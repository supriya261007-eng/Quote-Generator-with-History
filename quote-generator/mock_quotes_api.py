"""Practice quotes API for Task 4: runs on your own computer, needs nothing to install.

    python mock_quotes_api.py                 a random quote each time
    python mock_quotes_api.py --fail 0.5      about half of the requests fail with status 500
    python mock_quotes_api.py --slow 8        every answer takes 8 seconds (longer than your timeout)
    python mock_quotes_api.py --repeat        only 3 quotes, so you get the same ones again and again
    python mock_quotes_api.py --bad-json      the answer is not valid JSON
    python mock_quotes_api.py --port 5056     use another port

The address is http://127.0.0.1:5055/quotes/random and the answer looks like DummyJSON's:
    {"id": 3, "quote": "...", "author": "..."}
There is also http://127.0.0.1:5055/quotes (all quotes in one list), used for the category feature.
Stop it with Ctrl+C. The sayings below were written for this practice API.
"""
import argparse
import json
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

QUOTES = [
    ("Small steps every day add up to big progress.", "Practice Bot"),
    ("A bug found today is a bug your users never meet.", "Practice Bot"),
    ("Read the error message twice before you search for it.", "Debug Diaries"),
    ("Good names save more time than clever code.", "Debug Diaries"),
    ("Commit early, commit often, write messages you will understand later.", "Git Notes"),
    ("The best time to write a test is before the bug appears.", "Test First"),
    ("Every expert was once a beginner who kept going.", "Practice Bot"),
    ("Simple code is easier to fix at two in the morning.", "Night Shift"),
    ("Ask for help after you have tried, and say what you tried.", "Team Lead Tips"),
    ("A clear README is a gift to your future self.", "Git Notes"),
    ("Make it work, make it right, then make it fast.", "Workshop Wall"),
    ("Sleep is part of the debugging process.", "Night Shift"),
    ("Users remember how your app behaves when things go wrong.", "Support Desk"),
    ("Delete code you do not need; it cannot break.", "Workshop Wall"),
    ("If it is not saved, it did not happen.", "Database Days"),
    ("Timeouts are promises you keep to your users.", "Support Desk"),
    ("One clear error message beats ten silent failures.", "Support Desk"),
    ("Practice the boring parts until they become easy.", "Practice Bot"),
    ("Version control is an undo button for your whole project.", "Git Notes"),
    ("Learning to read code is as important as learning to write it.", "Workshop Wall"),
    # Extra sayings so every category of the app has something to show.
    ("Dream big, start small, and never give up.", "Practice Bot"),
    ("Discipline carries you when motivation takes a day off.", "Workshop Wall"),
    ("Success is the sum of small efforts repeated every day.", "Night Shift"),
    ("Failing early is the cheapest way to succeed later.", "Test First"),
    ("Love is the quiet habit of showing up for someone.", "Team Lead Tips"),
    ("A kind heart is the best tool you can carry.", "Support Desk"),
    ("Life is a long journey, so pack some curiosity.", "Night Shift"),
    ("Live in a way your future self would thank you for.", "Git Notes"),
    ("A real friend tells you the truth and stays anyway.", "Team Lead Tips"),
    ("Good friends make the hard days lighter.", "Support Desk"),
    ("Happiness grows when you share it.", "Practice Bot"),
    ("A small smile can change a whole afternoon.", "Database Days"),
    ("A good teacher lights the way and lets you walk it.", "Workshop Wall"),
    ("Knowledge grows when you teach it to someone else.", "Debug Diaries"),
    ("Imagine it first; the building comes later.", "Workshop Wall"),
    ("Hope is the spark and effort is the fire.", "Practice Bot"),
    ("Believe in the idea long enough to try it.", "Test First"),
]


def make_handler(args):
    pool = QUOTES[:3] if args.repeat else QUOTES

    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, content_type="application/json"):
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            route = self.path.split("?")[0]
            if route not in ("/quotes/random", "/quotes"):
                return self.send(404, json.dumps({"message": "Not found. Use /quotes/random or /quotes"}))
            if args.slow:
                time.sleep(args.slow)
            if random.random() < args.fail:
                return self.send(500, json.dumps({"message": "Practice failure (--fail)"}))
            if args.bad_json:
                return self.send(200, '{"id": 1, "quote": "This answer is cut off')
            if route == "/quotes":   # like DummyJSON's /quotes?limit=0: every quote in one answer
                items = [{"id": n + 1, "quote": t, "author": a} for n, (t, a) in enumerate(pool)]
                return self.send(200, json.dumps({"quotes": items, "total": len(items), "skip": 0, "limit": 0}))
            i = random.randrange(len(pool))
            text, author = pool[i]
            self.send(200, json.dumps({"id": i + 1, "quote": text, "author": author}))

        def log_message(self, fmt, *a):
            print("  " + (fmt % a))

    return Handler


def main():
    ap = argparse.ArgumentParser(description="Practice quotes API")
    ap.add_argument("--port", type=int, default=5055)
    ap.add_argument("--fail", type=float, default=0.0, help="share of requests that fail (0 to 1)")
    ap.add_argument("--slow", type=float, default=0.0, help="seconds to wait before answering")
    ap.add_argument("--repeat", action="store_true", help="only 3 different quotes")
    ap.add_argument("--bad-json", action="store_true", help="send broken JSON")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(args))
    print(f"Practice quotes API on http://127.0.0.1:{args.port}/quotes/random  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
