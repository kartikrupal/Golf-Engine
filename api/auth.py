"""Google Sign-In authentication & signed Bearer session utilities.

Strictly requires Google OAuth 2.0 / Google Identity Services ID token
verification (configured via ``GOOGLE_CLIENT_ID`` in ``.env``) and issues
HMAC-SHA256 signed Bearer tokens bound to the player's ``auth_user_id``.
"""

import base64
import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status

from storage import get_repository

_TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
_SECRET_KEY_CACHE: Optional[str] = None


def _is_production() -> bool:
    return os.getenv("ENVIRONMENT", "development").strip().lower() == "production"


def validate_auth_config() -> None:
    """Fail fast in production when signing secret or Google Client ID is missing."""
    if _is_production():
        env_key = os.getenv("AUTH_SECRET_KEY", "").strip()
        if len(env_key) < 32:
            raise RuntimeError(
                "AUTH_SECRET_KEY must be set to at least 32 characters when ENVIRONMENT=production."
            )
        if not get_google_client_id():
            raise RuntimeError("GOOGLE_CLIENT_ID must be set when ENVIRONMENT=production.")


def _get_secret_key() -> bytes:
    """Return signing key from ``AUTH_SECRET_KEY`` (strict in production)."""
    global _SECRET_KEY_CACHE
    env_key = os.getenv("AUTH_SECRET_KEY", "").strip()
    if env_key:
        if _is_production() and len(env_key) < 32:
            raise RuntimeError("AUTH_SECRET_KEY must be at least 32 characters in production.")
        return env_key.encode("utf-8")
    if _is_production():
        raise RuntimeError("AUTH_SECRET_KEY is required when ENVIRONMENT=production.")
    if _SECRET_KEY_CACHE is None:
        _SECRET_KEY_CACHE = hashlib.sha256(
            f"golf-engine-local:{os.path.abspath(__file__)}".encode("utf-8")
        ).hexdigest()
    return _SECRET_KEY_CACHE.encode("utf-8")


def get_google_client_id() -> Optional[str]:
    val = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    return val or None


# ── Signed Bearer Tokens (HMAC-SHA256) ──────────────────────────────────────

def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * ((4 - len(encoded) % 4) % 4)
    return base64.urlsafe_b64decode((encoded + pad).encode("ascii"))


def create_access_token(player: Dict[str, Any]) -> str:
    payload = {
        "sub": str(player["auth_user_id"] or player["id"]),
        "player_id": int(player["player_id"]),
        "email": player["email"],
        "provider": "google",
        "exp": int(time.time()) + _TOKEN_TTL_SECONDS,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token.",
        )

    expected_sig = hmac.new(_get_secret_key(), payload_b64.encode("ascii"), hashlib.sha256).digest()
    actual_sig = _b64url_decode(sig_b64)
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token signature.",
        )

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token payload.",
        )

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in with Google again.",
        )
    return payload


# ── Google ID Token Verification ────────────────────────────────────────────

def verify_google_id_token(id_token: str) -> Dict[str, Any]:
    """Verify a Google Identity Services ID token via Google's tokeninfo endpoint."""
    client_id = get_google_client_id()
    if not client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Sign-In is unavailable. Set GOOGLE_CLIENT_ID in .env.",
        )

    url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": id_token})
    try:
        with urllib.request.urlopen(url, timeout=8) as resp:
            info = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google Sign-In credential.",
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to reach Google to verify your sign-in.",
        )

    if info.get("aud") != client_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google token audience mismatch.",
        )
    if str(info.get("email_verified")).lower() != "true" or not info.get("email") or not info.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Google account email must be verified.",
        )

    return {
        "sub": info["sub"],
        "email": info["email"].strip().lower(),
        "name": info.get("name") or info["email"].split("@")[0],
        "picture": info.get("picture"),
    }


# ── FastAPI Dependencies ────────────────────────────────────────────────────

def get_token(authorization: Optional[str] = Header(None)) -> Optional[str]:
    if authorization and authorization.startswith("Bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


def get_current_player(token: Optional[str] = Depends(get_token)) -> Dict[str, Any]:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in with Google to access your rounds.",
        )
    payload = decode_access_token(token)
    player = get_repository().get_player_by_auth_id(payload.get("sub", ""))
    if not player:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found. Please sign in with Google again.",
        )
    return player


def get_current_user(player: Dict[str, Any] = Depends(get_current_player)) -> UUID:
    raw = player.get("auth_user_id") or player.get("id")
    return UUID(str(raw))
