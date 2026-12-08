from dataclasses import dataclass
from functools import lru_cache
import os
from urllib.parse import urlsplit


def _integer(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


def _cors_origins(raw: str, production: bool) -> tuple[str, ...]:
    origins = tuple(sorted({item.strip().rstrip("/") for item in raw.split(",") if item.strip()}))
    for origin in origins:
        if origin == "*":
            if production:
                raise RuntimeError("Wildcard CORS is not allowed in production")
            continue
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid CORS origin: {origin}")
        if production and parsed.scheme != "https":
            raise RuntimeError("Production CORS origins must use HTTPS")
    return origins


@dataclass(frozen=True, slots=True)
class Settings:
    env: str
    database_path: str
    api_key: str | None
    cors_origins: tuple[str, ...]
    request_timeout_seconds: int
    user_agent: str
    max_pages_per_run: int
    max_download_bytes: int
    log_level: str

    @property
    def production(self) -> bool:
        return self.env.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    env = os.getenv("PERMITSIGNAL_ENV", "development")
    production = env.lower() == "production"
    api_key = os.getenv("PERMITSIGNAL_API_KEY", "").strip() or None
    settings = Settings(
        env=env,
        database_path=os.getenv("PERMITSIGNAL_DATABASE_PATH", "./permitsignal.db"),
        api_key=api_key,
        cors_origins=_cors_origins(os.getenv("PERMITSIGNAL_CORS_ORIGINS", ""), production),
        request_timeout_seconds=_integer("PERMITSIGNAL_REQUEST_TIMEOUT_SECONDS", 30),
        user_agent=os.getenv("PERMITSIGNAL_USER_AGENT", "PermitSignal/0.2").strip(),
        max_pages_per_run=_integer("PERMITSIGNAL_MAX_PAGES_PER_RUN", 25),
        max_download_bytes=_integer("PERMITSIGNAL_MAX_DOWNLOAD_BYTES", 25 * 1024 * 1024),
        log_level=os.getenv("PERMITSIGNAL_LOG_LEVEL", "INFO"),
    )
    if settings.production and not settings.api_key:
        raise RuntimeError("PERMITSIGNAL_API_KEY is required in production")
    return settings
