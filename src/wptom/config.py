"""Application configuration via environment variables."""

from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """All settings sourced from environment / .env file."""

    github_token: str = ""

    target_lang: str = "fr"
    http_timeout: int = 30
    http_retries: int = 3
    log_level: str = "INFO"
    translation_provider: str = "google"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return cached settings singleton."""
    global _settings  # noqa: PLW0603
    if _settings is None:
        _settings = Settings()
    return _settings


def is_safe_url(url: str) -> bool:
    """Return False if *url* resolves to a private/internal network (SSRF protection)."""
    import ipaddress
    import socket
    from urllib.parse import urlparse as _urlparse

    parsed = _urlparse(url)
    hostname = parsed.hostname
    if not hostname:
        return False
    if hostname in ("localhost", "0.0.0.0", "[::]"):
        return False
    try:
        for info in socket.getaddrinfo(hostname, None):
            addr = info[4][0]
            ip = ipaddress.ip_address(addr)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
    except (socket.gaierror, ValueError):
        return False
    return True
