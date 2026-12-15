"""Yozuvlar, daftarlar, teglar, eslatmalar, savat va qidiruv. Sahifalar ham, API ham shundan foydalanadi."""
import json
import re
import time
from urllib.parse import urlparse, urlsplit, urlunsplit

from fastapi import HTTPException

from db import get_db

KINDS = ("term", "formula", "passage")
LEGACY_KINDS = {"word": "term", "sentence": "passage"}   # eski kengaytma
NOTE_COLORS = ("yellow", "pink", "blue", "green")
TRASH_DAYS = 30
MAX_TAGS = 10


# ---------- Ma'no ----------
def _first_sentence(text: str, limit: int = 220) -> str:
    text = " ".join((text or "").split())
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    s = m.group(1) if m else text
    return s if len(s) <= limit else s[:limit].rstrip() + "…"


def meaning_of(raw) -> dict:
    """Har xil formatdagi ma'noni bitta ko'rinishga keltiradi: v2 JSON, eski lug'at JSON'i yoki oddiy matn."""
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except ValueError:
            data = None
    m = {"short": "", "explanation": "", "expansion": None, "senses": [], "examples": [],
         "phonetic": None, "source": "manual"}
    if isinstance(data, dict) and ("short" in data or "explanation" in data):
        m.update({k: v for k, v in data.items() if k in m and v is not None})
    elif isinstance(data, dict) and data.get("found"):                  # eski lug'at formati
        senses = [s for s in data.get("senses") or [] if s.get("definition")]
        if data.get("source") == "gemini":                              # eski kengaytmaning AI izohi
            m.update(explanation=senses[0]["definition"] if senses else "", source="ai")
        else:
            m.update(senses=senses, examples=data.get("examples") or [], phonetic=data.get("phonetic"),
                     source="dictionary", short=senses[0]["definition"] if senses else "")
    elif isinstance(raw, str):                                          # eski gap izohi
        m.update(explanation=raw, source="ai")
    if not m["short"]:
        m["short"] = _first_sentence(m["explanation"])
    return m


def preview(m: dict) -> str:
    return m["explanation"] or m["short"] or "; ".join(s["definition"] for s in m["senses"])


def domain(url: str | None) -> str:
    try:
        host = urlparse(url or "").hostname or ""
    except ValueError:
        return ""
    return host.removeprefix("www.")


def page_url(url: str) -> str:
    """Canonical page key without query parameters or fragments."""
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        host = parts.hostname
        port = parts.port
    except ValueError:
        return ""
    if scheme not in ("http", "https") or not host:
        return ""
    authority = f"[{host}]" if ":" in host else host
    if port and not (scheme == "http" and port == 80) and not (scheme == "https" and port == 443):
        authority += f":{port}"
    return urlunsplit((scheme, authority, parts.path or "/", "", ""))


def clean_tag(name: str) -> str:
    name = (name or "").strip().lstrip("#").lower()
    name = re.sub(r"\s+", "-", name)
    name = re.sub(r"[^\w-]", "", name)
    return name.strip("-")[:32]


def _default_title(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= 120 else line[:117].rstrip() + "…"


# ---------- Qidiruv indeksi ----------
def reindex(db, item_id: int):
    db.execute("DELETE FROM items_fts WHERE rowid = ?", (item_id,))
    row = db.execute("SELECT title, text, meaning FROM items WHERE id = ?", (item_id,)).fetchone()
    if not row:
        return
    m = meaning_of(row["meaning"])
    body = "\n".join(filter(None, [row["text"], m["short"], m["explanation"], m["expansion"]]))
    tags = " ".join(r[0] for r in db.execute(
        "SELECT t.name FROM item_tags it JOIN tags t ON t.id = it.tag_id WHERE it.item_id = ?", (item_id,)))
    notes = "\n".join(r[0] for r in db.execute("SELECT body FROM notes WHERE item_id = ?", (item_id,)))
    db.execute("INSERT INTO items_fts (rowid, title, body, tags, notes) VALUES (?, ?, ?, ?, ?)",
               (item_id, row["title"], body, tags, notes))


# ---------- Foydalanuvchi ----------
def user_brief(user_id: int) -> dict | None:
    with get_db() as db:
        r = db.execute(
            """SELECT id, email, name, lang, google_id IS NOT NULL AS google,
                      password_hash != '' AS has_password
               FROM users WHERE id = ?""", (user_id,)).fetchone()
    return dict(r) if r else None


def update_profile(user_id: int, name: str, lang: str):
    with get_db() as db:
        db.execute("UPDATE users SET name = ?, lang = ? WHERE id = ?", (name, lang, user_id))


def delete_account(user_id: int):
    with get_db() as db:
        db.execute("DELETE FROM items_fts WHERE rowid IN (SELECT id FROM items WHERE user_id = ?)", (user_id,))
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))   # qolganlari CASCADE bilan


