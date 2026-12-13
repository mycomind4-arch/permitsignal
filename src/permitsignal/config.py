from dataclasses import dataclass
from functools import lru_cache
import os


def _integer(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    env: str
    database_path: str
    api_key: str | None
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
    env = os.getenv("PERMITSIGNAL_ENV", "development").strip().lower()
    if env not in {"development", "test", "production"}:
        raise ValueError("PERMITSIGNAL_ENV must be development, test, or production")

    api_key = os.getenv("PERMITSIGNAL_API_KEY", "").strip() or None
    if api_key and not api_key.isascii():
        raise ValueError("PERMITSIGNAL_API_KEY must contain ASCII characters only")
    if env == "production":
        if not api_key:
            raise RuntimeError("PERMITSIGNAL_API_KEY is required in production")
        if len(api_key) < 32:
            raise RuntimeError("PERMITSIGNAL_API_KEY must contain at least 32 characters")

    user_agent = os.getenv("PERMITSIGNAL_USER_AGENT", "PermitSignal/0.3").strip()
    if not user_agent:
        raise ValueError("PERMITSIGNAL_USER_AGENT cannot be empty")

    log_level = os.getenv("PERMITSIGNAL_LOG_LEVEL", "INFO").strip().upper()
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ValueError("PERMITSIGNAL_LOG_LEVEL is invalid")

    return Settings(
        env=env,
        database_path=os.getenv("PERMITSIGNAL_DATABASE_PATH", "./permitsignal.db"),
        api_key=api_key,
        request_timeout_seconds=_integer("PERMITSIGNAL_REQUEST_TIMEOUT_SECONDS", 30),
        user_agent=user_agent,
        max_pages_per_run=_integer("PERMITSIGNAL_MAX_PAGES_PER_RUN", 25),
        max_download_bytes=_integer("PERMITSIGNAL_MAX_DOWNLOAD_BYTES", 25 * 1024 * 1024, 1024),
        log_level=log_level,
    )
