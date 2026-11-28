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
and the `SERVER_SSH_PRIVATE_KEY` secret. The runner builds and uploads the
application image. The workflow can also be run manually.
The admin panel listens on VPS loopback; use `ssh -L 8100:127.0.0.1:8100 dayz`
and open <http://localhost:8100>. Monitoring is available through the optional
`monitoring` Compose profile.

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
port lookup uses Steam's DayZ listings to match game addresses and ports, and
checks common A2S ports when the listing is missing or ambiguous. Cards with no
unique match stay in the database without live status.

## Contacts
<hr/>

* [Telegram](https://t.me/maglctea)
* [VK](https://vk.com/maglctea)
* Discord: _**.magictea**_
