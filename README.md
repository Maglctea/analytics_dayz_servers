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
The admin panel and Grafana listen on VPS loopback. Use
`ssh -N -L 8100:127.0.0.1:8100 -L 3000:127.0.0.1:3000 dayz` and open
<http://localhost:8100> or <http://localhost:3000>. To enable monitoring on a
deployment, set `COMPOSE_PROFILES=monitoring` and `GRAFANA_PASSWORD` in the
server's `.env` before starting Compose.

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
