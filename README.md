# Развёртывание Analytics DayZ Servers
1. Склонируйте репозиторий:

   ```bash
   git clone https://github.com/Maglctea/analytics_dayz_servers.git
   cd analytics_dayz_servers
   ```

2. Скопируйте шаблон и заполните `.env` своими значениями:

   ```bash
   cp .env.example .env
   ```

3. Запустите проект:

   ```bash
   docker compose up -d --build
   ```
