"""Restore existing Discord cards without publishing messages or broker events."""

import argparse
import asyncio
import ipaddress
import logging
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit

import a2s
import aiohttp
import discord
from sqlalchemy import select, text

from dayz.config import BotConfig, DBConfig
from dayz.infrastructure.db.core import create_engine, create_session_factory
from dayz.infrastructure.db.models.server import PVEServer, PVPServer

STEAM_SERVER_LOOKUP = 'https://api.steampowered.com/ISteamApps/GetServersAtAddress/v0001/'
DAYZ_APP_ID = 221100
logger = logging.getLogger(__name__)


def parse_invite(url: str) -> str:
    # Older cards sometimes prepended discord.gg to an already complete invite.
    while url.startswith('https://discord.gg/https://'):
        url = url.removeprefix('https://discord.gg/')
    invite = urlsplit(url)
    parts = invite.path.strip('/').split('/')
    if invite.hostname == 'discord.gg' and len(parts) == 1:
        return parts[0]
    if invite.hostname in {'discord.com', 'discordapp.com'} and len(parts) == 2 and parts[0] == 'invite':
        return parts[1]
    raise ValueError('invalid Discord invite')


def parse_card(message: discord.Message, guild_id: int) -> dict:
    embed = message.embeds[0]
    fields = {field.name: field.value for field in embed.fields}
    endpoint = next((field for field in fields if field.startswith(':link:')), None)
    address, port = None, None
    if endpoint:
        address, separator, port_text = endpoint.removeprefix(':link:').strip().rpartition(':')
        if not separator or not address or not port_text.isascii() or not port_text.isdecimal():
            raise ValueError('invalid game endpoint')
        port = int(port_text)
        if not 1 <= port <= 65535:
            raise ValueError('invalid game port')

    review_links = [
        urlsplit(button.url)
        for row in message.components
        for button in row.children
        if getattr(button, 'label', None) == 'Отзывы сервера' and getattr(button, 'url', None)
    ]
    if len(review_links) != 1:
        raise ValueError('expected one review link')
    review = review_links[0]
    parts = review.path.strip('/').split('/')
    if (review.scheme != 'https' or review.hostname not in {'discord.com', 'discordapp.com'}
            or len(parts) not in {3, 4} or parts[:2] != ['channels', str(guild_id)]):
        raise ValueError('invalid review link')

    card = {
        'name': embed.title,
        'address': address,
        'port': port,
        'mode': fields['Режим'],
        'registration_type': fields['Регистрация'],
        'description': embed.description,
        'invite_code': parse_invite(embed.author.url or ''),
        'banner_url': embed.image.url,
        'message_id': message.id,
        'forum_id': int(parts[2]),
    }
    if not all(value for key, value in card.items() if key not in {'address', 'port'}):
        raise ValueError('missing required card data')
    return card


async def read_cards(config: BotConfig) -> dict:
    batches = {}
    async with discord.Client(intents=discord.Intents.none()) as client:
        await client.login(config.bot_token)
        for model, channel_id in ((PVPServer, config.pvp_channel_embeds_id),
                                   (PVEServer, config.pve_channel_embeds_id)):
            channel = await client.fetch_channel(channel_id)
            if not isinstance(channel, discord.TextChannel) or channel.guild.id != config.guild_id:
                raise ValueError(f'Unexpected card channel: {channel_id}')
            cards = []
            async for message in channel.history(limit=None):
                if message.author.id != client.user.id or not message.embeds:
                    continue
                try:
                    cards.append(parse_card(message, config.guild_id))
                except (KeyError, ValueError, AttributeError) as exc:
                    raise ValueError(f'Invalid card {message.jump_url}: {exc}') from exc
            duplicates = [name for name, count in Counter(card['name'] for card in cards).items() if count > 1]
            if not cards or duplicates:
                raise ValueError(f'{model.__tablename__}: cards={len(cards)}, duplicate names={duplicates}')
            print(f'{model.__tablename__}: {len(cards)} cards, '
                  f'{sum(card["port"] is None for card in cards)} missing game endpoints', flush=True)
            batches[model] = cards
    return batches


async def import_cards(session_factory, batches: dict) -> None:
    async with session_factory.begin() as session:
        await session.execute(text('LOCK TABLE pvp_servers, pve_servers IN SHARE ROW EXCLUSIVE MODE'))
        for model, cards in batches.items():
            existing = (await session.scalars(select(model))).all()
            by_message = {row.message_id: row for row in existing if row.message_id is not None}
            by_name = {row.name: row for row in existing}
            inserted = 0
            for card in cards:
                row = by_message.get(card['message_id'])
                if row is not None:
                    continue
                if card['name'] in by_name:
                    raise ValueError(f'{model.__tablename__}: {card["name"]!r} already has a different message ID')
                session.add(model(**card))
                inserted += 1
            print(f'{model.__tablename__}: {inserted} new, {len(cards) - inserted} already imported', flush=True)


