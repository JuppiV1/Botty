# BottyRPG image storage

Guild icons and custom profile backgrounds are now stored in BottyRPG's local `bottyrpg/uploads/` directory.
The bot keeps content-addressed filenames, so identical uploads are stored only once. Guild info embeds attach the local icon directly to Discord, and profile-card images are cached locally by their rendered data.

## No public domain yet

You do not need a public domain for local guild icons or profile backgrounds when they are displayed through BottyRPG commands. `media_base_url` is intentionally blank as a placeholder. Do not put a fake domain there.

The local Okapi container fetches saved background images through `media_internal_url` (`http://host.docker.internal:8099`). Docker Compose maps `host.docker.internal` to the host gateway for Linux Docker; Docker Desktop on Windows also supports this hostname.

When you later own a BottyRPG domain, set `media_base_url` to a short public HTTPS hostname that reverse-proxies to port `8099`. This is only needed for public image URLs outside the bot's own Discord responses.

## Persistence

The bot runs outside the Compose services in the supplied setup, so `bottyrpg/uploads/` is a normal persistent folder beside the source. Back it up with the database. If you later containerize the bot, mount a persistent Docker volume at `/app/bottyrpg/uploads` (or the actual runtime path resolved by `bottyrpg.paths.ROOT / uploads`).

## Behavior

- `bguild create` accepts an image URL or Discord image attachment and stores a local copy.
- `guild icon` accepts an image URL or attachment and stores a local copy.
- `background` accepts an image URL or attachment; long links and attachments are copied locally.
- `makebackground` saves the generated overlay locally and returns a `local:<hash>.<ext>` key to use with `background`.
- Profile cards are cached by their data; changing stats, gear, guild, god, color or background produces a new cache entry.
- No Imgur, ImgBB, Catbox or 0x0 upload fallback is enabled.
