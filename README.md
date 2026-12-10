# BottyRPG

BottyRPG is a clean-room, independently implemented Discord RPG project. The current branch contains the application foundation, destination database schema, and a first-pass legacy-data archive tool. The actual RPG gameplay systems are still being built.

## Clean-room and provenance

- The current application package is independently authored and does not include the previous IdleRPG-derived implementation.
- Earlier commits in this repository did contain code derived from IdleRPG under AGPL-3.0. Those commits remain in Git history; this branch cleanup does not rewrite history or erase provenance.
- Do not copy or adapt historical implementation code, translations, artwork, or documentation into the new application.
- Feature notes under docs/feature-specs/ are requirements for future independent implementation, not working code.
- A project license has not yet been selected. Decide it only after reviewing all future code and asset provenance.

## Data safety

- Keep the original Botty checkout, containers, PostgreSQL volume, and database unchanged.
- The new application uses a separate PostgreSQL database named bottyrpg.
- Never connect the new bot to the legacy production database.
- The original backup must remain unchanged and outside Git.
- The legacy archive tool defaults to a read-only dry run. Its explicit --apply mode writes a lossless raw archive into the new database only; it does not populate gameplay tables or perform cutover.
- Do not run both bot versions as writers against the same player records.

See the legacy data audit (docs/legacy-data-mapping.md), migration safety plan (docs/legacy-data-migration.md), and handoff (BOTTYRPG_HANDOFF.md) before any data operation.

## Requirements

- Python 3.11+
- Docker Desktop with Docker Compose
- A Discord application and bot token

## Windows PowerShell setup

```powershell
Copy-Item .env.example .env
notepad .env
docker compose up -d
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m bottyrpg migrate
python -m bottyrpg
```

Set a long random POSTGRES_PASSWORD, your DISCORD_BOT_TOKEN, and your Discord numeric user ID in BOT_OWNER_IDS. Never commit .env or database dumps.

## Current commands

- /about — show BottyRPG version and source.
- /health — check PostgreSQL and Redis.
- /admin ping — verify the configured owner permission gate.

The bot syncs slash commands after connecting to its services. Gameplay commands are not implemented yet.

## Legacy archive (not gameplay import)

After the destination migrations are applied, set LEGACY_DATABASE_URL to an isolated, read-only restored copy of the old backup and BOTTYRPG_DATABASE_URL to the separate new database. Run:

```powershell
python scripts/import_legacy.py
```

This reports the source fingerprint and row counts without writing. Only after reviewing the report and ensuring the destination is correct should the raw archive mode be considered:

```powershell
python scripts/import_legacy.py --apply
```

Do not use --apply against production or an unverified source. This step preserves source rows in legacy_import_rows; it does not convert them into playable characters, inventory, guilds, or balances. A read-only normalization preflight is available after archiving a batch:

```powershell
python scripts/plan_legacy_materialization.py --batch-id 1
```

Replace 1 with the batch ID printed by the archive importer. This checks expected destination row counts and important source relationships without writing. Any blocking references must be resolved before a normalized importer is built or run. A normalized importer and full reconciliation remain separate future gates.

## Tests

```powershell
python -m unittest discover -s tests -v
python -m compileall -q bottyrpg tests scripts
```
