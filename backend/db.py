import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

DB_PATH = Path(os.getenv("DB_PATH", Path(__file__).parent / "reader.db"))


def _connect(**kw) -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10, **kw)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db():
    """Bazaga ulanadi, ish tugagach saqlaydi va ulanishni yopadi."""
    conn = _connect()
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# 0-versiya (eski) sxema. Yangi o'zgarishlar faqat MIGRATIONS orqali qo'shiladi.
BASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created       REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token   TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notebooks (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name    TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notebook_id INTEGER NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL CHECK (kind IN ('word', 'sentence')),
    text        TEXT NOT NULL,
    meaning     TEXT NOT NULL,
    context     TEXT,
    source_url  TEXT,
    created     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    item_id  INTEGER PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
    reps     INTEGER NOT NULL DEFAULT 0,
    interval INTEGER NOT NULL DEFAULT 0,
    ease     REAL    NOT NULL DEFAULT 2.5,
    due      REAL    NOT NULL
);
CREATE TABLE IF NOT EXISTS cache (
    key       TEXT PRIMARY KEY,
    value     TEXT NOT NULL,
    last_used REAL NOT NULL,
    expires   REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_notebook  ON items(notebook_id);
CREATE INDEX IF NOT EXISTS idx_reviews_due     ON reviews(due);
CREATE INDEX IF NOT EXISTS idx_cache_last_used ON cache(last_used);
"""


def _run(conn: sqlite3.Connection, sql: str):
    """executescript o'zi COMMIT qiladi, shuning uchun buyruqlarni birma-bir bajaramiz."""
    for stmt in sql.split(";"):
        if stmt.strip():
            conn.execute(stmt)


def _m1_accounts(conn):
    """Ism, Google, til, xeshlangan sessiyalar, savat, teglar va eslatmalar."""
    _run(conn, """
        ALTER TABLE users ADD COLUMN name TEXT NOT NULL DEFAULT '';
        ALTER TABLE users ADD COLUMN google_id TEXT;
        ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'en';
        UPDATE users SET name = substr(email, 1, instr(email, '@') - 1) WHERE name = '';
        CREATE UNIQUE INDEX idx_users_google ON users(google_id) WHERE google_id IS NOT NULL;

        DROP TABLE sessions;
        CREATE TABLE sessions (
            token_hash TEXT PRIMARY KEY,
            user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created    REAL NOT NULL,
            expires    REAL NOT NULL
        );
        CREATE INDEX idx_sessions_user    ON sessions(user_id);
        CREATE INDEX idx_sessions_expires ON sessions(expires);

        ALTER TABLE notebooks ADD COLUMN deleted_at REAL;
        CREATE INDEX idx_notebooks_user ON notebooks(user_id);
        CREATE INDEX idx_items_user     ON items(user_id);

        CREATE TABLE tags (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name    TEXT NOT NULL,
            UNIQUE (user_id, name)
        );
        CREATE TABLE item_tags (
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            tag_id  INTEGER NOT NULL REFERENCES tags(id)  ON DELETE CASCADE,
            PRIMARY KEY (item_id, tag_id)
        );
        CREATE INDEX idx_item_tags_tag ON item_tags(tag_id);

        CREATE TABLE notes (
            id      INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            body    TEXT NOT NULL DEFAULT '',
            color   TEXT NOT NULL DEFAULT 'yellow',
            created REAL NOT NULL,
            updated REAL NOT NULL
        );
        CREATE INDEX idx_notes_item ON notes(item_id)
    """)


def _m2_items(conn):
    """Yangi turlar (term/formula/passage), sarlavha, yulduzcha, savat va qidiruv indeksi."""
    _run(conn, """
        CREATE TABLE items_new (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            notebook_id INTEGER NOT NULL REFERENCES notebooks(id) ON DELETE CASCADE,
            kind        TEXT NOT NULL CHECK (kind IN ('term', 'formula', 'passage')),
            title       TEXT NOT NULL,
            text        TEXT NOT NULL,
            meaning     TEXT NOT NULL,
            context     TEXT,
            source_url  TEXT,
            doc_title   TEXT,
            highlight   TEXT,
            quiz        TEXT,
            starred     INTEGER NOT NULL DEFAULT 0,
            created     REAL NOT NULL,
            updated     REAL NOT NULL,
            deleted_at  REAL
        );
        INSERT INTO items_new (id, user_id, notebook_id, kind, title, text, meaning,
                               context, source_url, created, updated)
            SELECT id, user_id, notebook_id,
                   CASE kind WHEN 'word' THEN 'term' ELSE 'passage' END,
                   substr(text, 1, 120), text, meaning, context, source_url, created, created
            FROM items;
        DROP TABLE items;
        ALTER TABLE items_new RENAME TO items;
        CREATE INDEX idx_items_notebook ON items(notebook_id);
        CREATE INDEX idx_items_user     ON items(user_id, deleted_at, created);
        CREATE VIRTUAL TABLE items_fts USING fts5(
            title, body, tags, notes, tokenize = 'unicode61 remove_diacritics 2'
        )
    """)
def _m3_url_index(conn):
    """Sahifadagi highlight'larni URL bo'yicha tez topish uchun."""
    _run(conn, "CREATE INDEX IF NOT EXISTS idx_items_url ON items(user_id, source_url)")

    from library import reindex  # aylanma importdan qochish uchun shu yerda
    for row in conn.execute("SELECT id FROM items").fetchall():
        reindex(conn, row["id"])


def _m4_quiz_sessions(conn):
    """Dictionary cache churn must not evict active quiz sessions."""
    _run(conn, """
        CREATE TABLE quiz_sessions (
            key       TEXT PRIMARY KEY,
            user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            value     TEXT NOT NULL,
            created   REAL NOT NULL,
            expires   REAL NOT NULL
        );
        CREATE INDEX idx_quiz_sessions_expires ON quiz_sessions(expires)
    """)
    rows = conn.execute(
        "SELECT key, value, last_used, expires FROM cache WHERE key LIKE 'quiz:%'"
    ).fetchall()
    for row in rows:
        try:
            quiz = json.loads(row["value"])
            user_id = quiz["user_id"]
            if not isinstance(user_id, int):
                continue
        except (ValueError, KeyError, TypeError):
            continue
        if not conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
            continue
        conn.execute(
            """INSERT OR IGNORE INTO quiz_sessions (key, user_id, value, created, expires)
               VALUES (?, ?, ?, ?, ?)""",
            (row["key"], user_id, row["value"], row["last_used"], row["expires"]),
        )
    conn.execute("DELETE FROM cache WHERE key LIKE 'quiz:%'")


def _m5_password_resets(conn):
    _run(conn, """
        CREATE TABLE IF NOT EXISTS password_resets (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires REAL NOT NULL,
            used INTEGER NOT NULL DEFAULT 0
        );
        CREATE INDEX IF NOT EXISTS idx_password_resets_user ON password_resets(user_id);
        CREATE INDEX IF NOT EXISTS idx_password_resets_expires ON password_resets(expires)
    """)


MIGRATIONS = [_m1_accounts, _m2_items, _m3_url_index, _m4_quiz_sessions, _m5_password_resets]


def init_db():
    conn = _connect(isolation_level=None)          # tranzaksiyalarni o'zimiz boshqaramiz
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = OFF")   # jadval qayta qurilganda CASCADE ishlab ketmasin
        if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
            conn.executescript(BASE_SCHEMA)
        for version, migrate in enumerate(MIGRATIONS, start=1):
            conn.execute("BEGIN IMMEDIATE")         # bir nechta worker bir vaqtda migratsiya qilmasin
            try:
                if conn.execute("PRAGMA user_version").fetchone()[0] >= version:
                    conn.execute("ROLLBACK")
                    continue
                migrate(conn)
                if conn.execute("PRAGMA foreign_key_check").fetchall():
                    raise RuntimeError(f"Migratsiya {version}: foreign key xatosi")
                conn.execute(f"PRAGMA user_version = {version}")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
    finally:
        conn.close()
