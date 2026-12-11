"""Runs the 7 tests from test_plan.md plus tests for categories, favorites and pages, using the practice API.
Usage: python run_tests.py"""
import os, re, subprocess, sys, tempfile, time
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
APP_PORT, API_PORT = 5077, 5066
APP = f"http://127.0.0.1:{APP_PORT}"
results = []


def start(cmd, env=None):
    p = subprocess.Popen(cmd, cwd=HERE, env={**os.environ, **(env or {})},
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.2)
    return p


def wait_for(url):
    for _ in range(40):
        try:
            requests.get(url, timeout=1); return
        except requests.RequestException:
            time.sleep(0.25)
    raise RuntimeError("could not start " + url)


class Env:
    """Practice API (with flags) + the Flask app on a throw-away database."""
    def __init__(self, db, *api_flags):
        self.db, self.flags = db, api_flags
    def __enter__(self):
        self.api = start([PY, "mock_quotes_api.py", "--port", str(API_PORT), *self.flags])
        self.app = self.start_app()
        return self
    def start_app(self):
        p = start([PY, "app.py"], {"PORT": str(APP_PORT), "QUOTES_DB": self.db,
                                   "QUOTES_API": f"http://127.0.0.1:{API_PORT}/quotes/random"})
        wait_for(APP + "/api/history"); return p
    def __exit__(self, *a):
        for p in (self.app, self.api): p.terminate(); p.wait()


def record(n, name, ok, detail=""):
    results.append(ok)
    print(f"Test {n}: {'PASSED' if ok else 'FAILED'} - {name} {detail}")


def newdb():
    return os.path.join(tempfile.mkdtemp(), "t.db")


# 1 normal
with Env(newdb()) as e:
    seen = [requests.get(APP + "/api/quote").json() for _ in range(5)]
    h = requests.get(APP + "/api/history").json()
    ok = all("quote" in s for s in seen) and len(h) == len({(x["text"], x["author"]) for x in h}) >= 1
    record(1, "normal: 5 quotes, history grows newest first", ok, f"(history size {len(h)})")
    last_saved = [s["quote"]["text"] for s in seen if s["saved"]][-1]
    record("1b", "newest saved quote is first in history", h[0]["text"] == last_saved)

# 2 failing
db = newdb()
with Env(db, "--fail", "1") as e:
    r = requests.get(APP + "/api/quote")
    ok = r.status_code == 502 and "error" in r.json() and "history" in r.json() and "<html" not in r.text.lower()
    record(2, "API failing -> friendly JSON message", ok, r.json()["error"])
    record("2b", "page still served", requests.get(APP + "/").status_code == 200)

# 3 slow
with Env(newdb(), "--slow", "8") as e:
    t = time.time(); r = requests.get(APP + "/api/quote", timeout=15); dt = time.time() - t
    record(3, "slow API -> message after ~5 s", r.status_code == 502 and 4.5 < dt < 7, f"({dt:.1f}s: {r.json()['error']})")

# 4 repeat + 7 limit shares nothing; do 4 here
with Env(newdb(), "--repeat") as e:
    for _ in range(25): requests.get(APP + "/api/quote")
    h = requests.get(APP + "/api/history").json()
    record(4, "repeating API -> no duplicates", len(h) <= 3 and len(h) == len({(x["text"], x["author"]) for x in h}), f"(history size {len(h)})")

# 5 bad json
with Env(newdb(), "--bad-json") as e:
    r = requests.get(APP + "/api/quote")
    record(5, "broken JSON -> friendly message", r.status_code == 502 and "error" in r.json())

# 6 restart, 7 limit
db = newdb()
with Env(db) as e:
    for _ in range(80): requests.get(APP + "/api/quote")   # 20 quotes in pool -> plenty of unique ones
    before = requests.get(APP + "/api/history").json()
    record(7, "history shows only last 10", len(before) == 10, f"(size {len(before)})")
    e.app.terminate(); e.app.wait()
    e.app = e.start_app()
    after = requests.get(APP + "/api/history").json()
    record(6, "history survives a restart", after == before and len(after) == 10)

