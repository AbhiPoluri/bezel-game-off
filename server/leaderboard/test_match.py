"""1v1 matches end to end (lib/match.js) against a local test server with seconds-long rounds:
  cd server/leaderboard && MATCH_TEST=1 node local.js --data <scratch> &  python3 -I test_match.py http://127.0.0.1:8787
Two accounts: a public ranked match is made and the other joins it (no code); no peeking; ready,
runs in each round's window, the best kept; ghosts after the round; first to 2 wins; ratings move
once. Then a room code: join by code, a third can't, the host can't join their own.
"""
import json
import random
import string
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://127.0.0.1:8787"
FAILS = []


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except ValueError:
            return e.code, {}


def check(name, ok, info=""):
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        FAILS.append(name)


def main():
    tag = "".join(random.choices(string.ascii_lowercase, k=6))
    a, b, c = "A" + tag, "B" + tag, "C" + tag
    tok = {}
    for n in (a, b, c):
        s, out = call("POST", "/claim", {"name": n, "pass": "hunter22"})
        tok[n] = out.get("token")
    s, out = call("POST", "/match", {"op": "new", "name": a, "token": tok[a], "ranked": True, "public": True})
    m = out.get("match") or {}
    mid = m.get("id")
    check("make a public ranked match", s == 200 and mid and len(m.get("rounds", [])) >= 1 and m.get("open"), out)
    s, out = call("GET", "/match?op=online")
    check("online: one searching (the open match)", s == 200 and out.get("searching", 0) >= 1, out)
    check("three cities picked", s == 200 and m["rounds"][0]["city"].startswith("res://data/maps/city_"), m)
    s, out = call("POST", "/match", {"op": "join", "name": b, "token": tok[b], "ranked": True})
    check("the other finds and joins it (no code)", s == 200 and (out.get("match") or {}).get("id") == mid
          and out["match"]["players"] == [a, b], out)
    s, out = call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": mid})
    check("a third can't join a full match", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "here", "name": a, "token": tok[a], "id": mid})
    call("POST", "/match", {"op": "here", "name": b, "token": tok[b], "id": mid})
    import time as _t
    _t.sleep(10.5)  # (the counts are kept 10 s)
    s, out = call("GET", "/match?op=online")
    check("online: both in a match, a match was found just now", s == 200 and out.get("in_matches", 0) >= 2 and out.get("last_match_at"), out)
    s, out = call("POST", "/match", {"op": "ready", "name": a, "token": "f" * 48, "id": mid, "round": 0})
    check("no token: refused", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "mine", "name": b, "token": tok[b]})
    check("rejoin: the match you're in", s == 200 and (out.get("match") or {}).get("id") == mid, out)
    s, out = call("POST", "/match", {"op": "mine", "name": c, "token": tok[c]})
    check("rejoin: nothing for someone not in one", s == 200 and out.get("match") is None, out)
    times = [[800, 900], [700, 650], [500, 600]]  # a wins round 0, b round 1, a round 2
    for r in range(3):
        for n in (a, b):
            s, out = call("POST", "/match", {"op": "ready", "name": n, "token": tok[n], "id": mid, "round": r})
        st = out["match"]["rounds"][r]
        check(f"round {r}: both ready, a start time", s == 200 and st["start_at"] and st["state"] == "starting", out)
        time.sleep(1.2)
        s, out = call("POST", "/match", {"op": "run", "name": a, "token": tok[a], "id": mid, "round": r, "ticks": times[r][0] + 100, "ghost": "AAAA"})
        s, out = call("POST", "/match", {"op": "run", "name": a, "token": tok[a], "id": mid, "round": r, "ticks": times[r][0], "ghost": "QUFB"})
        check(f"round {r}: a better run is kept", s == 200 and out.get("best") == times[r][0], out)
        s, out = call("POST", "/match", {"op": "run", "name": b, "token": tok[b], "id": mid, "round": r, "ticks": times[r][1], "ghost": "QkJC"})
        rd = out["match"]["rounds"][r]
        check(f"round {r}: no peeking at a's time while it runs", s == 200 and rd["best"][0] is None and rd["best"][1] == times[r][1], rd)
        check(f"round {r}: but b sees that a has a time", rd.get("finished") == [True, True], rd)
        s, out = call("GET", f"/match?op=ghost&id={mid}&round={r}&name={a}")
        check(f"round {r}: no ghost before the end", s == 403, (s, out))
        time.sleep(5.6)
        s, out = call("GET", f"/match?id={mid}&name={b}")
        mm = out.get("match") or {}
        rd = mm["rounds"][r]
        want = 0 if times[r][0] < times[r][1] else 1
        check(f"round {r}: over, both times, the winner", rd["state"] == "done" and rd["best"] == times[r] and rd["winner"] == want, rd)
        s, out = call("GET", f"/match?op=ghost&id={mid}&round={r}&name={a}")
        check(f"round {r}: a's best ghost after it", s == 200 and out.get("ghost") == "QUFB", (s, out))
    check("a wins 2-1", mm.get("over") and mm.get("score") == [2, 1] and mm.get("winner") == 0, mm)
    s, out = call("GET", f"/rating?name={a}")
    s2, out2 = call("GET", f"/rating?name={b}")
    check("ratings moved once", out.get("rating") == 1016 and out2.get("rating") == 984 and out.get("played") == 1, (out, out2))
    call("GET", f"/match?id={mid}&name={a}")
    s, out = call("GET", f"/rating?name={a}")
    check("reading again doesn't rate again", out.get("rating") == 1016, out)
    s, out = call("POST", "/match", {"op": "mine", "name": a, "token": tok[a]})
    check("rejoin: nothing once the match is over", s == 200 and out.get("match") is None, out)
    # records, in buckets
    s, out = call("GET", f"/match?op=record&name={a}")
    rec = out.get("record") or {}
    check("record: a won a ranked match", s == 200 and rec.get("ranked", {}).get("wins") == 1 and rec["ranked"]["rounds_won"] == 2
          and rec["unranked"]["wins"] == 0 and rec["friends"]["wins"] == 0, rec)
    check("record: the last match", (rec.get("recent") or [{}])[0].get("opp") == b and rec["recent"][0]["won"] == 1, rec)
    s, out = call("GET", f"/match?op=record&name={b}")
    check("record: b lost it", (out.get("record") or {}).get("ranked", {}).get("losses") == 1, out)
    call("GET", f"/match?id={mid}&name={b}")
    s, out = call("GET", f"/match?op=record&name={a}")
    check("record: reading again doesn't count it twice", (out.get("record") or {}).get("ranked", {}).get("wins") == 1, out)
    s, out = call("GET", f"/match?op=history&name={a}")
    h = (out.get("matches") or [{}])[0]
    check("history: the match, its rounds and both times", s == 200 and out.get("total") == 1 and h.get("opp") == b and h.get("kind") == "ranked"
          and [x["mine"] for x in h.get("rounds", [])] == [t[0] for t in times] and [x["theirs"] for x in h["rounds"]] == [t[1] for t in times], out)
    # a rematch: b asks first and waits; a's rematch joins it; c can't
    s, out = call("POST", "/match", {"op": "rematch", "name": b, "token": tok[b], "id": mid})
    rm = out.get("match") or {}
    check("rematch: b asks, a new match waits for a", s == 200 and rm.get("id") and rm.get("id") != mid and rm["players"] == [b, None]
          and rm.get("rematch_of") == mid and rm.get("ranked") is True, out)
    s, out = call("GET", f"/match?id={mid}&name={a}")
    check("rematch: a sees b asked", ((out.get("match") or {}).get("rematch") or {}).get("by") == b, out)
    s, out = call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": rm.get("id")})
    check("rematch: someone else can't take it", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "rematch", "name": a, "token": tok[a], "id": mid})
    check("rematch: a's rematch joins it", s == 200 and (out.get("match") or {}).get("id") == rm.get("id") and out["match"]["players"] == [b, a], out)
    s, out = call("POST", "/match", {"op": "rematch", "name": b, "token": tok[b], "id": mid})
    check("rematch: asking again is the same match", (out.get("match") or {}).get("id") == rm.get("id"), out)
    s, out = call("POST", "/match", {"op": "mine", "name": a, "token": tok[a]})
    check("rematch: a can rejoin it", (out.get("match") or {}).get("id") == rm.get("id"), out)
    call("POST", "/match", {"op": "abandon", "name": a, "token": tok[a], "id": rm.get("id")})
    # two searching at the same moment: each opened one; the newer one's keep joins the older
    d, e = "D" + tag, "E" + tag
    for n in (d, e):
        s, out = call("POST", "/claim", {"name": n, "pass": "hunter22"})
        tok[n] = out.get("token")
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": True})
    md = (out.get("match") or {}).get("id")
    time.sleep(0.05)
    s, out = call("POST", "/match", {"op": "new", "name": e, "token": tok[e], "ranked": False, "public": True})
    me_ = (out.get("match") or {}).get("id")
    s, out = call("POST", "/match", {"op": "keep", "name": d, "token": tok[d], "id": md})
    check("keep: the older one stays put", s == 200 and (out.get("match") or {}).get("id") == md and out["match"]["players"] == [d, None], out)
    s, out = call("POST", "/match", {"op": "keep", "name": e, "token": tok[e], "id": me_})
    check("keep: the newer one joins the older", s == 200 and (out.get("match") or {}).get("id") == md and out["match"]["players"] == [d, e], out)
    s, out = call("GET", f"/match?id={me_}&name={e}")
    check("keep: the newer one's own match is closed", (out.get("match") or {}).get("cancelled") is True, out)
    s, out = call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": me_})
    check("keep: nobody can join the closed one", s == 409, (s, out))
    # cancel: nobody can join after; a host who stopped keeping it alive (game closed) isn't joined
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": True})
    mc = (out.get("match") or {}).get("id")
    s, out = call("POST", "/match", {"op": "cancel", "name": d, "token": tok[d], "id": mc})
    check("cancel: closed", s == 200 and (out.get("match") or {}).get("cancelled") is True, out)
    s, out = call("POST", "/match", {"op": "join", "name": e, "token": tok[e], "ranked": False})
    check("cancel: Find a match doesn't land in it", s == 200 and out.get("match") is None, out)
    # a double search (owner 2026-11-24: "we both queued he loaded in and I didn't"): the second gets
    # the first's match back, not a second one
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": True})
    m1 = (out.get("match") or {}).get("id")
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": True})
    m2 = (out.get("match") or {}).get("id")
    check("a second search returns your open match, not a new one", s == 200 and m1 and m1 == m2, (m1, m2))
    call("POST", "/match", {"op": "cancel", "name": d, "token": tok[d], "id": m1})
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": True})
    ms = (out.get("match") or {}).get("id")
    time.sleep(3.5)
    s, out = call("POST", "/match", {"op": "join", "name": e, "token": tok[e], "ranked": False})
    check("stale: a host gone quiet isn't joined", s == 200 and out.get("match") is None, out)
    s, out = call("POST", "/match", {"op": "cancel", "name": c, "token": tok[c], "id": ms})
    check("cancel: only the host", s == 403, (s, out))
    # the round ends as soon as both games say their last time is in (op ended), not after the grace
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": False})
    mq = (out.get("match") or {}).get("id")
    call("POST", "/match", {"op": "join", "name": e, "token": tok[e], "id": mq})
    lobby_start(tok, d, e, mq)
    for n in (d, e):
        s, out = call("POST", "/match", {"op": "ready", "name": n, "token": tok[n], "id": mq, "round": 0})
    st = out["match"]["rounds"][0]
    s, out = call("POST", "/match", {"op": "ended", "name": d, "token": tok[d], "id": mq, "round": 0})
    check("ended: not before the clock's out", s == 409, (s, out))
    time.sleep(max(0.0, (st["end_at"] - out.get("now", st["end_at"] - 5000)) / 1000.0) + 0.05 if "now" in out else 5.1)
    s, out = call("POST", "/match", {"op": "ended", "name": d, "token": tok[d], "id": mq, "round": 0})
    check("ended: one in, the round waits for the other", s == 200 and out["match"]["rounds"][0]["state"] == "running", out)
    s, out = call("POST", "/match", {"op": "ended", "name": e, "token": tok[e], "id": mq, "round": 0})
    check("ended: both in, the round's done at once", s == 200 and out["match"]["rounds"][0]["state"] == "done", out)
    # the 1v1 board: d beat e earlier (friends, rounds 0-1... ), a vs b was ranked: not on it
    time.sleep(0.1)
    s, out = call("GET", f"/match?op=board&name={d}")
    names = [r["name"] for r in out.get("top", [])]
    check("board: ranked matches don't count", s == 200 and a not in names and b not in names, out)
    # leaving: a game that goes quiet mid-match forfeits; "gone" forfeits at once; a rematch knows
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": False})
    ml = (out.get("match") or {}).get("id")
    call("POST", "/match", {"op": "join", "name": e, "token": tok[e], "id": ml})
    lobby_start(tok, d, e, ml)
    for n in (d, e):
        call("POST", "/match", {"op": "here", "name": n, "token": tok[n], "id": ml})
    s, out = call("GET", f"/match?id={ml}&name={d}")
    check("here: both on, nobody away", (out.get("match") or {}).get("away") == [False, False], out)
    for i in range(6):  # d keeps saying it's there, e's gone quiet
        time.sleep(1.0)
        call("POST", "/match", {"op": "here", "name": d, "token": tok[d], "id": ml})
    s, out = call("GET", f"/match?id={ml}&name={d}")
    mm = out.get("match") or {}
    check("quiet: e forfeits, d wins", mm.get("over") and mm.get("winner") == 0 and mm.get("abandoned") == e and mm.get("away") == [False, True], mm)
    s, out = call("POST", "/match", {"op": "new", "name": d, "token": tok[d], "ranked": False, "public": False})
    mg = (out.get("match") or {}).get("id")
    call("POST", "/match", {"op": "join", "name": e, "token": tok[e], "id": mg})
    lobby_start(tok, d, e, mg)
    call("POST", "/match", {"op": "here", "name": d, "token": tok[d], "id": mg})
    call("POST", "/match", {"op": "gone", "name": e, "token": tok[e], "id": mg})
    s, out = call("GET", f"/match?id={mg}&name={d}")
    mm = out.get("match") or {}
    check("gone: forfeits at once", mm.get("over") and mm.get("abandoned") == e, mm)
    s, out = call("POST", "/match", {"op": "rematch", "name": d, "token": tok[d], "id": mg})
    rmid = (out.get("match") or {}).get("id")
    s, out = call("GET", f"/match?id={rmid}&name={d}")
    check("rematch: it knows the other's gone", (out.get("match") or {}).get("opp_left") is True, out)
    s, out = call("GET", f"/match?op=board&name={d}")
    rows = {r["name"]: r for r in out.get("top", [])}
    check("board: games with friends don't count (d's wins were all with a code)", s == 200 and d not in rows and e not in rows, out)
    # a room code
    s, out = call("POST", "/match", {"op": "new", "name": c, "token": tok[c], "ranked": False, "public": False})
    code = (out.get("match") or {}).get("id")
    s, out = call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": code})
    check("the host can't join their own", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "join", "name": a, "token": tok[a], "id": code.lower()})
    check("join by room code (any case)", s == 200 and out["match"]["players"] == [c, a], out)
    s, out = call("POST", "/match", {"op": "join", "name": b, "token": tok[b], "ranked": False})
    check("a private match isn't in the queue", s == 200 and out.get("match") is None, out)
    lobby_start(tok, c, a, code)
    # c's room match (c vs a): c readies, a never does -> it starts anyway; then a abandons
    s, out = call("POST", "/match", {"op": "ready", "name": c, "token": tok[c], "id": code, "round": 0})
    time.sleep(2.4)
    s, out = call("GET", f"/match?id={code}&name={c}")
    check("a no-show doesn't hold the round up", (out.get("match") or {}).get("rounds", [{}])[0].get("start_at") is not None, out)
    s, out = call("POST", "/match", {"op": "mine", "name": a, "token": tok[a]})
    check("rejoin: a sees the match it's in", (out.get("match") or {}).get("id") == code, out)
    s, out = call("POST", "/match", {"op": "abandon", "name": a, "token": tok[a], "id": code})
    mm = out.get("match") or {}
    check("abandon: the other wins, the match is over", s == 200 and mm.get("over") and mm.get("winner") == 0 and mm.get("abandoned") == a, mm)
    s, out = call("POST", "/match", {"op": "mine", "name": a, "token": tok[a]})
    check("abandon: nothing to rejoin after", out.get("match") is None, out)
    s, out = call("GET", f"/match?op=record&name={a}")
    rec = out.get("record") or {}
    check("record: a's abandons are losses, by bucket", rec.get("friends", {}).get("losses") == 1 and rec.get("ranked", {}).get("losses") == 1
          and rec["ranked"]["wins"] == 1, rec)
    format_check(tok, a, b, c)
    lobby_check(tok, a, b, c)
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


