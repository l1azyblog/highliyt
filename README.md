# highliyt.

**Understand what you read — not just highlight it.**

highliyt is a browser extension and web app for reading difficult texts: research papers, reports, documentation. Select any unfamiliar **term, abbreviation, formula or sentence**, and highliyt explains it **in the meaning it has in *this* document** — in English, Uzbek or Russian. Keep what matters in notebooks, highlight it on the page, and review it later with flashcards and tests.

> *Stuck on **CNG** or **MtCO2eq** in a climate paper? Select it. highliyt finds that the paper defines CNG as "compressed natural gas", recognises MtCO2eq as a unit, and explains both in plain words — in your language.*

---

## Why

Readers rarely get stuck on a whole article — they get stuck on one fragment: an abbreviation defined three pages earlier, a unit, a formula, or a sentence full of field-specific jargon. Dictionaries give the everyday meaning; generic AI chats lose the context. highliyt explains the exact fragment you selected using the document itself: its title, abstract, sections, the surrounding paragraph and the definitions it contains.

## Features

### Browser extension
- **Context-aware explanations** — the selected fragment is explained using the document title, abstract, section headings, the surrounding paragraph and definitions found on the page.
- **Knows what you selected** — terms, abbreviations, formulas/units (e.g. `MtCO2eq`, `E = mc²`) and passages are handled differently.
- **Instant abbreviation lookup** — patterns like `compressed natural gas (CNG)` are detected on the page, so the expansion appears immediately, before the AI answers.
- **Bring your own AI** — Google Gemini, OpenAI, Anthropic Claude, OpenRouter, DeepSeek, Groq, or any OpenAI-compatible server (e.g. local Ollama). Models are loaded from the provider; keys never leave your browser.
- **Highlights that stay** — "Highlight & save" marks the fragment on the page; highlights are restored when you come back. Click a highlight to see its meaning, open it, or remove it.
- **Works without an AI key** for single English words (dictionary fallback).
- **Explanations and interface in English, Uzbek and Russian.**
- **Shared session** with the website — sign in on one, you're signed in on both.

### Web app
- **Notebooks, tags, stars and search** (full-text search across titles, explanations, tags and notes; `#tag` filters).
- **Own Notes** — colourful sticky notes on every item, with simple formatting (bold, lists).
- **Flashcards** with spaced repetition (SM-2 based; *Again* schedules a 10-minute retry; the first successful review is due in 1 day, with later intervals adapting to review history and grade).
- **Tests** — contextual cloze, meaning-in-context, meaning → term and explanation → passage questions, with distractors chosen from related saved meanings.
- **PDF export** of all notebooks or a single notebook.
- **Trash** with 30-day retention, **grid / list views**, **email + password** and **Sign in with Google**.
- **Interface in English, Uzbek and Russian.**

## Tech stack

| Part | Technology |
|---|---|
| Backend | Python 3.13, FastAPI, SQLite (WAL, FTS5 full-text search), Jinja2 |
| Frontend | Server-rendered HTML, vanilla JS and CSS (no framework) |
| Extension | Chrome Manifest V3, Shadow DOM UI, ES modules |
| AI | Provider-agnostic adapters (Gemini, OpenAI-compatible, Anthropic) |
| Other | PBKDF2 password hashing, hashed session tokens, rate limiting, Google OAuth 2.0, fpdf2 for PDF |

## Project structure

```
highliyt/
├── backend/
│   ├── main.py            # FastAPI app and JSON API
│   ├── pages.py           # Web pages (home, notebooks, items, search, trash, settings)
│   ├── auth.py            # Passwords, users, sessions
│   ├── auth_routes.py     # Login, sign-up, Google OAuth, language
│   ├── library.py         # Items, notebooks, tags, notes, search, trash
│   ├── practice.py        # Flashcards and tests (pages)
│   ├── quiz.py, srs.py    # Test builder and spaced repetition
│   ├── pdf_export.py      # PDF export
│   ├── db.py              # SQLite connection and migrations
│   ├── i18n.py            # Translations (en, uz, ru)
│   ├── templates/         # Jinja2 templates
│   └── static/            # CSS, JS, fonts, images
└── extension/
    ├── manifest.json
    ├── background.js      # API, session sync, AI calls
    ├── content.js         # Selection, explanation card, highlights
    ├── providers.js       # AI provider adapters
    ├── i18n.js            # Extension strings (en, uz, ru)
    └── popup.*            # Sign-in, AI provider and language settings
```

