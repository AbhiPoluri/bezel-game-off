"""The account save keeps the weekly challenges' progress (cos.wk) and Daily Endless's days in a row
(edaily), and merges them with what it had (2026-11-24, scripts/modes/challenges.gd):

  python3 -I server/leaderboard/test_save_weekly.py http://127.0.0.1:8787

Claims a throwaway name, writes saves as two devices would, and reads them back.
"""
import random
import string
import sys
import time

sys.path.insert(0, __import__("os").path.dirname(__file__))
from test_api import call, check, FAILS  # noqa: E402
import test_api  # noqa: E402

test_api.BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8787"


def cos(wk=None, earned=None, cases=3):
    c = {"owned": [], "equipped": {}, "cases": cases, "scrap": 0, "earned": earned or {"starter": True}, "opened": 0}
    if wk is not None:
        c["wk"] = wk
    return c


def main():
    tag = "".join(random.choices(string.ascii_lowercase + string.digits, k=7))
    who = "W" + tag
    s, out, _ = call("POST", "/claim", {"name": who, "pass": "hunter22"})
    tok = out.get("token", "")
    check("claim a name", s == 200 and tok, out)

    def slow(body):
        # (/save allows 12 a minute from one address: wait out the limit rather than fail on it)
        for _ in range(30):
            s, out, h = call("POST", "/save", body)
            if s != 429:
                return s, out, h
            time.sleep(5)
        return s, out, h

    def save(data):
        return slow({"name": who, "token": tok, "data": data})

    def read():
        s, out, _ = slow({"name": who, "token": tok})
        return out.get("data", {})

    # device A: one 1v1 won, a Vertical city done (week 2916)
    a = {"w": 2916, "p": {"versus_2": ["m1"], "vertical_3": ["res://data/maps/city_1_gear.json"], "endless_800": ["d420"]}}
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos(a), "edaily": {"last": "2026-11-23", "count": 2}})
    check("a save with this week's progress and Daily Endless's days is kept", s == 200
          and out["data"]["cos"].get("wk") == a and out["data"].get("edaily") == {"last": "2026-11-23", "count": 2}, out)
    # device B (hadn't synced): another 1v1 won, a better distance, the same week
    b = {"w": 2916, "p": {"versus_2": ["m2"], "endless_800": ["d610"]}}
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos(b), "edaily": {"last": "2026-11-22", "count": 5}})
    wk = read().get("cos", {}).get("wk", {})
    check("the same week: tokens joined (two 1v1 wins from two devices)", sorted(wk.get("p", {}).get("versus_2", [])) == ["m1", "m2"], wk)
    check("...the Vertical city from the other device stays", wk.get("p", {}).get("vertical_3") == ["res://data/maps/city_1_gear.json"], wk)
    check("...a distance keeps the best", wk.get("p", {}).get("endless_800") == ["d610"], wk)
    check("Daily Endless: the later run of days stays (an older device can't wind it back)",
          read().get("edaily") == {"last": "2026-11-23", "count": 2}, read().get("edaily"))
    # an older week from a stale device doesn't wipe this week's
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos({"w": 2915, "p": {"daily_3": ["2026-11-20"]}})})
    wk = read().get("cos", {}).get("wk", {})
    check("an older week's copy doesn't replace this week's", wk.get("w") == 2916 and "versus_2" in wk.get("p", {}), wk)
    check("...and an old game that sends no Daily Endless days keeps the account's", read().get("edaily") == {"last": "2026-11-23", "count": 2}, read())
    # a newer week replaces
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos({"w": 2917, "p": {"set_1": ["ab12"]}})})
    wk = read().get("cos", {}).get("wk", {})
    check("a newer week's copy takes over", wk == {"w": 2917, "p": {"set_1": ["ab12"]}}, wk)
    # an old game that sends a Locker without "wk" keeps the account's
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos()})
    check("a Locker without wk keeps the account's", read().get("cos", {}).get("wk", {}).get("w") == 2917, read().get("cos"))
    # junk in wk is dropped, not refused
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos({"w": 2917, "p": {"BAD ID!": ["x"], "set_1": [1, "cd34", "z" * 500]}})})
    wk = read().get("cos", {}).get("wk", {})
    check("bad ids and tokens are dropped, the rest kept", s == 200 and "BAD ID!" not in wk.get("p", {})
          and sorted(wk["p"]["set_1"]) == ["ab12", "cd34"], (s, wk))
    s, out, _ = save({"saved": [], "wings": {}, "edaily": {"last": "yesterday", "count": 1}})
    check("a bad edaily is refused", s == 400, (s, out))
    # claims ride "earned"; a pile of old reasons is capped (the newest kept)
    many = {f"first:2025-{i:04d}": True for i in range(390)}
    s, out, _ = save({"saved": [], "wings": {}, "cos": cos(earned={**many, "wk:2917:set_1": True})})
    e = read().get("cos", {}).get("earned", {})
    check("a weekly claim key is kept", e.get("wk:2917:set_1") is True, len(e))
    check("earned is capped at 400 on the account", 0 < len(e) <= 400, len(e))
    print("FAILED: " + ", ".join(FAILS) if FAILS else "ALL PASSED")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