def lobby_start(tok, host, guest, mid):
    """A friend's match waits in its lobby: the friend says Ready, the host starts."""
    call("POST", "/match", {"op": "lobby_ready", "name": guest, "token": tok[guest], "id": mid, "ready": True})
    s, out = call("POST", "/match", {"op": "start", "name": host, "token": tok[host], "id": mid})
    if s != 200 or not (out.get("match") or {}).get("started"):
        check("lobby: started", False, (s, out))


def lobby_check(tok, a, b, c):
    """The lobby (owner 2026-11-23): settings changeable till Start, custom amounts, picked cities,
    the friend's Ready, only the host starts, leaving frees the seat, nothing runs before Start."""
    pool = json.load(open(__file__.rsplit("/", 1)[0] + "/lib/match_pool.json"))["unranked"]
    s, out = call("POST", "/match", {"op": "new", "name": a, "token": tok[a], "ranked": False, "public": False})
    m = out.get("match") or {}
    mid = m.get("id")
    check("lobby: a friend's match opens as a lobby, not started", s == 200 and m.get("lobby") and m.get("started") is False, m)
    s, out = call("POST", "/match", {"op": "join", "name": b, "token": tok[b], "id": mid})
    s, out = call("POST", "/match", {"op": "ready", "name": a, "token": tok[a], "id": mid, "round": 0})
    check("lobby: no round before Start", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "set", "name": b, "token": tok[b], "id": mid, "rounds": 5})
    check("lobby: only the host changes it", s == 403, (s, out))
    call("POST", "/match", {"op": "lobby_ready", "name": b, "token": tok[b], "id": mid, "ready": True})
    s, out = call("POST", "/match", {"op": "set", "name": a, "token": tok[a], "id": mid, "rounds": 7, "minutes": 13, "shifts": 23,
                                     "picks": [pool[5], "", pool[9], "res://nope.json"]})
    m = out.get("match") or {}
    cities = [rd.get("city") for rd in m.get("rounds", [])][:1]
    check("lobby: custom amounts (7 rounds, 13 minutes, 23 shifts)", s == 200 and m.get("rounds_n") == 7 and m.get("minutes") == 13 and m.get("shifts") == 23, m)
    check("lobby: picked cities kept, a bad one is random", m.get("picks") == [pool[5], "", pool[9], ""] and cities == [pool[5]], (m.get("picks"), cities))
    check("lobby: a change takes the friend's Ready back", m.get("guest_ready") is False, m.get("guest_ready"))
    s, out = call("POST", "/match", {"op": "start", "name": a, "token": tok[a], "id": mid})
    check("lobby: can't start till the friend's ready", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "lobby_leave", "name": b, "token": tok[b], "id": mid})
    s, out = call("GET", f"/match?id={mid}&name={a}")
    check("lobby: the friend leaves, the seat's free (no forfeit)", (out.get("match") or {}).get("players") == [a, None] and not (out.get("match") or {}).get("over"), out)
    s, out = call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": mid})
    check("lobby: someone else takes it", s == 200 and (out.get("match") or {}).get("players") == [a, c], out)
    call("POST", "/match", {"op": "lobby_ready", "name": c, "token": tok[c], "id": mid, "ready": True})
    s, out = call("POST", "/match", {"op": "start", "name": c, "token": tok[c], "id": mid})
    check("lobby: only the host starts", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "start", "name": a, "token": tok[a], "id": mid})
    m = out.get("match") or {}
    check("lobby: Start", s == 200 and m.get("started") is True and m.get("rounds_n") == 7, m)
    s, out = call("POST", "/match", {"op": "set", "name": a, "token": tok[a], "id": mid, "rounds": 1})
    check("lobby: no changes once it's started", s == 409, (s, out))
    s, out = call("POST", "/match", {"op": "ready", "name": a, "token": tok[a], "id": mid, "round": 0})
    check("lobby: rounds run after Start", s == 200, (s, out))
    s, out = call("POST", "/match", {"op": "new", "name": b, "token": tok[b], "ranked": False, "public": False})
    m2 = (out.get("match") or {}).get("id")
    call("POST", "/match", {"op": "join", "name": c, "token": tok[c], "id": m2})
    s, out = call("POST", "/match", {"op": "cancel", "name": b, "token": tok[b], "id": m2})
    s, out = call("GET", f"/match?id={m2}&name={c}")
    mm = out.get("match") or {}
    check("lobby: the host closes it with the friend in: closed, nobody forfeits", mm.get("closed") is True and not mm.get("abandoned"), mm)