## Getting started

### 1. Backend

Requires **Python 3.13** and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv venv --python 3.13
uv pip install -r requirements.txt
cp .env.example .env          # then edit .env
uv run uvicorn main:app --reload
```

Open **http://localhost:8000** (use `localhost`, not `127.0.0.1`). The database is created and migrated automatically on first start.

Noto Sans fonts are included for PDF export with non-Latin characters.

### 2. Extension

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Click **Load unpacked** and select the `extension/` folder.
3. Click the highliyt icon → sign in → choose an AI provider, paste your key, press **Load**, pick a model, **Test**, **Save**.
4. Select text on any web page and click the **h.** button.

> Using Ollama? Choose **Custom**, set the base URL to `http://localhost:11434/v1`, and start Ollama with `OLLAMA_ORIGINS="chrome-extension://*"`.

### Configuration

| Variable | Description | Example |
|---|---|---|
| `PUBLIC_URL` | Public address of the site | `http://localhost:8000` |
| `DB_PATH` | SQLite database file | `./reader.db` |
| `COOKIE_SECURE` | Set to `0` only for local HTTP | `0` |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID (optional) | `…apps.googleusercontent.com` |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret (optional) | `GOCSPX-…` |
| `SMTP_HOST` | SMTP server for password reset emails (optional) | `smtp.example.com` |
| `SMTP_PORT` | SMTP port | `587` |
| `SMTP_USER` | SMTP login user (optional) | `reset@example.com` |
| `SMTP_PASSWORD` | SMTP login password (optional) | `…` |
| `SMTP_FROM` | Sender address for reset emails | `reset@example.com` |

Without Google credentials, the "Sign in with Google" button is simply hidden. To enable it, create an OAuth client (Web application) in Google Cloud Console and add `{PUBLIC_URL}/auth/google/callback` as an authorised redirect URI.

## Deployment

The app is a single process with a SQLite file, so any host with a **persistent disk** works (Railway with a volume, Fly.io, a VPS). Example for Railway:

- Root directory: `backend`
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips="*"`
- Volume mounted at `/data`, and `DB_PATH=/data/reader.db`
- Run **one** worker (SQLite and the in-memory rate limiter assume a single process)

After setting `PUBLIC_URL` in `backend/.env`, configure the extension automatically:

```bash
python3 scripts/configure_extension.py
```

This updates `SERVER` in `extension/config.js` and the deployed app origin in `extension/manifest.json` (`host_permissions`, `exclude_matches`). The script reads `PUBLIC_URL` from `backend/.env`.

> Serverless platforms with a read-only filesystem (e.g. Vercel) are not supported with SQLite.

## Privacy

- AI keys are stored **only in the browser** and are sent **only to the provider you choose** — never to the highliyt server.
- When signed in, the extension sends the current page's origin and path (without query parameters or fragments) to the server to restore saved highlights. It does not send page contents automatically.
- When you request an explanation, the selected text and context go directly from your browser to your chosen AI provider. When you save an item, its selected text, context, title and page address are sent to the highliyt server.
- The server stores your account, the items you explicitly save, your notes and review progress. No ads, no tracking, no selling of data. You can export or delete everything from Settings.

## Roadmap

- [ ] Built-in PDF viewer (PDF.js) so research papers in PDF can be explained and highlighted
- [ ] AI-generated tests with plausible, context-aware distractors
- [ ] Markdown / Obsidian and Notion export
- [ ] Email verification
- [ ] PostgreSQL option for larger deployments

## Built it

Made it by TTPU (Turin Polytechnic University in Tashkent) student for readers who want to *understand* the papers they read.
