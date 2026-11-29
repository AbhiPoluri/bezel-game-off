"""End-to-end check of a leaderboard API (the Vercel one, serve.py, local.js or the dev server's /lb):

  python3 -I server/leaderboard/test_api.py https://<host>          # or http://127.0.0.1:8787, https://<lan>:8443/lb

Uses its own throwaway level (res://tests/lb_selftest_<random>.tscn), so a live board is untouched.
Submits runs, reads the board and the placement, fetches the ghost, and checks the rejections and CORS.
"""
import json
import random
import ssl
import string
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8787"
CTX = ssl.create_default_context()
if "--insecure" in sys.argv:  # the LAN dev server's self-signed cert
    CTX.check_hostname = False
    CTX.verify_mode = ssl.CERT_NONE
FAILS = []


def call(method, path, body=None, origin=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("User-Agent", "bezel-lb-test")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if origin:
        req.add_header("Origin", origin)
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=20) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {}), dict(r.headers)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            out = json.loads(raw)
        except ValueError:
            out = {"raw": raw[:200].decode(errors="replace")}
        return e.code, out, dict(e.headers)


def check(name, ok, info=""):
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        FAILS.append(name)


def main():
    tag = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
    level = f"res://tests/lb_selftest_{tag}.tscn"
    q = urllib.parse.quote(level, safe="")
    ghost = "AQYA" + "A" * 400
    print("API", BASE, "level", level)
    s, out, _ = call("GET", "/health")
    check("health", s == 200 and out.get("ok"), out)
    s, out, _ = call("POST", "/run", {"level": level, "name": "Tester#aaaa", "ticks": 7690, "ghost": ghost, "client_version": "test"})
    check("submit a run", s == 200 and out.get("rank") == 1 and out.get("improved"), out)
    s, out, _ = call("POST", "/run", {"level": level, "name": "Other#bbbb", "ticks": 7000, "ghost": ghost + "B", "client_version": "test"})
    check("a faster run takes #1", s == 200 and out.get("rank") == 1 and out.get("total") == 2, out)
    s, out, _ = call("POST", "/run", {"level": level, "name": "Tester#aaaa", "ticks": 9000, "ghost": ghost, "client_version": "test"})
    check("a slower run keeps the best", s == 200 and not out.get("improved") and out.get("best") == 7690 and out.get("rank") == 2, out)
    s, out, _ = call("GET", f"/board?level={q}&limit=10&name=Tester%23aaaa")
    check("read the board", s == 200 and [e["name"] for e in out.get("top", [])] == ["Other#bbbb", "Tester#aaaa"]
          and out["top"][0]["ticks"] == 7000, out)
    check("placement", (out.get("you") or {}).get("rank") == 2, out)
    s, out, _ = call("POST", "/run", {"level": "res://data/maps/city_8148_gear.json", "name": "Fast#cccc", "ticks": 1800, "ghost": ghost, "client_version": "test"})
    check("a run far under par is kept (owner: don't throw out any times)", s == 200 and out.get("improved"), (s, out))
    s, out, _ = call("GET", "/overall?name=Fast%23cccc&mine=1")
    cl = "res://data/maps/city_8148_gear.json"
    mine = {m["level"]: m for m in out.get("mine", [])}
    check("your bests on every level (mine=1; test levels left out)", s == 200 and cl in mine and mine[cl]["ticks"] == 1800 and mine[cl]["rank"] == 1 and level not in mine, out)
    s, out, _ = call("GET", f"/ghost?level={q}&rank=1")
    check("fetch the #1 ghost", s == 200 and out.get("name") == "Other#bbbb" and out.get("ghost") == ghost + "B", {k: out.get(k) for k in ("name", "rank", "error")})
    s, out, _ = call("GET", f"/ghost?level={q}&rank=2")
    check("fetch the #2 ghost", s == 200 and out.get("name") == "Tester#aaaa", {k: out.get(k) for k in ("name", "rank", "error")})
    # names with passwords: the first claim sets it; a run under a claimed name needs a token
    who = "T" + tag[:7]
    s, out, _ = call("POST", "/claim", {"name": who, "pass": "hunter22"})
    tok = out.get("token", "")
    check("claim a new name", s == 200 and out.get("new") is True and len(tok) >= 32, out)
    s, out, _ = call("POST", "/claim", {"name": who.lower(), "pass": "wrong-pass"})
    check("a wrong password can't take it (any case)", s == 403, (s, out))
    s, out, _ = call("POST", "/claim", {"name": who, "pass": "hunter22"})
    tok2 = out.get("token", "")
    check("the right password signs another device in", s == 200 and out.get("new") is False and tok2 and tok2 != tok, out)
    s, out, _ = call("POST", "/run", {"level": level, "name": who, "ticks": 8000, "ghost": ghost, "token": tok, "client_version": "test"})
    check("a run with its token posts", s == 200 and out.get("improved"), out)
    s, out, _ = call("POST", "/run", {"level": level, "name": who, "ticks": 7900, "ghost": ghost, "client_version": "test"})
    check("no token: refused", s == 403, (s, out))
    s, out, _ = call("POST", "/run", {"level": level, "name": who, "ticks": 7900, "ghost": ghost, "token": "f" * 48, "client_version": "test"})
    check("someone else's token: refused", s == 403, (s, out))
    s, out, _ = call("POST", "/run", {"level": level, "name": "U" + tag[:7], "ticks": 7900, "ghost": ghost, "client_version": "test"})
    check("an unclaimed name (no #): refused", s == 403, (s, out))
    # the account's save: read empty, write, read back, refused without the token
    s, out, _ = call("POST", "/save", {"name": who, "token": tok})
    check("a new account's save is empty", s == 200 and out.get("data", {}).get("saved") == [], out)
    sv = {"saved": ["res://data/maps/city_8148_gear.json"], "wings": {"legs": True}}
    s, out, _ = call("POST", "/save", {"name": who, "token": tok2, "data": sv})
    check("write the save", s == 200 and out.get("data") == sv, out)
    s, out, _ = call("POST", "/save", {"name": who.upper(), "token": tok})
    check("another device reads it back", s == 200 and out.get("data") == sv, out)
    s, out, _ = call("POST", "/save", {"name": who, "token": "f" * 48})
    check("no save without the token", s == 403, (s, out))
    s, out, _ = call("POST", "/save", {"name": who, "token": tok, "data": {"saved": ["http://evil/x"]}})
    check("a bad save is refused", s == 400, (s, out))
    s, out, _ = call("POST", "/claim", {"name": "a#b", "pass": "hunter22"})
    check("no # in a claimed name", s == 400, (s, out))
    s, out, _ = call("POST", "/claim", {"name": "V" + tag[:7], "pass": "abc"})
    check("a password under 4 characters", s == 400, (s, out))
    # the overall board: who posted runs here has points (no par on a test level: 500 each)
    s, out, _ = call("GET", f"/overall?limit=100&name={urllib.parse.quote(who)}")
    check("overall board: answers, and test levels don't count", s == 200 and "you" not in out, out.get("you") if isinstance(out, dict) else out)
    # rejections
    bad = [
        ("bad level path", {"level": "http://evil/../x", "name": "a", "ticks": 7000}),
        ("empty name", {"level": level, "name": "  ", "ticks": 7000}),
        ("long name", {"level": level, "name": "x" * 17, "ticks": 7000}),
        ("control chars in name", {"level": level, "name": "a\u0007b", "ticks": 7000}),
        ("ticks not an int", {"level": level, "name": "a", "ticks": 70.5}),
        ("ticks under 3 s", {"level": level, "name": "a", "ticks": 100}),
        ("ghost too big", {"level": level, "name": "a", "ticks": 7000, "ghost": "A" * 70000}),
        ("ghost not base64", {"level": level, "name": "a", "ticks": 7000, "ghost": "<script>"}),
    ]
    for name, body in bad:
        s, out, _ = call("POST", "/run", body)
        check("rejects " + name, s in (400, 413), (s, out))
    s, out, _ = call("GET", "/board?level=nope")
    check("rejects a bad board level", s == 400, (s, out))
    s, out, h = call("GET", f"/board?level={q}", origin="https://html-classic.itch.zone")
    check("CORS for the itch.io frame", h.get("Access-Control-Allow-Origin") == "https://html-classic.itch.zone", h)
    s, out, h = call("GET", f"/board?level={q}", origin="https://192.168.1.20:8443")
    check("CORS for the LAN", h.get("Access-Control-Allow-Origin") == "https://192.168.1.20:8443", h)
    s, out, h = call("GET", f"/board?level={q}", origin="https://evil.example")
    check("no CORS for anyone else", "Access-Control-Allow-Origin" not in h, h)
    s, out, h = call("OPTIONS", "/run", origin="https://bezel.itch.io")
    check("preflight", s in (200, 204) and h.get("Access-Control-Allow-Origin") == "https://bezel.itch.io", (s, h))
    # rate limit (last: it blocks this IP for a minute)
    if "--rate" in sys.argv:
        codes = [call("POST", "/run", {"level": level, "name": "Spam#cccc", "ticks": 8000 + i})[0] for i in range(14)]
        check("rate limit", 429 in codes, codes)
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
