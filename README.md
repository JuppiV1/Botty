# BottyRPG — Phase 1 foundation

BottyRPG is a new, independently implemented Discord RPG project. This Phase 1 package establishes the application foundation; it does not yet include the full RPG feature set or import live player records.

## Clean-room and data-safety rules

- This implementation is newly written. The previous Botty repository is used only as a functional and database-compatibility reference.
- No IdleRPG source files, translations, artwork, or copied documentation are included in this package.
- The previous repository and its PostgreSQL database must remain untouched during development.
- Do not point this new application at the old database. Phase 1 uses a separate database named `bottyrpg`.
- Legacy data import will be a later, separately tested step. It must start with a verified backup, a read-only schema/data audit, a mapping report, and a dry run. Never run both bots as writers against the same player records.
- A project license has intentionally not been selected yet. Choose one after reviewing the complete provenance of any future assets and dependencies.

## Requirements

- Python 3.11+
- Docker Desktop with Docker Compose
- A Discord application and bot token

## Windows PowerShell setup

```powershell
Copy-Item .env.example .env
notepad .env
```

Set a long random `POSTGRES_PASSWORD`, your `DISCORD_BOT_TOKEN`, and your Discord numeric user ID in `BOT_OWNER_IDS` (comma-separated if there is more than one).

Start the isolated services:

```powershell
docker compose up -d
```

Create and activate a virtual environment, then install the project:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Run database migrations and start the bot:

```powershell
python -m bottyrpg migrate
python -m bottyrpg
```

## Phase 1 commands

- `/about` — application version and source link.
- `/health` — checks Discord process, PostgreSQL, and Redis availability.
- `/admin ping` — owner-only permission-gated test command.

The bot does not sync global slash commands until it has successfully connected and initialized its services. For development, set `DISCORD_GUILD_ID` only if you later add that optional setting; it is not required in this foundation.

## Tests and checks

```powershell
python -m unittest discover -s tests -v
python -m compileall -q bottyrpg tests
```

## Current limitations

Phase 1 intentionally does not implement player creation, economy, inventory, combat, trading, raids, hunting, AI chat, image hosting, or legacy import. Those features will be designed and tested as independent modules in later phases. The database migration runner is idempotent and tracks applied migration filenames.

## Legacy data preservation

Read [the migration safety plan](docs/legacy-data-migration.md) before touching any existing Botty data. No import command is provided in Phase 1 by design.
