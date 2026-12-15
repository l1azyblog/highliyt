"""Parollar, foydalanuvchilar va sessiyalar."""
import hashlib
import hmac
import os
import secrets
import sqlite3
import time

from fastapi import Cookie, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from db import get_db

# Sukut bo'yicha Secure. Faqat http://localhost uchun: COOKIE_SECURE=0
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "1") != "0"

ITERATIONS = 600_000          # OWASP tavsiyasi (PBKDF2-SHA256)
LEGACY_ITERATIONS = 200_000   # eski "salt$digest" formatidagi hashlar
DAY = 86400
SESSION_LONG = 30 * DAY       # "Keep me logged in" yoki kengaytma
SESSION_SHORT = 1 * DAY       # belgilanmagan holat
bearer = HTTPBearer(auto_error=False)


# ---------- Parollar ----------
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"


def _parse_hash(stored: str):
    parts = (stored or "").split("$")
    if len(parts) == 2:
        return LEGACY_ITERATIONS, parts[0], parts[1]
    if len(parts) == 4 and parts[0] == "pbkdf2_sha256" and parts[1].isdigit():
        return int(parts[1]), parts[2], parts[3]
    return None


def verify_password(password: str, stored: str) -> bool:
    parsed = _parse_hash(stored)
    if not parsed:
        return False                      # masalan, faqat Google orqali kiradigan akkaunt
    iterations, salt_hex, digest_hex = parsed
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), iterations)
    return hmac.compare_digest(check.hex(), digest_hex)


def _needs_rehash(stored: str) -> bool:
    parsed = _parse_hash(stored)
    return parsed is not None and parsed[0] != ITERATIONS


# Email topilmasa ham PBKDF2 ishlaydi: javob vaqtiga qarab email borligini bilib bo'lmaydi
_DUMMY_HASH = hash_password(secrets.token_hex(16))


# ---------- Foydalanuvchilar ----------
def _clean_email(email: str) -> str:
    return (email or "").strip().lower()


def _create_user(db, email: str, name: str, password_hash: str, google_id: str | None = None) -> int:
    now = time.time()
    try:
        cur = db.execute(
            "INSERT INTO users (email, name, password_hash, google_id, created) VALUES (?, ?, ?, ?, ?)",
            (email, name, password_hash, google_id, now),
        )
    except sqlite3.IntegrityError:        # bir vaqtda ikkita ro'yxatdan o'tish
        raise HTTPException(400, "This email is already registered")
    user_id = cur.lastrowid
    db.execute("INSERT INTO notebooks (user_id, name, created) VALUES (?, ?, ?)",
               (user_id, "General", now))
    return user_id


def register_user(name: str, email: str, password: str) -> int:
    email = _clean_email(email)
    with get_db() as db:
        if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
            raise HTTPException(400, "This email is already registered")
        return _create_user(db, email, name.strip(), hash_password(password))


def authenticate(email: str, password: str) -> int:
    email = _clean_email(email)
    with get_db() as db:
        user = db.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
        stored = user["password_hash"] if user and user["password_hash"] else _DUMMY_HASH
        if not verify_password(password, stored) or not user:
            raise HTTPException(401, "Invalid email or password")
        if _needs_rehash(stored):
            db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                       (hash_password(password), user["id"]))
        return user["id"]


def google_user(google_id: str, email: str, name: str) -> int:
    """Google profili bo'yicha foydalanuvchini topadi, bog'laydi yoki yaratadi."""
    email = _clean_email(email)
    with get_db() as db:
        row = db.execute("SELECT id FROM users WHERE google_id = ?", (google_id,)).fetchone()
        if row:
            return row["id"]
        row = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if row:
            # Bu emailni ilgari hech kim tasdiqlamagan. Begona odam oldindan ochib qo'ygan
            # bo'lishi mumkin, shuning uchun eski parol va sessiyalar bekor qilinadi.
            db.execute(
                """UPDATE users SET google_id = ?, password_hash = '',
                          name = CASE WHEN name = '' THEN ? ELSE name END
                   WHERE id = ?""",
                (google_id, name, row["id"]),
            )
            db.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
            return row["id"]
        return _create_user(db, email, name or email.split("@")[0], "", google_id)


def user_lang(user_id: int) -> str:
    with get_db() as db:
        row = db.execute("SELECT lang FROM users WHERE id = ?", (user_id,)).fetchone()
    return row["lang"] if row else "en"


def set_user_lang(user_id: int, lang: str):
    with get_db() as db:
        db.execute("UPDATE users SET lang = ? WHERE id = ?", (lang, user_id))


