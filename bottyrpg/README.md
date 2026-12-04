> **BottyRPG** is the RPG module bundled with Botty. It is derived from
> [IdleRPG](https://github.com/Gelbpunkt/IdleRPG) by Diniboy and Gelbpunkt and
> retains the upstream project's **AGPL-3.0** licensing and attribution.
> See [`LICENSE`](LICENSE). This repository contains Botty-specific modifications.

# BottyRPG

BottyRPG is a Discord RPG game module with characters, equipment, adventures,
Hunting, God followers, God Monsters, trading and an in-game economy.

## Source and license

- License: [GNU AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)
- Upstream project and attribution: [Gelbpunkt/IdleRPG](https://github.com/Gelbpunkt/IdleRPG)
- The running Botty instance can link to its actual public source repository by
  setting `BOTTY_SOURCE_URL` in the root `.env` file. Do not point this setting
  at the upstream repository if it does not contain your Botty-specific changes.

## Running Botty

Use the project-level setup instructions in the root `README` / handoff notes.
The RPG module expects PostgreSQL and Redis as configured in `config.toml`.
Copy the root `.env.example` to `.env` and supply your own Discord token and
other deployment settings. Never commit `.env`.

## Database migrations

SQL migrations are stored in `migrations/`. Read the accompanying migration
notes before applying a migration, and take a database backup first.

## Development checks

Run the regression tests from the project root:

```sh
python -m unittest discover -s bottyrpg/tests -v
python -m compileall -q bottyrpg discord_botty.py botty_help.py
```

The project uses the AGPL-3.0 license. If you modify and operate this software
over a network, review the source-offer requirements in AGPL section 13.
