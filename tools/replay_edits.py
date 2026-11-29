"""Keep the owner's map-editor edits across a regenerate.

The owner edits data/maps/<name>.json in the map editor; Claude changes the generator
(tools/gen_<name>_map.py) and regenerates, which rewrites the whole file. This tool carries the
owner's edits over: it diffs the editor's file against the generated file it started from, then
applies the same edits to the new generated file, matching pieces by content (kind, position,
size, rotation, ...), not by id (regenerating renumbers ids).

  python3 tools/replay_edits.py save <name> <base.json>    # owner's file vs the base it came from -> qa/out/edits_<name>.json
  python3 tools/replay_edits.py apply <name>               # apply the saved edits to the freshly generated map

An edit whose piece no longer exists in the new map (Claude changed or removed it in the generator)
is reported, not guessed at.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEYS_IGNORED = ("id",)


def sig(p):
    """A piece's content, without its id, rounded so float noise doesn't break a match."""
    def r(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return round(float(v), 2)  # the editor writes 2 as 2.0
        if isinstance(v, list):
            return [r(x) for x in v]
        if isinstance(v, dict):
            return {k: r(x) for k, x in sorted(v.items())}
        return v
    return json.dumps({k: r(v) for k, v in sorted(p.items()) if k not in KEYS_IGNORED}, sort_keys=True)


def save(name, base_path):
    base = json.loads(Path(base_path).read_text())
    mine = json.loads((ROOT / "data" / "maps" / f"{name}.json").read_text())
    b = {p["id"]: p for p in base["pieces"]}
    m = {p["id"]: p for p in mine["pieces"]}
    edits = {
        "removed": [b[k] for k in b if k not in m],
        "changed": [[b[k], m[k]] for k in m if k in b and sig(b[k]) != sig(m[k])],
        "added": [m[k] for k in m if k not in b],
        "top": {k: mine[k] for k in mine if k != "pieces" and mine.get(k) != base.get(k)},
    }
    out = ROOT / "qa" / "out" / f"edits_{name}.json"
    out.write_text(json.dumps(edits, indent=1))
    print(f"saved {len(edits['removed'])} removed, {len(edits['changed'])} changed, {len(edits['added'])} added, "
          f"{len(edits['top'])} map settings -> {out}")


def apply(name):
    edits = json.loads((ROOT / "qa" / "out" / f"edits_{name}.json").read_text())
    path = ROOT / "data" / "maps" / f"{name}.json"
    m = json.loads(path.read_text())
    index = {}
    for i, p in enumerate(m["pieces"]):
        index.setdefault(sig(p), []).append(i)
    drop, missing = set(), []
    for p in edits["removed"]:
        hits = [i for i in index.get(sig(p), []) if i not in drop]
        if hits:
            drop.add(hits[0])
        else:
            missing.append(("removed", p))
    for old, new in edits["changed"]:
        hits = [i for i in index.get(sig(old), []) if i not in drop]
        if hits:
            keep_id = m["pieces"][hits[0]]["id"]
            m["pieces"][hits[0]] = dict(new, id=keep_id)
        else:
            missing.append(("changed", old))
    m["pieces"] = [p for i, p in enumerate(m["pieces"]) if i not in drop]
    n = max([int(p["id"][1:]) for p in m["pieces"] if str(p["id"]).startswith("p") and p["id"][1:].isdigit()] + [0])
    for p in edits["added"]:
        n += 1
        m["pieces"].append(dict(p, id=f"p{n}"))
    m.update(edits["top"])
    path.write_text(json.dumps(m, indent=1))
    print(f"applied: {len(drop)} removed, {len(edits['changed'])} changed, {len(edits['added'])} added; "
          f"{len(missing)} could not be matched")
    for kind, p in missing:
        print(f"  UNMATCHED {kind}: {p['kind']} {p.get('prop', '')} at {[round(v, 1) for v in p['pos']]}")


if __name__ == "__main__":
    if sys.argv[1] == "save":
        save(sys.argv[2], sys.argv[3])
    else:
        apply(sys.argv[2])
