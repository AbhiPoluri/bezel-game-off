"""Plan a pieces city (no build, nothing written) and print what the stamp did: the modules
placed, the pieces kept, and the kinds' reject counts (setpieces.REJECT).

    GB_MODULE_SPECS=lift_tall python3 -I tools/procgen/plan_pieces.py 8101 [8102 ...] [--kinds lift,points]"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import city as C  # noqa: E402
import setpieces as SP  # noqa: E402

a = sys.argv[1:]
kinds = a[a.index("--kinds") + 1].split(",") if "--kinds" in a else None
for s in [int(x) for x in a if x.isdigit()]:
    SP.REJECT.clear()
    c, g, start, goal, found, BR = C.make(s, pieces=True)
    mods = next((l for l in c.log if l.startswith("modules:") and "placed" in l), "")
    pcs = [l for l in c.log if l.startswith("pieces:")]
    rej = {k: v for k, v in SP.REJECT.items() if kinds is None or k.split(":")[0] in kinds}
    print(f"{s} | {mods[:90]} | {pcs[-1][:110] if pcs else 'no stamp'} | {rej}", flush=True)
