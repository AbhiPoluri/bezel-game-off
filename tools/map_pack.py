"""Compact map files, .bzm (owner: "I want to pack all the cities"): a generated city's 2 MB of
JSON in about 80 KB, so all of them can ride in the web pack.

    python3 -I tools/map_pack.py data/maps/city_8148_gear.json [...]   # writes <name>.bzm beside it
    python3 -I tools/map_pack.py --check data/maps/city_8148_gear.json  # round-trips and compares

Format (scripts/maps/map_pack.gd decodes it): brotli over
    b"BZM1" | u32 header length | header JSON | column blobs, in header order
The header holds the map's own keys (everything but "pieces"), the piece schemas
(kind + its keys, each "n" number, "v<k>" k-number list, "j" JSON value) and the columns.
Pieces are stored column by column: one column per (kind, key, component), numbers as
round(v * 1000) delta-coded in int32 (int64 when a delta won't fit), so they decode to exactly
the same doubles (the division is correctly rounded); a column with a value that isn't an exact
multiple of 0.001 is stored as its JSON text instead. Ids "p<n>" are a delta-coded number column.
Lossless: --check proves the decode equals the JSON.
"""
import gzip
import json
import pathlib
import re
import struct
import sys

import brotli

MAGIC = b"BZM1"
SCALE = 1000


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _ktype(val):
    if _is_num(val):
        return "n"
    if isinstance(val, list) and val and all(_is_num(v) for v in val):
        return "v%d" % len(val)
    return "j"


def load(path):
    p = pathlib.Path(path)
    raw = gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
    return json.loads(raw)


def encode(m):
    pieces = m.get("pieces", [])
    schemas, schema_ix = [], {}
    cols, order = {}, []

    def col(key):
        if key not in cols:
            cols[key] = []
            order.append(key)
        return cols[key]

    sch_col = col(("schema",))
    for p in pieces:
        if p.get("kind") == "windows" and not p.get("lit", 0) and "seed" in p:
            # An unlit window grid's seed changes nothing on screen (map_builder windows_node: it
            # only picks lit windows, and the parked looks' relight); 14% of a city. The decoder
            # gives it seed_for(id) instead.
            p = {k: v for k, v in p.items() if k != "seed"}
        keys = []
        for k, v in p.items():
            t = "id" if k == "id" and isinstance(v, str) and re.fullmatch(r"p\d+", v) else _ktype(v)
            keys.append([k, t])
        sk = json.dumps([p.get("kind", ""), keys])
        if sk not in schema_ix:
            schema_ix[sk] = len(schemas)
            schemas.append([p.get("kind", ""), keys])
        si = schema_ix[sk]
        sch_col.append(si)
        kind = p.get("kind", "")
        for k, t in keys:
            v = p[k]
            if t == "id":
                col(("id",)).append(int(v[1:]))
            elif t == "n":
                col((kind, k, 0)).append(v)
            elif t.startswith("v"):
                for j, x in enumerate(v):
                    col((kind, k, j)).append(x)
            else:
                col((kind, k, "j")).append(json.dumps(v, separators=(",", ":")))
    head_cols, blobs = [], []
    for key in order:
        c = cols[key]
        name = "|".join(str(x) for x in key)
        if key[-1] == "j":
            b = "\n".join(c).encode()
            head_cols.append([name, "j", len(c)])
        elif key == ("schema",) or key == ("id",):
            b, w = _ints([int(x) for x in c])
            head_cols.append([name, "i%d" % w, len(c)])
        else:
            q = [round(x * SCALE) for x in c]
            if all(qi / SCALE == x for qi, x in zip(q, c)):
                b, w = _ints(q)
                head_cols.append([name, "q%d" % w, len(c)])
            else:
                # (as their JSON text: Godot's JSON reader isn't always correctly rounded, so the
                # game reads them the way it read the .json the bot verified)
                b = "\n".join(json.dumps(x) for x in c).encode()
                head_cols.append([name, "j", len(c)])
        blobs.append(b)
    meta = {k: v for k, v in m.items() if k != "pieces"}
    head = json.dumps({"meta": meta, "schemas": schemas, "cols": head_cols, "seedless": True,
                       "sizes": [len(b) for b in blobs], "n": len(pieces)}, separators=(",", ":")).encode()
    body = MAGIC + struct.pack("<I", len(head)) + head + b"".join(blobs)
    return brotli.compress(body, quality=11, lgwin=24)


