import json
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

import library as lib
from auth import (
    authenticate,
    clear_login_cookie,
    create_session,
    current_user,
    get_token,
    logout_user,
    register_user,
    set_login_cookie,
)
from auth_routes import router as auth_router
from db import init_db
from dictionary import define_word
from pages import LoginRequired
from pages import router as pages_router
from practice import router as practice_router
from rate_limit import allow, client_ip

init_db()
lib.purge_expired()

app = FastAPI(title="highliyt API")
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
TOO_MANY = "Too many attempts. Please try again in a few minutes."
NoteColor = Literal["yellow", "pink", "blue", "green"]


@app.exception_handler(LoginRequired)
async def login_required(request: Request, exc: LoginRequired):
    return RedirectResponse("/login", status_code=303)


# ---------- Kiruvchi ma'lumot shakllari ----------
class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = True                       # kengaytma uchun sukut bo'yicha uzoq sessiya


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Please enter your name")
        return v.strip()

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip()
        if "@" not in v[1:-1]:
            raise ValueError("Please enter a valid email")
        return v


class LookupIn(BaseModel):
    text: str = Field(min_length=1, max_length=64)


class NotebookIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ItemIn(BaseModel):
    notebook_id: int
    kind: Literal["term", "formula", "passage", "word", "sentence"]   # word/sentence: eski kengaytma
    text: str = Field(min_length=1, max_length=2000)
    title: str | None = Field(None, max_length=200)
    meaning: str | dict                                              # JSON matn yoki obyekt
    context: str | None = Field(None, max_length=2000)
    source_url: str | None = Field(None, max_length=2000)
    doc_title: str | None = Field(None, max_length=300)
    highlight: dict | None = None
    tags: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("meaning")
    @classmethod
    def _meaning(cls, v):
        size = len(v) if isinstance(v, str) else len(json.dumps(v))
        if not 1 <= size <= 20000:
            raise ValueError("meaning is empty or too long")
        return v

    @field_validator("highlight")
    @classmethod
    def _highlight(cls, v):
        if v is not None and len(json.dumps(v)) > 5000:
            raise ValueError("highlight is too large")
        return v


class ItemPatch(BaseModel):
    title: str | None = Field(None, max_length=200)
    explanation: str | None = Field(None, max_length=20000)
    notebook_id: int | None = None
    starred: bool | None = None


class TagsIn(BaseModel):
    tags: list[str] = Field(default_factory=list, max_length=10)


class NoteIn(BaseModel):
    body: str = Field("", max_length=5000)
    color: NoteColor = "yellow"


class NotePatch(BaseModel):
    body: str | None = Field(None, max_length=5000)
    color: NoteColor | None = None


# ---------- Kirish ----------
@app.post("/api/register")
def register(data: RegisterIn, request: Request, response: Response):
    if not allow(f"register:{client_ip(request)}", 5, 3600):
        raise HTTPException(429, TOO_MANY)
    user_id = register_user(data.name, data.email, data.password)
    token = create_session(user_id, remember=True)
    set_login_cookie(response, token, remember=True)
    return {"token": token}


@app.post("/api/login")
def login(data: LoginIn, request: Request, response: Response):
    if not allow(f"login:{client_ip(request)}", 10, 900):
        raise HTTPException(429, TOO_MANY)
    user_id = authenticate(data.email, data.password)
    token = create_session(user_id, data.remember)
    set_login_cookie(response, token, data.remember)
    return {"token": token}


@app.post("/api/logout")
def logout(response: Response, token: str = Depends(get_token)):
    logout_user(token)
    clear_login_cookie(response)
    return {"ok": True}


@app.get("/api/me")
def me(user_id: int = Depends(current_user)):
    return lib.user_brief(user_id)


# ---------- So'z ma'nosi ----------
@app.post("/api/lookup")
async def lookup(data: LookupIn, request: Request):
    if not allow(f"lookup:{client_ip(request)}", 30, 60):
        raise HTTPException(429, TOO_MANY)
    text = data.text.strip()
    if " " in text:
        raise HTTPException(400, "Passages are explained by AI in the extension")
    return await define_word(text)


# ---------- Daftarlar ----------
@app.get("/api/notebooks")
def list_notebooks(user_id: int = Depends(current_user)):
    return lib.sidebar_notebooks(user_id)


@app.post("/api/notebooks")
def create_notebook(data: NotebookIn, user_id: int = Depends(current_user)):
    return lib.create_notebook(user_id, data.name)


@app.delete("/api/notebooks/{notebook_id}")
def delete_notebook(notebook_id: int, user_id: int = Depends(current_user)):
    lib.trash_notebook(user_id, notebook_id)
    return {"ok": True}


@app.get("/api/notebooks/{notebook_id}/items")
def notebook_items(notebook_id: int, user_id: int = Depends(current_user)):
    lib.get_notebook(user_id, notebook_id)
    return lib.list_items(user_id, notebook_id=notebook_id)


# ---------- Yozuvlar ----------
@app.post("/api/items")
def save_item(data: ItemIn, user_id: int = Depends(current_user)):
    item_id = lib.create_item(
        user_id, notebook_id=data.notebook_id, kind=data.kind, text=data.text, title=data.title,
        meaning=data.meaning, context=data.context, source_url=data.source_url,
        doc_title=data.doc_title, highlight=data.highlight, tags=data.tags,
    )
    return {"id": item_id}


@app.get("/api/items/{item_id}")
def get_item(item_id: int, user_id: int = Depends(current_user)):
    return lib.get_item(user_id, item_id)


@app.patch("/api/items/{item_id}")
def patch_item(item_id: int, data: ItemPatch, user_id: int = Depends(current_user)):
    return lib.update_item(user_id, item_id, **data.model_dump(exclude_none=True))


@app.delete("/api/items/{item_id}")
def delete_item(item_id: int, user_id: int = Depends(current_user)):
    lib.trash_item(user_id, item_id)                 # butunlay emas, savatga
    return {"ok": True}


@app.put("/api/items/{item_id}/tags")
def put_tags(item_id: int, data: TagsIn, user_id: int = Depends(current_user)):
    return {"tags": lib.set_tags(user_id, item_id, data.tags)}


@app.post("/api/items/{item_id}/notes")
def add_note(item_id: int, data: NoteIn, user_id: int = Depends(current_user)):
    return lib.add_note(user_id, item_id, data.body, data.color)


@app.patch("/api/notes/{note_id}")
def patch_note(note_id: int, data: NotePatch, user_id: int = Depends(current_user)):
    return lib.update_note(user_id, note_id, body=data.body, color=data.color)


@app.delete("/api/notes/{note_id}")
def delete_note(note_id: int, user_id: int = Depends(current_user)):
    lib.delete_note(user_id, note_id)
    return {"ok": True}


@app.get("/api/export")
def export_data(user_id: int = Depends(current_user)):
    return lib.export_data(user_id)

@app.get("/api/highlights")
def highlights(url: str, user_id: int = Depends(current_user)):
    return lib.highlights_for_url(user_id, url)


app.include_router(auth_router)
app.include_router(pages_router)
app.include_router(practice_router)
