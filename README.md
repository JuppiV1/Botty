# Botty

The integrated RPG game is derived from [IdleRPG](https://github.com/Gelbpunkt/IdleRPG) by Gelbpunkt and contributors. Its source retains the original copyright notices and is licensed under AGPL-3.0; see [LICENSE](LICENSE).

Botty is a Discord bot with a sarcastic chat personality, practical AI help mode, and an integrated RPG game. AI replies use a local Ollama server.

## Requirements

- Python 3.12+
- Discord application and bot token
- Ollama (default model: qwen3.5:9b)
- Docker Compose for PostgreSQL, Redis, and optional Okapi image rendering

## Windows setup

    git clone https://github.com/JuppiV1/Botty.git
    cd Botty
    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    Copy-Item .env.example .env
    notepad .env

Set DISCORD_BOT_TOKEN, OWNER_ID, and a strong POSTGRES_PASSWORD. AI and RPG are enabled by default; set AI_ENABLED=0 or BOTTYRPG_ENABLED=0 to disable either.

## Environment settings

| Variable | Purpose | Default |
|---|---|---|
| DISCORD_BOT_TOKEN | Discord bot token | required |
| OWNER_ID | Discord ID for owner-only commands | required |
| BOT_PREFIX | Command prefix | b |
| AI_ENABLED | AI replies (1/0) | 1 |
| OLLAMA_URL | Ollama chat endpoint | http://localhost:11434/api/chat |
| OLLAMA_MODEL | Local model | qwen3.5:9b |
| TARGET_CHANNEL_ID | Optional AI channel restriction | unset |
| GUILD_ID | Optional server ID | unset |
| BOTTYRPG_ENABLED | Load RPG (1/0) | 1 |
| BOTTYRPG_MEMBERS_INTENT | Enable member lookups | 0 |
| POSTGRES_DB / POSTGRES_USER | Compose database name/user | bottyrpg |
| POSTGRES_PASSWORD | Compose database password | required |

Never commit .env or share tokens/passwords.

## Ollama

    ollama pull qwen3.5:9b

Change OLLAMA_URL or OLLAMA_MODEL in .env if needed.

The owner-only `bthinking` command controls reply length and help-mode reasoning. `off` and `low` both disable Ollama thinking: `off` adds a direct-response instruction and shortens the output budget, while `low` uses the normal prompt and budget. `high` enables Ollama thinking only in `help` mode and increases that mode's output budget by 2.5×; it does not enable thinking or increase the chat-mode budget.

## RPG configuration and database

On first RPG startup, Botty copies bottyrpg/config_example.toml to bottyrpg/config.toml and stops so you can edit it. Set the database password and replace placeholder Discord IDs. The local config is ignored by Git because it can contain credentials.

Match the [database] settings in bottyrpg/config.toml to POSTGRES_DB, POSTGRES_USER, and POSTGRES_PASSWORD in .env. Redis defaults to 127.0.0.1:6379. Start services with docker compose up -d.

PostgreSQL mounts bottyrpg/schema.sql into its initialization directory. The official image runs it only when initializing a brand-new empty data directory; it will not rerun for an existing volume. Do not delete or recreate existing volumes. Back up existing databases and apply schema changes deliberately; do not re-import the full schema into an existing game database.

Okapi uses gelbpunkt/okapi:latest on localhost port 3000 and mounts okapi/config.json plus okapi/download.js. Image rendering is optional.

## Run

    python discord_botty.py

## Main commands

| Command | Purpose | Access |
|---|---|---|
| bhelp | Browse Botty and RPG commands | everyone |
| bcon / bcoff | Toggle no-mention chat | everyone |
| broast [@member] | Roast a player using BottyRPG stats (10-second AI cooldown; channel restriction applies) | everyone |
| bquest | Draw a personal ranked quest (24-hour draw cooldown; max 2 active quests) | everyone |
| bquests | View active quests and progress | everyone |
| bquestabandon <quest_id> | Abandon an active quest (does not reset draw cooldown) | everyone |
| bmode chat / bmode help | Change global AI mode | owner |
| bai on / bai off | Toggle AI replies | owner |
| bstatus | Show bot status | everyone |
| bthinking off/low/high | Set reply style and help-mode thinking | owner |
| breset | Clear conversation history | owner |
| btokens | Show last-request token usage | owner |
| bclean [amount] | Delete messages | administrator or owner |
| babout | Show Botty info | everyone |
| bshutdown | Shut down | owner |
| bcd | Show active personal and AI cooldowns (adventure timers: btimers) | everyone |
| bresetcd [@member] | Reset one player's personal cooldowns (defaults to yourself) | owner |
| btrialspawn [max_players] / btsp | Spawn a random-level private Trial (2-hour personal cooldown; default 10 players; owner may override cap) | everyone |
| btrialjoin <id> / btj | Join a Trial lobby by ID | everyone |
| btrials / bts | List active public Trials | everyone |
| btrialstart <id> / btstart | Start your Trial; locks the lobby | Trial Lead or owner |
| btrialprivate <id> / btpriv | Make your Trial private | Trial Lead or owner |
| btrialpublic <id> / btpub | Make your Trial public | Trial Lead or owner |
| btrialkick <id> @member / btk | Remove a player before the Trial starts | Trial Lead or owner |
| btrialattack <id> / bta | Spend 1 stamina to attack a started Trial boss | participant |
| btrialstatus <id> / btst | View Trial boss and lobby status | everyone (public) or authorized private members |
| btrialstamina / btm | Check Trial stamina (5 max; +1 every 10 minutes) | everyone |
| btrialmedals / btmed | Check your Trial medal balance | everyone |
| btrialshop / btshop | Browse the Trial medal shop | everyone |
| btrialbuy <time/luck/money> [amount] / btbuy | Buy boosters with Trial medals | everyone |

Mention Botty to address it directly. No-mention chat is per-user opt-in. Quest progress is earned only from successful completed adventures at the required difficulty; rewards are granted once when a quest completes. Community Trials are persistent, ID-based boss lobbies. Each spawn rolls a random boss level, starts private, and sends the creator its ID by DM. The creator is the Trial Lead and can change visibility, start the battle, and kick players before it starts. Public Trials appear in `btrials`; lobby messages show the current roster, player cap, boss HP, and expiry. Empty waiting lobbies automatically become public when fewer than 45 minutes remain. Every Trial expires two hours after creation. A Trial accepts up to 10 players by default; only the bot owner can override that cap when spawning. Players spend one Trial stamina per attack (5 maximum, regenerating one every 10 minutes). The Lead starts the battle manually, after which the lobby is locked. Trial attack damage uses half the raid-stat multiplier. Spawning has a 2-hour per-user cooldown, visible in `bcd` and resettable with owner-only `bresetcd`. Only players who dealt damage receive Trial medals; medals can be spent on boosters in the Trial shop.

## Troubleshooting

- Login: verify DISCORD_BOT_TOKEN and bot permissions.
- Message visibility: enable Message Content Intent in Discord Developer Portal.
- Owner commands: verify OWNER_ID.
- Ollama: check server, endpoint, and installed model.
- RPG: check Docker health and matching credentials in bottyrpg/config.toml.
- Images: inspect docker compose logs okapi.

## Credits and license

The integrated RPG game is derived from IdleRPG by Gelbpunkt and contributors. RPG source retains original copyright headers and AGPL-3.0 terms.
