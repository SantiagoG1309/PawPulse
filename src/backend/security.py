"""Anti-bot, anti-abuse and payment-simulation primitives.

Layers implemented here:
* one-time HMAC-signed form nonces with a minimum dwell time (blocks scripted
  instant submits and replay);
* honeypot field validation;
* sliding-window per-client and per-actor rate limiting;
* text sanitisation and content originality fingerprints;
* deterministic *simulated* payment references (Stripe/FPX test mode).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from . import config

_SECRET = os.environ.get("PAWPULSE_SECRET", secrets.token_hex(32)).encode()
_NONCE_TTL_MS = 2 * 60 * 60 * 1000  # 2 hours
_MAX_NONCES = 50_000


class BotCheckError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class RateLimitError(Exception):
    def __init__(self, retry_after: int, message: str = "Too many requests"):
        super().__init__(message)
        self.retry_after = retry_after
        self.message = message


class RateLimiter:
    """Thread-safe sliding-window limiter keyed by arbitrary strings."""

    def __init__(self):
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: float):
        now = time.time()
        with self._lock:
            q = self._hits[key]
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry = max(1, int(q[0] + window_seconds - now) + 1)
                raise RateLimitError(retry)
            q.append(now)
            # opportunistic cleanup to avoid unbounded growth
            if len(self._hits) > 20_000:
                for k in [
                    k for k, v in self._hits.items() if not v or v[-1] < now - 3600
                ]:
                    self._hits.pop(k, None)

    def count(self, key: str, window_seconds: float) -> int:
        now = time.time()
        with self._lock:
            q = self._hits.get(key)
            if not q:
                return 0
            cutoff = now - window_seconds
            return sum(1 for t in q if t > cutoff)

    def reset(self):
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()

_nonces: dict[str, dict] = {}
_nonce_lock = threading.Lock()


def _sign(nonce: str, issued_ms: int, form: str) -> str:
    msg = f"{nonce}:{issued_ms}:{form}".encode()
    return hmac.new(_SECRET, msg, hashlib.sha256).hexdigest()


def issue_nonce(form: str) -> dict:
    """Issue a single-use form token bound to a form name."""
    form = clean_key(form)
    nonce = secrets.token_urlsafe(18)
    issued_ms = int(time.time() * 1000)
    sig = _sign(nonce, issued_ms, form)
    now = time.time()
    with _nonce_lock:
        if len(_nonces) > _MAX_NONCES:
            cutoff = (now - _NONCE_TTL_MS / 1000) * 1000
            for k in [k for k, v in _nonces.items() if v["issued_ms"] < cutoff]:
                _nonces.pop(k, None)
        _nonces[nonce] = {"issued_ms": issued_ms, "form": form, "used": False}
    return {
        "form": form,
        "nonce": nonce,
        "token": f"{nonce}.{issued_ms}.{sig}",
        "issued_in_ms": int((now - now) * 1000),
        "min_dwell_ms": config.min_dwell_ms(),
    }


def verify_nonce(token: str | None, form: str, min_dwell_ms: int | None = None) -> dict:
    """Validate a one-time token. Does not consume it if the dwell is too short."""
    if not token or not isinstance(token, str) or token.count(".") != 2:
        raise BotCheckError(
            "missing_token", "Missing or malformed form security token."
        )
    nonce, issued_raw, sig = token.split(".")
    form = clean_key(form)
    try:
        issued_ms = int(issued_raw)
    except ValueError:
        raise BotCheckError("bad_token", "Malformed form security token.")
    if not hmac.compare_digest(_sign(nonce, issued_ms, form), sig):
        raise BotCheckError("bad_token", "Invalid form security token signature.")
    now_ms = int(time.time() * 1000)
    with _nonce_lock:
        rec = _nonces.get(nonce)
        if not rec:
            raise BotCheckError(
                "unknown_token", "Form token was not issued by this server."
            )
        if rec["form"] != form:
            raise BotCheckError(
                "wrong_form", "Form token is not valid for this action."
            )
        if rec["used"]:
            raise BotCheckError(
                "replay", "Form token has already been used (possible replay/bot)."
            )
        if now_ms - issued_ms > _NONCE_TTL_MS:
            raise BotCheckError(
                "expired_token", "Form token expired; please reload the form."
            )
        dwell = config.min_dwell_ms() if min_dwell_ms is None else int(min_dwell_ms)
        elapsed = time.time() * 1000 - issued_ms
        if elapsed < dwell:
            raise BotCheckError(
                "too_fast",
                f"Submitted {int(elapsed)} ms after the form opened (minimum {dwell} ms); treated as automated traffic.",
            )
        rec["used"] = True
    return {"nonce": nonce, "issued_ms": issued_ms, "elapsed_ms": int(elapsed)}


def check_honeypot(value: str | None, field: str = "website") -> None:
    """Hidden fields humans never fill; any content means a bot."""
    if value is not None and str(value).strip() != "":
        raise BotCheckError(
            "honeypot", f"Hidden field '{field}' was filled; rejected as bot traffic."
        )


def clean_key(value: str) -> str:
    return re.sub(r"[^a-z0-9_\-]", "", str(value or "").lower())[:40] or "default"


_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value, max_len: int = 300, min_len: int = 0) -> str:
    """Strip control characters and HTML tags, collapse whitespace, enforce length."""
    if value is None:
        value = ""
    s = str(value)
    s = _CTRL_RE.sub("", s)
    s = _TAG_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        s = s[:max_len].rstrip()
    if len(s) < min_len:
        raise ValueError(f"Text too short: minimum {min_len} characters.")
    return s


_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_PHONE_RE = re.compile(r"^\+?[0-9\s\-]{8,16}$")


def valid_email(value: str) -> bool:
    return bool(_EMAIL_RE.match(str(value or "").strip())) and len(str(value)) <= 120


def valid_phone(value: str) -> bool:
    return bool(_PHONE_RE.match(str(value or "").strip()))


def is_plausible_contact(email: str, phone: str) -> float:
    return 1.0 if (valid_email(email) and valid_phone(phone)) else 0.0


def content_fingerprint(text: str) -> str:
    norm = re.sub(
        r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", str(text or "").lower())
    ).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def looks_like_spam(text: str) -> list[str]:
    flags = []
    low = str(text or "").lower()
    if re.search(r"https?://|www\.", low):
        flags.append("contains_links")
    if re.search(r"(.)\1{6,}", str(text or "")):
        flags.append("repeated_characters")
    if re.search(r"\+?60\s?1\d[\s\-]?\d{3,4}[\s\-]?\d{4}", low):
        flags.append("contains_phone_number")
    alpha = [c for c in low if c.isalpha()]
    if len(alpha) >= 20 and len(set(alpha)) <= 4:
        flags.append("low_character_diversity")
    return flags


def client_id_from_request(request, explicit: str | None = None) -> str:
    """Stable client fingerprint for rate limiting (respects reverse-proxy header)."""
    raw = explicit or request.headers.get("x-client-id") or ""
    raw = raw.strip()[:80]
    if raw:
        return clean_key(raw)
    fwd = request.headers.get("x-forwarded-for", "")
    ip = (
        fwd.split(",")[0].strip()
        if fwd
        else (request.client.host if request.client else "unknown")
    )
    return clean_key(ip.replace(".", "_").replace(":", "_"))


def simulate_payment(amount_myr: float, method: str, kind: str = "donation") -> dict:
    """Deterministic *fake* payment authorisation. No real money, no network call."""
    ref = "sim_" + kind[:4] + "_" + secrets.token_hex(8)
    brand = {
        "fpx": "FPX Online Banking (Test Mode)",
        "card": "Visa •••• 4242 (Test Mode)",
        "ewallet": "Touch 'n Go eWallet (Test Mode)",
    }.get(method, "Test Mode")
    return {
        "provider": "Simulated payment sandbox",
        "brand": brand,
        "reference": ref,
        "amount_myr": round(float(amount_myr), 2),
        "status": "succeeded",
        "mode": "test",
        "disclaimer": "SIMULATED PAYMENT HOOK — Stripe/FPX test mode; no real money moves.",
        "processed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
