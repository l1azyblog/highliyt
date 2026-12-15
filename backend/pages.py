"""Saytning asosiy sahifalari: Home, Saved, daftarlar, yozuv, qidiruv, savat, sozlamalar."""
import re

from fastapi import APIRouter, Cookie, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

import library as lib
from auth import (
    COOKIE_SECURE,
    change_email,
    change_password,
    clear_login_cookie,
    current_user,
)
from i18n import SUPPORTED, pick_lang
from pdf_export import build_pdf
from rate_limit import allow
from templating import templates  # practice.py ham shu yerdan import qiladi

router = APIRouter(include_in_schema=False)
YEAR = 365 * 86400

SETTINGS_SAVED = {
    "profile": "Profile saved",
    "email": "Email updated",
    "password": "Password updated. Other devices were signed out.",
}
SETTINGS_ERRORS = {
    "name": "Please enter your name",
    "email": "Please enter a valid email",
    "taken": "This email is already registered",
    "password": "Current password is incorrect",
    "length": "Password must be 8–128 characters",
    "limit": "Too many attempts. Please try again in a few minutes.",
}
_ERROR_CODE = {text: code for code, text in SETTINGS_ERRORS.items()}


class LoginRequired(Exception):
    """main.py dagi handler /login ga yo'naltiradi."""


def page_user(token: str | None) -> int | None:
    if not token:
        return None
    try:
        return current_user(token)
    except HTTPException:
        return None


def page_auth(token: str | None = Cookie(None)) -> int:
    user_id = page_user(token)
    if not user_id:
        raise LoginRequired()
    return user_id


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)


def render(request: Request, name: str, ctx: dict | None = None, status: int = 200):
    return templates.TemplateResponse(request, name, ctx or {}, status_code=status)


def _list(request, items, *, empty, heading=None, heading_raw=None, **extra):
    return render(request, "list.html", {"items": items, "heading": heading, "heading_raw": heading_raw,
                                         "empty": empty, **extra})


# ---------- Ro'yxatlar ----------
@router.get("/")
def home(request: Request, user_id: int = Depends(page_auth)):
    return _list(request, lib.list_items(user_id, limit=60), heading="Recents",
                 empty="Nothing saved yet. Select text on any page and save it with the extension, or add a note.")


@router.get("/saved")
def saved(request: Request, offset: int = 0, user_id: int = Depends(page_auth)):
    offset = max(0, offset)
    rows = lib.list_items(user_id, starred=True, limit=61, offset=offset)
    items, has_more = rows[:60], len(rows) > 60
    return _list(request, items, heading="Saved", empty="Star an item to find it here quickly.",
                 offset=offset, limit=60, has_more=has_more)


@router.get("/search")
def search_page(request: Request, q: str = "", user_id: int = Depends(page_auth)):
    q = q.strip()[:200]
    return _list(request, lib.search(user_id, q) if q else [], heading="Search", query=q,
                 found_notebooks=lib.search_notebooks(user_id, q) if q else [], empty="Nothing found.")


# ---------- Daftarlar ----------
@router.get("/notebooks")
def notebooks_redirect():
    return redirect("/")


@router.post("/notebooks")
def notebook_create(name: str = Form(""), user_id: int = Depends(page_auth)):
    try:
        nb = lib.create_notebook(user_id, name)
    except HTTPException:
        return redirect("/")
    return redirect(f"/notebooks/{nb['id']}")


@router.get("/notebooks/{notebook_id}")
def notebook_page(request: Request, notebook_id: int, offset: int = 0, user_id: int = Depends(page_auth)):
    try:
        nb = lib.get_notebook(user_id, notebook_id)
    except HTTPException:
        return redirect("/")
    offset = max(0, offset)
    rows = lib.list_items(user_id, notebook_id=notebook_id, limit=61, offset=offset)
    items, has_more = rows[:60], len(rows) > 60
    return _list(request, items, heading_raw=nb["name"], notebook=nb,
                 empty="This notebook is empty.", offset=offset, limit=60, has_more=has_more)


@router.post("/notebooks/{notebook_id}/rename")
def notebook_rename(notebook_id: int, name: str = Form(""), user_id: int = Depends(page_auth)):
    try:
        lib.rename_notebook(user_id, notebook_id, name)
    except HTTPException:
        pass
    return redirect(f"/notebooks/{notebook_id}")


@router.post("/notebooks/{notebook_id}/delete")
def notebook_delete(notebook_id: int, user_id: int = Depends(page_auth)):
    try:
        lib.trash_notebook(user_id, notebook_id)
    except HTTPException:
        pass
    return redirect("/")


# ---------- Yozuv ----------
def _quote(context: str | None, text: str):
    """Kontekstni (oldi, belgilangan, keyingi) bo'laklarga ajratadi."""
    if not context:
        return None
    m = re.search(re.escape(text.strip()), context, re.IGNORECASE) if text.strip() else None
    return (context[:m.start()], m.group(0), context[m.end():]) if m else (context, "", "")


@router.get("/item/{item_id}")
def item_page(request: Request, item_id: int, user_id: int = Depends(page_auth)):
    try:
        item = lib.get_item(user_id, item_id)
    except HTTPException:
        return redirect("/")
    if item["deleted_at"]:
        return redirect("/trash")
    return render(request, "item.html", {"item": item, "m": item["meaning"],
                                         "quote": _quote(item["context"], item["text"])})


