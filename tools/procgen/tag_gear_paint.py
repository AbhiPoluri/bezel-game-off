"""Tag a gear city's set-piece fittings for the machinery paint (owner 2026-11-20: "make the
blocks part of the gear object yellow"). The moving parts (gear_config.morphs) are painted by
gear_rules; this tags the strips' small fixed fittings (posts, rails, brackets: under FIT_W m
across and FIT_H m tall) with "paint": "gear". The strips' buildings, stairs and run-in roofs stay
concrete. Idempotent.

    python3 -I tools/procgen/tag_gear_paint.py city_8148_gear [...]   # or --menu: every menu map
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
from blend_strips import strip_tail  # noqa: E402

FIT_W, FIT_H = 5.0, 6.0


def tag(name):
    mp, rp = ROOT / f"data/maps/{name}.json", ROOT / f"tests/{name}_routes.json"
    if not mp.exists() or not rp.exists():
        return 0
    m, r = json.loads(mp.read_text()), json.loads(rp.read_text())
    tail = strip_tail(r)
    if not tail:
        return 0
    n = 0
    for q in m["pieces"][-tail:]:
        if q["kind"] != "block" or len(q.get("size", [])) != 3:
            continue
        sx, sy, sz = q["size"]
        if max(sx, sz) <= FIT_W and sy <= FIT_H and q.get("paint") != "gear":
            q["paint"] = "gear"
            n += 1
    if n:
        mp.write_text(json.dumps(m, separators=(",", ":")))
    return n


if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--menu" in sys.argv:
        rs = json.loads((ROOT / "data/routes.json").read_text())
        names += [r["path"].split("/")[-1][:-5] for r in rs if r.get("menu") and r["path"].endswith(".json")]
    for nm in names:
        print(nm, tag(nm))
