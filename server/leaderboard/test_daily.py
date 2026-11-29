"""The daily city (lib/daily.js) against a local server: today's city, a run on it sent as today's
goes on the day's board too, one sent for another day or another city doesn't.
  cd server/leaderboard && node local.js --data <scratch> &  python3 -I test_daily.py http://127.0.0.1:8787
"""
import random
import string
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from test_match import call, check, FAILS  # noqa: E402

GHOST = "QkcBBgAA" * 4


def main():
    tag = "".join(random.choices(string.ascii_lowercase, k=4))
    s, d = call("GET", "/daily")
    check("today's city: a city, its date, when it changes", s == 200 and d.get("level", "").startswith("res://data/maps/city_") and d.get("date") and d.get("ends_at"), d)
    s, d2 = call("GET", "/daily")
    check("the same city all day", d2.get("level") == d.get("level"), (d.get("level"), d2.get("level")))
    lv, date = d["level"], d["date"]
    s, out = call("POST", "/run", {"level": lv, "name": f"Day{tag}#aaaa", "ticks": 7000, "ghost": GHOST, "client_version": "test", "daily": date})
    check("a run sent as today's: on the day's board", s == 200 and (out.get("daily") or {}).get("rank") == 1, out)
    s, out = call("POST", "/run", {"level": lv, "name": f"Old{tag}#bbbb", "ticks": 6000, "ghost": GHOST, "client_version": "test", "daily": "2020-01-01"})
    check("one sent for another day: not on it", s == 200 and out.get("daily") is None, out)
    other = "res://data/maps/city_8148_gear.json" if lv != "res://data/maps/city_8148_gear.json" else "res://data/maps/city_8131_blend.json"
    s, out = call("POST", "/run", {"level": other, "name": f"Off{tag}#cccc", "ticks": 5000, "ghost": GHOST, "client_version": "test", "daily": date})
    check("another city sent as today's: not on it", s == 200 and out.get("daily") is None, out)
    s, d = call("GET", f"/daily?name=Day{tag}%23aaaa")
    check("the day's board: just the one, and you on it", d.get("total") == 1 and (d.get("me") or {}).get("rank") == 1 and d["top"][0]["ticks"] == 7000, d)
    s, d = call("GET", "/daily?date=2099-01-01")
    check("no peeking at tomorrow", s == 400, (s, d))
    s, d = call("GET", "/daily?date=2026-11-01")
    check("an old day: its city and board", s == 200 and d.get("level") and d.get("ends_at") is None, d)
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
