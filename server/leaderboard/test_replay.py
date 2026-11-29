"""Saved and shared replays (lib/replays.js) against a local server: save needs a signed-in name,
anyone reads one by its id, only you list or delete yours, bad ones are refused.
  cd server/leaderboard && node local.js --data <scratch> &  python3 -I test_replay.py http://127.0.0.1:8787
"""
import random
import string
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from test_match import call, check, FAILS  # noqa: E402


def main():
    tag = "".join(random.choices(string.ascii_lowercase, k=6))
    a, b = "R1" + tag, "R2" + tag
    tok = {}
    for n in (a, b):
        s, out = call("POST", "/claim", {"name": n, "pass": "hunter22"})
        tok[n] = out.get("token")
    lv = "res://data/maps/city_8148_gear.json"
    run = {"name": a, "token": tok[a], "level": lv, "ticks": 7718, "ghost": "QkcBBgAA"}
    s, out = call("POST", "/replay", dict(run, token="nope"))
    check("a wrong token can't save", s == 403, (s, out))
    s, out = call("POST", "/replay", run)
    rid = out.get("id")
    check("saved: an 8-character id", s == 200 and isinstance(rid, str) and len(rid) == 8, out)
    s, out = call("GET", f"/replay?id={rid}")
    r = out.get("replay") or {}
    check("anyone reads it by its id", s == 200 and r.get("name") == a and r.get("level") == lv and r.get("ticks") == 7718 and r.get("ghost") == "QkcBBgAA", out)
    s, out = call("GET", f"/replay?id={rid.lower()}")
    check("ids aren't case-fussy", s == 200, (s, out))
    s, out = call("GET", "/replay?id=ZZZZZZZZ")
    check("an unknown id: gone", s == 404, (s, out))
    for bad, what in [({"level": "http://evil/x"}, "a level that isn't ours"), ({"ticks": -5}, "a bad time"),
                      ({"ghost": "<script>"}, "a ghost that isn't one"), ({"ghost": "A" * 70000}, "an oversized ghost")]:
        s, out = call("POST", "/replay", dict(run, **bad))
        check(f"refused: {what}", s in (400, 413), (s, out))
    s, out = call("POST", "/replay", {"op": "mine", "name": a, "token": tok[a]})
    check("you list yours", s == 200 and [x.get("id") for x in out.get("replays", [])] == [rid], out)
    s, out = call("POST", "/replay", {"op": "mine", "name": b, "token": tok[b]})
    check("someone else's list doesn't have it", s == 200 and out.get("replays") == [], out)
    s, out = call("POST", "/replay", {"op": "del", "name": b, "token": tok[b], "id": rid})
    check("someone else can't delete it", s == 403, (s, out))
    s, out = call("POST", "/replay", {"op": "del", "name": a, "token": tok[a], "id": rid})
    s2, out2 = call("GET", f"/replay?id={rid}")
    check("you delete yours: it's gone", s == 200 and s2 == 404, (s, s2))
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
