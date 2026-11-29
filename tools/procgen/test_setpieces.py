"""The Gear Beats gate (docs/GEAR_BEATS.md acceptance): every registered kind's fixtures must fit, and
every piece they make must pass
  - housed poses inside a solid mass (out of sight), unless the kind houses on piers;
  - the active pose resting at least 0.5 m on both lips (A's and B's), never standing proud
    (a piece with mount "face" instead: each of its mounts keyed into solid mass);
  - nothing below the street (poses above the fog band; housings no deeper than the dark);
  - the gear flag led at least max(10 m, 0.6 s x v) before the piece;
  - all three gear poses written, the active gear != the arrival gear (a real shift decision);
  - poses and sweeps clear of the other lines.
    python3 -I tools/procgen/test_setpieces.py        # exits 1 on any failure
A new kind passes here before it goes on gear-beats."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/procgen"))
sys.path.insert(0, str(ROOT / "tools"))
import setpieces as SP  # noqa: E402

fails = 0
checks = 0


def check(name, ok, info=""):
    global fails, checks
    checks += 1
    if not ok:
        fails += 1
        print(f"  FAIL {name} {info}")


def rests(p, fx, boxes=None, sids=None):
    """The active pose's two ends: the end box over A overlaps A's footprint by >= 0.5 m along
    the travel (likewise B), its underside at or below that lip (resting, not hovering) and its
    top at most 0.35 m proud of it. (boxes/sids: another pose and the two lips it rests on.)"""
    S = fx.c.surf
    F = SP.Frame(p["n"])
    ends = sorted(boxes or p["active_boxes"], key=lambda b: F.edge(b, False))
    sa, sb = sids or (p["A"], p["B"])
    out = []
    pairs = ((sa, ends[0]), (sb, ends[-1]))
    # (rest_on: a kind whose active pose bears on one lip only, e.g. "A"; another pose's lips: both)
    for sid, b in [x for x, k in zip(pairs, "AB") if sids or k in p.get("rest_on", "AB")]:
        R = S[sid]
        o = min(F.edge(b, True), F.edge(R, True)) - max(F.edge(b, False), F.edge(R, False))
        # a deck keyed into A's face rests in A's wall: its end is below A's roof, inside A
        # (a ramp's end box rises along it: its contact is the end nearest the lip's height)
        top_contact = min(b.y1, b.y0 + 0.85)
        out.append(o >= 0.5 - 1e-6 and b.y0 <= R.h + 0.01 and top_contact <= R.h + 0.35)
    return all(out)


def main():
    kinds = SP.load_kinds()
    print(f"kinds: {sorted(kinds)}")
    for name, kind in sorted(kinds.items()):
        fxs = kind.fixtures()
        check(f"{name}: has fixtures", len(fxs) > 0)
        for label, fx, _ in fxs:
            ps = kind.fit(fx.ctx, fx.i, fx.j)
            check(f"{label}: fits", len(ps) > 0, str(dict(sorted(SP.REJECT.items()))))
            lo_h = min(L.h for L in fx.c.lots)
            for p in ps:
                tag = f"{label} [{p['variant']}]"
                masses = fx.ctx.g.masses
                if p["variant"] != "rise" and not p.get("on_piers"):
                    check(f"{tag}: housed inside mass", all(SP.inside_mass(b, masses) for b in p["housed"]
                                                             if p.get("hinge") != "lip"), str(p["housed"]))
                if p.get("wall_pose"):
                    # a wall (the Flip's plate): keyed into a solid face at both ends, not resting on lips
                    check(f"{tag}: wall pose keyed into both faces", all(SP.inside_mass(b, masses) for b in p["keyed"]))
                elif p.get("mount") == "face":
                    # a facade piece (the Shutters) hangs on a face, not across lips: every
                    # hinge and strut foot it lists is keyed into solid mass
                    check(f"{tag}: mounted on the face (hinges, strut feet in solid)", len(p["mounts"]) > 0
                          and all(SP.inside_mass(b, masses) for _, b in p["mounts"]), str(p["mounts"][:2]))
                else:
                    check(f"{tag}: active pose rests >= 0.5 m on both lips", rests(p, fx))
                if p.get("open_boxes"):
                    # an inactive pose that is a working structure (the Flip's stair), not housed: it rests
                    check(f"{tag}: open pose rests >= 0.5 m on both its lips", rests(p, fx, p["open_boxes"], p["open_rests"]))
                check(f"{tag}: nothing below the street", all(b.y0 >= lo_h - 10.0 for b in p["active_boxes"] + p["housed"] + p.get("open_boxes", []))
                      and all(b.y0 >= lo_h - 30.01 for b in p["housings"]))
                need = max(10.0, 0.6 * p["v_lineup"])
                check(f"{tag}: flag lead >= max(10 m, 0.6 s x v)", p["lead"] >= need - 0.01, f"{p['lead']:.1f} < {need:.1f}")
                check(f"{tag}: three poses, active != arrival", all(set(m["poses"]) == {"0", "1", "2"} for m in p["morphs"])
                      and p["active"] != p["arrival"], f"{p['active']} vs {p['arrival']}")
                check(f"{tag}: poses clear of other lines", SP._clear_of(p, fx.others))
                check(f"{tag}: the line-up flag carries the gear", p["wps"][0][3].get("gear") is not None)
                # a kind's own checks: kind.checks(p, fx) -> [(name, ok)] or [(name, ok, info)]
                for item in (kind.checks(p, fx) if hasattr(kind, "checks") else []):
                    nm, ok, info = (tuple(item) + ("",))[:3]
                    check(f"{tag}: {nm}", ok, info)
                print(f"  ok   {tag}: active {p['active']} arrival {p['arrival']} moment {p['moment']} lead {p['lead']:.1f} "
                      f"save {p['t_save']:.2f}s")
    # module specs (docs/GEAR_BEATS.md "Module API"): every registered spec and a two-kind chain
    import modules as M
    M.load_specs()
    names = sorted(M.SPECS) + ["chain:reach_flat+jaws_flat", "chain:fulcrum_seesaw+shutters_beat"]
    for name in names:
        sp = M.spec_of(name)
        lots = {x[0]: x for x in sp.lots}
        check(f"module {name}: lot names unique", len(lots) == len(sp.lots))
        over = [(a[0], b[0]) for ia, a in enumerate(sp.lots) for b in sp.lots[ia + 1:]
                if a[1] < b[2] - 1e-6 and b[1] < a[2] - 1e-6 and a[3] < b[4] - 1e-6 and b[3] < a[4] - 1e-6]
        check(f"module {name}: lots don't overlap", not over, str(over))
        for k, sub in enumerate(sp.subs):
            check(f"module {name}#{k}: entry, exit, slow lots exist",
                  all(x in lots for x in [sub["entry"], sub["exit"]] + sub["slow"]), str(sub))
            check(f"module {name}#{k}: arrival is a gear or None", sub.get("arrival") in (None, 0, 1, 2))
            check(f"module {name}#{k}: entry lot has 8 m+ of run-in", lots[sub["entry"]][2] - lots[sub["entry"]][1] >= 8.0)
            if k:
                check(f"module {name}#{k}: chained (exit of {k - 1} is entry of {k})", sp.subs[k - 1]["exit"] == sub["entry"])
    print(f"RAN {checks} CHECKS, {fails} FAILED  [setpieces]")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