def _ints(vals):
    """Delta-coded ints: int32 if every delta fits, else int64. Returns (bytes, width)."""
    ds, prev = [], 0
    for v in vals:
        ds.append(v - prev)
        prev = v
    if all(-2 ** 31 <= d < 2 ** 31 for d in ds):
        return struct.pack("<%di" % len(ds), *ds), 4
    return struct.pack("<%dq" % len(ds), *ds), 8


def decode(data):
    body = brotli.decompress(data)
    assert body[:4] == MAGIC
    hl, = struct.unpack_from("<I", body, 4)
    head = json.loads(body[8:8 + hl])
    off = 8 + hl
    cols = {}
    for (name, t, n), size in zip(head["cols"], head["sizes"]):
        blob = body[off:off + size]
        off += size
        if t == "j":
            vals = [json.loads(s) for s in blob.decode().split("\n")] if n else []
        elif t == "f":
            vals = list(struct.unpack("<%dd" % n, blob))
        else:
            w = int(t[1:])
            ds = struct.unpack("<%d%s" % (n, "i" if w == 4 else "q"), blob)
            acc, vals = 0, []
            for d in ds:
                acc += d
                vals.append(acc)
            if t[0] == "q":
                vals = [v / SCALE for v in vals]
        cols[name] = iter(vals)
    pieces = []
    sch = cols["schema"]
    for _ in range(head["n"]):
        kind, keys = head["schemas"][next(sch)]
        p = {}
        for k, t in keys:
            if t == "id":
                p[k] = "p%d" % next(cols["id"])
            elif t == "n":
                p[k] = next(cols["%s|%s|0" % (kind, k)])
            elif t.startswith("v"):
                p[k] = [next(cols["%s|%s|%d" % (kind, k, j)]) for j in range(int(t[1:]))]
            else:
                p[k] = next(cols["%s|%s|j" % (kind, k)])
        if head.get("seedless") and kind == "windows" and "seed" not in p and "lit" in p:
            p["seed"] = seed_for(p.get("id", "p0"))
        pieces.append(p)
    m = dict(head["meta"])
    m["pieces"] = pieces
    return m


def seed_for(pid):
    """An unlit window grid's stand-in seed (scripts/maps/map_pack.gd does the same)."""
    n = int(pid[1:]) if isinstance(pid, str) and pid[1:].isdigit() else 0
    return (n * 2654435761) % (1 << 30)


def _same(a, b):
    """Equal as the game sees it (Godot's JSON has one number type)."""
    if _is_num(a) and _is_num(b):
        return float(a) == float(b)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def out_path(path):
    p = pathlib.Path(path)
    name = p.name[:-len(".json.gz")] if p.name.endswith(".json.gz") else p.stem
    return p.with_name(name + ".bzm")


ROOT = pathlib.Path(__file__).resolve().parents[1]
BZM_DIR = ROOT / "data" / "bzm"   ## gitignored cache the web export packs (scripts/maps/map_io.gd reads it)


def city_paths():
    """Every generated city routes.json lists (the pool and the parked ones)."""
    rs = json.loads((ROOT / "data/routes.json").read_text())
    return [r["path"] for r in rs if r.get("menu") in ("city", "parked")]


def _src(res_path):
    p = ROOT / res_path.replace("res://", "")
    return p if p.exists() else p.with_name(p.name + ".gz")


def _build_one(res_path):
    src = _src(res_path)
    dst = BZM_DIR / (pathlib.Path(res_path).stem + ".bzm")
    if dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime:
        return 0
    dst.write_bytes(encode(load(src)))
    return 1


def build_all(workers=8):
    """Brings data/bzm up to date for every city (cached by mtime). Returns how many it wrote."""
    from concurrent.futures import ProcessPoolExecutor
    BZM_DIR.mkdir(parents=True, exist_ok=True)
    (BZM_DIR / ".gdignore").unlink(missing_ok=True)
    with ProcessPoolExecutor(workers) as ex:
        return sum(ex.map(_build_one, city_paths(), chunksize=8))


def main(args):
    if "--all" in args:
        print("wrote", build_all(), "of", len(city_paths()))
        return
    check = "--check" in args
    for a in [x for x in args if not x.startswith("--")]:
        m = load(a)
        data = encode(m)
        if check:
            ref = json.loads(json.dumps(m))
            for p in ref["pieces"]:
                if p.get("kind") == "windows" and not p.get("lit", 0) and "seed" in p:
                    p["seed"] = seed_for(p.get("id"))
            ok = _same(decode(data), ref)
            print(f"{a}: {len(data) / 1024:.1f} KB {'OK' if ok else 'MISMATCH'}")
            if not ok:
                sys.exit(1)
        else:
            out_path(a).write_bytes(data)


if __name__ == "__main__":
    main(sys.argv[1:])
