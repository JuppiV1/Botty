"""Self-hosted image storage (replaces the Imgur re-upload).

Images are downloaded by the bot, checked (real image bytes, size limit, no private/loopback
targets), saved to ``uploads/`` and served by a tiny built-in web server at
``<media_base_url>/i/<name>``. ``media_base_url`` must be a URL that Discord and the Okapi image
service can reach from the internet (a reverse proxy, Cloudflare tunnel, ngrok, ... in front of
``media_host:media_port``). The resulting URLs are short, so they fit the 60 character limits.

If ``media_base_url`` is empty, ``media_fallback`` lists third-party hosts to try IN ORDER, e.g.
``"imgbb,catbox,imgur,0x0"`` (no domain, tunnel or open port needed). If one host refuses the upload (rate
limit, blocked IP, outage) the next one is tried, and the final error names what each host answered.
Supported: ``imgbb`` (permanent, needs a free key in ``imgbb_key``), ``catbox`` (permanent), ``imgur`` (permanent, needs a Client-ID in ``imgur_token``) and
``0x0`` (0x0.st, files expire after 30-365 days depending on size).
"""
import asyncio
import hashlib
import ipaddress
import json
import logging
import os
import re
import socket

from urllib.parse import urljoin, urlparse

import aiohttp

from aiohttp import web

from bottyrpg.paths import ROOT

log = logging.getLogger("bottyrpg.imagehost")

