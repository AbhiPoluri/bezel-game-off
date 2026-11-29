"""Bezel leaderboards in Python: the same rules and endpoints as lib/board.js (the Vercel
function), over a folder on disk. tools/dev_server.py mounts it at /lb; serve.py runs it alone.

  POST /run    {level, name, ticks, ghost, client_version} -> {ok, rank, total, best, improved, top}
  GET  /board?level=...&limit=10[&name=...]                -> {level, total, top, you?}
  GET  /ghost?level=...&rank=1                              -> {level, rank, name, ticks, ghost}
  POST /claim  {name, pass}                                  -> {ok, name, token, new}
  POST /save   {name, token[, data]}                         -> {ok, data, at}   (see lib/board.js)

Names (owner 2026-11-22: "should add a password when u set ur name"): see lib/board.js. The first
/claim sets a name's password (salted PBKDF2); a /claim with it hands out a token (its SHA-256 kept,
eight per name); a run under a claimed name needs a token. "#" names (old tags) stay open.
"""
import hmac
import secrets
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs

TICK_HZ = 120
MAX_ENTRIES = 1000
GHOSTS = 10
MAX_GHOST = 65536
MAX_BODY = 80000
RATE_RUNS, RATE_SECS = 12, 60.0
LEVEL_RE = re.compile(r"^res://[A-Za-z0-9_\-./]{1,160}\.(tscn|json)$")
B64_RE = re.compile(r"^[A-Za-z0-9+/]*={0,2}$")
MIN_TICKS = 3 * TICK_HZ
MAX_TICKS = 60 * 60 * TICK_HZ
ORIGIN_RES = [re.compile(p) for p in (
    r"^https://([a-z0-9-]+\.)*itch\.io$",
    r"^https://([a-z0-9-]+\.)*itch\.zone$",
    r"^https://([a-z0-9-]+\.)*hwcdn\.net$",
    r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$",
    r"^https?://(10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+|[a-z0-9-]+\.local)(:\d+)?$",
)]

try:
    PARS = json.loads((Path(__file__).resolve().parent / "lib" / "pars.json").read_text())
except (OSError, ValueError):
    PARS = {}


class HttpError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


def key(s):
    return hashlib.sha1(s.encode()).hexdigest()[:20]


def check_level(level):
    if not isinstance(level, str) or not LEVEL_RE.match(level) or ".." in level:
        raise HttpError(400, "bad level")
    return level


def check_name(name):
    if not isinstance(name, str):
        raise HttpError(400, "bad name")
    n = name.strip()
    if not 1 <= len(n) <= 16 or any(unicodedata.category(c).startswith("C") for c in n):
        raise HttpError(400, "bad name")
    return n


def check_run(body):
    if not isinstance(body, dict):
        raise HttpError(400, "not a JSON object")
    level = check_level(body.get("level"))
    name = check_name(body.get("name"))
    ticks = body.get("ticks")
    if not isinstance(ticks, int) or isinstance(ticks, bool) or not MIN_TICKS <= ticks <= MAX_TICKS:
        raise HttpError(400, "bad ticks")
    par = PARS.get(level, 0)
    if par > 0 and ticks < 0.5 * par * TICK_HZ:
        raise HttpError(400, "too fast for this level")
    ghost = body.get("ghost") or ""
    if not isinstance(ghost, str) or len(ghost) > MAX_GHOST or not B64_RE.match(ghost):
        raise HttpError(400, "bad ghost")
    token = body.get("token")
    return {"level": level, "name": name, "ticks": ticks, "ghost": ghost,
            "client_version": str(body.get("client_version", ""))[:32],
            "token": token[:128] if isinstance(token, str) else ""}


PASS_MIN, PASS_MAX = 4, 64
PBKDF2_ITER = 60000
TOKENS = 8


def hash_pass(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), PBKDF2_ITER, 32).hex()


def _sha256(s):
    return hashlib.sha256(s.encode()).hexdigest()


def check_pass(pw):
    if not isinstance(pw, str):
        raise HttpError(400, "bad password")
    if not PASS_MIN <= len(pw) <= PASS_MAX:
        raise HttpError(400, "a password is %d to %d characters" % (PASS_MIN, PASS_MAX))
    return pw


def cors_headers(origin):
    h = {"Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type",
         "Access-Control-Max-Age": "86400", "Vary": "Origin"}
    extra = [s.strip() for s in os.environ.get("LB_ORIGINS", "").split(",") if s.strip()]
    if origin and (any(r.match(origin) for r in ORIGIN_RES) or origin in extra):
        h["Access-Control-Allow-Origin"] = origin
    return h