@router.post("/item/{item_id}/delete")
def item_delete(item_id: int, user_id: int = Depends(page_auth)):
    try:
        notebook_id = lib.trash_item(user_id, item_id)
    except HTTPException:
        return redirect("/")
    return redirect(f"/notebooks/{notebook_id}")


# ---------- Qo'lda yozuv qo'shish ----------
@router.get("/new")
def new_page(request: Request, notebook: int | None = None, user_id: int = Depends(page_auth)):
    return render(request, "new.html", {"form": {"notebook_id": notebook, "kind": "term"}})


@router.post("/new")
def new_submit(request: Request, notebook_id: int = Form(0), kind: str = Form("term"), text: str = Form(""),
               explanation: str = Form(""), source_url: str = Form(""), tags: str = Form(""),
               user_id: int = Depends(page_auth)):
    form = {"notebook_id": notebook_id, "kind": kind, "text": text, "explanation": explanation,
            "source_url": source_url, "tags": tags}
    text, explanation, url = text.strip(), explanation.strip(), source_url.strip()
    error = None
    if not text:
        error = "Please enter a term or passage"
    elif not explanation:
        error = "Please add an explanation"
    elif len(text) > 2000 or len(explanation) > 20000:
        error = "Text is too long"
    elif url and not url.startswith(("http://", "https://")):
        error = "Link must start with http:// or https://"
    if not error:
        try:
            item_id = lib.create_item(user_id, notebook_id=notebook_id, kind=kind, text=text,
                                      meaning={"explanation": explanation, "source": "manual"},
                                      source_url=url[:2000] or None, tags=re.split(r"[,\s]+", tags))
            return redirect(f"/item/{item_id}")
        except HTTPException as e:
            error = e.detail
    return render(request, "new.html", {"form": form, "error": error}, 400)


# ---------- Savat ----------
@router.get("/trash")
def trash_page(request: Request, offset: int = 0, user_id: int = Depends(page_auth)):
    lib.purge_expired()
    offset = max(0, offset)
    rows = lib.list_items(user_id, trashed=True, limit=61, offset=offset)
    items, has_more = rows[:60], len(rows) > 60
    return _list(request, items, heading="Trash", trash=True, empty="Trash is empty.",
                 offset=offset, limit=60, has_more=has_more)


@router.post("/trash/{item_id}/restore")
def trash_restore(item_id: int, user_id: int = Depends(page_auth)):
    try:
        lib.restore_item(user_id, item_id)
    except HTTPException:
        pass
    return redirect("/trash")


@router.post("/trash/{item_id}/delete")
def trash_delete(item_id: int, user_id: int = Depends(page_auth)):
    lib.purge_item(user_id, item_id)
    return redirect("/trash")


@router.post("/trash/empty")
def trash_empty(user_id: int = Depends(page_auth)):
    lib.empty_trash(user_id)
    return redirect("/trash")


# ---------- Sozlamalar ----------
@router.get("/settings")
def settings_page(request: Request, saved: str = "", error: str = "", user_id: int = Depends(page_auth)):
    return render(request, "settings.html", {"account": lib.user_brief(user_id),
                                             "notice": SETTINGS_SAVED.get(saved),
                                             "alert": SETTINGS_ERRORS.get(error)})


@router.post("/settings/profile")
def settings_profile(name: str = Form(""), lang: str = Form("en"), user_id: int = Depends(page_auth)):
    name = name.strip()
    if not name or len(name) > 80:
        return redirect("/settings?error=name")
    lang = lang if lang in SUPPORTED else "en"
    lib.update_profile(user_id, name, lang)
    resp = redirect("/settings?saved=profile")
    resp.set_cookie("lang", lang, max_age=YEAR, samesite="lax", secure=COOKIE_SECURE)
    return resp


@router.post("/settings/email")
def settings_email(email: str = Form(""), password: str = Form(""), user_id: int = Depends(page_auth)):
    if not allow(f"settings:{user_id}", 10, 900):
        return redirect("/settings?error=limit#email")
    try:
        change_email(user_id, email, password)
    except HTTPException as e:
        return redirect(f"/settings?error={_ERROR_CODE.get(e.detail, 'email')}#email")
    return redirect("/settings?saved=email#email")


@router.post("/settings/password")
def settings_password(current: str = Form(""), new: str = Form(""), token: str | None = Cookie(None),
                      user_id: int = Depends(page_auth)):
    if not allow(f"settings:{user_id}", 10, 900):
        return redirect("/settings?error=limit#password")
    if not 8 <= len(new) <= 128:
        return redirect("/settings?error=length#password")
    try:
        change_password(user_id, current, new, keep_token=token)
    except HTTPException:
        return redirect("/settings?error=password#password")
    return redirect("/settings?saved=password#password")


@router.get("/export")
def export_file(request: Request, notebook: int | None = None, user_id: int = Depends(page_auth)):
    """PDF eksport: ?notebook=ID bo'lsa faqat o'sha daftar, aks holda hammasi."""
    pdf = build_pdf(user_id, pick_lang(request), notebook)
    if pdf is None:
        return redirect("/")
    name = f"highliyt-notebook-{notebook}.pdf" if notebook else "highliyt-export.pdf"
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/account/delete")
def delete_account(user_id: int = Depends(page_auth)):
    lib.delete_account(user_id)
    resp = redirect("/register")
    clear_login_cookie(resp)
    return resp


# ---------- Maxfiylik ----------
@router.get("/privacy")
def privacy_page(request: Request, token: str | None = Cookie(None)):
    return render(request, "privacy.html", {"user": page_user(token)})