UPLOAD_DIR = ROOT / "uploads"
MAX_BYTES = 8 * 1024 * 1024
MAX_REDIRECTS = 3
CATBOX_API = "https://catbox.moe/user/api.php"
IMGUR_API = "https://api.imgur.com/3/image"
IMGBB_API = "https://api.imgbb.com/1/upload"
ZEROX0_API = "https://0x0.st"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) BottyRPG/1.0 image-upload"
PLACEHOLDER_IMGUR = "my secret imgur token"
MAX_URL_LEN = 60  # guild icon / pet image / etc. columns are varchar(60)
DISCORD_CDN_HOSTS = ("discordapp.com", "discordapp.net", "discord.com")
NAME_RE = re.compile(r"^[0-9a-f]{20}\.(png|jpg|gif|webp)$")
LOCAL_KEY_RE = re.compile(r"^local:([0-9a-f]{20}\.(?:png|jpg|gif|webp))$")
MIME = {"png": "image/png", "jpg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


class ImageHostError(Exception):
    """Raised with a short human readable reason when an image cannot be stored."""


def sniff_extension(data: bytes) -> str | None:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


async def _check_public_host(host: str) -> None:
    """Refuse loopback / private / link-local targets so users can't make the bot probe
    your internal services (Postgres, Redis, Okapi ...)."""
    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(loop.getaddrinfo(host, None, type=socket.SOCK_STREAM), 10)
    except (socket.gaierror, asyncio.TimeoutError):
        raise ImageHostError("I couldn't look up that host (DNS problem).")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise ImageHostError("That address is not allowed.")


class ImageHost:
    def __init__(self, bot) -> None:
        self.bot = bot
        ext = bot.config.external
        self.base_url = (ext.media_base_url or "").rstrip("/")
        raw = (getattr(ext, "media_fallback", "") or "").strip().lower()
        self.providers = [p.strip() for p in re.split(r"[,\s]+", raw) if p.strip()]
        self.fallback = ",".join(self.providers)
        imgur = (getattr(ext, "imgur_token", "") or "").strip()
        self.imgur_client_id = "" if imgur == PLACEHOLDER_IMGUR else imgur
        self.imgbb_key = (getattr(ext, "imgbb_key", "") or os.getenv("IMGBB_KEY", "")).strip()
        self.host = ext.media_host
        self.port = ext.media_port
        self._runner: web.AppRunner | None = None

    # -- web server ---------------------------------------------------------------------
    async def start(self) -> None:
        UPLOAD_DIR.mkdir(exist_ok=True)
        app = web.Application()
        app.router.add_get("/i/{name}", self._serve)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        await web.TCPSite(self._runner, self.host, self.port).start()
        log.info(
            "serving uploads on %s:%s (public url: %s, fallback: %s)",
            self.host, self.port, self.base_url or "NOT SET", self.fallback or "none",
        )

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()

    async def _serve(self, request: web.Request) -> web.StreamResponse:
        name = request.match_info["name"]
        if not NAME_RE.match(name):  # also blocks path traversal
            raise web.HTTPNotFound()
        path = UPLOAD_DIR / name
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.Response(
            body=path.read_bytes(),
            content_type=MIME[name.rsplit(".", 1)[1]],
            headers={"Cache-Control": "public, max-age=31536000", "X-Content-Type-Options": "nosniff"},
        )

    # -- storing ------------------------------------------------------------------------
    @staticmethod
    def _validate(data: bytes) -> str:
        if not data or len(data) > MAX_BYTES:
            raise ImageHostError("The image is empty or bigger than 8 MB.")
        ext = sniff_extension(data)
        if ext is None:
            raise ImageHostError("That file is not a PNG, JPEG, GIF or WEBP image.")
        return ext

    async def publish(self, data: bytes) -> str:
        """Host ``data`` and return a short public URL: self-hosted if ``media_base_url`` is set,
        otherwise via the configured ``media_fallback`` hosts, tried in order."""
        if self.base_url:
            return self.store_bytes(data)
        if not self.providers:
            raise ImageHostError(
                "No image host is set up: put a public URL in `media_base_url`, or e.g. "
                "`media_fallback = \"catbox,0x0\"`, in config.toml."
            )
        ext = self._validate(data)
        uploaders = {
            "imgbb": self._upload_imgbb,
            "catbox": self._upload_catbox,
            "imgur": self._upload_imgur,
            "0x0": self._upload_0x0,
        }
        failures: list[str] = []
        for name in self.providers:
            uploader = uploaders.get(name)
            if uploader is None:
                failures.append(f"{name}: unknown host")
                continue
            if name == "imgbb" and not self.imgbb_key:
                failures.append("imgbb: no key (free at api.imgbb.com -> imgbb_key in bottyrpg/config.toml)")
                continue
            if name == "imgur" and not self.imgur_client_id:
                failures.append("imgur: no Client-ID in imgur_token")
                continue
            try:
                url = await uploader(data, ext)
            except ImageHostError as e:
                log.warning("image host %s failed: %s", name, e)
                failures.append(f"{name}: {e}")
                continue
            if len(url) > MAX_URL_LEN:
                failures.append(f"{name}: link too long")
                continue
            return url
        raise ImageHostError("No image host accepted the upload (" + "; ".join(failures) + ").")

    async def _post(self, name: str, url: str, form: aiohttp.FormData, headers: dict | None = None):
        """POST ``form``; returns (status, body_text). Network problems become ImageHostError."""
        hdrs = {"User-Agent": USER_AGENT}
        hdrs.update(headers or {})
        try:
            async with self.bot.trusted_session.post(
                url, data=form, headers=hdrs, timeout=aiohttp.ClientTimeout(total=40, sock_connect=10)
            ) as r:
                return r.status, (await r.text()).strip()
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise ImageHostError(f"could not be reached ({type(e).__name__})")

    async def _upload_imgbb(self, data: bytes, ext: str) -> str:
        form = aiohttp.FormData()
        form.add_field("key", self.imgbb_key)
        form.add_field("image", data, filename=f"image.{ext}", content_type=MIME[ext])
        status, text = await self._post("imgbb", IMGBB_API, form)
        try:
            link = json.loads(text)["data"]["url"]
        except Exception:
            link = ""
        if status != 200 or not link.startswith("http"):
            log.warning("imgbb rejected upload: HTTP %s body=%r", status, text[:300])
            raise ImageHostError(f"HTTP {status}")
        return link.replace("http://", "https://", 1)

    async def _upload_catbox(self, data: bytes, ext: str) -> str:
        form = aiohttp.FormData()
        form.add_field("reqtype", "fileupload")
        form.add_field("fileToUpload", data, filename=f"image.{ext}", content_type=MIME[ext])
        status, text = await self._post("catbox", CATBOX_API, form)
        if status != 200 or not text.startswith("https://"):
            log.warning("catbox rejected upload: HTTP %s body=%r", status, text[:300])
            raise ImageHostError(f"HTTP {status}")
        return text

    async def _upload_imgur(self, data: bytes, ext: str) -> str:
        form = aiohttp.FormData()
        form.add_field("image", data, filename=f"image.{ext}", content_type=MIME[ext])
        form.add_field("type", "file")
        status, text = await self._post("imgur", IMGUR_API, form, {"Authorization": f"Client-ID {self.imgur_client_id}"})
        try:
            import json

            link = json.loads(text)["data"]["link"]
        except Exception:
            link = ""
        if status != 200 or not link.startswith("http"):
            log.warning("imgur rejected upload: HTTP %s body=%r", status, text[:300])
            raise ImageHostError(f"HTTP {status}")
        return link.replace("http://", "https://", 1)

    async def _upload_0x0(self, data: bytes, ext: str) -> str:
        form = aiohttp.FormData()
        form.add_field("file", data, filename=f"image.{ext}", content_type=MIME[ext])
        status, text = await self._post("0x0", ZEROX0_API, form)
        if status != 200 or not text.startswith("http"):
            log.warning("0x0.st rejected upload: HTTP %s body=%r", status, text[:300])
            raise ImageHostError(f"HTTP {status}")
        return text.splitlines()[0].strip()

    def store_local(self, data: bytes) -> str:
        """Persist an image locally and return a compact internal key.

        Internal keys are stored in BottyRPG's database; they are not public URLs.
        Commands that display them attach the local file to the Discord response.
        """
        ext = self._validate(data)
        name = f"{hashlib.sha256(data).hexdigest()[:20]}.{ext}"
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        path = UPLOAD_DIR / name
        if not path.exists():
            path.write_bytes(data)
        return f"local:{name}"

    def local_path(self, key: str):
        """Return a safe local file path for a BottyRPG internal image key."""
        match = LOCAL_KEY_RE.fullmatch(key or "")
        if not match:
            return None
        path = UPLOAD_DIR / match.group(1)
        return path if path.is_file() else None

    async def store_local_url(self, url: str) -> str:
        """Download an image URL once and persist it locally without a third-party host."""
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            raise ImageHostError("Please provide a valid http(s) image URL or attach an image.")
        host = (urlparse(url).hostname or "").lower()
        if host in DISCORD_CDN_HOSTS or host.endswith(tuple("." + h for h in DISCORD_CDN_HOSTS)):
            try:
                data = await asyncio.wait_for(self.bot.http.get_from_cdn(url), 30)
            except Exception as e:
                raise ImageHostError(f"I couldn't download that Discord attachment ({type(e).__name__}).")
            return self.store_local(data)
        current = url
        for _hop in range(MAX_REDIRECTS + 1):
            parsed = urlparse(current)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ImageHostError("That is not a valid http(s) image link.")
            await _check_public_host(parsed.hostname)
            try:
                async with self.bot.trusted_session.get(
                    current, allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=30, sock_connect=10),
                    headers={"User-Agent": USER_AGENT},
                ) as response:
                    if response.status in (301, 302, 303, 307, 308) and response.headers.get("Location"):
                        current = urljoin(current, response.headers["Location"])
                        continue
                    if response.status != 200:
                        raise ImageHostError(f"The image site answered HTTP {response.status}.")
                    if response.content_length and response.content_length > MAX_BYTES:
                        raise ImageHostError("The image is bigger than 8 MB.")
                    chunks = bytearray()
                    async for chunk in response.content.iter_chunked(64 * 1024):
                        chunks.extend(chunk)
                        if len(chunks) > MAX_BYTES:
                            raise ImageHostError("The image is bigger than 8 MB.")
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                raise ImageHostError(f"I couldn't download that image ({type(e).__name__}).")
            return self.store_local(bytes(chunks))
        raise ImageHostError("Too many redirects while downloading the image.")

    def store_bytes(self, data: bytes) -> str:
        """Save ``data`` in ``uploads/`` and return its self-hosted URL (needs ``media_base_url``)."""
        if not self.base_url:
            raise ImageHostError("`media_base_url` is not set in config.toml, so I can't host images.")
        ext = self._validate(data)
        name = f"{hashlib.sha256(data).hexdigest()[:20]}.{ext}"
        UPLOAD_DIR.mkdir(exist_ok=True)
        path = UPLOAD_DIR / name
        if not path.exists():
            path.write_bytes(data)
        return f"{self.base_url}/i/{name}"

    async def store_url(self, url: str) -> str:
        """Download ``url`` and return the URL of our own copy. Never takes longer than ~45s."""
        try:
            return await asyncio.wait_for(self._store_url(url), 45)
        except asyncio.TimeoutError:
            log.warning("download of %s timed out", url.split("?")[0])
            raise ImageHostError("The download timed out.")

    async def _store_discord_cdn(self, url: str) -> str:
        """Discord attachments: fetch through discord.py's own connection (the one the bot already
        uses to talk to Discord) instead of a separate HTTP client."""
        try:
            data = await self.bot.http.get_from_cdn(url)
        except Exception as e:
            log.warning("discord cdn download of %s failed: %r", url.split("?")[0], e)
            raise ImageHostError(f"I couldn't download that attachment ({type(e).__name__}).")
        return await self.publish(data)

    async def _store_url(self, url: str) -> str:
        if url.startswith(f"{self.base_url}/i/") and self.base_url:
            return url  # already ours
        host = (urlparse(url).hostname or "").lower()
        if (
            host in ("files.catbox.moe", "i.imgur.com", "0x0.st")
            and not self.base_url
            and len(url) <= MAX_URL_LEN
            and urlparse(url).scheme == "https"
        ):
            return url  # already on a short, public host
        if host in DISCORD_CDN_HOSTS or host.endswith(tuple("." + h for h in DISCORD_CDN_HOSTS)):
            return await self._store_discord_cdn(url)
        for _hop in range(MAX_REDIRECTS + 1):
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                raise ImageHostError("That is not a valid http(s) link.")
            await _check_public_host(parsed.hostname)
            try:
                async with self.bot.trusted_session.get(
                    url,
                    allow_redirects=False,
                    timeout=aiohttp.ClientTimeout(total=30, sock_connect=10),
                    headers={"User-Agent": "Mozilla/5.0 (BottyRPG image fetch)"},
                ) as r:
                    if r.status in (301, 302, 303, 307, 308) and "Location" in r.headers:
                        url = urljoin(url, r.headers["Location"])
                        continue
                    if r.status != 200:
                        raise ImageHostError(f"The site answered HTTP {r.status}.")
                    if r.content_length and r.content_length > MAX_BYTES:
                        raise ImageHostError("The image is bigger than 8 MB.")
                    data = bytearray()
                    async for chunk in r.content.iter_chunked(64 * 1024):
                        data += chunk
                        if len(data) > MAX_BYTES:
                            raise ImageHostError("The image is bigger than 8 MB.")
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                log.warning("download of %s failed: %r", url.split("?")[0], e)
                raise ImageHostError(
                    f"I couldn't download that image ({type(e).__name__}"
                    f"{': ' + str(e)[:100] if str(e) else ''})."
                )
            return await self.publish(bytes(data))
        raise ImageHostError("Too many redirects.")