def normalized_name(name: str) -> str:
    return re.sub(r'[^\w]+', '', unicodedata.normalize('NFKC', name).casefold())


async def steam_ports(http: aiohttp.ClientSession, address: str, semaphore: asyncio.Semaphore) -> dict[int, set[int]]:
    async with semaphore:
        try:
            async with http.get(STEAM_SERVER_LOOKUP, params={'addr': address}) as response:
                response.raise_for_status()
                servers = (await response.json(content_type=None)).get('response', {}).get('servers', [])
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            logger.warning('Steam lookup failed for %s: %s', address, exc)
            return {}

    ports: dict[int, set[int]] = {}
    for server in servers:
        if server.get('appid') != DAYZ_APP_ID:
            continue
        game_port = server.get('gameport')
        host, _, port = server.get('addr', '').rpartition(':')
        if game_port and host == address and port.isascii() and port.isdecimal() and 1 <= int(port) <= 65535:
            ports.setdefault(game_port, set()).add(int(port))
    return ports


async def discover_port(server, listing: dict[int, set[int]], unique_endpoint: bool,
                        semaphore: asyncio.Semaphore) -> int | None:
    # A2S answers may belong to another game instance sharing the same address.
    registered = listing.get(server.port, set())
    # Older cards can contain an outdated game port; require a name match in that case.
    catalog_ports = set().union(*listing.values())
    candidates = dict.fromkeys((*sorted(catalog_ports), server.port, server.port + 1, server.port + 2,
                                server.port + 3, 2303, 2305, 27016, 27015))
    expected = normalized_name(server.name)
    async with semaphore:
        matches = []
        for port in candidates:
            if not 1 <= port <= 65535:
                continue
            try:
                info = await asyncio.to_thread(a2s.info, (server.address, port), timeout=1.5)
            except (TimeoutError, OSError, a2s.BrokenMessageError, a2s.BufferExhaustedError, ValueError):
                continue
            if not isinstance(info, a2s.SourceInfo) or not (
                    info.game_id == DAYZ_APP_ID or info.folder.casefold() == 'dayz'):
                continue
            invite_codes = re.findall(r'(?:discord\.gg/|discord\.com/invite/)([\w-]+)', info.server_name, re.I)
            if normalized_name(info.server_name) == expected or (
                    unique_endpoint and port in registered and server.invite_code in invite_codes):
                matches.append(port)
            elif unique_endpoint and port in registered:
                logger.warning('Check Steam listing for %s: A2S name is %r, query port %s',
                               server.name, info.server_name, port)
        return matches[0] if len(matches) == 1 else None


async def discover_ports(session_factory) -> None:
    semaphore = asyncio.Semaphore(8)
    models = (PVPServer, PVEServer)
    async with session_factory() as session:
        rows = [row for model in models for row in (await session.scalars(select(model))).all()]
    pending = [row for row in rows if row.query_port is None and row.address and row.port]
    addresses = sorted({row.address for row in pending if is_ip_address(row.address)})
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as http:
        listings = dict(zip(addresses, await asyncio.gather(*(steam_ports(http, address, semaphore)
                                                              for address in addresses))))
    game_endpoints = Counter((row.address, row.port) for row in rows)
    ports = await asyncio.gather(*(
        discover_port(row, listings.get(row.address, {}),
                      game_endpoints[row.address, row.port] == 1, semaphore)
        for row in pending
    ))
    candidates = Counter((row.address, port) for row, port in zip(pending, ports) if port is not None)
    async with session_factory.begin() as session:
        await session.execute(text('LOCK TABLE pvp_servers, pve_servers IN SHARE ROW EXCLUSIVE MODE'))
        current = [row for model in models for row in (await session.scalars(select(model))).all()]
        by_id = {(type(row), row.id): row for row in current}
        occupied = {(row.address, row.query_port) for row in current if row.query_port is not None}
        for server, port in zip(pending, ports):
            endpoint = (server.address, port)
            if port is None or endpoint in occupied or candidates[endpoint] != 1:
                print(f'{server.__tablename__}: no unique query port for {server.name}', flush=True)
                continue
            row = by_id.get((type(server), server.id))
            if (row and row.query_port is None and
                    (row.name, row.address, row.port) == (server.name, server.address, server.port)):
                row.query_port = port
                print(f'{server.__tablename__}: {server.name} query_port={port}', flush=True)


def is_ip_address(address: str) -> bool:
    try:
        ipaddress.ip_address(address)
    except ValueError:
        return False
    return True


async def main(action: str) -> None:
    if action in {'check', 'import'}:
        batches = await read_cards(BotConfig())
        if action == 'check':
            return
    config = DBConfig()
    engine = create_engine(config.full_url, config.echo)
    try:
        session_factory = create_session_factory(engine)
        if action == 'import':
            await import_cards(session_factory, batches)
        else:
            await discover_ports(session_factory)
    finally:
        await engine.dispose()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'import', 'discover-ports'))
    asyncio.run(main(parser.parse_args().action))
