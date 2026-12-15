"""Barcha sahifalar uchun umumiy Jinja sozlamalari."""
from datetime import datetime
from pathlib import Path

from fastapi import HTTPException
from fastapi.templating import Jinja2Templates

import library as lib
from auth import current_user
from i18n import i18n_context
from icons import icon


def sidebar_context(request) -> dict:
    """Chap panel uchun: kim kirgan va daftarlar ro'yxati (har bir sahifada)."""
    token = request.cookies.get("token")
    if token:
        try:
            user_id = current_user(token)
            return {"me": lib.user_brief(user_id), "nav_notebooks": lib.sidebar_notebooks(user_id)}
        except HTTPException:
            pass
    return {"me": None, "nav_notebooks": []}


templates = Jinja2Templates(
    directory=Path(__file__).parent / "templates",
    context_processors=[i18n_context, sidebar_context],
)
templates.env.globals["icon"] = icon
templates.env.filters["date"] = lambda ts: datetime.fromtimestamp(ts).strftime("%d.%m.%Y") if ts else ""
templates.env.filters["meaning"] = lib.meaning_of
