# Image storage — product requirements

**Status:** planned behavior for an independent BottyRPG implementation. Image hosting is not currently part of the application foundation.

## Goals

- Support guild icons and optional player profile backgrounds.
- Store uploads with content-addressed filenames so identical content is not duplicated.
- Validate file type and size from actual content, not only the filename or URL extension.
- Fetch remote images with strict timeouts, redirect limits, host/IP validation, and response-size limits to prevent SSRF and resource exhaustion.
- Never expose local filesystem paths to Discord users.
- Profile-card caches should be keyed by the data used to render them and invalidated when relevant character, gear, guild, God, color, or background data changes.

## Hosting and persistence

Start with a persistent local storage adapter behind an interface so it can later be replaced by object storage. Back up uploaded media alongside the database. A public HTTPS domain is optional when images are attached directly to Discord responses; if public URLs are needed later, use a controlled reverse proxy and signed or unguessable object paths.

## Safety and operations

Enforce per-user and per-server quotas, reject executable or malformed content, strip unnecessary metadata where practical, and provide cleanup for unreferenced files. Do not rely on third-party upload fallbacks without an explicit privacy and reliability review.