def format_check(tok, a, b, c):
    """A friend's match sets its format (owner 2026-11-23): rounds, minutes, a city style; public ones can't."""
    tags = json.load(open(__file__.rsplit("/", 1)[0] + "/lib/city_tags.json"))["tags"]
    s, out = call("POST", "/match", {"op": "new", "name": c, "token": tok[c], "ranked": False, "public": True, "rounds": 5, "style": "Fast"})
    m = out.get("match") or {}
    check("format: a public match stays best of 3, any style", s == 200 and m.get("rounds_n") == 3 and m.get("style") == "", m)
    call("POST", "/match", {"op": "cancel", "name": c, "token": tok[c], "id": m.get("id")})
    s, out = call("POST", "/match", {"op": "new", "name": a, "token": tok[a], "ranked": False, "public": False, "rounds": 1, "style": "Fast"})
    m = out.get("match") or {}
    mid = m.get("id")
    import re
    city = (m.get("rounds") or [{}])[0].get("city", "")
    num = (re.search(r"city_(\d+)", city) or [None, ""])[1]
    check("format: a friend's match, one round, need one", s == 200 and m.get("rounds_n") == 1 and m.get("need") == 1 and m.get("style") == "Fast", m)
    check("format: its city is of the style", "Fast" in tags.get(num, []), (city, tags.get(num)))
    s, out = call("POST", "/match", {"op": "new", "name": c, "token": tok[c], "ranked": False, "public": False, "rounds": 12, "minutes": 99, "style": "Nope"})
    m2 = out.get("match") or {}
    check("format: nonsense asks get the standard format", s == 200 and m2.get("rounds_n") == 3 and m2.get("style") == "", m2)
    call("POST", "/match", {"op": "cancel", "name": c, "token": tok[c], "id": m2.get("id")})
    s, out = call("POST", "/match", {"op": "join", "name": b, "token": tok[b], "id": mid})
    check("format: the friend joins by code", s == 200 and (out.get("match") or {}).get("players") == [a, b], out)
    lobby_start(tok, a, b, mid)
    for n in (a, b):
        s, out = call("POST", "/match", {"op": "ready", "name": n, "token": tok[n], "id": mid, "round": 0})
    time.sleep(1.2)
    call("POST", "/match", {"op": "run", "name": a, "token": tok[a], "id": mid, "round": 0, "ticks": 600, "ghost": "QUFB"})
    call("POST", "/match", {"op": "run", "name": b, "token": tok[b], "id": mid, "round": 0, "ticks": 700, "ghost": "QkJC"})
    s, out = call("POST", "/match", {"op": "ready", "name": a, "token": tok[a], "id": mid, "round": 1})
    check("format: there's no round 2 in a one-round match", s == 400, (s, out))
    time.sleep(5.6)
    s, out = call("GET", f"/match?id={mid}&name={b}")
    mm = out.get("match") or {}
    check("format: one round won, the match is over", mm.get("over") and mm.get("score") == [1, 0] and mm.get("winner") == 0, mm)
    s, out = call("POST", "/match", {"op": "rematch", "name": a, "token": tok[a], "id": mid})
    rm = out.get("match") or {}
    check("format: a rematch keeps it", s == 200 and rm.get("rounds_n") == 1 and rm.get("style") == "Fast", rm)
    s, out = call("POST", "/match", {"op": "new", "name": c, "token": tok[c], "ranked": False, "public": False, "mode": "b2b", "legs": 5, "shifts": 6})
    m3 = out.get("match") or {}
    rd0 = (m3.get("rounds") or [{}])[0]
    check("format: back to back, one round through 5 cities, 6 shifts", s == 200 and m3.get("mode") == "b2b" and m3.get("rounds_n") == 1
          and m3.get("legs") == 5 and len(rd0.get("cities") or []) == 5 and len(set(rd0["cities"])) == 5 and rd0.get("city") == rd0["cities"][0]
          and m3.get("shifts") == 6, m3)
    call("POST", "/match", {"op": "cancel", "name": c, "token": tok[c], "id": m3.get("id")})


if __name__ == "__main__":
    main()
