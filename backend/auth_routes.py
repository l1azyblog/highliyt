"""Kirish, ro'yxatdan o'tish, Google OAuth va til tanlash."""
import hmac
import logging
import secrets

from fastapi import APIRouter, Cookie, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

import google_oauth as google
from auth import (
    COOKIE_SECURE,
    authenticate,
    clear_login_cookie,
    create_session,
    current_user,
    google_user,
    logout_user,
    register_user,
    create_password_reset,
    reset_password,
    set_login_cookie,
    set_user_lang,
    user_lang,
)
from i18n import SUPPORTED
from password_reset import send_reset_email, smtp_enabled
from rate_limit import allow, client_ip
from templating import templates

router = APIRouter(include_in_schema=False)
logger = logging.getLogger(__name__)
YEAR = 365 * 86400
TOO_MANY = "Too many attempts. Please try again in a few minutes."
GOOGLE_FAILED = "Google sign-in failed. Please try again."


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def _signed_in(token: str | None) -> bool:
    if not token:
        return False
    try:
        current_user(token)
        return True
    except HTTPException:
        return False


def _page(request: Request, mode: str, error: str | None = None, form: dict | None = None, status: int = 200):
    return templates.TemplateResponse(
        request, "auth.html",
        {"mode": mode, "error": error, "form": form or {}, "google": google.enabled()},
        status_code=status,
    )


def _enter(request: Request, user_id: int, remember: bool) -> RedirectResponse:
    """Sessiya ochadi, cookie qo'yadi va tilni sinxronlaydi."""
    resp = _redirect("/")
    set_login_cookie(resp, create_session(user_id, remember), remember)
    chosen = request.cookies.get("lang")
    if chosen in SUPPORTED:
        set_user_lang(user_id, chosen)               # kirish sahifasida tanlangan til saqlanadi
    else:
        resp.set_cookie("lang", user_lang(user_id), max_age=YEAR, samesite="lax", secure=COOKIE_SECURE)
    return resp


# ---------- Kirish ----------
@router.get("/login")
def login_page(request: Request, token: str | None = Cookie(None)):
    return _redirect("/") if _signed_in(token) else _page(request, "login")


@router.post("/login")
def login_submit(request: Request, email: str = Form(""), password: str = Form(""),
                 remember: str | None = Form(None)):
    form = {"email": email.strip(), "remember": bool(remember)}
    if not allow(f"login:{client_ip(request)}", 10, 900):
        return _page(request, "login", TOO_MANY, form, 429)
    try:
        user_id = authenticate(email, password)
    except HTTPException as e:
        return _page(request, "login", e.detail, form, e.status_code)
    return _enter(request, user_id, bool(remember))


# ---------- Parolni tiklash ----------
@router.get("/forgot-password")
def forgot_password_page(request: Request):
    error = None if smtp_enabled() else "Password reset email is not configured."
    return _page(request, "forgot-password", error)


@router.post("/forgot-password")
def forgot_password_submit(request: Request, email: str = Form("")):
    if not allow(f"forgot:{client_ip(request)}", 3, 3600):
        return _page(request, "forgot-password", TOO_MANY, {"email": email}, 429)
    if not smtp_enabled():
        return _page(request, "forgot-password", "Password reset email is not configured.",
                     {"email": email}, 503)
    token = create_password_reset(email)
    if token:
        try:
            send_reset_email(email, f"{google.PUBLIC_URL}/reset-password?token={token}")
        except Exception:
            logger.exception("Could not send password reset email")
    return _page(request, "forgot-password", "If that account exists, a reset email will be sent.")


@router.get("/reset-password")
def reset_password_page(request: Request, token: str = ""):
    return _page(request, "reset-password", form={"token": token})


@router.post("/reset-password")
def reset_password_submit(request: Request, token: str = Form(""), password: str = Form("")):
    try:
        changed = reset_password(token, password)
    except HTTPException as e:
        return _page(request, "reset-password", e.detail, {"token": token}, e.status_code)
    if not changed:
        return _page(request, "reset-password", "This reset link is invalid or expired.", {"token": token}, 400)
    return _redirect("/login")


# ---------- Ro'yxatdan o'tish ----------
@router.get("/register")
def register_page(request: Request, token: str | None = Cookie(None)):
    return _redirect("/") if _signed_in(token) else _page(request, "register")


@router.post("/register")
def register_submit(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form("")):
    name, email = name.strip(), email.strip()
    form = {"name": name, "email": email}
    if not allow(f"register:{client_ip(request)}", 5, 3600):
        return _page(request, "register", TOO_MANY, form, 429)

    error = None
    if not name or len(name) > 80:
        error = "Please enter your name"
    elif "@" not in email[1:-1] or not 5 <= len(email) <= 254:
        error = "Please enter a valid email"
    elif not 8 <= len(password) <= 128:
        error = "Password must be 8–128 characters"
    if error:
        return _page(request, "register", error, form, 400)

    try:
        user_id = register_user(name, email, password)
    except HTTPException as e:
        return _page(request, "register", e.detail, form, e.status_code)
    return _enter(request, user_id, True)


@router.post("/logout")
def logout(token: str | None = Cookie(None)):
    if token:
        logout_user(token)
    resp = _redirect("/login")
    clear_login_cookie(resp)
    return resp


# ---------- Google ----------
@router.get("/auth/google")
def google_start(remember: int = 1):
    if not google.enabled():
        return _redirect("/login")
    state = secrets.token_urlsafe(24)
    resp = _redirect(google.auth_url(state))
    resp.set_cookie("g_state", f"{state}:{1 if remember else 0}", max_age=600, httponly=True,
                    samesite="lax", secure=COOKIE_SECURE, path="/auth/google")
    return resp


@router.get("/auth/google/callback")
async def google_callback(request: Request, code: str = "", state: str = "", error: str = "",
                          g_state: str | None = Cookie(None)):
    if error:                                        # foydalanuvchi oynani yopdi yoki rad etdi
        return _redirect("/login")
    saved, _, remember = (g_state or "").partition(":")
    if not code or not saved or not hmac.compare_digest(saved, state):
        return _page(request, "login", GOOGLE_FAILED, status=400)
    try:
        profile = await google.fetch_profile(code)
    except google.GoogleError:
        return _page(request, "login", GOOGLE_FAILED, status=400)
    if not profile.get("email_verified"):
        return _page(request, "login", "Your Google email is not verified.", status=400)

    user_id = await run_in_threadpool(google_user, profile["sub"], profile["email"], profile.get("name", ""))
    resp = await run_in_threadpool(_enter, request, user_id, remember == "1")
    resp.delete_cookie("g_state", path="/auth/google")
    return resp


# ---------- Til ----------
@router.get("/lang/{code}")
def set_language(code: str, next: str = "/", token: str | None = Cookie(None)):
    code = code if code in SUPPORTED else "en"
    if not next.startswith("/") or next[1:2] in ("/", "\\"):   # boshqa saytga yo'naltirishning oldini olish
        next = "/"
    if token:
        try:
            set_user_lang(current_user(token), code)
        except HTTPException:
            pass
    resp = _redirect(next)
    resp.set_cookie("lang", code, max_age=YEAR, samesite="lax", secure=COOKIE_SECURE)
    return resp
