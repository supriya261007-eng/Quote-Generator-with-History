r"""Quote Generator with History, Favorites and Categories.

Fetches a random quote from an external API (server side, with a timeout), shows it,
and keeps every distinct quote in a SQLite history table. Users can also copy/share
quotes, save favorites and pick a category.

Run it:
    Windows:        python -m venv .venv
                    .venv\Scripts\python -m pip install -r requirements.txt
                    .venv\Scripts\python app.py
    macOS / Linux:  python3 -m venv .venv
                    .venv/bin/python -m pip install -r requirements.txt
                    .venv/bin/python app.py

Use the practice API instead of the real one:
    PowerShell:     $env:QUOTES_API = "http://127.0.0.1:5055/quotes/random"; .venv\Scripts\python app.py
    macOS / Linux:  QUOTES_API=http://127.0.0.1:5055/quotes/random .venv/bin/python app.py
"""
import os
import random
import re
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path

import requests
from flask import Flask, jsonify, render_template, request

QUOTES_API = os.environ.get("QUOTES_API", "https://dummyjson.com/quotes/random")
# The list of ALL quotes (used for categories): DummyJSON's /quotes?limit=0.
ALL_QUOTES_API = os.environ.get("QUOTES_ALL_API") or (
    QUOTES_API[: -len("/random")] if QUOTES_API.endswith("/random") else QUOTES_API
)
TIMEOUT_SECONDS = 5        # one random quote
TIMEOUT_BULK_SECONDS = 10  # the full list is bigger, so it may take a little longer
POOL_TTL_SECONDS = 6 * 3600
HISTORY_LIMIT = 10
DB_PATH = Path(os.environ.get("QUOTES_DB", Path(__file__).with_name("quotes.db")))

FRIENDLY_ERROR = "We could not get a new quote right now. Please try again."
FRIENDLY_TIMEOUT = "The quote service is taking too long to answer. Please try again in a moment."

# DummyJSON quotes have no category, so each category is a list of keywords (regex fragments).
# A quote belongs to every category whose keywords appear in it as the start of a word.
CATEGORIES = {
    "motivation": {
        "label": "Motivation", "emoji": "\U0001F525", "description": "Keep going, even on slow days.",
        "keywords": [r"motivat", r"dream", r"persever", r"persist", r"courage", r"determin", r"discipline",
                     r"keep going", r"never give up", r"don'?t give up", r"effort", r"action", r"strive",
                     r"hard work", r"work hard", r"begin", r"start", r"brave", r"strong"],
    },
    "success": {
        "label": "Success", "emoji": "\U0001F3C6", "description": "Goals, wins and how to reach them.",
        "keywords": [r"success", r"succeed", r"achiev", r"accomplish", r"victor", r"win(?:s|ning|ner|ners)?\b",
                     r"fail", r"goals?\b", r"prosper", r"wealth", r"excel", r"ambition"],
    },
    "love": {
        "label": "Love", "emoji": "\u2764\uFE0F", "description": "Words for the heart.",
        "keywords": [r"love", r"loving", r"heart", r"romanc", r"kiss", r"affection", r"adore", r"passion"],
    },
    "life": {
        "label": "Life", "emoji": "\U0001F331", "description": "Big thoughts about living.",
        "keywords": [r"life", r"live\b", r"lives\b", r"living", r"alive", r"death", r"exist", r"journey"],
    },
    "friendship": {
        "label": "Friendship", "emoji": "\U0001F91D", "description": "For the people beside you.",
        "keywords": [r"friend", r"companion", r"loyal", r"trust", r"together"],
    },
    "happiness": {
        "label": "Happiness", "emoji": "\U0001F60A", "description": "Joy, smiles and good moods.",
        "keywords": [r"happ(?:y|i)", r"joy", r"smil", r"laugh", r"cheer", r"delight", r"content(?:ment)?\b",
                     r"pleasure"],
    },
    "education": {
        "label": "Education", "emoji": "\U0001F4DA", "description": "Learning, teaching and knowledge.",
        "keywords": [r"educat", r"learn", r"teach", r"school", r"knowledge", r"student", r"stud(?:y|ies)\b",
                     r"books?\b", r"read(?:ing)?\b", r"wisdom", r"curio", r"scholar"],
    },
    "inspiration": {
        "label": "Inspiration", "emoji": "\u2728", "description": "Ideas that light a spark.",
        "keywords": [r"inspir", r"imagin", r"creat", r"believe", r"belief", r"vision", r"hope", r"beauty",
                     r"light\b", r"spirit", r"wonder"],
    },
}
for _c in CATEGORIES.values():
    _c["regex"] = re.compile(r"\b(?:%s)" % "|".join(_c["keywords"]), re.IGNORECASE)