def _limit(v, dflt=10):
    try:
        return min(max(int(v), 1), 100)
    except (TypeError, ValueError):
        return dflt


def _top(board, limit):
    return [{"rank": i + 1, "name": e["name"], "ticks": e["ticks"]} for i, e in enumerate(board["entries"][:limit])]


def _rank_of(board, name):
    for i, e in enumerate(board["entries"]):
        if e["name"] == name:
            return {"rank": i + 1, "ticks": e["ticks"]}
    return None


class Board:
    """Boards as JSON files under root/boards, ghosts under root/ghosts (one lock: a dev tool)."""

    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.Lock()
        self.hits = {}

    def _bpath(self, level):
        return self.root / "boards" / (key(level) + ".json")

    def _gpath(self, level, name):
        return self.root / "ghosts" / key(level) / (key(name) + ".txt")

    def _cpath(self, name):
        return self.root / "claims" / (key(name.lower()) + ".json")

    def _claim_of(self, name):
        p = self._cpath(name)
        return json.loads(p.read_text()) if p.exists() else None

    def claim(self, body, ip):
        with self.lock:
            if self._limited("claim:" + ip):
                raise HttpError(429, "slow down")
            if not isinstance(body, dict):
                raise HttpError(400, "not a JSON object")
            name = check_name(body.get("name"))
            if "#" in name:
                raise HttpError(400, "no # in a name")
            pw = check_pass(body.get("pass"))
            c = self._claim_of(name)
            fresh = c is None
            if fresh:
                salt = secrets.token_hex(16)
                c = {"name": name, "salt": salt, "hash": hash_pass(pw, salt), "tokens": [], "at": int(time.time() * 1000)}
            elif not hmac.compare_digest(hash_pass(pw, c["salt"]), c["hash"]):
                raise HttpError(403, "name taken")
            token = secrets.token_hex(24)
            c["tokens"] = ([_sha256(token)] + list(c.get("tokens", [])))[:TOKENS]
            self._write(self._cpath(c["name"]), json.dumps(c))
            return {"ok": True, "name": c["name"], "token": token, "new": fresh}

    def _spath(self, name):
        return self.root / "saves" / (key(name.lower()) + ".json")

    def _check_token(self, name, token):
        c = self._claim_of(name)
        if c is None:
            raise HttpError(403, "claim this name first")
        if not isinstance(token, str) or not token or _sha256(token[:128]) not in c.get("tokens", []):
            raise HttpError(403, "not your name")
        return c

    def save(self, body, ip):
        with self.lock:
            if self._limited("save:" + ip):
                raise HttpError(429, "slow down")
            if not isinstance(body, dict):
                raise HttpError(400, "not a JSON object")
            name = check_name(body.get("name"))
            if "#" in name:
                raise HttpError(403, "claim this name first")
            c = self._check_token(name, body.get("token"))
            if "data" in body:
                d = body["data"]
                if not isinstance(d, dict):
                    raise HttpError(400, "bad save")
                saved = d.get("saved", [])
                wings = d.get("wings", {})
                if not isinstance(saved, list) or len(saved) > 300 or not isinstance(wings, dict) or len(wings) > 32:
                    raise HttpError(400, "bad save")
                data = {"saved": [check_level(x) for x in saved], "wings": {}}
                for k, v in wings.items():
                    if not isinstance(k, str) or not re.match(r"^[a-z_]{1,24}$", k):
                        raise HttpError(400, "bad save")
                    if v:
                        data["wings"][k] = True
                rec = {"name": c["name"], "data": data, "at": int(time.time() * 1000)}
                self._write(self._spath(c["name"]), json.dumps(rec))
                return {"ok": True, "data": data, "at": rec["at"]}
            p = self._spath(c["name"])
            rec = json.loads(p.read_text()) if p.exists() else None
            return {"ok": True, "data": rec["data"] if rec else {"saved": [], "wings": {}}, "at": rec["at"] if rec else 0}

    def _check_owner(self, run):
        if "#" in run["name"]:
            return
        c = self._claim_of(run["name"])
        if c is None:
            raise HttpError(403, "claim this name first")
        if not run["token"] or _sha256(run["token"]) not in c.get("tokens", []):
            raise HttpError(403, "not your name")

    def _get(self, level):
        p = self._bpath(level)
        return json.loads(p.read_text()) if p.exists() else {"level": level, "entries": []}

    @staticmethod
    def _write(p, text):
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_text(text)
        os.replace(tmp, p)

    def _limited(self, ip):
        now = time.time()
        h = [t for t in self.hits.get(ip, []) if now - t < RATE_SECS]
        if len(h) >= RATE_RUNS:
            self.hits[ip] = h
            return True
        h.append(now)
        self.hits[ip] = h
        return False

    def run(self, body, ip):
        with self.lock:
            run = check_run(body)  # (a malformed run is refused before it counts or touches the disk)
            if self._limited(ip):
                raise HttpError(429, "slow down")
            self._check_owner(run)
            board = self._get(run["level"])
            before = {e["name"] for e in board["entries"][:GHOSTS]}
            ents = board["entries"]
            cur = next((e for e in ents if e["name"] == run["name"]), None)
            now = int(time.time() * 1000)
            improved = False
            if cur is None:
                ents.append({"name": run["name"], "ticks": run["ticks"], "at": now, "cv": run["client_version"], "g": False})
                improved = True
            elif run["ticks"] < cur["ticks"]:
                cur.update(ticks=run["ticks"], at=now, cv=run["client_version"], g=False)
                improved = True
            ents.sort(key=lambda e: (e["ticks"], e["at"]))
            dropped = [e["name"] for e in ents[MAX_ENTRIES:]]
            del ents[MAX_ENTRIES:]
            me = _rank_of(board, run["name"])
            if improved and run["ghost"] and me and me["rank"] <= GHOSTS:
                ents[me["rank"] - 1]["g"] = True
                self._write(self._gpath(run["level"], run["name"]), run["ghost"])
            fell = dropped
            for i, e in enumerate(ents):
                if i >= GHOSTS and e.get("g"):
                    e["g"] = False
                    fell.append(e["name"])
            if improved:
                self._write(self._bpath(run["level"]), json.dumps(board))
            for n in fell:
                if n in before:
                    self._gpath(run["level"], n).unlink(missing_ok=True)
            return {"ok": True, "rank": me["rank"] if me else None, "total": len(ents),
                    "best": me["ticks"] if me else run["ticks"], "improved": improved, "top": _top(board, 10)}

    def board(self, q):
        level = check_level(q.get("level"))
        board = self._get(level)
        out = {"level": level, "total": len(board["entries"]), "top": _top(board, _limit(q.get("limit")))}
        if q.get("name"):
            out["you"] = _rank_of(board, q["name"].strip())
        return out

    def ghost(self, q):
        level = check_level(q.get("level"))
        rank = _limit(q.get("rank"), 1)
        board = self._get(level)
        for i in range(rank - 1, min(len(board["entries"]), GHOSTS)):
            e = board["entries"][i]
            p = self._gpath(level, e["name"])
            if e.get("g") and p.exists():
                return {"level": level, "rank": i + 1, "name": e["name"], "ticks": e["ticks"], "ghost": p.read_text()}
        raise HttpError(404, "no ghost")

    def handle(self, method, path, query, raw, ip):
        """-> (status, dict). path without the mount prefix ("/run"), query a raw query string."""
        q = {k: v[0] for k, v in parse_qs(query or "").items()}
        try:
            if method == "POST" and path == "/run":
                if len(raw) > MAX_BODY:
                    raise HttpError(413, "too big")
                try:
                    body = json.loads(raw)
                except ValueError:
                    raise HttpError(400, "not JSON")
                return 200, self.run(body, ip)
            if method == "POST" and path == "/save":
                if len(raw) > MAX_BODY:
                    raise HttpError(413, "too big")
                try:
                    body = json.loads(raw)
                except ValueError:
                    raise HttpError(400, "not JSON")
                return 200, self.save(body, ip)
            if method == "POST" and path == "/claim":
                if len(raw) > MAX_BODY:
                    raise HttpError(413, "too big")
                try:
                    body = json.loads(raw)
                except ValueError:
                    raise HttpError(400, "not JSON")
                return 200, self.claim(body, ip)
            if method == "GET" and path == "/board":
                return 200, self.board(q)
            if method == "GET" and path == "/ghost":
                return 200, self.ghost(q)
            if method == "GET" and path in ("/", "/health"):
                return 200, {"ok": True, "service": "bezel-leaderboard"}
            raise HttpError(404, "not found")
        except HttpError as e:
            return e.status, {"ok": False, "error": str(e)}
