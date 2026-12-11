"""Google OAuth 2.0 (OpenID Connect), qo'shimcha kutubxonasiz."""
import os
from urllib.parse import urlencode

import httpx

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://localhost:8000").rstrip("/")
REDIRECT_URI = f"{PUBLIC_URL}/auth/google/callback"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleError(Exception):
    pass


def enabled() -> bool:
    return bool(CLIENT_ID and CLIENT_SECRET)


def auth_url(state: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": CLIENT_ID,
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })


async def fetch_profile(code: str) -> dict:
    """Kodni tokenga almashtiradi va profilni oladi: sub, email, email_verified, name."""
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(TOKEN_URL, data={
                "code": code,
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "redirect_uri": REDIRECT_URI,
                "grant_type": "authorization_code",
            })
            if r.status_code != 200:
                raise GoogleError(f"token {r.status_code}")
            access = r.json().get("access_token")
            if not access:
                raise GoogleError("access_token yo'q")
            u = await client.get(USERINFO_URL, headers={"Authorization": f"Bearer {access}"})
            if u.status_code != 200:
                raise GoogleError(f"userinfo {u.status_code}")
            profile = u.json()
    except httpx.HTTPError as e:
        raise GoogleError(str(e)) from e
    if not profile.get("sub") or not profile.get("email"):
        raise GoogleError("profil to'liq emas")
    return profile
