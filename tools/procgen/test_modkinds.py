"""Per-kind modules (Kind.modules() in pieces/<kind>.py) on their own: each spec laid out as lots in all four
axis directions, both mirrors, with a run-in roof behind its entry, its surfaces built as
roofs_and_pieces would, the move graph searched across it, and the kind's fit run on that line
(the line through the module is the module's slow way). Every orientation must give the same
piece: the fit finds it, its saving and its gear trade don't depend on the direction.

    python3 -I tools/procgen/test_modkinds.py [spec ...]     # exits 1 on any failure"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
sys.path.insert(0, str(ROOT / "tools"))
import city as C  # noqa: E402
import modules as M  # noqa: E402
import setpieces as SP  # noqa: E402

DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1)]
H0 = 20.0
RUN_IN = 60.0


class MiniCity:
    def __init__(self, seed=0):
        self.lots, self.surf, self.walls, self.log = [], [], [], []
        self.seed, self.modules = seed, []

    def add(self, s):
        s.id = len(self.surf)
        self.surf.append(s)
        return s


def lay(spec, n, mirror, org=(300.0, 300.0)):
    """The module of `spec` heading n with its entry lip at org, a run-in roof (RUN_IN m, level
    with A, across A's width) behind A, a low building for the street's depth. -> (c, m, start
    surface, exit surface)."""
    c = MiniCity()
    F = SP.Frame(n)
    m = M.Module(0, spec, F, F.a(*org), F.lat(*org))
    m.mirror = mirror
    c.modules.append(m)
    lots, mine = M._apply(c, m, [])
    for k, L in enumerate(lots):
        L.id = k
    c.lots = lots
    m.lots = mine
    A = mine[spec.entry]
    m.base = H0
    for L in mine.values():
        L.h = round((H0 + L.mdh) * 2) / 2
    ent = next(x for x in spec.lots if x[0] == spec.entry)
    R = C.Lot(*m.rect(ent[1] - RUN_IN, ent[1], *M._lat(m, ent[3], ent[4])))
    R.h, R.kind, R.id = A.h, "building", len(c.lots)
    c.lots.append(R)
    low = C.Lot(org[0] - 200.0, org[1] - 200.0, org[0] - 190.0, org[1] - 190.0)
    low.h, low.kind, low.id = H0 - 12.0, "building", len(c.lots)
    c.lots.append(low)
    for L in c.lots:
        L.roof = None
        if L.kind == "filler":
            L.h = H0 - 30.0                # (no roof: city_build stands it under the street's dark)
            continue
        L.roof = c.add(C.Surface("roof", L.x0, L.z0, L.x1, L.z1, L.h, bld=L.id))
        if getattr(L, "module", None) is not None:
            L.roof.module = 0
            if spec.surfaces:
                M.lot_surfaces(c, L)
    return c, m, R.roof, mine[spec.exit].roof


fails = checks = 0


def check(name, ok, info=""):
    global fails, checks
    checks += 1
    if not ok:
        fails += 1
        print(f"  FAIL {name} {info}")


def run(name):
    spec = M.spec_of(name)
    kinds = SP.load_kinds()
    K = kinds[spec.kind]
    got = []
    for n in DIRS:
        for mirror in (False, True):
            tag = f"{name} n{n}{' mirrored' if mirror else ''}"
            c, m, st, ex = lay(spec, n, mirror)
            g = C.Graph(c)
            t, path = C.search(c, g, st.id, ex.id)
            check(f"{tag}: the slow way goes", bool(path))
            if not path:
                continue
            blds = [c.surf[e["to"]].bld for e, _, _ in path]
            check(f"{tag}: the line crosses A and the slow way", m.lots[spec.entry].id in blds
                  and all(m.lots[w].id in blds for w in spec.subs[0]["slow"]))
            stops = SP.replay_line(c, g, st.id, None, None, None, path, spawn=True)
            ctx = SP.Ctx(c, g, stops, path, [], t)
            SP.REJECT.clear()
            ps = []
            for i in range(len(stops)):
                for j in range(i + 1, len(stops)):
                    try:
                        ps += [p for p in K.fit(ctx, i, j) if p is not None]
                    except Exception as err:          # noqa: BLE001 (report, don't hide)
                        check(f"{tag}: fit raises", False, repr(err))
            check(f"{tag}: the kind fits", len(ps) > 0, str(dict(sorted(SP.REJECT.items()))))
            for p in ps:
                got.append((tag, p))
                print(f"  ok   {tag} [{p['variant']}]: stops {p['i']}->{p['j']} active {p['active']} arrival {p['arrival']} "
                      f"save {p['t_save']:.2f}s (plan) line {t:.2f}s")
    vs = sorted({p["variant"] for _, p in got})
    for v in vs:
        sv = [p["t_save"] for _, p in got if p["variant"] == v]
        check(f"{name} [{v}]: every orientation", len(sv) == 8, f"{len(sv)} of 8")
        check(f"{name} [{v}]: the same saving every way", max(sv) - min(sv) < 0.05, f"{min(sv):.2f}..{max(sv):.2f}")


def main():
    M.load_specs()
    names = sys.argv[1:] or [n for n in M.SPECS if M.SPECS[n]().kind in ("sump", "piston")]
    for nm in names:
        run(nm)
    print(f"RAN {checks} CHECKS, {fails} FAILED  [modkinds]")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
