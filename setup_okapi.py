"""Download Okapi's example config to okapi/config.json (run once, then edit it).

    python setup_okapi.py

Then make sure the token in okapi/config.json equals `okapi_token` in bottyrpg/config.toml,
and that the port matches the 3000 published in docker-compose.yml. Then:

    docker compose up -d okapi
    docker compose logs -f okapi
"""
import pathlib
import sys
import urllib.request

URL = "https://raw.githubusercontent.com/Kenvyra/okapi-rewrite/master/config.example.json"
dest = pathlib.Path(__file__).parent / "okapi" / "config.json"

if dest.exists():
    sys.exit(f"{dest} already exists - edit it instead of overwriting.")
dest.parent.mkdir(exist_ok=True)
with urllib.request.urlopen(URL, timeout=30) as r:
    dest.write_bytes(r.read())
print(f"Wrote {dest}\n\n{dest.read_text(encoding='utf-8')}")
