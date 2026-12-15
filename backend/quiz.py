"""AI'siz testlar: savollar va chalg'ituvchilar foydalanuvchining yozuvlaridan tuziladi."""
import random
import re
import secrets
import time

import srs
from cache import quiz_consume, quiz_set
from db import get_db
from library import meaning_of

QUIZ_SIZE = 10
OPTIONS = 4
BLANK = "_____"

# Inglizcha kalitlar, shablonda tarjima qilinadi
PROMPTS = {
    "meaning_to_word": "Which term matches this meaning?",
    "fill_blank": "Which term best completes this passage?",
    "context_to_meaning": "What does this idea mean in this context?",
    "explanation_to_sentence": "Which passage does this explanation belong to?",
}

STOP_WORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "it", "of", "on", "or", "that", "the", "this", "to", "was",
    "were", "with", "which", "what", "when", "where", "while", "than", "then",
}


def short_meaning(item) -> str:
    m = meaning_of(item["meaning"])
    return (m["short"] or m["explanation"] or m.get("expansion")
            or next((s.get("definition", "") for s in m.get("senses", [])
                     if s.get("definition")), ""))


def _meaning_text(item) -> str:
    m = meaning_of(item["meaning"])
    parts = [m.get("short", ""), m.get("explanation", ""), m.get("expansion") or ""]
    parts.extend(s.get("definition", "") for s in m.get("senses", []))
    return " ".join(part for part in parts if part)


def _tokens(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[^\W_]{2,}", (text or "").lower())
        if token not in STOP_WORDS
    }


def _similarity(item, other) -> float:
    """Rank distractors by overlap in their saved explanations, not random item kind."""
    left = _tokens(_meaning_text(item))
    right = _tokens(_meaning_text(other))
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def _word_re(word: str):
    return re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)


def mask(text: str, word: str) -> str:
    """Ta'rif ichida atamaning o'zi uchrasa, javobni oshkor qilmaslik uchun yashiramiz."""
    return _word_re(word).sub(BLANK, text)


def blank_context(item) -> str | None:
    ctx = item["context"] or ""
    rx = _word_re(item["text"])
    if len(ctx) < 50 or len(rx.findall(ctx)) != 1:
        return None
    masked = rx.sub(BLANK, ctx, count=1)
    if len(_tokens(masked)) < 7:
        return None
    return masked


def label(item) -> str:
    text = item["text"]
    return text if len(text) <= 220 else text[:220] + "…"


# ---------- Test tuzish ----------
def _load_items(user_id: int, notebook_id: int | None):
    sql = """SELECT i.*, COALESCE(r.due, 0) AS due FROM items i
             LEFT JOIN reviews r ON r.item_id = i.id
             WHERE i.user_id = ? AND i.deleted_at IS NULL"""
    args = [user_id]
    if notebook_id:
        sql += " AND i.notebook_id = ?"
        args.append(notebook_id)
    with get_db() as db:
        return db.execute(sql, args).fetchall()


def _distractors(item, same: list, k: int) -> list:
    """Pick plausible distractors from items with related saved meanings."""
    seen = {item["text"].strip().lower()}
    candidates = []
    for o in same:
        key = o["text"].strip().lower()
        if key not in seen:
            seen.add(key)
            candidates.append(o)
    if len(candidates) <= k:
        return candidates

    ranked = sorted(candidates, key=lambda o: _similarity(item, o), reverse=True)
    # Randomize among the nearest matches so repeated quizzes are not identical.
    pool = ranked[:max(k, min(len(ranked), k * 3))]
    return random.sample(pool, k)


def _question_types(item) -> list[str]:
    if item["kind"] == "passage":
        return ["explanation_to_sentence"] if len(_meaning_text(item).strip()) >= 20 else []

    types = []
    definition = mask(short_meaning(item), item["text"])
    if len(_tokens(definition)) >= 3:
        types.extend(("meaning_to_word", "context_to_meaning"))
    if blank_context(item):
        types.append("fill_blank")
    return types


def _answer_label(item, question_type: str) -> str:
    if question_type == "context_to_meaning":
        text = mask(short_meaning(item), item["text"])
        return text if len(text) <= 220 else text[:220] + "…"
    return label(item)