# ---------- Daftarlar ----------
def _own_notebook(db, user_id: int, notebook_id: int):
    nb = db.execute("SELECT id, name FROM notebooks WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                    (notebook_id, user_id)).fetchone()
    if not nb:
        raise HTTPException(404, "Notebook not found")
    return nb


def sidebar_notebooks(user_id: int) -> list[dict]:
    with get_db() as db:
        rows = db.execute(
            """SELECT n.id, n.name, COUNT(i.id) AS count
               FROM notebooks n
               LEFT JOIN items i ON i.notebook_id = n.id AND i.deleted_at IS NULL
               WHERE n.user_id = ? AND n.deleted_at IS NULL
               GROUP BY n.id ORDER BY n.name COLLATE NOCASE""", (user_id,)).fetchall()
    return [dict(r) for r in rows]


def get_notebook(user_id: int, notebook_id: int) -> dict:
    with get_db() as db:
        return dict(_own_notebook(db, user_id, notebook_id))


def create_notebook(user_id: int, name: str) -> dict:
    name = (name or "").strip()[:100]
    if not name:
        raise HTTPException(400, "Please enter a notebook name")
    with get_db() as db:
        cur = db.execute("INSERT INTO notebooks (user_id, name, created) VALUES (?, ?, ?)",
                         (user_id, name, time.time()))
    return {"id": cur.lastrowid, "name": name}


def rename_notebook(user_id: int, notebook_id: int, name: str):
    name = (name or "").strip()[:100]
    if not name:
        raise HTTPException(400, "Please enter a notebook name")
    with get_db() as db:
        _own_notebook(db, user_id, notebook_id)
        db.execute("UPDATE notebooks SET name = ? WHERE id = ?", (name, notebook_id))


def trash_notebook(user_id: int, notebook_id: int):
    now = time.time()
    with get_db() as db:
        _own_notebook(db, user_id, notebook_id)
        db.execute("UPDATE notebooks SET deleted_at = ? WHERE id = ?", (now, notebook_id))
        db.execute("UPDATE items SET deleted_at = ? WHERE notebook_id = ? AND deleted_at IS NULL",
                   (now, notebook_id))


def search_notebooks(user_id: int, q: str) -> list[dict]:
    with get_db() as db:
        rows = db.execute(
            """SELECT id, name FROM notebooks WHERE user_id = ? AND deleted_at IS NULL
               AND name LIKE ? ESCAPE '\\' ORDER BY name LIMIT 10""",
            (user_id, "%" + re.sub(r"([%_\\])", r"\\\1", q) + "%")).fetchall()
    return [dict(r) for r in rows]


# ---------- Yozuvlar ----------
def _own_item(db, user_id: int, item_id: int):
    if not db.execute("SELECT 1 FROM items WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                      (item_id, user_id)).fetchone():
        raise HTTPException(404, "Not found")


def _card(row) -> dict:
    m = meaning_of(row["meaning"])
    return {
        "id": row["id"], "kind": row["kind"], "title": row["title"], "preview": preview(m),
        "tags": sorted((row["tag_str"] or "").split()), "domain": domain(row["source_url"]),
        "starred": bool(row["starred"]), "notebook_id": row["notebook_id"],
        "notebook_name": row["notebook_name"], "created": row["created"], "deleted_at": row["deleted_at"],
    }


def list_items(user_id: int, *, notebook_id: int | None = None, starred: bool = False,
               trashed: bool = False, tags: list[str] | None = None, ids: list[int] | None = None,
               limit: int = 200, offset: int = 0) -> list[dict]:
    where: list[str] = ["i.user_id = ?"]
    args: list[object] = [user_id]
    where.append("i.deleted_at IS NOT NULL" if trashed else "i.deleted_at IS NULL")
    if notebook_id is not None:
        where.append("i.notebook_id = ?")
        args.append(notebook_id)
    if starred:
        where.append("i.starred = 1")
    for tag in tags or []:
        where.append("""EXISTS (SELECT 1 FROM item_tags it JOIN tags t ON t.id = it.tag_id
                                WHERE it.item_id = i.id AND t.name = ?)""")
        args.append(tag)
    if ids is not None:
        if not ids:
            return []
        where.append(f"i.id IN ({','.join('?' * len(ids))})")
        args.extend(ids)
    order = "i.deleted_at DESC" if trashed else "i.created DESC"
    with get_db() as db:
        rows = db.execute(
            f"""SELECT i.*, n.name AS notebook_name,
                       (SELECT group_concat(t.name, ' ') FROM item_tags it JOIN tags t ON t.id = it.tag_id
                         WHERE it.item_id = i.id) AS tag_str
                FROM items i JOIN notebooks n ON n.id = i.notebook_id
                WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?""",
            (*args, limit, max(0, offset))).fetchall()
    return [_card(r) for r in rows]


def search(user_id: int, q: str) -> list[dict]:
    """Matn bo'yicha FTS5 qidiruv. '#teg' yozilsa, teg bo'yicha filtrlanadi."""
    tags = [t for t in (clean_tag(x) for x in re.findall(r"#([\w-]+)", q)) if t]
    tokens = re.findall(r"\w+", re.sub(r"#[\w-]+", " ", q))[:8]
    if not tokens:
        return list_items(user_id, tags=tags, limit=100) if tags else []
    query = " ".join(f'"{t}"*' for t in tokens)
    with get_db() as db:
        ids = [r[0] for r in db.execute(
            """SELECT items_fts.rowid FROM items_fts JOIN items i ON i.id = items_fts.rowid
               WHERE items_fts MATCH ? AND i.user_id = ? AND i.deleted_at IS NULL
               ORDER BY rank LIMIT 100""", (query, user_id))]
    cards = {c["id"]: c for c in list_items(user_id, ids=ids, tags=tags)}
    return [cards[i] for i in ids if i in cards]


def get_item(user_id: int, item_id: int) -> dict:
    with get_db() as db:
        row = db.execute(
            """SELECT i.*, n.name AS notebook_name, r.due FROM items i
               JOIN notebooks n ON n.id = i.notebook_id
               LEFT JOIN reviews r ON r.item_id = i.id
               WHERE i.id = ? AND i.user_id = ?""", (item_id, user_id)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        tags = [r[0] for r in db.execute(
            "SELECT t.name FROM item_tags it JOIN tags t ON t.id = it.tag_id WHERE it.item_id = ? ORDER BY t.name",
            (item_id,))]
        notes = [dict(r) for r in db.execute(
            "SELECT id, body, color, updated FROM notes WHERE item_id = ? ORDER BY created", (item_id,))]
    item = dict(row)
    try:
        item["highlight"] = json.loads(row["highlight"]) if row["highlight"] else None
    except ValueError:
        item["highlight"] = None
    item.update(meaning=meaning_of(row["meaning"]), tags=tags, notes=notes,
                domain=domain(row["source_url"]), starred=bool(row["starred"]))
    return item


def _set_tags(db, user_id: int, item_id: int, names) -> list[str]:
    clean = []
    for n in names:
        c = clean_tag(n)
        if c and c not in clean:
            clean.append(c)
    clean = clean[:MAX_TAGS]
    db.execute("DELETE FROM item_tags WHERE item_id = ?", (item_id,))
    for name in clean:
        db.execute("INSERT OR IGNORE INTO tags (user_id, name) VALUES (?, ?)", (user_id, name))
        tag_id = db.execute("SELECT id FROM tags WHERE user_id = ? AND name = ?", (user_id, name)).fetchone()[0]
        db.execute("INSERT OR IGNORE INTO item_tags (item_id, tag_id) VALUES (?, ?)", (item_id, tag_id))
    db.execute("DELETE FROM tags WHERE user_id = ? AND id NOT IN (SELECT tag_id FROM item_tags)", (user_id,))
    return sorted(clean)


def create_item(user_id: int, *, notebook_id: int, kind: str, text: str, meaning, title: str | None = None,
                context: str | None = None, source_url: str | None = None, doc_title: str | None = None,
                highlight: dict | None = None, tags=()) -> int:
    kind = LEGACY_KINDS.get(kind, kind)
    if kind not in KINDS:
        raise HTTPException(400, "Unknown kind")
    text = text.strip()
    m = meaning_of(meaning)
    now = time.time()
    with get_db() as db:
        _own_notebook(db, user_id, notebook_id)
        cur = db.execute(
            """INSERT INTO items (user_id, notebook_id, kind, title, text, meaning, context, source_url,
                                  doc_title, highlight, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, notebook_id, kind, (title or "").strip()[:200] or _default_title(text), text,
             json.dumps(m, ensure_ascii=False), context, source_url, doc_title,
             json.dumps(highlight) if highlight else None, now, now))
        item_id = cur.lastrowid
        if item_id is None:
            raise HTTPException(500, "item_id None bo'lishi mumkin emas!")
        db.execute("INSERT INTO reviews (item_id, due) VALUES (?, ?)", (item_id, now))
        _set_tags(db, user_id, item_id, tags)
        reindex(db, item_id)
    return item_id


def update_item(user_id: int, item_id: int, *, title: str | None = None, explanation: str | None = None,
                notebook_id: int | None = None, starred: bool | None = None) -> dict:
    with get_db() as db:
        row = db.execute("SELECT meaning FROM items WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                         (item_id, user_id)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        sets: list[str] = ["updated = ?"]
        args: list[object] = [time.time()]
        if title is not None:
            if not title.strip():
                raise HTTPException(400, "Title cannot be empty")
            sets.append("title = ?")
            args.append(title.strip()[:200])
        if explanation is not None:
            m = meaning_of(row["meaning"])
            m["explanation"] = explanation.strip()
            m["short"] = _first_sentence(m["explanation"]) or m["short"]
            sets.append("meaning = ?")
            args.append(json.dumps(m, ensure_ascii=False))
        if notebook_id is not None:
            _own_notebook(db, user_id, notebook_id)
            sets.append("notebook_id = ?")
            args.append(notebook_id)
        if starred is not None:
            sets.append("starred = ?")
            args.append(1 if starred else 0)
        db.execute(f"UPDATE items SET {', '.join(sets)} WHERE id = ?", (*args, item_id))
        reindex(db, item_id)
    return get_item(user_id, item_id)


def set_tags(user_id: int, item_id: int, names) -> list[str]:
    with get_db() as db:
        _own_item(db, user_id, item_id)
        result = _set_tags(db, user_id, item_id, names)
        reindex(db, item_id)
    return result


# ---------- Eslatmalar ----------
def _check_color(color: str) -> str:
    if color not in NOTE_COLORS:
        raise HTTPException(400, "Unknown color")
    return color


def add_note(user_id: int, item_id: int, body: str, color: str) -> dict:
    now = time.time()
    with get_db() as db:
        _own_item(db, user_id, item_id)
        cur = db.execute("INSERT INTO notes (item_id, body, color, created, updated) VALUES (?, ?, ?, ?, ?)",
                         (item_id, body, _check_color(color), now, now))
        reindex(db, item_id)
    return {"id": cur.lastrowid, "body": body, "color": color, "updated": now}


def _own_note(db, user_id: int, note_id: int):
    row = db.execute("SELECT n.* FROM notes n JOIN items i ON i.id = n.item_id WHERE n.id = ? AND i.user_id = ?",
                     (note_id, user_id)).fetchone()
    if not row:
        raise HTTPException(404, "Not found")
    return row


def update_note(user_id: int, note_id: int, body: str | None = None, color: str | None = None) -> dict:
    now = time.time()
    with get_db() as db:
        row = _own_note(db, user_id, note_id)
        body = row["body"] if body is None else body
        color = row["color"] if color is None else _check_color(color)
        db.execute("UPDATE notes SET body = ?, color = ?, updated = ? WHERE id = ?", (body, color, now, note_id))
        reindex(db, row["item_id"])
    return {"id": note_id, "body": body, "color": color, "updated": now}


def delete_note(user_id: int, note_id: int):
    with get_db() as db:
        row = _own_note(db, user_id, note_id)
        db.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        reindex(db, row["item_id"])


# ---------- Savat ----------
def trash_item(user_id: int, item_id: int) -> int:
    with get_db() as db:
        row = db.execute("SELECT notebook_id FROM items WHERE id = ? AND user_id = ? AND deleted_at IS NULL",
                         (item_id, user_id)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        db.execute("UPDATE items SET deleted_at = ? WHERE id = ?", (time.time(), item_id))
    return row["notebook_id"]


def restore_item(user_id: int, item_id: int):
    with get_db() as db:
        row = db.execute("SELECT notebook_id FROM items WHERE id = ? AND user_id = ? AND deleted_at IS NOT NULL",
                         (item_id, user_id)).fetchone()
        if not row:
            raise HTTPException(404, "Not found")
        db.execute("UPDATE items SET deleted_at = NULL WHERE id = ?", (item_id,))
        db.execute("UPDATE notebooks SET deleted_at = NULL WHERE id = ?", (row["notebook_id"],))


def _drop_empty_trashed_notebooks(db, user_id: int):
    db.execute("""DELETE FROM notebooks WHERE user_id = ? AND deleted_at IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM items i WHERE i.notebook_id = notebooks.id)""", (user_id,))


def purge_item(user_id: int, item_id: int):
    with get_db() as db:
        cur = db.execute("DELETE FROM items WHERE id = ? AND user_id = ? AND deleted_at IS NOT NULL",
                         (item_id, user_id))
        if cur.rowcount:
            db.execute("DELETE FROM items_fts WHERE rowid = ?", (item_id,))
        _drop_empty_trashed_notebooks(db, user_id)


def empty_trash(user_id: int):
    with get_db() as db:
        db.execute("""DELETE FROM items_fts WHERE rowid IN
                      (SELECT id FROM items WHERE user_id = ? AND deleted_at IS NOT NULL)""", (user_id,))
        db.execute("DELETE FROM items WHERE user_id = ? AND deleted_at IS NOT NULL", (user_id,))
        _drop_empty_trashed_notebooks(db, user_id)


def purge_expired():
    """30 kundan oshgan savatni tozalaydi (ishga tushganda va Trash ochilganda)."""
    cutoff = time.time() - TRASH_DAYS * 86400
    with get_db() as db:
        db.execute("DELETE FROM items WHERE deleted_at IS NOT NULL AND deleted_at < ?", (cutoff,))
        db.execute("""DELETE FROM notebooks WHERE deleted_at IS NOT NULL AND deleted_at < ?
                      AND NOT EXISTS (SELECT 1 FROM items i WHERE i.notebook_id = notebooks.id)""", (cutoff,))
        db.execute("DELETE FROM items_fts WHERE rowid NOT IN (SELECT id FROM items)")
        db.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM item_tags)")


# ---------- Eksport ----------
def export_data(user_id: int) -> dict:
    with get_db() as db:
        notebooks = [dict(r) for r in db.execute(
            "SELECT id, name, created, deleted_at FROM notebooks WHERE user_id = ?", (user_id,))]
        ids = [r[0] for r in db.execute("SELECT id FROM items WHERE user_id = ? ORDER BY created", (user_id,))]
    return {"exported_at": time.time(), "notebooks": notebooks, "items": [get_item(user_id, i) for i in ids]}


def export_tree(user_id: int, notebook_id: int | None = None) -> list[dict]:
    """PDF uchun: daftarlar va ichidagi yozuvlar (savatdagilarsiz)."""
    sql = "SELECT id, name FROM notebooks WHERE user_id = ? AND deleted_at IS NULL"
    args: list = [user_id]
    if notebook_id:
        sql += " AND id = ?"
        args.append(notebook_id)
    with get_db() as db:
        notebooks = []
        for nb in db.execute(sql + " ORDER BY name COLLATE NOCASE", args).fetchall():
            ids = [r[0] for r in db.execute(
                "SELECT id FROM items WHERE notebook_id = ? AND deleted_at IS NULL ORDER BY created", (nb["id"],))]
            notebooks.append({"id": nb["id"], "name": nb["name"], "ids": ids})
    for nb in notebooks:
        nb["items"] = [get_item(user_id, i) for i in nb.pop("ids")]
    return notebooks

def highlights_for_url(user_id: int, url: str) -> list[dict]:
    """Kengaytma sahifani ochganda belgilarni tiklashi uchun."""
    url = page_url(url)
    if not url or len(url) > 2000:
        return []
    with get_db() as db:
        rows = db.execute(
            """SELECT id, kind, title, meaning, highlight FROM items
               WHERE user_id = ? AND deleted_at IS NULL AND highlight IS NOT NULL
                 AND (source_url = ? OR
                      (substr(source_url, 1, ?) = ? AND substr(source_url, ?, 1) IN ('?', '#')))
               ORDER BY created""",
            (user_id, url, len(url), url, len(url) + 1)).fetchall()
    out = []
    for r in rows:
        if page_url(r["source_url"] or "") != url:
            continue
        try:
            anchor = json.loads(r["highlight"])
        except ValueError:
            continue
        m = meaning_of(r["meaning"])
        out.append({"id": r["id"], "kind": r["kind"], "title": r["title"], "short": m["short"],
                    "expansion": m["expansion"], "highlight": anchor})
    return out
