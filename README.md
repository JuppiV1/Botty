# Botty

Botty is a Discord bot with a sarcastic chat personality and a practical AI help mode, powered by a local [Ollama](https://ollama.com/) model. The project also includes an integrated BottyRPG module.

Repository: https://github.com/JuppiV1/Botty

## Features

- **Local AI chat:** uses Ollama; the default model is `qwen3.5:9b`.
- **Chat mode:** short, sarcastic, casual replies.
- **Help mode:** useful explanations, problem solving, and code generation.
- **Per-user chat opt-in:** users can enable or disable no-mention chat in a channel.
- **Discord commands:** prefix and slash-command support.
- **BottyRPG integration:** RPG functionality backed by PostgreSQL and Redis.
- **Optional channel restriction:** configure a target channel for AI replies.

Botty sends prompts to your local Ollama server. It does not require a hosted AI API key.

## Requirements

- Windows, macOS, or Linux
- Python 3.12 recommended
- A Discord application and bot token
- [Ollama](https://ollama.com/) with the configured model available locally
- Docker Desktop / Docker Compose for the BottyRPG PostgreSQL and Redis services

## Setup (Windows PowerShell)

### 1. Get the project and create a virtual environment

```powershell
git clone https://github.com/JuppiV1/Botty.git
cd Botty
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, you can run the environment's Python directly with `\.venv\Scripts\python.exe`.

### 2. Configure environment variables

Create a local `.env` file:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set at least:

```dotenv
DISCORD_BOT_TOKEN=your_discord_bot_token
BOT_PREFIX=b
OLLAMA_URL=http://localhost:11434/api/chat
OLLAMA_MODEL=qwen3.5:9b
AI_ENABLED=1
```

Optional settings:

| Variable | Purpose | Default |
|---|---|---|
| `BOT_PREFIX` | Prefix used for Botty's text commands and AI trigger | `b` |
| `OLLAMA_URL` | Ollama chat API endpoint | `http://localhost:11434/api/chat` |
| `OLLAMA_MODEL` | Local Ollama model name | `qwen3.5:9b` |
| `AI_ENABLED` | Enable AI replies at startup (`1` or `0`) | `1` |
| `TARGET_CHANNEL_ID` | Optional channel ID where AI replies are allowed | unset |
| `GUILD_ID` | Optional Discord server ID used for guild command syncing / channel filtering | unset |
| `BOTTYRPG_ENABLED` | Enable the integrated RPG module (`1` or `0`) | `1` |
| `BOTTYRPG_MEMBERS_INTENT` | Enable the Discord members intent for RPG member lookups | `0` |

Keep your real `.env` file private. Do not commit bot tokens, passwords, or other secrets.

### 3. Start Ollama

Install and start Ollama, then make sure the model configured in `OLLAMA_MODEL` is available. For the default configuration:

```powershell
ollama pull qwen3.5:9b
```

Confirm Ollama is running before starting Botty.

### 4. Start the RPG services

If you want to use the integrated BottyRPG module, configure its database settings and start the services:

```powershell
docker compose up -d
```

PostgreSQL and Redis are defined in `docker-compose.yml`. If you only want the basic AI Discord bot, set `BOTTYRPG_ENABLED=0` in `.env`.

### 5. Run Botty

```powershell
python discord_botty.py
```

Keep the terminal open while the bot is running.

## Using Botty

The default text prefix is `b`. You can change it with `BOT_PREFIX` in `.env`.

| Command | Description |
|---|---|
| `bhelp` | Show the available Botty commands and help |
| `bcon` | Enable no-mention chat for yourself in the current channel |
| `bcoff` | Disable your no-mention chat |
| `bmode chat` | Switch the bot to Chat mode (owner only) |
| `bmode help` | Switch the bot to Help mode (owner only) |
| `bmode` | Show the current mode (owner only) |
| `bai on` / `bai off` | Enable or disable AI replies globally (owner only) |
| `bstatus` | Show the current bot and chat status |
| `bthinking off`, `low`, or `high` | Set the model's response depth (owner only) |
| `breset` | Clear conversation history (owner only) |
| `btokens` | Show token usage for the last AI request (owner only) |
| `bclean [amount]` | Delete messages (administrator/owner only) |
| `babout` | Show information about Botty |
| `bshutdown` | Shut down the bot (owner only) |

Slash-command equivalents are available for supported hybrid commands. You can also mention Botty to address it directly. No-mention chat is enabled per user with `bcon` and disabled with `bcoff`.

## Troubleshooting

- **Bot does not log in:** check that `DISCORD_BOT_TOKEN` is correct and that the bot is invited to your server.
- **Bot does not see messages:** enable the Message Content Intent for your bot in the Discord Developer Portal.
- **Ollama is not responding:** make sure Ollama is running, the `OLLAMA_URL` is correct, and the configured model is installed.
- **RPG module does not start:** check that Docker containers are running and that the RPG database and Redis settings are correct. Botty can continue without the RPG module if its startup fails.
- **Commands do not appear:** allow time for Discord slash commands to sync and check the startup log for sync errors.

## Security

- Never commit `.env` or share your Discord bot token.
- Use a strong, unique PostgreSQL password.
- Give the Discord bot only the permissions and intents it needs.
- Do not expose local database or Redis ports to the public internet.

## License

See the repository's license and source files for the applicable terms.