app = Flask(__name__)


class QuoteError(Exception):
    """The quotes API answered, but not with a usable quote."""


@app.context_processor
def inject_categories():
    items = [{"key": k, "label": v["label"], "emoji": v["emoji"], "description": v["description"]}
             for k, v in CATEGORIES.items()]
    return {"categories": items, "category_info": {i["key"]: i for i in items}}


# ---------------------------------------------------------------- database
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    # UNIQUE (text, author): the database itself refuses a second copy of the same quote.
    with closing(get_db()) as conn, conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS history (
                id         INTEGER PRIMARY KEY,
                text       TEXT NOT NULL,
                author     TEXT NOT NULL,
                fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (text, author)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS favorites (
                id         INTEGER PRIMARY KEY,
                text       TEXT NOT NULL,
                author     TEXT NOT NULL,
                category   TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (text, author)
            )
            """
        )


def _clean(value):
    """Return a trimmed string with single spaces, or "" if the value is missing or not text."""
    return " ".join(value.split()) if isinstance(value, str) else ""


def _iso(ts):
    # CURRENT_TIMESTAMP is UTC; send it as ISO 8601 so the browser can show local time.
    return ts.replace(" ", "T") + "Z"


def save_quote(quote):
    """Saves the quote to the history unless it is already there. Returns True if it was added."""
    with closing(get_db()) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO history (text, author) VALUES (?, ?)",
            (quote["text"], quote["author"]),
        )
        return cur.rowcount == 1


def last_quotes(limit=HISTORY_LIMIT):
    try:
        with closing(get_db()) as conn:
            rows = conn.execute(
                "SELECT text, author, fetched_at FROM history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
    except sqlite3.Error as err:
        app.logger.error("could not read history: %s", err)
        return []
    return [{"text": r["text"], "author": r["author"], "fetched_at": _iso(r["fetched_at"])} for r in rows]


def favorite_id(quote):
    try:
        with closing(get_db()) as conn:
            row = conn.execute(
                "SELECT id FROM favorites WHERE text = ? AND author = ?", (quote["text"], quote["author"])
            ).fetchone()
    except sqlite3.Error:
        return None
    return row["id"] if row else None


def _favorite_dict(row):
    return {"id": row["id"], "text": row["text"], "author": row["author"],
            "category": row["category"], "created_at": _iso(row["created_at"])}


# ---------------------------------------------------------------- quotes API
def _parse_quote(data):
    if not isinstance(data, dict):
        raise QuoteError("unexpected response shape")
    text, author = _clean(data.get("quote")), _clean(data.get("author"))
    if not text or not author:
        raise QuoteError("quote or author missing in the response")
    return {"text": text, "author": author}


def fetch_quote():
    """Returns {"text": ..., "author": ...}. Raises an exception if the API fails in any way."""
    res = requests.get(QUOTES_API, timeout=TIMEOUT_SECONDS)
    res.raise_for_status()          # 4xx / 5xx -> requests.HTTPError
    return _parse_quote(res.json())  # broken body -> ValueError


_pools = {"at": 0.0, "data": None}
_pools_lock = threading.Lock()


def load_pools():
    """All quotes from the API, sorted into the categories. Cached in memory for a few hours.
    If the API is down but we still have an older copy, that copy is used."""
    with _pools_lock:
        if _pools["data"] is not None and time.time() - _pools["at"] < POOL_TTL_SECONDS:
            return _pools["data"]
        try:
            res = requests.get(ALL_QUOTES_API, params={"limit": 0}, timeout=TIMEOUT_BULK_SECONDS)
            res.raise_for_status()
            body = res.json()
            items = body.get("quotes") if isinstance(body, dict) else None
            if not isinstance(items, list):
                raise QuoteError("unexpected response shape")
            pools = {key: [] for key in CATEGORIES}
            for item in items:
                try:
                    quote = _parse_quote(item)
                except QuoteError:
                    continue  # skip one bad entry, keep the rest
                for key, cat in CATEGORIES.items():
                    if cat["regex"].search(quote["text"]):
                        pools[key].append(quote)
            _pools.update(at=time.time(), data=pools)
            return pools
        except (requests.RequestException, ValueError, QuoteError):
            if _pools["data"] is not None:
                return _pools["data"]
            raise


def fetch_category_quote(category):
    pool = load_pools()[category]
    if not pool:
        raise QuoteError("no quotes found for category " + category)
    return dict(random.choice(pool))


# ---------------------------------------------------------------- pages
@app.get("/")
def home():
    return render_template("home.html")


@app.get("/favorites")
def favorites_page():
    return render_template("favorites.html")


@app.get("/categories")
def categories_page():
    return render_template("categories.html")


@app.get("/about")
def about_page():
    return render_template("about.html")


# ---------------------------------------------------------------- JSON API
@app.get("/api/quote")
def new_quote():
    category = request.args.get("category", "").strip().lower()
    if category and category not in CATEGORIES:
        return jsonify({"error": "Unknown category.", "history": last_quotes()}), 400
    try:
        quote = fetch_category_quote(category) if category else fetch_quote()
    except requests.Timeout as err:
        app.logger.warning("quotes API timed out: %s", err)
        return jsonify({"error": FRIENDLY_TIMEOUT, "history": last_quotes()}), 502
    except (requests.RequestException, ValueError, QuoteError) as err:
        app.logger.warning("quotes API failed: %s", err)
        return jsonify({"error": FRIENDLY_ERROR, "history": last_quotes()}), 502
    try:
        saved = save_quote(quote)
    except sqlite3.Error as err:
        app.logger.error("could not save quote: %s", err)
        saved = False  # the quote itself is fine, so still show it
    quote["category"] = category or None
    quote["favorite_id"] = favorite_id(quote)
    return jsonify({"quote": quote, "saved": saved, "history": last_quotes()})


@app.get("/api/history")
def history():
    return jsonify(last_quotes())


@app.get("/api/favorites")
def list_favorites():
    try:
        with closing(get_db()) as conn:
            rows = conn.execute(
                "SELECT id, text, author, category, created_at FROM favorites ORDER BY id DESC"
            ).fetchall()
    except sqlite3.Error as err:
        app.logger.error("could not read favorites: %s", err)
        return jsonify({"error": "We could not load your favorites right now."}), 500
    return jsonify([_favorite_dict(r) for r in rows])


@app.post("/api/favorites")
def add_favorite():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Send the quote as JSON."}), 400
    text, author = _clean(data.get("text")), _clean(data.get("author"))
    cat = data.get("category")
    category = cat if isinstance(cat, str) and cat in CATEGORIES else None
    if not text or not author or len(text) > 1000 or len(author) > 200:
        return jsonify({"error": "A quote needs text and an author."}), 400
    try:
        with closing(get_db()) as conn, conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO favorites (text, author, category) VALUES (?, ?, ?)",
                (text, author, category),
            )
            created = cur.rowcount == 1
            row = conn.execute(
                "SELECT id, text, author, category, created_at FROM favorites WHERE text = ? AND author = ?",
                (text, author),
            ).fetchone()
    except sqlite3.Error as err:
        app.logger.error("could not save favorite: %s", err)
        return jsonify({"error": "We could not save this favorite right now."}), 500
    return jsonify({"favorite": _favorite_dict(row)}), (201 if created else 200)


@app.delete("/api/favorites/<int:fav_id>")
def delete_favorite(fav_id):
    try:
        with closing(get_db()) as conn, conn:
            cur = conn.execute("DELETE FROM favorites WHERE id = ?", (fav_id,))
    except sqlite3.Error as err:
        app.logger.error("could not delete favorite: %s", err)
        return jsonify({"error": "We could not remove this favorite right now."}), 500
    if cur.rowcount == 0:
        return jsonify({"error": "That favorite was not found."}), 404
    return jsonify({"ok": True})


# Errors under /api/ are always JSON, never an HTML error page.
@app.errorhandler(404)
def not_found(err):
    if request.path.startswith("/api/"):
        return jsonify({"error": "Not found."}), 404
    return render_template("404.html"), 404


@app.errorhandler(405)
def bad_method(err):
    return jsonify({"error": "Method not allowed."}), 405


@app.errorhandler(500)
def server_error(err):
    return jsonify({"error": "Something went wrong on our side. Please try again."}), 500


init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", "5000")))
