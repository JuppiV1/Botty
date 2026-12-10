"""Validated environment-based application settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import quote_plus


class ConfigurationError(ValueError):
    """Raised when required environment configuration is missing or invalid."""


def _required(name: str, environ: dict[str, str]) -> str:
    value = environ.get(name, "").strip()
    if not value or value.lower().startswith("replace") or value.lower() in {"your_discord_bot_token", "change_me"}:
        raise ConfigurationError(f"Required setting {name} is missing or still contains a placeholder.")
    return value


def _positive_int(name: str, default: int, environ: dict[str, str]) -> int:
    raw = environ.get(name, str(default)).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigurationError(f"{name} must be an integer.") from exc
    if value < 1 or value > 65535:
        raise ConfigurationError(f"{name} must be between 1 and 65535.")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    discord_bot_token: str
    owner_ids: frozenset[int]
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    redis_url: str
    source_url: str
    log_level: str
    ollama_base_url: str
    ollama_model: str

    @property
    def postgres_dsn(self) -> str:
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        database = quote_plus(self.postgres_db)
        return f"postgresql://{user}:{password}@{self.postgres_host}:{self.postgres_port}/{database}"

    @classmethod
    def from_env(
        cls,
        environ: dict[str, str] | None = None,
        *,
        require_discord_token: bool = True,
    ) -> "Settings":
        values = os.environ if environ is None else environ
        token = (
            _required("DISCORD_BOT_TOKEN", values)
            if require_discord_token
            else values.get("DISCORD_BOT_TOKEN", "").strip()
        )
        password = _required("POSTGRES_PASSWORD", values)

        raw_owner_ids = values.get("BOT_OWNER_IDS", "").strip()
        owner_ids: set[int] = set()
        if raw_owner_ids:
            try:
                owner_ids = {int(part.strip()) for part in raw_owner_ids.split(",") if part.strip()}
            except ValueError as exc:
                raise ConfigurationError("BOT_OWNER_IDS must contain comma-separated numeric IDs.") from exc
            if any(owner_id <= 0 for owner_id in owner_ids):
                raise ConfigurationError("BOT_OWNER_IDS must contain positive numeric IDs.")

        for name in ("POSTGRES_HOST", "POSTGRES_DB", "POSTGRES_USER"):
            if not values.get(name, {"POSTGRES_HOST": "127.0.0.1", "POSTGRES_DB": "bottyrpg", "POSTGRES_USER": "bottyrpg"}[name]).strip():
                raise ConfigurationError(f"{name} cannot be empty.")

        log_level = values.get("LOG_LEVEL", "INFO").upper().strip()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigurationError("LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL.")

        return cls(
            discord_bot_token=token,
            owner_ids=frozenset(owner_ids),
            postgres_host=values.get("POSTGRES_HOST", "127.0.0.1").strip(),
            postgres_port=_positive_int("POSTGRES_PORT", 5432, values),
            postgres_db=values.get("POSTGRES_DB", "bottyrpg").strip(),
            postgres_user=values.get("POSTGRES_USER", "bottyrpg").strip(),
            postgres_password=password,
            redis_url=values.get("REDIS_URL", "redis://127.0.0.1:6379/0").strip(),
            source_url=values.get("BOTTY_SOURCE_URL", "https://github.com/JuppiV1/Botty").strip(),
            log_level=log_level,
            ollama_base_url=values.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip(),
            ollama_model=values.get("OLLAMA_MODEL", "").strip(),
        )
