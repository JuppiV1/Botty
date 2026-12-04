# Botty

Botty is a Discord bot with an Ollama-powered chat assistant and an integrated RPG game.

## Features

- Discord chat and help modes powered by a local Ollama model
- RPG characters, classes, equipment, adventures and battles
- Hunting encounters and a player-to-player market
- Gods, God Monsters, raids and player progression
- Server, economy and moderation utilities
- PostgreSQL persistence and Redis-backed coordination

## Requirements

- Python 3.11 or newer
- Docker Desktop (for PostgreSQL, Redis and the image service)
- A Discord application and bot token
- Ollama, if you want to use the AI chat features

## Setup

1. Clone this repository.
2. Create your environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

3. Set `DISCORD_BOT_TOKEN` and `POSTGRES_PASSWORD` in `.env`. Use the same PostgreSQL password in `bottyrpg/config.toml`.
4. Create the local RPG configuration:

   ```powershell
   Copy-Item bottyrpg/config_example.toml bottyrpg/config.toml
   ```

5. Edit `bottyrpg/config.toml`. Set its PostgreSQL password to match `.env`, then set the required Discord IDs.
6. Start the supporting services:

   ```powershell
   docker compose up -d
   ```

7. Install Python dependencies and start Botty:

   ```powershell
   py -m pip install -r requirements.txt
   py discord_botty.py
   ```

Never commit `.env`, `bottyrpg/config.toml`, database files or API credentials.

## Configuration

- `.env.example` documents the environment variables used by the main bot.
- `bottyrpg/config_example.toml` is the template for the RPG module.
- `BOTTY_SOURCE_URL` controls the source link displayed by the bot. It defaults to this repository.
- `BOT_PREFIX` controls the prefix used by Botty and the RPG module.
- PostgreSQL and Redis connection settings are stored in `bottyrpg/config.toml`.

## Development

Run the RPG regression tests:

```powershell
py -m unittest discover -s bottyrpg/tests -v
py -m compileall -q bottyrpg discord_botty.py botty_help.py
```

Feature notes:

- [Hunting](HUNTING.md)
- [God system](GOD_SYSTEM_UPDATE.md)
- [City development](CITY_DEVELOPMENT.md)
- [Image storage](IMAGE_STORAGE.md)

## License and attribution

Botty contains original Botty code and modifications alongside code derived from the IdleRPG project. The inherited portions remain under the GNU Affero General Public License v3.0 or later. Their original copyright and license notices are retained in the relevant files; see [bottyrpg/LICENSE](bottyrpg/LICENSE).

If you modify and operate the AGPL-covered portions over a network, comply with the applicable source-code offer requirements, including AGPL section 13.
