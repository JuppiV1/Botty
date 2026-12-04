# BottyRPG → Botty integration: status & handoff

> **Current-state note (Botty(6) source):** This note supersedes older historical
> round entries below where they conflict. The current `docker-compose.yml` uses
> `gelbpunkt/okapi:latest` (not `gelbpunkt/okapi-rewrite`). The current
> `bottyrpg/config.toml` has `media_fallback = ""`; external Catbox/ImgBB/Imgur/0x0
> upload fallback is disabled. `IMAGE_STORAGE.md` describes the current local-storage
> behavior. Older round notes about Catbox or the Okapi rewrite are historical and
> should not be treated as current deployment instructions.


Source: https://github.com/Gelbpunkt/IdleRPG (AGPL-3.0, see `bottyrpg/LICENSE`) copied wholesale into `bottyrpg/`
and wired into `discord_botty.py`. This file is both the user guide and the notes for any Claude/dev continuing the work.

## Run it
1. `docker compose up -d`  (Postgres 16 + Redis 7 + Okapi image API; schema auto-loads from `bottyrpg/schema.sql`)
2. `pip install -r requirements.txt`   (Python 3.11+)
3. `python discord_botty.py`
4. In Discord: `%create` (make a character), `%rpgprofile`... BottyRPG commands use Botty's prefix, set in one place: `BOT_PREFIX` in `discord_botty.py` (or `BOT_PREFIX` in `.env`; default is now `b`, so `bcreate`, `brpgprofile`, `bhelp`). Examples in older notes below use `%`; read that as "your prefix". Help is unified: `/help` (or `%help`, legacy `%rpghelp`) shows Botty + BottyRPG together; `/help topic:<command|module>` for details.

Env switches (`.env`): `BOTTYRPG_ENABLED=0` disables the module; `BOTTYRPG_MEMBERS_INTENT=1` turns on the Server Members intent
(must also be enabled in the Discord Developer Portal). If Postgres/Redis are down Botty still starts, without BottyRPG.
Config for the game lives in `bottyrpg/config.toml` (no bot token needed there).

## What was changed from upstream
- Package namespaced: `classes/ utils/ cogs/` → `bottyrpg.classes / bottyrpg.utils / bottyrpg.cogs` (all imports + extension names rewritten).
- `bottyrpg/paths.py`: assets/locales/config resolved from the package dir, not the CWD (Botty keeps its own `data/`).
- `classes/bot.py`: upstream `Bot` split into `BottyRPGMixin` (`init_bottyrpg`, `setup_bottyrpg`, `close_bottyrpg`) +
  a thin standalone `Bot`. `Botty(BottyRPGMixin, commands.Bot)` uses the mixin. BottyRPG's global cooldown check only applies to
  commands from `bottyrpg.*` cogs, so Botty's own commands are unaffected.
