"""Authentication & Player Profile REST routes — Google Sign-In only."""

import re
import sqlite3
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from api.auth import (
    create_access_token,
    get_current_player,
    get_google_client_id,
    verify_google_id_token,
)
from storage import get_repository

router = APIRouter()
_USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,32}$")


class GoogleAuthRequest(BaseModel):
    credential: str = Field(..., min_length=10, description="Google Identity Services ID token")


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=80)
    username: Optional[str] = Field(None, min_length=3, max_length=32)
    handicap_index: Optional[float] = Field(None, ge=-10.0, le=54.0)
    home_course_id: Optional[int] = Field(None, ge=1)
    dominant_hand: Optional[str] = Field(None, pattern="^(right|left)$")
    phone: Optional[str] = Field(None, max_length=30)
    city: Optional[str] = Field(None, max_length=60)
    bio: Optional[str] = Field(None, max_length=240)


def _public_user(player: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": player["auth_user_id"] or str(player["player_id"]),
        "player_id": player["player_id"],
        "username": player.get("username"),
        "email": player["email"],
        "full_name": player["full_name"],
        "handicap_index": player.get("handicap_index"),
        "home_course_id": player.get("home_course_id"),
        "dominant_hand": player.get("dominant_hand", "right"),
        "phone": player.get("phone") or "",
        "city": player.get("city") or "",
        "bio": player.get("bio") or "",
        "member_since": player.get("member_since"),
        "auth_provider": player.get("auth_provider", "google"),
        "avatar_url": player.get("avatar_url"),
        "last_login_at": player.get("last_login_at"),
    }


@router.get("/config")
def auth_config():
    """Return Google Sign-In configuration for the frontend."""
    client_id = get_google_client_id()
    return {
        "google_enabled": bool(client_id),
        "google_client_id": client_id,
    }


@router.post("/google")
def google_sign_in(payload: GoogleAuthRequest):
    """Verify a Google ID token and sign in or create the golfer's account."""
    claims = verify_google_id_token(payload.credential)
    repo = get_repository()

    picture = claims.get("picture")
    if isinstance(picture, str) and "=s96-c" in picture:
        picture = picture.replace("=s96-c", "=s256-c")

    player = repo.get_player_by_google_sub(claims["sub"])
    if player:
        player = (
            repo.update_player_auth(
                player["player_id"],
                avatar_url=picture,
                full_name=claims.get("name"),
                last_login_at="now",
            )
            or player
        )
    else:
        existing_by_email = repo.get_player_by_identifier(claims["email"])
        if existing_by_email:
            player = (
                repo.update_player_auth(
                    existing_by_email["player_id"],
                    auth_provider="google",
                    google_sub=claims["sub"],
                    avatar_url=picture,
                    last_login_at="now",
                )
                or existing_by_email
            )
        else:
            base_handle = re.sub(r"[^a-z0-9._-]", "", claims["email"].split("@")[0].lower())[:24] or "golfer"
            candidate = base_handle
            suffix = 1
            while repo.get_player_by_identifier(candidate):
                suffix += 1
                candidate = f"{base_handle}{suffix}"

            player = repo.create_player(
                email=claims["email"],
                full_name=claims["name"],
                username=candidate,
                auth_provider="google",
                google_sub=claims["sub"],
                avatar_url=picture,
            )

    if not player:
        raise HTTPException(status_code=500, detail="Could not create golfer account.")

    token = create_access_token(player)
    return {"access_token": token, "token_type": "bearer", "user": _public_user(player)}


@router.get("/me")
def me(player: Dict[str, Any] = Depends(get_current_player)):
    """Return the authenticated golfer profile plus compact career stats."""
    stats = get_repository().get_player_summary_stats(player["player_id"])
    return {"user": _public_user(player), "stats": stats}


@router.get("/check-username")
def check_username(
    username: str,
    player: Dict[str, Any] = Depends(get_current_player),
):
    """Live username availability check (excludes the signed-in player's own username)."""
    uname = (username or "").strip().lower()
    if not _USERNAME_RE.match(uname):
        return {
            "username": uname,
            "valid": False,
            "available": False,
            "is_current": False,
            "message": "3–32 chars (letters, numbers, . _ - only)",
        }

    current_uname = (player.get("username") or "").strip().lower()
    if uname == current_uname:
        return {
            "username": uname,
            "valid": True,
            "available": True,
            "is_current": True,
            "message": "Your current username",
        }

    existing = get_repository().get_player_by_identifier(uname)
    if existing and existing["player_id"] != player["player_id"]:
        return {
            "username": uname,
            "valid": True,
            "available": False,
            "is_current": False,
            "message": "Already taken — try another",
        }

    return {
        "username": uname,
        "valid": True,
        "available": True,
        "is_current": False,
        "message": "Available!",
    }


@router.put("/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    player: Dict[str, Any] = Depends(get_current_player),
):
    """Update the authenticated golfer's profile (home course, contact, handicap, bio)."""
    repo = get_repository()
    fields: Dict[str, Any] = {}

    if payload.full_name is not None:
        fields["full_name"] = payload.full_name.strip()
    if payload.username is not None:
        uname = payload.username.strip().lower()
        if not _USERNAME_RE.match(uname):
            raise HTTPException(
                status_code=400,
                detail="Username must be 3–32 characters (letters, numbers, dot, underscore, hyphen).",
            )
        existing = repo.get_player_by_identifier(uname)
        if existing and existing["player_id"] != player["player_id"]:
            raise HTTPException(status_code=409, detail="That username is already taken.")
        fields["username"] = uname
    if payload.handicap_index is not None:
        fields["handicap_index"] = round(float(payload.handicap_index), 1)
    if payload.home_course_id is not None:
        if not repo.get_course_details(payload.home_course_id):
            raise HTTPException(status_code=400, detail="Selected home course does not exist.")
        fields["home_course_id"] = payload.home_course_id
    if payload.dominant_hand is not None:
        fields["dominant_hand"] = payload.dominant_hand
    if payload.phone is not None:
        fields["phone"] = payload.phone.strip() or None
    if payload.city is not None:
        fields["city"] = payload.city.strip() or None
    if payload.bio is not None:
        fields["bio"] = payload.bio.strip() or None

    try:
        updated = repo.update_player_profile(player["player_id"], fields)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Could not update profile due to duplicate value.")

    if not updated:
        raise HTTPException(status_code=404, detail="Profile not found.")
    stats = repo.get_player_summary_stats(player["player_id"])
    return {"user": _public_user(updated), "stats": stats}