# ---------- Sessiyalar ----------
def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id: int, remember: bool = True) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with get_db() as db:
        db.execute("DELETE FROM sessions WHERE expires < ?", (now,))
        db.execute(
            "INSERT INTO sessions (token_hash, user_id, created, expires) VALUES (?, ?, ?, ?)",
            (_token_hash(token), user_id, now, now + (SESSION_LONG if remember else SESSION_SHORT)),
        )
    return token


def logout_user(token: str):
    with get_db() as db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


RESET_TTL = 60 * 60


def create_password_reset(email: str) -> str | None:
    email = _clean_email(email)
    with get_db() as db:
        user = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if not user:
            return None
        db.execute("DELETE FROM password_resets WHERE user_id = ? OR expires < ?", (user["id"], time.time()))
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO password_resets (token_hash, user_id, expires) VALUES (?, ?, ?)",
            (_token_hash(token), user["id"], time.time() + RESET_TTL),
        )
    return token


def reset_password(token: str, new_password: str) -> bool:
    if not 8 <= len(new_password) <= 128:
        raise HTTPException(400, "Password must be 8–128 characters")
    now = time.time()
    with get_db() as db:
        row = db.execute(
            "SELECT user_id FROM password_resets WHERE token_hash = ? AND used = 0 AND expires >= ?",
            (_token_hash(token), now),
        ).fetchone()
        if not row:
            return False
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                   (hash_password(new_password), row["user_id"]))
        db.execute("UPDATE password_resets SET used = 1 WHERE token_hash = ?", (_token_hash(token),))
        db.execute("DELETE FROM sessions WHERE user_id = ?", (row["user_id"],))
    return True


def get_token(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    token: str | None = Cookie(None),
) -> str:
    """Kengaytma tokenni 'Authorization: Bearer ...' sarlavhasida yuboradi, sayt esa cookie orqali."""
    value = creds.credentials if creds else token
    if not value:
        raise HTTPException(401, "Please log in")
    return value


def current_user(token: str = Depends(get_token)) -> int:
    now, expired = time.time(), False
    with get_db() as db:
        row = db.execute("SELECT user_id, expires FROM sessions WHERE token_hash = ?",
                         (_token_hash(token),)).fetchone()
        if row and row["expires"] < now:
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))
            row, expired = None, True
    # Xato `with` dan tashqarida ko'tariladi, aks holda DELETE rollback bo'lib ketardi
    if expired:
        raise HTTPException(401, "Session expired, please log in again")
    if not row:
        raise HTTPException(401, "Please log in")
    return row["user_id"]


def change_password(user_id: int, current: str | None, new: str, keep_token: str | None = None):
    """Parolni o'zgartiradi yoki birinchi marta o'rnatadi (Google akkaunti). Boshqa sessiyalar yopiladi."""
    with get_db() as db:
        row = db.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        if row["password_hash"] and not verify_password(current or "", row["password_hash"]):
            raise HTTPException(400, "Current password is incorrect")
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(new), user_id))
        db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?",
                   (user_id, _token_hash(keep_token or "")))


# ---------- Cookie ----------
def set_login_cookie(response, token: str, remember: bool = True):
    response.set_cookie(
        "token", token, httponly=True, samesite="lax", secure=COOKIE_SECURE,
        max_age=SESSION_LONG if remember else None,   # None: brauzer yopilguncha
    )


def clear_login_cookie(response):
    response.delete_cookie("token", httponly=True, samesite="lax", secure=COOKIE_SECURE)

def change_email(user_id: int, new_email: str, password: str | None = None):
    """Emailni o'zgartiradi. Paroli bor akkauntda joriy parol so'raladi."""
    new_email = _clean_email(new_email)
    if "@" not in new_email[1:-1] or len(new_email) > 254:
        raise HTTPException(400, "Please enter a valid email")
    with get_db() as db:
        row = db.execute("SELECT email, password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        if row["password_hash"] and not verify_password(password or "", row["password_hash"]):
            raise HTTPException(400, "Current password is incorrect")
        if new_email == row["email"]:
            return
        if db.execute("SELECT 1 FROM users WHERE email = ? AND id != ?", (new_email, user_id)).fetchone():
            raise HTTPException(400, "This email is already registered")
        try:
            db.execute("UPDATE users SET email = ? WHERE id = ?", (new_email, user_id))
        except sqlite3.IntegrityError:
            raise HTTPException(400, "This email is already registered")