- `tomli` → stdlib `tomllib`; token in config optional; `shard_ids` defaults to `[0]`; Sentry only if `sentry_url` is non-empty.
- `sly` lexer/parser (unmaintained) → `cogs/maths/evaluator.py`, a safe `ast`-based calculator (no eval; `^` = power; exponent/factorial caps).
- `aiowiki` (PyPI name is a different project) → `utils/wiki.py`, tiny MediaWiki client over aiohttp.
- `fantasy_names` (unpublished) → `utils/weapon_names.py`.
- i18n: locales without a compiled `.mo` fall back to English.
- `schema.sql`: removed `GRANT ... TO prest` lines (role doesn't exist; would abort Docker init).
- Renamed BottyRPG commands that collided with Botty's: `profile`→`rpgprofile` (aliases `me`, `p`), `status`→`adventurestatus` (alias `s`), dropped alias `about` on `web`, upstream BottyRPG help menu was removed and merged into Botty's unified `/help` (`botty_help.py`).
- `bottyrpg.py` / `launcher.py` (upstream multi-cluster launchers) are kept but unused; they need `uvloop` (Linux only) and were not ported.

## Verified
- All 36 cogs (35 BottyRPG; the Genshin cog has since been removed) load together with zero command/alias collisions (186 commands).
- `setup_bottyrpg()` against real Postgres 16 + Redis 7: schema loads clean, pool/redis connect, ranks query, cooldowns, adventure helpers work.
- Calculator safety/precedence checked (`__import__`, `9**9**9`, `1/0`, reserved names).
- **NOT verified:** live Discord gateway behavior (no token in the sandbox), every individual game command, external services.

## TODO / next steps for the next Claude
1. Fill placeholder IDs in `bottyrpg/config.toml` `[game]` (raid_channel, gm_log_channel, helpme_channel, bot_event_channel, support_server_id, ...)
   — cogs that post to these channels will fail silently/with errors until set. `game_masters` is already the owner ID.
2. "Modern commands": BottyRPG commands are prefix-only (`@commands.command`). Converting to hybrid/slash is NOT done: there are ~186 commands vs Discord's
   100 global slash limit, so group them (`commands.hybrid_group`) or convert only the core set (create, profile, adventure, crates, steal, guild...),
   add `app_commands.describe`, and replace upstream `locale_doc` docstrings where descriptions exceed 100 chars. Then `bot.tree.sync()` (Botty's `setup_hook` already syncs).
3. Smoke-test commands live: `%create`, `%rpgprofile`, `%adventure 1`, `%adventurestatus`, `%crates`, `%daily`, `%guild create`, `%raid` etc.; fix any runtime errors.
4. Features needing external keys (leave off or provide in `config.toml`): patreon, vote (top.gg), imgur, okapi image API, proxy.
   `cogs/shard_communication` works single-process over Redis pub/sub; `wait_for_dms` depends on it.
5. Seasonal cogs (`halloween`, `easter`, `valentine`, `wintersday`, `snowballfight`) are present but not in `initial_extensions`; add them in `config.toml` to enable.
6. Optional modernization: type hints/ruff pass over `bottyrpg/`, replace `execute_command("SET"...)` in `classes/bot.py` with redis-py high-level calls, port `discord.ui` usages to v2 components.
7. Licensing: BottyRPG is AGPL-3.0. If other people use this bot, you must offer them the (modified) source of the whole bot.

## Changes after the first handoff
- **Genshin removed**: `genshin_cog.py`, `/resin`, the Genshin help section, and the whole `data/` folder (characters/guides/cache/profiles) are gone.
- **Unified help**: `botty_help.py` is loaded from `setup_hook`. BottyRPG's `IdleHelp`/`CogMenu`/`SubcommandMenu` were deleted from `bottyrpg/cogs/help/__init__.py` (`chunks` is kept, other cogs import it).
- **Okapi**: `docker-compose.yml` has an `okapi` service (`gelbpunkt/okapi:latest`, published on 127.0.0.1:3000) and `config.toml` uses `okapi_url = "http://localhost:3000"`. NOT verified: the Docker Hub image was last pushed ~6 years ago, and the port/endpoints/auth were not tested. If profile/adventure images fail, check `docker compose logs okapi` or try `gelbpunkt/okapi-rewrite` (what upstream's podman unit uses).

## Round 3: chess removed, BottyRPG rename, admin tools
- **Chess removed**: `cogs/chess`, `utils/chess.py`, its extension in `config.toml`, the `chess` requirement(s), and the `chess_*` tables in `schema.sql`.
  An already-initialised database still has those tables; they are unused. To drop them:
  `DROP TABLE IF EXISTS chess_matches, chess_players CASCADE;`
- **Renamed IdleRPG -> BottyRPG**: package `bottyrpg/`, mixin `BottyRPGMixin` (`init_bottyrpg` / `setup_bottyrpg` / `close_bottyrpg`),
  env vars `BOTTYRPG_ENABLED` / `BOTTYRPG_MEMBERS_INTENT`, gettext domain `bottyrpg` (`.po`/`.mo` files renamed), user-facing text.
  **Deliberately left alone**: upstream URLs (idlerpg.xyz, wiki, patreon, top.gg, GitHub/GitLab), the AGPL `LICENSE`, `CHANGELOG.md`,
  upstream deployment files (`scripts/`, `units/`, `.gitlab-ci.yml`, `.github/`), and the Postgres **database name** (`idlerpg`), because renaming it
  would orphan an existing database. To rename it too: `ALTER DATABASE idlerpg RENAME TO bottyrpg;` (connect to another DB first), then update
  `POSTGRES_DB` in `docker-compose.yml` and `postgres_name` in `bottyrpg/config.toml` + the default in `bottyrpg/utils/config.py`.
  Translations: strings that contained "IdleRPG" no longer match their `.po` msgids, so non-English locales show the English text for those lines.
- **Security fix**: upstream's `is_gm()` returned True for everyone when `is_beta = true` (it is, in `config.toml`), which exposed every `gm*` command
  (`gmgive`, `gmxp`, `gmitem`, `gmdelete`, `gmban`, ...) to all users. It now only allows `[game] game_masters`.
- **New owner-only cog** `bottyrpg/cogs/rpgadmin` (`%gm` (renamed from `%rpgadmin`; the `%ra` alias was dropped)): `money`, `xp`, `level`, `weapon`, `crate`, `booster`, `look`.
  Locked by `is_rpg_admin()` (`utils/checks.py`) to Botty's `owner_id` (set in `discord_botty.py`); fails closed if no owner is set.
  Changes are logged via the `bottyrpg.rpgadmin` logger. XP changes don't trigger level-up rewards (same as `gmxp`).
- **Help**: `botty_help.py` now has curated BottyRPG categories (`RPG_SECTIONS`: start, character, adventure, economy, guilds/family, battles/games)
  built from the live command list, plus an owner-only admin section. The per-module dropdown entries remain. `/help topic:rpg-start` etc. work too.
- Not verified: no Discord/Postgres in the sandbox. Syntax, import resolution and the help layout (with stubbed discord) were checked; commands were not run live.

## Round 4: Okapi fix + `%gm`
- **Okapi**: compose now uses `gelbpunkt/okapi-rewrite` (what upstream actually runs) with `okapi/config.json` mounted. Run `python setup_okapi.py` once to
  download the example config, edit token/port to match `bottyrpg/config.toml`, then `docker compose up -d`. Not verified (no network/Docker in the sandbox).
- All Okapi calls go through `BottyRPGMixin.okapi_request()` (timeout, status/JSON/URL validation, `OkapiError`). `%p`/`%rpgprofile` falls back to the embed
  profile (`%profile2`) if Okapi fails; `%adventures`, `%background` overlays and `pixelfy/edgy/invert/oil` show a short "image service unavailable" message.
  The real reason is logged under the `bottyrpg.okapi` logger.
- `%rpgadmin` -> `%gm` (subcommands unchanged: money, xp, level, weapon, crate, booster, look). Upstream `gm*` commands (`gmgive`, `gmxp`, ...) already had the gm prefix and are untouched.

## Round 5: Okapi (gelbpunkt/okapi:latest) really needs
- The image is a Node app that requires `/okapi/config.json` (`{"proxy": null, "proxy_auth": null}`, see `okapi/config.json`) and has **no auth token / no Imgur**.
- Its `utils/download.js` only fetches through a private proxy, so `okapi/download.js` replaces it (direct fetch); both files are mounted in `docker-compose.yml`.
- Okapi may return raw image bytes instead of a URL; `okapi_request` accepts both and `okapi_attach` uploads bytes as a Discord attachment (profile + avatar filters done).
- Payloads/responses now match the legacy Okapi source: `genprofile` takes `damage/defense/swordName/shieldName/guild/pvpWins/adventure/icons`, CSS `color`, returns PNG bytes;
  `genadventures` returns 30 data-URL PNGs (shown with prev/next buttons as attachments); `genoverlay` returns base64 PNG (uploaded to Imgur as base64, or sent as a file if Imgur fails).
- Not run live (no Docker/Discord in the sandbox).

## Round 6
- `error_handler`: `utils.checks.X` -> `bottyrpg.utils.checks.X` (leftover from the namespace rename; it crashed every command error handler, e.g. "no character"). An AST scan of the whole project found no other undefined names.
- `config.toml`: `%follow` asserts 2-25 gods; the config only had one placeholder. Added 6 gods (Astraea, Drakath, Elysia, Sepulchure, Fortuna, Thorn) with luck boundaries. `user` IDs are unique fake placeholders (the gods dict is keyed by it). Edit freely; restart the bot.
- **`%gm god`** (owner only): `list`, `add "Name" <low> <high> [description]`, `edit "Name" <low> <high> [description]`, `remove <name>` (followers become Godless).
  Edits are saved to `bottyrpg/gods.json`, which then overrides the gods in `config.toml` (delete it to go back). Limits: 2-25 gods, luck 0.1-3.0. `gmmakeluck` now rounds the float boundaries.
- `%gods` (aliases `%godlist`, `%deities`): public paginated list of all gods with luck range + follower count (previously `%gods` fell through to the AI chat).

## Round 5: prefix fix, paginator fix, removals
- **Prefix**: single source of truth `BOT_PREFIX` (`discord_botty.py`, overridable via `.env`). It is pushed into `config.bot.global_prefix` at startup, so `prefix`, help text,
  the about embed and the AI-chat trigger all match. `settings prefix` (per-server DB prefix) is still not used for dispatch.
- **Paginator**: all button/select clicks are now acknowledged (`interaction.response.edit_message` / `defer`), fixing "<app> didn't respond in time" on `gods`, shops, etc.
- **Removed**: Telegram bot (`telegram_botty.py`, `TELEGRAM_*` env vars), BottyRPG `werewolf` and `trivia` cogs (+ `utils/werewolf.py`, `WerewolfMode` converter, config/help/POTFILES entries).

## Round 7: prefix `b`, fully dynamic prefix, help rebuilt from a full command scan
- **Prefix is now `b`** (`BOT_PREFIX` default in `discord_botty.py`, `global_prefix` in `bottyrpg/config.toml`). Change it in ONE place (`BOT_PREFIX` in `.env` or the default in `discord_botty.py`) and everything follows.
- **Nothing hardcodes the prefix any more**: `botty_help.py` renders every command/example/footer with the live prefix (`resolve_prefix()`); `discord_botty.py` messages use `P`/`BOT_PREFIX`; the AI system prompt says `<prefix>mode help`; the last stray `%help`, `%create`, `%follow`, `$chocolate` strings in BottyRPG cogs now use `ctx.clean_prefix` / `{prefix}`. Slash commands (`/help`, ...) are still mentioned as the slash alternative.
- **Letter prefix guard**: with a letter prefix, AI chat only triggers on `b <question>` (with a space), not on every message that starts with "b" ("bro", "bad day"). `bhelp`, `bcreate`... are still ordinary commands.
- **Help**: scanned all cogs (272 command definitions incl. subcommands; 136 visible top-level commands for a normal user). Added `ai` (Botty admin), the full `gm` tree (equip/class/race/follow/makegod/unmakegod/raidstats/create/godspawn), and new categories `Utility & Info`, `Supporter Perks`, plus an auto-generated `More Commands` category that lists any visible BottyRPG command not named in a curated category, so new commands can never go missing.
- **Known limit**: `settings prefix` (per-server DB prefix) still does not affect command dispatch; the prefix is global via `BOT_PREFIX`.
- Verified with a stubbed discord + the real scanned command list (prefix `b`, `a`, `%`, backtick render correctly; all embed field/size limits OK; every visible command reachable). NOT run against a live Discord gateway.


## Round 8: guild icon / image hosting without a public URL
- Symptom: `guild icon` (attachment) answered "`media_base_url` is not set in config.toml, so I can't host images." Cause: self-hosting needs a PUBLIC url that reaches `media_host:media_port`, and none was configured.
- Fix: new `[external] media_fallback = "catbox"` (set in `bottyrpg/config.toml`). With `media_base_url` empty, `ImageHost.publish()` uploads the image anonymously to catbox.moe and stores the short link (<= 60 chars, fits the varchar(60) columns). `media_base_url` set => self-hosting still wins. `media_fallback = ""` disables the fallback.
- All callers (guild icon, pet image, background/overlays via `Miscellaneous.get_imgur_url`) go through `ImageHost.publish()`.
- Privacy: images users submit go to a third-party host. To keep everything on your own machine, expose `media_port` publicly (reverse proxy / tunnel), set `media_base_url`, and clear `media_fallback`.
- Verified with a faked HTTP session only; the live catbox upload was NOT run (no network in the sandbox).
