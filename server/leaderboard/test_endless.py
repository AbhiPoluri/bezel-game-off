"""Endless distance boards (lib/endless.js) against a local server: a run goes on its board, the
farthest first; a name keeps its best; Daily Endless takes today's seed only; distances impossible
for their time, bad boards, other days and other people's claimed names are refused; a board keeps
at most MAX_ENTRIES names; each generator version has its own boards.
  cd server/leaderboard && MATCH_TEST=1 node local.js --data <scratch> &  python3 -I test_endless.py http://127.0.0.1:8787
"""
import hashlib
import random
import string
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from test_match import call, check, FAILS  # noqa: E402


def seed_for(date):
    h = hashlib.sha256(("bezel-endless:" + date).encode()).digest()
    return int.from_bytes(h[:4], "big") % 99999989 + 1


def run(board, name, dist, secs, seed=1234, v=1, **kw):
    body = {"op": "run", "board": board, "name": name, "dist": dist, "secs": secs, "seed": seed, "v": v, "client_version": "test"}
    body.update(kw)
    return call("POST", "/endless", body)


def main():
    tag = "".join(random.choices(string.ascii_lowercase, k=4))
    v = random.randint(50, 98)  # (a version of its own: a clean board on a reused data folder)
    a, b, c = f"Ana{tag}#aaaa", f"Bo{tag}#bbbb", f"Cy{tag}#cccc"
    s, out = run("endless", a, 1200.0, 95.0, v=v)
    check("a run goes on the board", s == 200 and out.get("rank") == 1 and out.get("improved") is True, out)
    s, out = run("endless", b, 1500.5, 110.0, v=v)
    check("farther is higher", s == 200 and out.get("rank") == 1 and out["top"][1]["name"] == a, out)
    s, out = run("endless", a, 900.0, 70.0, v=v)
    check("a shorter run keeps your best", s == 200 and out.get("improved") is False and out["me"]["dist"] == 1200.0 and out["me"]["rank"] == 2, out)
    s, out = run("endless", a, 1800.0, 130.0, v=v)
    check("a longer one replaces it", s == 200 and out.get("improved") is True and out.get("rank") == 1, out)
    s, d = call("GET", f"/endless?op=board&board=endless&v={v}&name={a.replace('#', '%23')}")
    check("the board: farthest first, you on it", s == 200 and d["total"] == 2 and d["top"][0]["dist"] == 1800.0 and d["me"]["rank"] == 1, d)
    s, d = call("GET", f"/endless?op=board&board=endless&v={v + 1}")
    check("another generator version: its own board", s == 200 and d["total"] == 0, d)
    s, out = run("endless_redline", c, 400.0, 35.0, v=v)
    s2, d = call("GET", f"/endless?op=board&board=endless_redline&v={v}")
    check("Redline or bust has its own board", s == 200 and d["total"] == 1 and d["top"][0]["name"] == c, (out, d))
    # impossible for the time, out of range, bad boards
    s, out = run("endless", c, 3000.0, 60.0, v=v)
    check("too far for the time: refused", s == 400 and "time" in out.get("error", ""), (s, out))
    s, out = run("endless", c, 21.0 * 100.0 + 50.0, 100.0, v=v)
    check("just inside the speed limit: taken", s == 200, (s, out))
    s, out = run("endless", c, -5.0, 10.0, v=v)
    check("a negative distance: refused", s == 400, (s, out))
    s, out = run("endless", c, 100.0, 0.0, v=v)
    check("no time: refused", s == 400, (s, out))
    s, out = run("endless", c, 1e9, 1e9, v=v)
    check("out of range: refused", s == 400, (s, out))
    s, out = run("../boards/x", c, 100.0, 20.0, v=v)
    check("a made-up board: refused", s == 400, (s, out))
    s, out = run("endless", c, "far", 20.0, v=v)
    check("a distance that isn't a number: refused", s == 400, (s, out))
    s, out = run("endless", c, 100.0, 20.0, v=0)
    check("a bad version: refused", s == 400, (s, out))
    # Daily Endless
    s, d = call("GET", f"/endless?op=daily&v={v}")
    date = d.get("date", "")
    check("today's Daily Endless: its date, its seed, when it changes", s == 200 and d.get("seed") == seed_for(date) and d.get("ends_at"), d)
    s, out = run(f"daily:{date}", a, 700.0, 55.0, seed=seed_for(date), v=v)
    check("a run on today's seed: on the day's board", s == 200 and out.get("rank") == 1, out)
    s, out = run(f"daily:{date}", b, 900.0, 55.0, seed=seed_for(date) + 1, v=v)
    check("another seed sent as today's: refused", s == 400 and "seed" in out.get("error", ""), (s, out))
    s, out = run("daily:2020-01-01", b, 900.0, 55.0, seed=seed_for("2020-01-01"), v=v)
    check("another day's: refused", s == 400, (s, out))
    s, d = call("GET", f"/endless?op=daily&v={v}&name={a.replace('#', '%23')}")
    check("the day's board has you", d.get("total") == 1 and (d.get("me") or {}).get("dist") == 700.0, d)
    s, d = call("GET", f"/endless?op=daily&v={v}&date=2099-01-01")
    check("no peeking at tomorrow", s == 400, (s, d))
    s, d = call("GET", f"/endless?op=daily&v={v}&date=2026-11-01")
    check("an old day: its seed and board, no end time", s == 200 and d.get("seed") == seed_for("2026-11-01") and d.get("ends_at") is None, d)
    # a claimed name needs its token
    who = f"End{tag}"
    s, out = call("POST", "/claim", {"name": who, "pass": "hunter22"})
    tok = out.get("token", "")
    s, out = run("endless", who, 300.0, 30.0, v=v)
    check("a claimed name without its token: refused", s == 403, (s, out))
    s, out = run("endless", who, 300.0, 30.0, v=v, token=tok)
    check("with its token: taken", s == 200 and out.get("ok"), (s, out))
    # the size cap
    cap_v = v + 1
    for i in range(505):
        s, out = run("endless", f"N{tag}{i}#x{i:03d}", 10.0 + i, 30.0, v=cap_v)
        if s == 429:
            break
    s, d = call("GET", f"/endless?op=board&board=endless&v={cap_v}")
    check("a board keeps at most 500 names, the farthest", s == 200 and d["total"] == 500 and d["top"][0]["dist"] == 514.0, (s, d.get("total"), d.get("top", [{}])[:1]))
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