def build_quiz(user_id: int, notebook_id: int | None = None, size: int = QUIZ_SIZE):
    """Test tuzadi va serverda saqlaydi. Natija: (quiz_id, savollar) yoki None."""
    now = time.time()
    items = _load_items(user_id, notebook_id)
    by_kind = {"term": [], "formula": [], "passage": []}
    for it in items:
        by_kind[it["kind"]].append(it)

    questions = []
    for it in sorted(items, key=lambda i: (i["due"] > now, random.random())):
        types = _question_types(it)
        if not types:
            continue
        others = _distractors(it, by_kind[it["kind"]], OPTIONS - 1)
        if not others:
            continue
        options = [o["id"] for o in others] + [it["id"]]
        random.shuffle(options)
        questions.append({"item_id": it["id"], "type": random.choice(types), "options": options})
        if len(questions) == size:
            break

    if not questions:
        return None
    random.shuffle(questions)
    quiz_id = secrets.token_urlsafe(16)
    quiz_set(f"quiz:{quiz_id}", {"user_id": user_id, "notebook_id": notebook_id, "questions": questions})
    return quiz_id, questions


def question_views(user_id: int, questions: list) -> list:
    """Shablon uchun savollar. Sahifaga faqat `n` (savol raqami) va `pos` (variant o'rni) chiqadi."""
    ids = {q["item_id"] for q in questions} | {o for q in questions for o in q["options"]}
    with get_db() as db:
        rows = db.execute(
            f"SELECT * FROM items WHERE user_id = ? AND id IN ({','.join('?' * len(ids))})",
            (user_id, *ids),
        ).fetchall()
    items = {r["id"]: r for r in rows}

    views = []
    for n, q in enumerate(questions):
        it = items.get(q["item_id"])
        if not it:
            continue  # yozuv o'chirib yuborilgan
        if q["type"] == "fill_blank":
            body = blank_context(it) or mask(short_meaning(it), it["text"])
        elif q["type"] == "context_to_meaning":
            body = it["context"] or it["text"]
        elif q["type"] == "meaning_to_word":
            body = mask(short_meaning(it), it["text"])
        else:
            body = meaning_of(it["meaning"])["explanation"] or short_meaning(it)
        views.append({
            "n": n,
            "item_id": it["id"],
            "type": q["type"],
            "prompt": PROMPTS[q["type"]],
            "body": body,
            "options": [{"pos": p, "id": o, "label": _answer_label(items[o], q["type"])}
                        for p, o in enumerate(q["options"]) if o in items],
        })
    return views


# ---------- Baholash ----------
def grade_quiz(user_id: int, quiz_id: str, answers: dict[int, int]):
    """answers: {savol raqami: variant o'rni}"""
    key = f"quiz:{quiz_id}"
    quiz = quiz_consume(key, user_id)
    if not quiz:
        return None

    qs = quiz["questions"]
    ids = [q["item_id"] for q in qs]
    with get_db() as db:
        due = {r["item_id"]: r["due"] for r in db.execute(
            f"SELECT item_id, due FROM reviews WHERE item_id IN ({','.join('?' * len(ids))})", ids)}

    now = time.time()
    results = []
    for v in question_views(user_id, qs):
        opts = qs[v["n"]]["options"]
        pos = answers.get(v["n"])
        chosen = opts[pos] if pos is not None and 0 <= pos < len(opts) else None
        correct = chosen == v["item_id"]
        labels = {o["id"]: o["label"] for o in v["options"]}
        results.append({
            **v,
            "correct": correct,
            "chosen_label": labels.get(chosen, "—"),
            "answer_label": labels.get(v["item_id"], ""),
        })
        if not correct:
            srs.review(user_id, v["item_id"], srs.QUALITY["again"])
        elif due.get(v["item_id"], 0) <= now:
            srs.review(user_id, v["item_id"], srs.QUALITY["good"])

    return {
        "score": sum(r["correct"] for r in results),
        "total": len(results),
        "results": results,
        "notebook_id": quiz.get("notebook_id"),
    }
