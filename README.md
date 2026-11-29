# Analytics DayZ servers

<hr/>

## Initialation
<hr/>

1. Rename .env.simple to .env and edit this file

<hr/>

## Deploy and restore

Copy `.env` to the deployment checkout on the VPS, restrict it to mode `600`,
and set `DB_HOST=db`, `DB_PORT=5432`, `BROKER_HOST=rabbitmq` and
`STORAGE_MEDIA_FOLDER=/app/media`. Start the application with:

```bash
docker compose up --build --detach --wait
```

GitHub Actions deploys `main` to the checkout at `COMPOSE_FOLDER_PATH` using
`REMOTE_SERVER_HOST`, `REMOTE_SERVER_USERNAME`, `REMOTE_SERVER_HOST_KEY`
and the `SERVER_SSH_PRIVATE_KEY` secret. The workflow builds the application
image on the VPS and can also be run manually.

On the VPS, Caddy exposes the admin panel at <https://159.194.236.29/login>
and Grafana at <https://159.194.236.29/grafana/>. Compose publishes the upstream
ports on loopback for Caddy. The host service and its configuration are in
`deploy/caddy/`; install them as `/etc/systemd/system/dayz-caddy.service` and
`/etc/dayz-caddy/Caddyfile`, with `DAYZ_PUBLIC_IP` in `/etc/dayz-caddy.env`.
Caddy runs as `dayz-caddy`, requires inbound TCP ports 80 and 443, and renews
the Let's Encrypt IP certificate automatically.

For this deployment, set `COMPOSE_PROFILES=monitoring`, `GRAFANA_PASSWORD`,
`GRAFANA_ROOT_URL=https://159.194.236.29/grafana/`, `API_SECURE_COOKIES=true`,
and `API_FORWARDED_ALLOW_IPS` (the Compose network gateway IP) in the VPS `.env`.

PostgreSQL listens on host loopback by default. Set
`POSTGRES_BIND_ADDRESS=0.0.0.0` in the VPS `.env` to publish port 5432 on all
IPv4 interfaces. The current PostgreSQL configuration does not enable TLS.

On a fresh database, restore existing Discord cards before starting the bot:

```bash
docker compose up -d --wait db rabbitmq
docker compose build bot
docker compose run --rm --no-deps bot alembic upgrade head
docker compose run --rm --no-deps -w /app/src bot python -m dayz.application.restore_servers check
docker compose run --rm --no-deps -w /app/src bot python -m dayz.application.restore_servers import
docker compose run --rm --no-deps -w /app/src bot python -m dayz.application.restore_servers discover-ports
docker compose up --build --detach --wait
```

`import` preserves existing message and forum IDs; it is safe to rerun. The
port lookup checks Steam-listed and common DayZ query ports via A2S. It verifies
the server name or Discord invite before updating a card. Steam listings whose
names differ are reported for review because the game address may have been reused.

## Contacts
<hr/>

* [Telegram](https://t.me/maglctea)
* [VK](https://vk.com/maglctea)
* Discord: _**.magictea**_
