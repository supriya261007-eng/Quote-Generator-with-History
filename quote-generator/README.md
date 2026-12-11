# Quote Generator with History

A responsive Flask web app that fetches random quotes from a free API, shows them with the author, keeps a history of every distinct quote in SQLite, and lets you copy, share and favorite quotes and pick a category. It keeps working when the quotes API fails.

![Home page](screenshots/home-desktop.png)

| Favorites | Categories | Mobile |
|---|---|---|
| ![Favorites](screenshots/favorites-desktop.png) | ![Categories](screenshots/categories-desktop.png) | ![Mobile home](screenshots/home-mobile.png) |

## Features
| Feature | How it works |
|---|---|
| Random quotes | Flask calls `https://dummyjson.com/quotes/random` with `requests` and a 5 second timeout (the browser never calls the API) |
| Author name | Shown under every quote |
| Next quote button | Fetches another quote and updates the history |
| Copy quote | Copies `“quote” — author` to the clipboard (with a fallback for older browsers) |
| Share quote | Uses the phone/desktop share sheet when available, otherwise a menu with WhatsApp, X (Twitter) and Email |
| Favorite quotes | Heart button saves a quote in the `favorites` table; the Favorites page lists them and lets you remove them |
| Category selection | 8 categories, chosen on the Categories page or with the dropdown on Home |
| Responsive design | Works on phones, tablets and desktops (tested at 390, 768 and 1000 px wide, no sideways scrolling) |
| History | The last 10 quotes are shown on Home and survive a restart |
| Friendly errors | Timeouts, HTTP errors and broken JSON show a message instead of an error page |
| No duplicates | `UNIQUE (text, author)` + `INSERT OR IGNORE` in both the history and the favorites tables |

## Pages
| Page | URL | Description |
|---|---|---|
| Home | `/` | Random quote, category dropdown, Next quote, Copy, Share, Favorite, last 10 quotes |
| Favorites | `/favorites` | Saved quotes (copy, share, remove) |
| Categories | `/categories` | Motivation, Success, Love, Life, Friendship, Happiness, Education, Inspiration |
| About | `/about` | What the app does and how it works |

## How categories work
The quotes API has no categories. So, for a category, the server downloads the full quote list once (`/quotes?limit=0`), keeps it in memory for 6 hours, and sorts the quotes into categories by looking for related words (for example "friend" or "trust" for Friendship). A quote can belong to more than one category and some matches are approximate. The keyword lists are at the top of `app.py` and easy to change. If the API is down but an older copy is in memory, that copy is used.

## Built with
Python, Flask, SQLite, requests, HTML, CSS, JavaScript (fetch)

## Run it on your computer
Requirements: Python 3.10 or newer.

Windows (PowerShell):
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```
macOS / Linux:
```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```
Open http://127.0.0.1:5000

### Optional settings (environment variables)
| Variable | Default | Purpose |
|---|---|---|
| `QUOTES_API` | `https://dummyjson.com/quotes/random` | Random quote address (use the practice API for testing) |
| `QUOTES_ALL_API` | `QUOTES_API` without `/random` | Address of the full quote list (used for categories) |
| `PORT` | `5000` | Port for the Flask app |
| `QUOTES_DB` | `quotes.db` next to `app.py` | SQLite file location |
| `FLASK_DEBUG` | off | Set to `1` for debug mode |

### Practice API (no internet, can fail on purpose)
```
python mock_quotes_api.py                # normal
python mock_quotes_api.py --fail 1       # always HTTP 500
python mock_quotes_api.py --slow 8       # slower than the timeout
python mock_quotes_api.py --repeat       # only 3 different quotes
python mock_quotes_api.py --bad-json     # broken JSON
```
Then start the app with `QUOTES_API=http://127.0.0.1:5055/quotes/random` (PowerShell: `$env:QUOTES_API = "..."`).

## JSON API
| Method | Path | What it does |
|---|---|---|
| GET | `/api/quote?category=love` | New quote (category optional). Returns `{quote, saved, history}`; on failure HTTP 502 `{error, history}`; unknown category HTTP 400 |
| GET | `/api/history` | The last 10 saved quotes, newest first |
| GET | `/api/favorites` | All favorites, newest first |
| POST | `/api/favorites` | Add `{text, author, category?}` (201 new, 200 if it already existed, 400 if invalid) |
| DELETE | `/api/favorites/<id>` | Remove a favorite (404 if it does not exist) |

Every error under `/api/` is JSON, never an HTML error page.

## How I tested it
Run everything with `python run_tests.py`. It starts the practice API and the app on a temporary database, so it never touches `quotes.db`.

| # | Test | Result |
|---|---|---|
| 1 | Normal API, 5 clicks, newest first | Passed |
| 2 | `--fail 1`: friendly message, page still works | Passed |
| 3 | `--slow 8`: message after about 5 s (the timeout) | Passed |
| 4 | `--repeat`, 25 clicks: no duplicates | Passed (3 rows) |
| 5 | `--bad-json`: friendly message | Passed |
| 6 | Restart: history is identical | Passed |
| 7 | 80 clicks: history shows only 10 | Passed |
| 8 | All 8 categories return matching quotes only | Passed |
| 9 | Unknown category | Passed (HTTP 400, JSON) |
| 10 | Favorites: add, no duplicate, list, invalid input, delete | Passed |
| 11 | A favorited quote comes back flagged as favorite | Passed |
| 12 | 4 pages load, 8 categories listed, 404 pages friendly | Passed |
| 13 | Favorites survive a restart | Passed |
| 14 | Category request while the API fails | Passed (friendly 502) |

I also tested the pages in a real browser (Chromium via Playwright): choosing a category from the Categories page, copying (clipboard content checked), the share menu, adding and removing favorites, and no horizontal scrolling at phone, tablet and desktop widths. There were no JavaScript errors.

Note: with the real DummyJSON data I could only test against the practice API, which has its own small set of quotes. The category keyword matching runs the same way on the real list.

## Project structure
```
app.py                 Flask server, SQLite tables, categories, JSON API
templates/             base layout + home, favorites, categories, about, 404
static/                common.js (copy/share/favorite), home.js, favorites.js, style.css
mock_quotes_api.py     Practice quotes API (can fail, be slow, repeat, send bad JSON)
run_tests.py           Automated tests
screenshots/           Images used in this README
requirements.txt       flask, requests
```

## What I learned
- Always pass `timeout=` to `requests`, and catch timeouts, bad statuses, bad JSON and unexpected shapes separately from real bugs.
- A `UNIQUE` constraint plus `INSERT OR IGNORE` is safer than "check then insert", because the database enforces it.
- Return the history even on errors so the page never goes blank.
- Build user-visible text with `textContent`, never `innerHTML`, so quote text cannot inject HTML.
- When an API lacks a feature (categories), the server can add it on top of the data it has.

## Credits
- Quotes: [DummyJSON](https://dummyjson.com/docs/quotes)
- Starter files and practice API: VirtualWorks internship task 4
