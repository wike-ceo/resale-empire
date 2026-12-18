"""Security primitives for untrusted marketplace data; no network access."""

import hmac
import re
from urllib.parse import urlsplit

ALLOWED_HOSTS = frozenset({"wallapop.com", "es.wallapop.com", "www.wallapop.com"})
SECRET_KEYS = frozenset(
    {
        "token",
        "telegram_token",
        "bot_token",
        "password",
        "api_key",
        "authorization",
        "secret",
        "access_token",
        "refresh_token",
        "cookie",
        "set_cookie",
        "chat_id",
    }
)


def clean_text(value: str, limit: int = 500) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected text")
    return "".join(ch for ch in value if ch.isprintable() or ch in "\n\t")[:limit]


def listing_url(value: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) > 2048
        or any(ord(c) < 33 or ord(c) == 127 for c in value)
        or "\\" in value
    ):
        raise ValueError("Invalid listing URL")
    try:
        u = urlsplit(value)
        ebay = u.hostname in {"www.ebay.es", "www.ebay.com", "ebay.es", "ebay.com"}
        valid = (
            u.scheme == "https"
            and (ebay or u.hostname in ALLOWED_HOSTS)
            and u.netloc.lower() in {u.hostname, f"{u.hostname}:443"}
            and re.fullmatch(
                r"/itm/[0-9]{6,20}" if ebay else r"/item/[a-zA-Z0-9_-]{1,256}", u.path
            )
            and not u.query
            and not u.fragment
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Invalid listing URL")
    return u.geturl()


def authorized(header: str | None, token: str) -> bool:
    if (
        not isinstance(token, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token)
        or not isinstance(header, str)
        or not header.isascii()
    ):
        return False
    return hmac.compare_digest(
        header.encode("utf-8"), ("Bearer " + token).encode("utf-8")
    )


def redact_config(value):
    """For diagnostic output only; do not expose raw config via an API."""
    if isinstance(value, dict):
        return {
            k: "[REDACTED]"
            if str(k).lower().replace("-", "_") in SECRET_KEYS
            or re.search(
                r"token|secret|password|(?:openai|api)[_-]?key|credential|chat_id|ebay_(?:sandbox|production)_id",
                str(k),
                re.IGNORECASE,
            )
            else redact_config(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_config(v) for v in value]
    return value


def notification_text(title: str, description: str) -> tuple[str, str]:
    """Plain text only. Consumers must never interpolate into shell/HTML code."""
    return clean_text(title, 120), clean_text(description, 1000)


def photo_url(value: str) -> str:
    """Only direct HTTPS images on supported CDNs. The server never fetches them."""
    if (
        not re.fullmatch(
            r"https://(?:i\.ebayimg\.com|cdn\.wallapop\.com)/[a-zA-Z0-9_/$.-]{1,450}\.(?:jpg|jpeg|png|webp)",
            value,
            re.IGNORECASE,
        )
        or ".." in value
    ):
        raise ValueError("Imagen no permitida")
    return value