# ---------------- extra features ----------------
# category -> a practice-API quote that must be able to appear in it
EXPECTED = {"motivation": "Dream big, start small, and never give up.",
            "success": "Failing early is the cheapest way to succeed later.",
            "love": "Love is the quiet habit of showing up for someone.",
            "life": "Live in a way your future self would thank you for.",
            "friendship": "Good friends make the hard days lighter.",
            "happiness": "A small smile can change a whole afternoon.",
            "education": "Knowledge grows when you teach it to someone else.",
            "inspiration": "Imagine it first; the building comes later."}
UNRELATED = "Delete code you do not need; it cannot break."   # belongs to no category

with Env(newdb()) as e:
    # 8 categories: each answers 200, echoes the category, can return its known quote, never the unrelated one
    ok = True
    for cat, expected in EXPECTED.items():
        texts = set()
        for _ in range(60):
            r = requests.get(APP + "/api/quote", params={"category": cat})
            j = r.json()
            ok &= r.status_code == 200 and j["quote"]["category"] == cat
            texts.add(j["quote"]["text"])
        good = expected in texts and UNRELATED not in texts
        if not good: print("   category problem:", cat, sorted(texts))
        ok &= good
    record(8, "all 8 categories return matching quotes only", ok)

    # 9 unknown category
    r = requests.get(APP + "/api/quote", params={"category": "nonsense"})
    record(9, "unknown category -> 400 JSON", r.status_code == 400 and "error" in r.json())

    # 10 favorites
    q = {"text": "Test quote.", "author": "Tester", "category": "love"}
    a = requests.post(APP + "/api/favorites", json=q)
    b = requests.post(APP + "/api/favorites", json=q)
    fid = a.json()["favorite"]["id"]
    lst = requests.get(APP + "/api/favorites").json()
    bad = requests.post(APP + "/api/favorites", json={"text": "", "author": "x"})
    bad2 = requests.post(APP + "/api/favorites", data="not json")
    d1 = requests.delete(f"{APP}/api/favorites/{fid}")
    d2 = requests.delete(f"{APP}/api/favorites/{fid}")
    ok = (a.status_code == 201 and b.status_code == 200 and b.json()["favorite"]["id"] == fid and len(lst) == 1
          and bad.status_code == 400 and bad2.status_code == 400 and d1.status_code == 200 and d2.status_code == 404
          and requests.get(APP + "/api/favorites").json() == [])
    record(10, "favorites: add, no duplicate, list, validate, delete", ok)

    # 11 a favorite is flagged on the quote response
    j = requests.get(APP + "/api/quote").json()["quote"]
    requests.post(APP + "/api/favorites", json={"text": j["text"], "author": j["author"]})
    flagged = [requests.get(APP + "/api/quote").json()["quote"] for _ in range(30)]
    ok = all(x["favorite_id"] is not None for x in flagged if x["text"] == j["text"])
    record(11, "favorited quote comes back with favorite_id", ok)

    # 12 pages + JSON 404
    pages = {p: requests.get(APP + p) for p in ["/", "/favorites", "/categories", "/about"]}
    missing = requests.get(APP + "/nope")
    api404 = requests.get(APP + "/api/nope")
    ok = (all(r.status_code == 200 and "Quote Generator" in r.text for r in pages.values())
          and all(c in pages["/categories"].text for c in ["Motivation", "Success", "Love", "Life", "Friendship", "Happiness", "Education", "Inspiration"])
          and missing.status_code == 404 and "<html" in missing.text.lower()
          and api404.status_code == 404 and api404.json()["error"])
    record(12, "4 pages load, 8 categories listed, 404s are friendly", ok)

    # 13 favorites survive a restart
    before = requests.get(APP + "/api/favorites").json()
    e.app.terminate(); e.app.wait(); e.app = e.start_app()
    record(13, "favorites survive a restart", len(before) == 1 and requests.get(APP + "/api/favorites").json() == before)

# 14 category while the API is failing
with Env(newdb(), "--fail", "1") as e:
    r = requests.get(APP + "/api/quote", params={"category": "love"})
    record(14, "category + failing API -> friendly 502", r.status_code == 502 and "error" in r.json())

print("\nALL PASSED" if all(results) else "\nSOME FAILED")
sys.exit(0 if all(results) else 1)
