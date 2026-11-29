"""Co-op sessions (lib/coop.js) against a local server: a code, friends join (up to six), each
reads only the offers and answers sent to them, nobody outside reads or sends any, leaving.
  cd server/leaderboard && node local.js --data <scratch> &  python3 -I test_coop.py http://127.0.0.1:8787
"""
import random
import string
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from test_match import call, check, FAILS  # noqa: E402


def main():
    tag = "".join(random.choices(string.ascii_lowercase, k=6))
    names = ["C%d%s" % (i, tag) for i in range(8)]
    a, b, c = names[0], names[1], names[2]
    tok = {}
    for n in names:
        s, out = call("POST", "/claim", {"name": n, "pass": "hunter22"})
        tok[n] = out.get("token")
    lv = "res://data/maps/city_8148_gear.json"
    s, out = call("POST", "/match", {"op": "coop_new", "name": a, "token": tok[a], "level": lv})
    co = out.get("coop") or {}
    cid = co.get("id")
    check("a session: a code, the level, the host in it", s == 200 and cid and co.get("level") == lv and [m["name"] for m in co.get("members", [])] == [a], out)
    check("no relay keys on this server: ice is null (connect directly)", "ice" in out and out["ice"] is None, out.get("ice"))
    s, out = call("POST", "/match", {"op": "coop_new", "name": a, "token": tok[a], "level": "http://evil/x"})
    check("a bad level is refused", s == 400, (s, out))
    s, out = call("POST", "/match", {"op": "coop_join", "name": b, "token": tok[b], "id": cid.lower()})
    check("a friend joins (any case)", s == 200 and [m["name"] for m in (out.get("coop") or {}).get("members", [])] == [a, b], out)
    s, out = call("POST", "/match", {"op": "coop_join", "name": c, "token": tok[c], "id": cid})
    check("a third joins too, oldest first", s == 200 and [m["name"] for m in out["coop"]["members"]] == [a, b, c], out)
    s, out = call("POST", "/match", {"op": "coop_join", "name": b, "token": tok[b], "id": cid})
    check("joining again is fine (no duplicate)", s == 200 and len(out["coop"]["members"]) == 3, out)
    for n in names[3:6]:
        call("POST", "/match", {"op": "coop_join", "name": n, "token": tok[n], "id": cid})
    s, out = call("POST", "/match", {"op": "coop_join", "name": names[6], "token": tok[names[6]], "id": cid})
    check("six is full", s == 409, (s, out))
    cands = [["0", 0, "candidate:1 1 udp 2122260223 192.168.1.2 50000 typ host"]]
    # c (newest) offers to a and b
    for to in (a, b):
        s, out = call("POST", "/match", {"op": "coop_sig", "name": c, "token": tok[c], "id": cid, "to": to, "kind": "offer", "sdp": "offer to " + to, "cands": cands})
    check("offers go up", s == 200, (s, out))
    s, out = call("POST", "/match", {"op": "coop_state", "name": a, "token": tok[a], "id": cid})
    sigs = (out.get("coop") or {}).get("sigs", [])
    check("each reads only what's sent to them", s == 200 and len(sigs) == 1 and sigs[0]["from"] == c and sigs[0]["sdp"] == "offer to " + a and sigs[0]["cands"] == cands, out)
    s, out = call("POST", "/match", {"op": "coop_state", "name": names[7], "token": tok[names[7]], "id": cid})
    check("someone not in it reads nothing", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_sig", "name": names[7], "token": tok[names[7]], "id": cid, "to": a, "kind": "offer", "sdp": "x", "cands": []})
    check("nor sends", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_sig", "name": a, "token": tok[a], "id": cid, "to": c, "kind": "answer", "sdp": "answer to c", "cands": []})
    s, out = call("POST", "/match", {"op": "coop_state", "name": c, "token": tok[c], "id": cid})
    got = [g for g in (out.get("coop") or {}).get("sigs", []) if g["kind"] == "answer"]
    check("the answer comes back", len(got) == 1 and got[0]["from"] == a and got[0]["sdp"] == "answer to c", out)
    # a fresh try (stuck on "connecting", 2026-11-24): c offers again with a new id; a's answer to the
    # old offer is gone, and the id rides along
    s, out = call("POST", "/match", {"op": "coop_sig", "name": c, "token": tok[c], "id": cid, "to": a, "kind": "offer", "sdp": "offer 2", "cands": [], "n": "try2"})
    s, out = call("POST", "/match", {"op": "coop_state", "name": c, "token": tok[c], "id": cid})
    got = [g for g in (out.get("coop") or {}).get("sigs", []) if g["kind"] == "answer" and g["from"] == a]
    check("a new offer clears the stale answer to the last one", s == 200 and not got, out)
    s, out = call("POST", "/match", {"op": "coop_state", "name": a, "token": tok[a], "id": cid})
    got = [g for g in (out.get("coop") or {}).get("sigs", []) if g["kind"] == "offer" and g["from"] == c]
    check("the offer carries its attempt id", len(got) == 1 and got[0].get("n") == "try2", out)
    s, out = call("POST", "/match", {"op": "coop_sig", "name": a, "token": tok[a], "id": cid, "to": c, "kind": "offer", "sdp": "x" * 30000, "cands": []})
    check("a huge signal is refused", s == 400, (s, out))
    s, out = call("POST", "/match", {"op": "coop_level", "name": c, "token": tok[c], "id": cid, "level": "res://data/maps/city_8395_gear.json"})
    check("anyone in it changes the level", s == 200 and (out.get("coop") or {}).get("level") == "res://data/maps/city_8395_gear.json", out)
    s, out = call("POST", "/match", {"op": "coop_level", "name": c, "token": tok[c], "id": cid, "level": "http://evil/x"})
    check("not to a bad level", s == 400, (s, out))
    s, out = call("POST", "/match", {"op": "coop_level", "name": c, "token": tok[c], "id": cid, "level": "res://scenes/map_editor.tscn"})
    check("not to a scene that isn't a level", s == 400, (s, out))
    s, out = call("POST", "/match", {"op": "coop_level", "name": names[7], "token": tok[names[7]], "id": cid, "level": lv})
    check("not from outside", s == 403, (s, out))
    # signals carry addresses: gone a little while after they're written (COOP_SIG_TTL_MS=3000 here)
    import time
    time.sleep(3.5)
    s, out = call("POST", "/match", {"op": "coop_state", "name": a, "token": tok[a], "id": cid})
    check("old signals are deleted and not handed out", s == 200 and not out["coop"].get("sigs"), out)
    s, out = call("POST", "/match", {"op": "coop_leave", "name": b, "token": tok[b], "id": cid})
    s, out = call("POST", "/match", {"op": "coop_state", "name": a, "token": tok[a], "id": cid})
    check("leaving: off the list", s == 200 and b not in [m["name"] for m in out["coop"]["members"]], out)
    s, out = call("POST", "/match", {"op": "coop_join", "name": names[6], "token": tok[names[6]], "id": cid})
    check("a place came free", s == 200, (s, out))
    # lock and remove (audit 2026-11-23): only the host; a locked code lets no one new in; a removed
    # name can't come back; the host leaving hands the session on
    s, out = call("POST", "/match", {"op": "coop_new", "name": a, "token": tok[a], "level": lv})
    lk = (out.get("coop") or {}).get("id")
    call("POST", "/match", {"op": "coop_join", "name": b, "token": tok[b], "id": lk})
    call("POST", "/match", {"op": "coop_join", "name": c, "token": tok[c], "id": lk})
    s, out = call("POST", "/match", {"op": "coop_lock", "name": b, "token": tok[b], "id": lk, "locked": True})
    check("lock: only the host", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_lock", "name": a, "token": tok[a], "id": lk, "locked": True})
    check("lock: the host locks it", s == 200 and out["coop"]["locked"] is True, out)
    s, out = call("POST", "/match", {"op": "coop_join", "name": names[3], "token": tok[names[3]], "id": lk})
    check("lock: someone new can't join", s == 409 and "locked" in out.get("error", ""), (s, out))
    s, out = call("POST", "/match", {"op": "coop_join", "name": c, "token": tok[c], "id": lk})
    check("lock: someone already in still can (a reconnect)", s == 200, (s, out))
    s, out = call("POST", "/match", {"op": "coop_kick", "name": b, "token": tok[b], "id": lk, "who": c})
    check("remove: only the host", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_kick", "name": a, "token": tok[a], "id": lk, "who": c})
    check("remove: the host removes c", s == 200 and c not in [m["name"] for m in out["coop"]["members"]], out)
    call("POST", "/match", {"op": "coop_lock", "name": a, "token": tok[a], "id": lk, "locked": False})
    s, out = call("POST", "/match", {"op": "coop_join", "name": c, "token": tok[c], "id": lk})
    check("remove: c can't come back, even unlocked", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_state", "name": c, "token": tok[c], "id": lk})
    check("remove: c reads nothing of it", s == 403, (s, out))
    call("POST", "/match", {"op": "coop_leave", "name": a, "token": tok[a], "id": lk})
    s, out = call("POST", "/match", {"op": "coop_state", "name": b, "token": tok[b], "id": lk})
    check("host leaves: b takes over", s == 200 and out["coop"]["host"] == b, out)
    # the last one out: the whole session goes
    s, out = call("POST", "/match", {"op": "coop_new", "name": a, "token": tok[a], "level": lv})
    solo = (out.get("coop") or {}).get("id")
    call("POST", "/match", {"op": "coop_leave", "name": a, "token": tok[a], "id": solo})
    s, out = call("POST", "/match", {"op": "coop_join", "name": b, "token": tok[b], "id": solo})
    check("the last one out ends the session (nothing left to join)", s == 404, (s, out))
    # the lobby (owner 2026-11-23: "make new ui for coop"): no level till the host picks; only the
    # host sets it up and starts; newcomers see it's not started; the start names a real level
    s, out = call("POST", "/match", {"op": "coop_new", "name": a, "token": tok[a], "lobby": True})
    co = out.get("coop") or {}
    lid = co.get("id")
    check("lobby: a co-op lobby, no level yet, not started", s == 200 and co.get("started") is False and co.get("level") == "", co)
    s, out = call("POST", "/match", {"op": "coop_join", "name": b, "token": tok[b], "id": lid})
    check("lobby: a friend joins and sees it waiting", s == 200 and (out.get("coop") or {}).get("started") is False, out)
    s, out = call("POST", "/match", {"op": "coop_setup", "name": b, "token": tok[b], "id": lid, "level": lv, "shifts": 10})
    check("lobby: only the host sets it up", s == 403, (s, out))
    s, out = call("POST", "/match", {"op": "coop_setup", "name": a, "token": tok[a], "id": lid, "level": "", "style": "Vertical", "shifts": 12})
    co = out.get("coop") or {}
    check("lobby: a random city of a style, 12 shifts", s == 200 and co.get("style") == "Vertical" and co.get("shifts") == 12 and co.get("level") == "", co)
    s, out = call("POST", "/match", {"op": "coop_start", "name": a, "token": tok[a], "id": lid, "level": "http://evil/x", "shifts": 12})
    check("lobby: Start needs a real level", s == 400, (s, out))
    s, out = call("POST", "/match", {"op": "coop_start", "name": a, "token": tok[a], "id": lid, "level": lv, "style": "Vertical", "shifts": 12})
    check("lobby: Start", s == 200 and (out.get("coop") or {}).get("started") is True and (out.get("coop") or {}).get("level") == lv, out)
    s, out = call("POST", "/match", {"op": "coop_state", "name": b, "token": tok[b], "id": lid})
    check("lobby: the friend sees it started, the level and the limit", (out.get("coop") or {}).get("started") is True and (out.get("coop") or {}).get("shifts") == 12, out)
    s, out = call("POST", "/match", {"op": "coop_setup", "name": a, "token": tok[a], "id": lid, "level": lv})
    check("lobby: no setup once started", s == 409, (s, out))
    print(f"RAN, {len(FAILS)} FAILED" + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    import test_match
    test_match.BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else test_match.BASE
    main()
