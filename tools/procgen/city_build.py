"""A city-first district (tools/procgen/city.py) built in 3D for the game, plus the bot's waypoints
for its routes.

    python3 -I tools/procgen/city_build.py 5      # data/maps/city_5.json, tests/city_5_routes.json

What gets built (owner: concrete for now; nothing floats; thick low fog; black windows only):
  buildings a route uses   plain concrete masses from the dark up to their roof, black window
                           grids on their faces; terraces as their own lower masses; an open
                           storey (passage) is a 4.5 m slot right through, the floors above
                           carried by the building on either side of it
  ledges                   0.6 m slabs on the face, corbels under them every 3.5 m; where a
                           stepped ledge steps up, a pier under the upper step is the face to climb
  catwalks                 0.4 m slabs on a beam, end to end between two faces (gear-only ones
                           exist only in their gear)
  wall-run walls           0.6 m slabs from the dark up, beside their gap (some gear-only)
  towers, filler           the approved kit (tools/procgen/arch.py): nobody runs on them
"""
import json
import math
import os
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/procgen"))
from map_kit import Map  # noqa: E402
import arch  # noqa: E402
import city as C  # noqa: E402

WARM = [1.0, 0.9, 0.76]
PASS_H = C.PASS_H   # an open storey's clear height
# BUILD_OUT=<dir> writes the map and its routes file there (<dir>/city_N.json,
# <dir>/city_N_routes.json) instead of data/maps and tests: scratch builds of shipped seeds never
# touch repo data (docs/GEAR_BEATS.md step 0).
BUILD_OUT = os.environ.get("BUILD_OUT") or None
ARCH_CAND = os.environ.get("BEZEL_ARCH_CAND") or None
if ARCH_CAND:
    import arch_candidates as CAND  # noqa: E402


def build(seed, gear_pieces=False, map_name=None):
    if os.environ.get("GB_STRIP_VARY"):
        import strips as _STR     # (each strip's connectors and lots from this city's seed: strips.py)
        _STR.SEED = seed
    # --no-bypass rebuilds a city as the owner first played it (City 24); otherwise the
    # generator's grown bypass routes are part of it (and of its waypoints file).
    c, g, start, goal, found, BR = C.make(seed, bypass="--no-bypass" not in sys.argv, pieces=gear_pieces)
    gear_pieces = gear_pieces and bool(getattr(c, "pieces", None))
    if not found:
        raise SystemExit(f"city {seed}: no route")
    S = c.surf
    live = [L for L in c.lots if L.kind == "building"]
    lo_h = min(L.h for L in live)
    deep = lo_h - 30.0
    kill_y = lo_h - 14.0
    # Gear Beats fixture strips (strips.py): the proxy crossings are not built (the fixtures are,
    # in their place); the kill plane and the street go under the fixtures' own
    strips_on = _strips(c, found)
    if strips_on:
        import strips as STR
        for sm in strips_on:
            off = sm.lots[sm.spec.entry].h - sm.spec.strip["E"][4]
            kw = min(P["kill"] for P in sm.spec.strip["parts"]) + off
            kill_y = min(kill_y, kw)
            deep = min(deep, kw - 16.0)
        for x in S:
            if getattr(x, "strip", False):
                x.kind = "gone"
    m = Map(map_name or f"city_{seed}", look="city", seed=seed)
    m.data["merge_solids"] = True
    m.data["kill_y"] = kill_y
    rng = random.Random(f"city:{seed}:build")
    art = random.Random(f"city:{seed}:art")   # the art pass draws from its own stream: every solid stays as it was
    cand_rng = random.Random(f"city:{seed}:cand:{'C_v3' if CAND.is_c_direction(ARCH_CAND) else ARCH_CAND}") if ARCH_CAND else None

    built = None    # while a route building is made: the masses really built, for its windows
    tone_of = {L.id: (CAND.pick_building_tone(ARCH_CAND, L, cand_rng) if ARCH_CAND else round(art.uniform(0.78, 1.12), 3)) for L in c.lots}   # each building its own concrete
    cur_tone = [1.0]

    # Gear Beats: openings cut through the masses (the Points' side door): a mass a hole crosses is
    # built as the pieces around it. No pieces, no holes: every mass as it was.
    # (and the Sump's shaft, its "voids": the roof and storeys over its plate stay open)
    holes = [pc["door"] for pc in (getattr(c, "pieces", None) or []) if gear_pieces and pc.get("door") is not None]
    holes += [b for pc in (getattr(c, "pieces", None) or []) if gear_pieces for b in pc.get("voids", ())]
    if any(getattr(s_, "cut", None) for s_ in c.surf):
        import setpieces as _SP   # (a module's door stub: module_surfs.py; pieces flag only)
        holes += [_SP.Box(s_.x0, s_.cut[0], s_.z0, s_.x1, s_.cut[1], s_.z1) for s_ in c.surf if getattr(s_, "cut", None)]

    def mass(x0, z0, x1, z1, y0, y1, band=-1):
        if x1 - x0 < 0.05 or z1 - z0 < 0.05 or y1 - y0 < 0.05:
            return
        for H in holes:
            if H.x0 < x1 and H.x1 > x0 and H.z0 < z1 and H.z1 > z0 and H.y0 < y1 and H.y1 > y0:
                hx0, hx1, hz0, hz1 = max(x0, H.x0), min(x1, H.x1), max(z0, H.z0), min(z1, H.z1)
                hy0, hy1 = max(y0, H.y0), min(y1, H.y1)
                mass(x0, z0, x1, z1, y0, hy0, band)                 # under the opening
                mass(x0, z0, x1, z1, hy1, y1, band)                 # over it (the lintel)
                mass(x0, z0, hx0, z1, hy0, hy1, band)               # beside it, along x
                mass(hx1, z0, x1, z1, hy0, hy1, band)
                mass(hx0, z0, hx1, hz0, hy0, hy1, band)             # beside it, along z
                mass(hx0, hz1, hx1, z1, hy0, hy1, band)
                return
        p = m.block(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), [x1 - x0, y1 - y0, z1 - z0], band=band)
        if band < 0:
            p["tone"] = cur_tone[0]
            if built is not None:
                built.append((x0, z0, x1, z1, y0, y1))

    # Each building its own window pattern (black only), from its zone: precast slots on the
    # facade buildings, ribbons on the terraces, punched or sparse on the rooftops.
    STYLES = {"punched": ([arch.BAY * 1.4, arch.FLOOR], [1.4, 1.5]), "slot": ([1.6, arch.FLOOR], [0.5, 2.3]),
              "ribbon": ([1.3, arch.FLOOR], [1.16, 1.05]), "sparse": ([3.9, arch.FLOOR * 1.5], [0.85, 1.7])}
    ZONE_STYLES = {"facades": ["slot", "slot", "punched"], "terraces": ["ribbon", "ribbon", "sparse"],
                   "rooftops": ["punched", "sparse", "slot"]}
    style_of = {L.id: art.choice(ZONE_STYLES.get(L.zone, ["punched"])) for L in c.lots}
    cand_style_of = {L.id: CAND.pick_window_style(ARCH_CAND, L.zone, cand_rng) for L in c.lots} if ARCH_CAND else None
    cur_style = ["punched"]
    cur_cand_style = [None]

    def windows(x0, z0, x1, z1, top, bottom):
        """Window grids on the four faces from bottom to 1.5 m under top."""
        hi = top - 1.5
        lo = max(bottom, hi - 30.0)
        if hi - lo < 3.0:
            return
        if ARCH_CAND and cur_cand_style[0] is not None:
            cell, win = cur_cand_style[0]
            lit_val = CAND.window_lit_ratio(ARCH_CAND, cand_rng)
        else:
            cell, win = STYLES[cur_style[0]]
            lit_val = 0.0
        for (cx, cz), yaw, L in (((((x0 + x1) / 2), z1), 0.0, x1 - x0), (((x0 + x1) / 2, z0), 180.0, x1 - x0),
                                 ((x1, (z0 + z1) / 2), 90.0, z1 - z0), ((x0, (z0 + z1) / 2), -90.0, z1 - z0)):
            if L < 4.0:
                continue
            m.add("windows", (cx, (lo + hi) / 2, cz), size=[round(L - 2.0, 2), round(hi - lo, 2)], rot=[0, yaw, 0],
                  cell=cell, win=win, lit=lit_val, seed=art.randrange(1 << 30))

    # The routes' waypoints first: a deck's columns keep clear of them, and so does all dressing.
    route_segs = []
    route_pts = []       # every metre along every route, (x, y, z): where the runner's body goes
    lines_w = [waypoints(c, g, start, p) for _, p in found]
    if gear_pieces:
        # Gear Beats: the fast line through the pieces is a route too, and every pose of every
        # piece is kept clear like one (the turned blocks and the dressing stay off them).
        lines_w.append(fast_waypoints(c, g, start))
        for pc in c.pieces:
            for b in pc["boxes"]["all"]:
                lines_w.append([[b.x0, b.y1, b.z0, {}], [b.x1, b.y1, b.z0, {}], [b.x1, b.y1, b.z1, {}], [b.x0, b.y1, b.z1, {}]])
    for wl in lines_w:
        route_segs += [((a[0], a[2]), (b[0], b[2])) for a, b in zip(wl, wl[1:])]
        for a, b in zip(wl, wl[1:]):
            n = max(1, int(math.dist(a[:3], b[:3])))
            route_pts += [(a[0] + (b[0] - a[0]) * k / n, min(a[1], b[1]), a[2] + (b[2] - a[2]) * k / n) for k in range(n + 1)]

    def seg_dist(q, a, b):
        ax, az = b[0] - a[0], b[1] - a[1]
        L2 = ax * ax + az * az or 1e-9
        u = max(0.0, min(1.0, ((q[0] - a[0]) * ax + (q[1] - a[1]) * az) / L2))
        return math.dist(q, (a[0] + ax * u, a[1] + az * u))

    def legacy_draws(x0, z0, x1, z1, top, bottom):
        """The draws the old lot-outline windows took from rng, replayed so every tower and filler
        after them comes out exactly as before (the route was verified on those)."""
        hi = top - 1.5
        if hi - max(bottom, hi - 30.0) < 3.0:
            return
        for L in (x1 - x0, x1 - x0, z1 - z0, z1 - z0):
            if L >= 4.0:
                rng.randrange(1 << 30)

    def windows_on(boxes):
        """Windows on the masses a building is really made of (not its lot's outline: a stepped
        building's windows would hang in the air over its terraces). Where two masses meet, the
        windows on the shared face sit inside the other mass, unseen."""
        for x0, z0, x1, z1, y0, y1 in boxes:
            windows(x0, z0, x1, z1, y1, max(y0 + (1.0 if y0 > deep + 0.1 else 0.0), lo_h - 6.0))

    # ---- off the grid: turned blocks away from the routes, a landmark by the goal ---------------
    angle_rng = random.Random(f"city:{seed}:angles")
    route_xz = [(x, z) for x, _, z in route_pts[::2]]

    def rect_clear(L, margin):
        """No route passes within margin m of lot L's footprint."""
        for x, z in route_xz:
            dx = max(L.x0 - x, 0.0, x - L.x1)
            dz = max(L.z0 - z, 0.0, z - L.z1)
            if dx * dx + dz * dz < margin * margin:
                return False
        return True

    # the landmark: the off-route block nearest the goal (within 70 m), far from the start
    cands = [L for L in c.lots if L.kind in ("filler", "tower") and not getattr(L, "wall_for", None)
             and min(L.x1 - L.x0, L.z1 - L.z0) >= 16.0 and rect_clear(L, 6.0)
             and math.hypot(L.cx - goal.cx, L.cz - goal.cz) < 70.0]
    # (the biggest plot near the goal: a drum 16 m+ across reads from across the city)
    landmark_id = max(cands, key=lambda L: min(L.x1 - L.x0, L.z1 - L.z0) - math.hypot(L.cx - goal.cx, L.cz - goal.cz) / 8.0).id if cands else None
    sky_h = max(L.h for L in c.lots)
    if ARCH_CAND and CAND.is_c_family(ARCH_CAND):
        CAND.init_context(ARCH_CAND, seed, c.lots, rect_clear, landmark_id=landmark_id)
        tone_of = {L.id: CAND.pick_building_tone(ARCH_CAND, L, cand_rng) for L in c.lots}
        cand_style_of = {L.id: CAND.pick_window_style(ARCH_CAND, L.zone, cand_rng, lot=L) for L in c.lots}
    bridge_anchor_lots = set()
    if ARCH_CAND and CAND.is_c_v4(ARCH_CAND):
        # Off-route lots that host a skybridge endpoint keep full footprint up to the bridge so zero catwalks float.
        for s in S:
            if s.kind == "bridge":
                for L in c.lots:
                    if L.kind in ("filler", "tower") and not getattr(L, "wall_for", None):
                        dx = max(L.x0 - s.x1, s.x0 - L.x1, 0.0)
                        dz = max(L.z0 - s.z1, s.z0 - L.z1, 0.0)
                        if dx <= 0.8 and dz <= 0.8:
                            bridge_anchor_lots.add(L.id)

    # ---- buildings ----------------------------------------------------------------------------
    pieces = {}
    for s in S:
        if s.bld is not None:
            pieces.setdefault(s.bld, []).append(s)
    for L in c.lots:
        w, d = L.x1 - L.x0, L.z1 - L.z0
        cur_tone[0], cur_style[0] = tone_of[L.id], style_of[L.id]
        if ARCH_CAND:
            cur_cand_style[0] = cand_style_of[L.id]
        if L.kind == "tower" and getattr(L, "wall_for", None):
            # A wall-run's wall: plain, so its face is flat to run (no fins, no crown on faces).
            mass(L.x0, L.z0, L.x1, L.z1, deep, L.h)
            legacy_draws(L.x0, L.z0, L.x1, L.z1, L.h, lo_h - 6.0)
            windows(L.x0, L.z0, L.x1, L.z1, L.h, lo_h - 6.0)
            if ARCH_CAND:
                CAND.dress_wall_tower_crown(ARCH_CAND, m, L, cur_tone[0], cand_rng, route_pts=route_pts)
            continue
        if L.kind in ("filler", "tower"):
            top = L.h if L.kind == "tower" else lo_h - 8.0
            kind = rng.choice(["slab", "bastion", "eggcrate"])
            if L.id == landmark_id:
                # The landmark by the goal: a drum far over everything, its crown lit warm like
                # the goal lamp, so the finish can be read from the start (owner 2026-11-18).
                top = sky_h + 45.0
                r = min(w, d) - 0.4
                if ARCH_CAND:
                    ltop = CAND.build_tower(ARCH_CAND, m, L.cx, L.cz, 0.0, w - 0.4, d - 0.4, deep, top - deep,
                                            cand_rng, cur_tone[0], is_tower=True, is_landmark=True)
                    m.lamp((L.cx, ltop + 1.4, L.cz), (r * 0.5, 0.4, r * 0.5), color=WARM, light=6.0)
                else:
                    arch.drum(m, L.cx, L.cz, 0.0, r, r, deep, top - deep, rng)
                    m.lamp((L.cx, top + 1.4, L.cz), (r * 0.5, 0.4, r * 0.5), color=WARM, light=6.0)
                continue
            # Off the routes, the blocks turn off the grid (owner: "it's a grid"): 8-25 deg,
            # shrunk to stand inside their own plot. A block next to a route stays square: its
            # face may be what stops a runner who overshoots a landing.
            yaw, bw, bd = 0.0, w - 0.4, d - 0.4
            is_clear_off = rect_clear(L, 7.0)
            if is_clear_off and min(w, d) >= 8.0:
                yaw = angle_rng.choice([-1, 1]) * angle_rng.uniform(8.0, 25.0)
                cs, sn = math.cos(math.radians(abs(yaw))), math.sin(math.radians(abs(yaw)))
                k = min(bw / (bw * cs + bd * sn), bd / (bw * sn + bd * cs))
                bw, bd = bw * k, bd * k
            if ARCH_CAND and CAND.is_c_v4(ARCH_CAND) and L.id in bridge_anchor_lots:
                # Grounded full-footprint bridge anchor + inset sculptural crown (zero floating catwalk endpoints)
                mass(L.x0, L.z0, L.x1, L.z1, deep, max(L.h, top))
                windows(L.x0, L.z0, L.x1, L.z1, max(L.h, top), lo_h - 6.0)
                CAND.dress_wall_tower_crown(ARCH_CAND, m, L, cur_tone[0], cand_rng, route_pts=route_pts)
                continue
            if ARCH_CAND:
                ctop = CAND.adjust_offroute_top(ARCH_CAND, top, lo_h, is_tower=(L.kind == "tower"),
                                                is_clear=is_clear_off, rng=cand_rng)
                CAND.build_tower(ARCH_CAND, m, L.cx, L.cz, yaw, bw, bd, deep, max(8.0, ctop - deep),
                                 cand_rng, cur_tone[0], is_tower=(L.kind == "tower"), is_landmark=False,
                                 lot_id=L.id, is_clear=is_clear_off, lo_h=lo_h)
                continue
            n0 = len(m.data["pieces"])
            arch.TYPES[kind](m, L.cx, L.cz, yaw, bw, bd, deep, top - deep, rng)
            for q in m.data["pieces"][n0:]:
                if q["kind"] == "block":
                    q["tone"] = cur_tone[0]
            if L.kind == "tower":
                if yaw:
                    # the roof clutter keeps to the square inside the turned roof (nothing hangs off it)
                    q_ = min(bw, bd) * 0.6
                    arch.roofscape(m, L.cx, L.cz, q_, q_, top, art)
                else:
                    arch.roofscape(m, L.cx, L.cz, w - 0.4, d - 0.4, top, art)
            continue
        built = []
        mine = pieces.get(L.id, [])
        deck = next((s for s in mine if s.kind == "deck"), None)
        if deck is not None:
            # An open deck: the floor (from the dark), corner columns, a PASS_H storey open on
            # every side, the floors above; terraces as their own masses; windows only on the
            # solid parts (none across the opening).
            top = L.h
            mass(deck.x0, deck.z0, deck.x1, deck.z1, deep, deck.h, band=deck.band)
            mass(deck.x0, deck.z0, deck.x1, deck.z1, deck.h + PASS_H, top)
            for cx, cz in ((deck.x0, deck.z0), (deck.x1 - 0.9, deck.z0), (deck.x0, deck.z1 - 0.9), (deck.x1 - 0.9, deck.z1 - 0.9)):
                if all(seg_dist((cx + 0.45, cz + 0.45), a, b) > 2.0 for a, b in route_segs):
                    mass(cx, cz, cx + 0.9, cz + 0.9, deck.h, deck.h + PASS_H)
            for s in mine:
                if s.kind == "terrace":
                    mass(s.x0, s.z0, s.x1, s.z1, deep, s.h, band=s.band)
            legacy_draws(L.x0, L.z0, L.x1, L.z1, deck.h - 0.5, lo_h - 6.0)
            legacy_draws(L.x0, L.z0, L.x1, L.z1, top, deck.h + PASS_H + 1.0)
            windows_on(built)
            built = None
            continue
        passage = next((s for s in mine if s.kind == "passage"), None)
        for s in mine:
            if s.kind not in ("roof", "terrace"):
                continue
            if passage is None:
                mass(s.x0, s.z0, s.x1, s.z1, deep, s.h, band=s.band)
                continue
            # Cut the open storey out: the rect minus the passage strip stands full height; over
            # the strip, the floor under it and the storeys above it.
            P = passage
            ix0, iz0, ix1, iz1 = max(s.x0, P.x0), max(s.z0, P.z0), min(s.x1, P.x1), min(s.z1, P.z1)
            if ix0 >= ix1 or iz0 >= iz1:
                mass(s.x0, s.z0, s.x1, s.z1, deep, s.h)
                continue
            if P.x1 - P.x0 >= P.z1 - P.z0:     # the passage runs along x: strips beside it in z
                mass(s.x0, s.z0, s.x1, iz0, deep, s.h)
                mass(s.x0, iz1, s.x1, s.z1, deep, s.h)
            else:
                mass(s.x0, s.z0, ix0, s.z1, deep, s.h)
                mass(ix1, s.z0, s.x1, s.z1, deep, s.h)
            mass(ix0, iz0, ix1, iz1, deep, P.h)
            ph = getattr(P, "slot_h", PASS_H)     # (a module's passage keeps its own clear height: the Sump's mouth)
            if s.h > P.h + ph + 0.6:
                mass(ix0, iz0, ix1, iz1, P.h + ph, s.h)
        if not any(s.band >= 1 for s in mine if s.kind == "roof"):
            legacy_draws(L.x0, L.z0, L.x1, L.z1, L.h, lo_h - 6.0)
        windows_on(built)       # (a gear-only mass has none: they'd float when it goes)
        built = None

    # ---- ledges, piers, catwalks, walls --------------------------------------------------------
    ledges = [s for s in S if s.kind == "ledge"]      # (unused facade ledges are kind "gone": not built)
    for s in ledges:
        mass(s.x0, s.z0, s.x1, s.z1, s.h - 0.6, s.h, band=s.band)
        if ARCH_CAND:
            CAND.build_ledge_supports(ARCH_CAND, m, mass, s, cur_tone[0])
            continue
        ax, sg = s.face
        along_x = ax == "z"         # a ledge on a z face runs along x
        a0, a1 = (s.x0, s.x1) if along_x else (s.z0, s.z1)
        k = a0 + 1.0
        while k < a1 - 0.5:          # corbels under it, into the wall
            if along_x:
                mass(k - 0.18, s.z0, k + 0.18, s.z1, s.h - 1.8, s.h - 0.6, band=s.band)
            else:
                mass(s.x0, k - 0.18, s.x1, k + 0.18, s.h - 1.8, s.h - 0.6, band=s.band)
            k += 3.5
    for A in ledges:                # piers: where a stepped ledge steps up at a seam
        for B in ledges:
            if A is B or A.bld != B.bld or A.face != B.face or B.h - A.h < 0.3:
                continue
            along_x = A.face[0] == "z"
            if along_x:
                if abs(A.x1 - B.x0) < 0.05:
                    mass(B.x0, B.z0, B.x0 + 1.0, B.z1, A.h - 0.6, B.h - 0.6, band=B.band)
                elif abs(B.x1 - A.x0) < 0.05:
                    mass(B.x1 - 1.0, B.z0, B.x1, B.z1, A.h - 0.6, B.h - 0.6, band=B.band)
            else:
                if abs(A.z1 - B.z0) < 0.05:
                    mass(B.x0, B.z0, B.x1, B.z0 + 1.0, A.h - 0.6, B.h - 0.6, band=B.band)
                elif abs(B.z1 - A.z0) < 0.05:
                    mass(B.x0, B.z1 - 1.0, B.x1, B.z1, A.h - 0.6, B.h - 0.6, band=B.band)
    for s in S:
        if s.kind == "bridge":
            mass(s.x0, s.z0, s.x1, s.z1, s.h - 0.4, s.h, band=s.band)
            if ARCH_CAND:
                CAND.build_bridge_supports(ARCH_CAND, m, mass, s)
            elif s.x1 - s.x0 > s.z1 - s.z0:
                mass(s.x0, s.cz - 0.25, s.x1, s.cz + 0.25, s.h - 1.2, s.h - 0.4, band=s.band)
            else:
                mass(s.cx - 0.25, s.z0, s.cx + 0.25, s.z1, s.h - 1.2, s.h - 0.4, band=s.band)
    for W in getattr(c, "walls", []):
        mass(W.x0, W.z0, W.x1, W.z1, deep, W.h, band=W.band)

    # ---- start, goal, light, fog ---------------------------------------------------------------
    path = found[0][1]
    first = path[0][0]
    t0 = S[start.id].clamp(*first["t"])
    corners = [(start.x0 + 1.0, start.z0 + 1.0), (start.x1 - 1.0, start.z0 + 1.0), (start.x0 + 1.0, start.z1 - 1.0), (start.x1 - 1.0, start.z1 - 1.0)]
    sp = max(corners, key=lambda q: math.dist(q, t0))
    yaw = math.degrees(math.atan2(-(t0[0] - sp[0]), -(t0[1] - sp[1])))
    m.spawn((sp[0], start.h + 0.05, sp[1]), yaw=round(yaw, 1))
    # The art pass, kept off the routes and off the spawn's first look down the line.
    wl0 = waypoints(c, g, start, path)
    look = [((sp[0], sp[1]), (wl0[1][0], wl0[1][2]))]
    dress(m, c, S, found, route_pts, route_segs + look, seg_dist, lo_h, deep, tone_of, art, cand_rng=cand_rng)
    m.trigger("start", (sp[0], start.h, sp[1]), (8, 4, 8), name="start")
    m.trigger("goal", (goal.cx, goal.h, goal.cz), (6, 4, 6), name="goal")
    m.add("cyl", (goal.cx, goal.h + 1.6, goal.cz), radius=0.18, height=3.2, rot=[0, 0, 0], band=-1, surface="concrete")
    m.lamp((goal.cx, goal.h + 3.3, goal.cz), (0.5, 0.25, 0.5), color=WARM, light=2.4)
    # Moody but readable: a low raking moon, lifted shadows (no crushed black roofs), the haze
    # pooled thick under the rooftops, and the city's megastructures out in it.
    m.data["atmos"] = {"fog_floor": lo_h - 5.0, "fog_floor_density": 0.03, "fog": 1.45, "scatter": 0.12, "ambient": 0.85,
                       "moon": 0.72, "moon_dir": [-30.0, -62.0], "shadow_dist": 90.0, "ramp_hi": 0.66, "ramp_gamma": 1.25,
                       "city_glow": 0.9, "city_col": [0.6, 0.33, 0.15], "sky_fog": 0.6}
    hi_h = max(L.h for L in live)
    m.data["backdrop"] = {"rect": [min(L.x0 for L in c.lots) - 6, min(L.z0 for L in c.lots) - 6, max(L.x1 for L in c.lots) + 6,
                                   max(L.z1 for L in c.lots) + 6], "seed": seed, "structures": 170, "root_y": round(deep - 60.0, 1),
                          "near_lo": round(lo_h - 18.0, 1), "near_hi": round(lo_h + (hi_h - lo_h) * 0.8, 1), "margin": 560.0, "clear": 60.0, "haze_floor": round(lo_h - 5.0, 1)}
    # Owner: "at the bottom of the buildings a black foggy abyss": a pale mist band at the fog
    # floor, black under it (the concrete, dressing and backdrop do their own fog for this).
    abyss = [round(lo_h - 5.0, 1), 38.0]
    m.data["concrete"] = {"panels": 1.0, "panel_size": [3.2, arch.FLOOR], "abyss": abyss}
    m.data["backdrop"]["abyss"] = abyss
    m.data["stencils"] = False      # owner: no text, signs or lettering
    if ARCH_CAND:
        CAND.apply_map_style(ARCH_CAND, m, lo_h)
    if gear_pieces:
        # Gear Beats (tools/procgen/setpieces.py): the morphs, city + mid-move rules, the chain's
        # flow bonus off (speed stays what the planner modelled), housings as plain masses.
        m.data["gear_rules"] = "city+midmove"
        # The flow cap (demo B's, the Shift Gym's: a gear's top speed is its band's top) only in a
        # Still piece's window (flow_band_cap_zones: the Sump pays only with it). City-wide it cost
        # 8102's Reach two thirds of its saving (1.04 -> 0.35 s): a Rush -> Drift shift became a real
        # clamp to 14 m/s. CITY_FLOW_CAP=1 turns it on city-wide instead (for comparison).
        zones = []
        for pc in c.pieces:
            # a self-contained module's run-in (setpieces._module_lineup, cond "cap"): the run speed
            # held to its arrival gear's top from the conditioning waypoint to the line-up
            cw = [w for w in pc["wps"] if w[3].get("cond") == "cap"]
            if cw:
                lu = next(w for w in pc["wps"] if "cond" not in w[3])
                pts = cw + [lu]
                xs, ys, zs = [w[0] for w in pts], [w[1] for w in pts], [w[2] for w in pts]
                zones.append([round(min(xs) - 3.0, 2), round(min(ys) - 2.0, 2), round(min(zs) - 3.0, 2),
                              round(max(xs) + 3.0, 2), round(max(ys) + 4.0, 2), round(max(zs) + 3.0, 2)])
            if pc["active"] == 0:
                xs = [w[0] for w in pc["wps"]]
                ys = [w[1] for w in pc["wps"]]
                zs = [w[2] for w in pc["wps"]]
                zones.append([round(min(xs) - 3.0, 2), round(min(ys) - 8.0, 2), round(min(zs) - 3.0, 2),
                              round(max(xs) + 3.0, 2), round(max(ys) + 6.0, 2), round(max(zs) + 3.0, 2)])
        m.data["gear_config"] = {"morphs": [mo for pc in c.pieces for mo in pc["morphs"]], "chain_flow": 0.0,
                                 "flow_band_cap": os.environ.get("CITY_FLOW_CAP") == "1", "flow_band_cap_zones": zones}
        for pc in c.pieces:
            for b in pc["housings"]:
                mass(b.x0, b.z0, b.x1, b.z1, b.y0, b.y1)
            for b in pc.get("tracks", ()):
                # (dressing only: floor tracks under sliding panels, no collision)
                m.deco(((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, (b.z0 + b.z1) / 2), [b.x1 - b.x0, max(b.y1 - b.y0, 0.02), b.z1 - b.z0], tone=0.6)
    if strips_on:
        # the fixtures, turned and moved onto their strips; their morphs and cap zones; the rules
        k0 = 0
        c.strip_emit = {}
        morphs, zones = [], []
        for sm in strips_on:
            em = STR.emit(sm, sm.lots[sm.spec.entry].h, deep, k0)
            c.strip_emit[sm.id] = em
            k0 += len(em["metas"])
            for q in em["pieces"]:
                kw_ = {k: v for k, v in q.items() if k not in ("id", "kind", "pos")}
                m.add(q["kind"], q["pos"], **kw_)
            morphs += em["morphs"]
            zones += em["zones"]
        m.data["gear_rules"] = "city+midmove"
        m.data["gear_config"] = {"morphs": morphs, "chain_flow": 0.0, "flow_band_cap": False, "flow_band_cap_zones": zones}
    out = m.save(BUILD_OUT)

    # ---- the bot's waypoints -------------------------------------------------------------------
    routes = {"_meta": {"auto_up": True, "source": "city.py", "times": [round(t, 1) for t, _ in found]}}
    if strips_on:
        metas = [mt for sm in strips_on for mt in c.strip_emit[sm.id]["metas"]]
        routes["_meta"]["pieces"] = metas
        routes["_meta"]["strips"] = [sm.spec.name for sm in strips_on]
        # (how many of the map's last pieces are the strips': blend_strips.strip_tail reads it, as
        # the run-in a strip keeps depends on the seed it was built with)
        routes["_meta"]["strip_tail"] = sum(1 for sm in strips_on for q in c.strip_emit[sm.id]["pieces"])
        routes["r1"] = strip_waypoints(c, g, start, found[0][1], lambda k: "fast")
        routes["r_safe"] = strip_waypoints(c, g, start, found[0][1], lambda k: "safe")
        for mt in metas:
            routes[f"r1_no{mt['k']}"] = strip_waypoints(c, g, start, found[0][1], lambda k, j=mt["k"]: "safe" if k == j else "fast")
        for k, (t, p) in enumerate(found[1:]):
            routes[f"r{k + 2}"] = strip_waypoints(c, g, start, p, lambda k: "safe")
    elif gear_pieces:
        # r1: the fast line through the pieces; r_safe: the old main line (or the way round a
        # piece that took a bridge's place), untagged; the alternatives as they were.
        import setpieces
        routes["_meta"]["pieces"] = [setpieces.plan_json(pc) for pc in c.pieces]
        routes["_meta"]["times"] = [round(c.t_fast, 1)] + [round(t, 1) for t, _ in found]
        routes["r1"] = fast_waypoints(c, g, start)
        routes["r_safe"] = waypoints(c, g, start, found[0][1])
        for pc in c.pieces:
            routes[f"r1_no{pc['k']}"] = fast_waypoints(c, g, start, skip=pc["k"])
        # a piece whose safe line needs its arrival gear held (the Points: through the side door in
        # Drift; in Rush its panel shuts it): the old way's waypoints on its storey carry the gear,
        # and the one after them (out through the door)
        for pc in c.pieces:
            if pc.get("safe_hold") is None:
                continue
            P = S[pc["A"]]
            for rn in ("r_safe", f"r1_no{pc['k']}"):
                W = routes[rn]
                on = [i for i, w in enumerate(W) if P.x0 - 0.1 <= w[0] <= P.x1 + 0.1 and P.z0 - 0.1 <= w[2] <= P.z1 + 0.1
                      and abs(w[1] - P.h) < 0.3 and "piece" not in w[3]]
                for i in on + ([on[-1] + 1] if on and on[-1] + 1 < len(W) else []):
                    W[i][3]["gear"] = pc["safe_hold"]
        for k, (t, p) in enumerate(found[1:]):
            routes[f"r{k + 2}"] = waypoints(c, g, start, p)
    else:
        for k, (t, p) in enumerate(found):
            routes[f"r{k + 1}"] = waypoints(c, g, start, p)
    (pathlib.Path(BUILD_OUT) if BUILD_OUT else ROOT / "tests").joinpath(f"{m.name}_routes.json").write_text(json.dumps(routes))
    n_pieces = len(m.data["pieces"])
    print(f"wrote {out}: {n_pieces} pieces; routes {[round(t, 1) for t, _ in found]}")
    return c, g, start, goal, found


def dress(m, c, S, found, route_pts, route_segs, seg_dist, lo_h, deep, tone_of, rng, cand_rng=None):
    """The art pass (owner: "make everything actually look good, not just blocky buildings").
    Everything here is Map.deco: looked at, never touched (no collision), so no surface a route
    uses changes. And it keeps away from where the runner's body goes anyway:
      faces        a building's face is dressed (plinth, then ribs, fins or string courses by its
                   zone) only up to 4.5 m under any route point within 5 m of that face, 4 m
                   under any surface the building hosts (6 m under a ledge on that face), and
                   0.5 m under its roof; a wall-run's wall is never dressed
      roofs        furniture (tanks on legs, plant rooms, vents, condensers, masts) on roofs that
                   are there in every gear, 4.5 m clear of every route segment and of any lower
                   piece of the same building (a terrace, a deck) it would overhang
      lips         every landable surface a route uses (in every gear) gets a lighter coping strip
                   along its edges, flush with its top: the runner reads where the roof ends
    """
    fog = lo_h - 5.0
    foot = fog - 3.0          # under this the haze hides everything
    used = set()
    for _, path in found:
        for e, vt, fr in path:
            used.update((fr, e["to"]))
    hosted = {}
    for s in S:
        if s.bld is not None and s.kind not in ("gone", "roof", "tower"):
            hosted.setdefault(s.bld, []).append(s)

    def faces(L):
        """(axis, sign, fixed coordinate, a0, a1): x faces run along z, z faces along x."""
        return [("x", -1, L.x0, L.z0, L.z1), ("x", 1, L.x1, L.z0, L.z1), ("z", -1, L.z0, L.x0, L.x1), ("z", 1, L.z1, L.x0, L.x1)]

    def face_box(ax, sg, f, a0, a1, y0, y1, out, tone, inset=0.0):
        """A box on a face: from the face plane out by `out`, along a0..a1, y0..y1."""
        if a1 - a0 < 0.05 or y1 - y0 < 0.05 or out <= 0:
            return
        o = f + sg * (out / 2 - inset)
        if ax == "x":
            m.deco((o, (y0 + y1) / 2, (a0 + a1) / 2), [out, y1 - y0, a1 - a0], tone=tone)
        else:
            m.deco(((a0 + a1) / 2, (y0 + y1) / 2, o), [a1 - a0, y1 - y0, out], tone=tone)

    def face_top(L, ax, sg, f, a0, a1):
        top = L.h - 0.5
        for s in hosted.get(L.id, []):
            if s.kind == "ledge":
                if s.face == ({"x": "x", "z": "z"}[ax], sg) or s.face[0] == ax:
                    top = min(top, s.h - 6.0)
            else:
                top = min(top, s.h - 4.0)
        for (px, py, pz) in route_pts:
            u, v = (pz, px) if ax == "x" else (px, pz)      # u along the face, v across it
            if a0 - 5.0 <= u <= a1 + 5.0 and abs(v - f) <= 5.0:
                top = min(top, py - 4.5)
        return top

    # ---- faces --------------------------------------------------------------------------------
    STYLE = {"facades": ["fins", "ribs"], "terraces": ["bands", "ribs"], "rooftops": ["ribs", "bands", "plain"]}
    for L in c.lots:
        if L.kind != "building":
            continue
        tone = tone_of[L.id]
        style = rng.choice(STYLE.get(L.zone, ["ribs"]))
        for ax, sg, f, a0, a1 in faces(L):
            top = face_top(L, ax, sg, f, a0, a1)
            if top - fog < 1.5 or a1 - a0 < 4.0:
                continue
            if ARCH_CAND:
                CAND.dress_face(ARCH_CAND, ax, sg, f, a0, a1, fog, foot, top, tone, face_box, cand_rng, lot_id=L.id)
                continue
            # The plinth: a darker, heavier skirt with a capping course, out of the haze.
            pt = min(top, fog + rng.uniform(2.0, 4.0))
            face_box(ax, sg, f, a0 - 0.6, a1 + 0.6, foot, pt, 0.6, tone * 0.72)
            face_box(ax, sg, f, a0 - 0.75, a1 + 0.75, pt - 0.3, pt, 0.8, tone * 0.9)
            if top - pt < 2.0:
                continue
            span = a1 - a0
            if style == "ribs":       # pilasters every ~4 m, a cornice where they stop
                n = max(2, int(span / 4.0))
                for k in range(n + 1):
                    u = a0 + 0.4 + (span - 0.8) * k / n
                    face_box(ax, sg, f, u - 0.3, u + 0.3, pt, top - 0.6, 0.38, tone * 0.95)
                face_box(ax, sg, f, a0 - 0.2, a1 + 0.2, top - 0.6, top, 0.55, tone * 1.05)
            elif style == "fins":     # thin deep precast fins at the window rhythm
                n = max(2, int(span / 2.66))
                for k in range(n + 1):
                    u = a0 + 0.3 + (span - 0.6) * k / n
                    face_box(ax, sg, f, u - 0.11, u + 0.11, pt, top, 0.75, tone * 1.02)
            elif style == "bands":    # a string course every storey
                y = pt + 3.4
                while y < top - 0.2:
                    face_box(ax, sg, f, a0 - 0.15, a1 + 0.15, y - 0.28, y, 0.35, tone * 1.04)
                    y += 3.4
            else:                     # plain: one deep cornice, the rest the precast panels
                face_box(ax, sg, f, a0 - 0.3, a1 + 0.3, top - 0.9, top, 0.7, tone * 0.98)

    # ---- roofs --------------------------------------------------------------------------------
    for s in S:
        if s.kind != "roof" or s.band >= 1 or s.bld is None:
            continue
        L = c.lots[s.bld]
        w, d = s.x1 - s.x0, s.z1 - s.z0
        if w < 7.0 or d < 7.0:
            continue
        lower = [q for q in hosted.get(s.bld, []) if q.h < s.h - 0.1]
        above = [q for q in S if q is not s and q.kind != "gone" and s.h - 0.5 < q.h < s.h + 16.0]

        def clear(px, pz, r):
            if px - r < s.x0 + 1.0 or px + r > s.x1 - 1.0 or pz - r < s.z0 + 1.0 or pz + r > s.z1 - 1.0:
                return False
            if any(seg_dist((px, pz), a, b) < 4.5 + r for a, b in route_segs):
                return False
            for q in lower + above:          # nothing overhanging a lower part or under another surface
                if q.x0 - r < px < q.x1 + r and q.z0 - r < pz < q.z1 + r:
                    return False
            return True

        tone = tone_of[s.bld]
        if ARCH_CAND:
            CAND.populate_roof(ARCH_CAND, m, s.x0, s.z0, s.x1, s.z1, s.h, clear, tone, cand_rng)
            continue
        n = 1 + int(w * d / 260.0)
        placed = []
        menu = ["tank", "plant", "vents", "hvac", "hvac", "mast", "tank", "vents"]
        rng.shuffle(menu)
        for kind in menu[:min(n + 1, len(menu))]:
            for _ in range(14):
                r0 = 2.9 if kind in ("plant", "tank") else 1.7
                px, pz = rng.uniform(s.x0 + r0, s.x1 - r0), rng.uniform(s.z0 + r0, s.z1 - r0)
                if not clear(px, pz, r0) or any(math.dist((px, pz), q) < r0 + qr + 0.8 for q, qr in placed):
                    continue
                fn = arch.ROOF_ITEMS[kind]
                kw = {"yaw": rng.choice([0.0, 90.0])} if kind in ("plant", "hvac") else {}
                fn(m, px, s.h, pz, rng, tone=tone * (1.0 if kind == "plant" else 0.9), **kw)
                placed.append(((px, pz), r0))
                break

    # ---- lips ---------------------------------------------------------------------------------
    for i in used:
        s = S[i]
        if s.band >= 1 or s.kind not in ("roof", "terrace", "ledge", "deck", "bridge"):
            continue
        y0, y1 = s.h - 0.32, s.h + 0.012
        t = 1.3
        m.deco(((s.x0 + s.x1) / 2, (y0 + y1) / 2, s.z0 + 0.13), [s.x1 - s.x0 + 0.04, y1 - y0, 0.3], tone=t)
        m.deco(((s.x0 + s.x1) / 2, (y0 + y1) / 2, s.z1 - 0.13), [s.x1 - s.x0 + 0.04, y1 - y0, 0.3], tone=t)
        m.deco((s.x0 + 0.13, (y0 + y1) / 2, (s.z0 + s.z1) / 2), [0.3, y1 - y0, s.z1 - s.z0 - 0.5], tone=t)
        m.deco((s.x1 - 0.13, (y0 + y1) / 2, (s.z0 + s.z1) / 2), [0.3, y1 - y0, s.z1 - s.z0 - 0.5], tone=t)


def fast_waypoints(c, g, start, skip=None):
    """The Gear Beats fast line (c.fast): the old main line's moves, each piece's own waypoints
    in place of its stretch (line-up, across, off), carrying on from where the piece puts you.
    skip=k: the same line with piece k's stretch run the old way (route r1_no<k>)."""
    W = []
    fast = c.fast
    if skip is not None:
        import setpieces
        fast = setpieces.fast_segments(start, c.main_line, c.main_stops, [p for p in c.pieces if p["k"] != skip])
    for seg in fast:
        if seg[0] == "piece":
            pw = [list(w[:3]) + [dict(w[3])] for w in c.pieces[seg[1]]["wps"]]
            n = c.pieces[seg[1]].get("n")
            # a module's conditioning point behind where the line already is (the move onto the
            # entry lot lands further on than its stop): the bot would turn back for it. Its gear
            # goes on the last point instead.
            while pw and W and n and pw[0][3].get("cond") and \
                    (pw[0][0] - W[-1][0]) * n[0] + (pw[0][2] - W[-1][2]) * n[1] < 1.0:
                f = pw.pop(0)[3]
                if "gear" in f:
                    W[-1][3]["gear"] = f["gear"]
            # (and a run-in waypoint on the piece's floor AHEAD of the piece's first one, along its
            # travel: the bot would run past it and turn back, 8107's Sump module)
            while n and pw and len(W) > 1 and abs(W[-1][1] - pw[0][1]) < 0.6 and not ({"jump", "climb"} & set(W[-1][3])) \
                    and (W[-1][0] - pw[0][0]) * n[0] + (W[-1][2] - pw[0][2]) * n[1] > -0.5:
                W.pop()
            arr = c.pieces[seg[1]].get("arrival")
            t = next((i for i, w in enumerate(pw) if "piece" in w[3]), None)
            prev = (pw[t - 1] if t else (W[-1] if W else None)) if t is not None else None
            if n and prev is not None and arr is not None and c.pieces[seg[1]].get("mod") is not None \
                    and (pw[t][0] - prev[0]) * n[0] + (pw[t][2] - prev[2]) * n[1] > 12.0:
                # (a module's arrival gear held up to 6 m before the piece: the hold control locks
                # the gear the bot has when it turns for the piece's first tagged waypoint, and back
                # at the conditioning point the upshift isn't in yet; 8101 / 8111's Piston held Drift)
                pw.insert(t, [round(pw[t][0] - 6.0 * n[0], 2), pw[t][1], round(pw[t][2] - 6.0 * n[1], 2), {"gear": arr}])
            W += pw
        else:
            a, p, v, din, _, spawn = seg[1]
            W += waypoints(c, g, start, seg[2], state=None if spawn else (a, p, v, din), first=not W, fix=True)
    return W


def _strips(c, found):
    """The fixture strips (strips.py) the main line runs through, in route order."""
    mods = [m for m in getattr(c, "modules", []) if getattr(m.spec, "strip", None) is not None]
    if not mods or not found:
        return []
    S = c.surf
    order = []
    for e, _, _ in found[0][1]:
        x = S[e["to"]]
        if getattr(x, "strip", False) and x.module not in order:
            order.append(x.module)
    return [c.modules[i] for i in order]


def strip_waypoints(c, g, start, path, choose):
    """A route through fixture strips: the city's waypoints up to the landing on a strip's entry
    lot, the strip's own (strips.route: choose(k) -> "fast" | "safe" per piece k), then the city's
    again from the landing on its exit lot."""
    import strips as STR
    S = c.surf
    W, k0, state = [], 0, None
    for k, (e, _, _) in enumerate(path):
        x = S[e["to"]]
        if not getattr(x, "strip", False) or k < k0:
            continue
        W += waypoints(c, g, start, path[k0:k], state=state, first=not W, fix=bool(W)) if k > k0 or not W else []
        em = c.strip_emit[x.module]
        W += STR.route(em, lambda j, em=em: choose(em["metas"][j]["k"]))
        land = em["exit"][-1]
        Xs = S[path[k + 1][0]["to"]] if k + 1 < len(path) else None
        if Xs is None:
            return W
        state = (Xs.id, (land[0], land[2]), 13.0, tuple(c.modules[x.module].F.n))
        k0 = k + 2
    W += waypoints(c, g, start, path[k0:], state=state, first=not W, fix=bool(W))
    return W


def waypoints(c, g, start, path, state=None, first=True, fix=False):
    """Bot waypoints for a found route: the takeoff and landing of every move, flagged the way
    tests/lib/route_bot.gd drives (jump at a gap's lip, climb onto the top of a face, gear for any
    gear-only piece from its approach on)."""
    S = c.surf
    W = []
    a = start.id
    p = (start.cx, start.cz)

    def add(x, y, z, f=None):
        W.append([round(x, 2), round(y, 2), round(z, 2), f or {}])

    def band_of(e):
        b = e["band"]
        w = e.get("wall")
        if isinstance(w, tuple) and c.walls[w[1]].band >= 1:
            b = max(b, c.walls[w[1]].band)
        return b

    prev_n = None
    v = C.V_START
    if state is not None:
        # (a Gear Beats piece's exit: carry on from there; wall-run landings replayed right)
        a, p, v, prev_n = state
    if first:
        add(p[0], S[a].h, p[1])
    for e, _, fr in path:
        A, B = S[fr], S[e["to"]]
        # the planner's own replay of the move (C.follow): the takeoff on the line it chose, and
        # whether the runner turns onto it (a sideways approach counts: city 10, 1024)
        tp, lp, vt, turned, q, vl, _ = C.follow(S, g, fr, e, p, v, prev_n, spawn=state is None and len(W) == 1)
        q_land = q
        n = (lp[0] - tp[0], lp[1] - tp[1])
        nl = math.hypot(*n) or 1.0
        n = (n[0] / nl, n[1] / nl)
        b = band_of(e)
        gf = {"gear": b} if b >= 1 else {}
        here = {"gear": A.band} if A.band >= 1 else {}
        m = e["move"]
        # Line up first: a point 4 m back from the takeoff, square to the move (inside A), so the
        # runner meets the edge or face head on, not turning along it.
        if m != "walk" and (prev_n is None or turned):
            ahead = (tp[0] - p[0]) * n[0] + (tp[1] - p[1]) * n[1]     # run-up available before the takeoff
            k = max(0.0, min(8.0, ahead - 1.0))
            back = A.clamp(tp[0] - n[0] * k, tp[1] - n[1] * k)
            if math.dist(back, p) > 1.5:
                add(back[0], A.h, back[1], here)
        prev_n = C.heading(prev_n, e)
        # On a gear-only floor the takeoff keeps its gear; the shift to the next floor's gear
        # happens in the air (from the landing waypoint): shift early and the floor goes.
        tf = here if A.band >= 1 else gf
        if m in ("walk", "vault"):
            add(tp[0], A.h, tp[1], {**here, **gf})
            add(lp[0] + n[0] * 1.0, B.h, lp[1] + n[1] * 1.0, gf)
        elif m in ("jump", "dropjump"):
            add(tp[0], A.h, tp[1], {"jump": True, **tf})
            add(lp[0] + n[0] * 1.5, B.h, lp[1] + n[1] * 1.5, gf)
        elif m == "drop":
            add(tp[0], A.h, tp[1], tf)
            add(lp[0] + n[0] * 4.0, B.h, lp[1] + n[1] * 4.0, gf)
        elif m == "climb":
            add(tp[0] - n[0] * 0.5, A.h, tp[1] - n[1] * 0.5, here)
            add(lp[0] + n[0] * 0.8, B.h, lp[1] + n[1] * 0.8, {"climb": True, **gf})
        elif m == "wallrun":
            w = e["wall"]
            add(tp[0], A.h, tp[1], {"jump": True, **tf})
            if isinstance(w, tuple):
                Wl = c.walls[w[1]]
                side = (Wl.cx - tp[0], Wl.cz - tp[1])
            else:
                Lw = c.lots[w]
                side = (Lw.cx - tp[0], Lw.cz - tp[1])
            # On the wall's face itself (pure pursuit steers into it, as in the moves fixture),
            # measured from the face, not the takeoff: a takeoff 3.7 m off the face with points
            # 1.6 m across left the bot flying past the wall (city 10, 2026-11-18).
            nx, nz = -n[1], n[0]
            sgn = 1.0 if side[0] * nx + side[1] * nz > 0 else -1.0
            box = c.walls[w[1]] if isinstance(w, tuple) else c.lots[w]
            if abs(nx) > 0.5:          # the flight runs along z: the face is an x plane
                face = box.x0 if sgn * nx > 0 else box.x1
                off = (face - tp[0]) * nx
            else:
                face = box.z0 if sgn * nz > 0 else box.z1
                off = (face - tp[1]) * nz
            L = math.dist(tp, lp)
            k = 2.0
            while k < L - 1.0:
                q = (tp[0] + n[0] * k + nx * off, tp[1] + n[1] * k + nz * off)
                add(q[0], A.h + 0.8 + (B.h - A.h) * k / L, q[1], gf)
                k += 3.0
            add(lp[0] + n[0] * 2.0, B.h, lp[1] + n[1] * 2.0, gf)
        a, p, v = e["to"], q, vl      # where the runner really comes down (C.landing)
        if fix:
            p = q_land                # (pieces path only: the wall-run branch reuses q above)
    G = S[a]
    add(G.cx, G.h, G.cz)              # the goal trigger, in the middle of the last roof
    return W


if __name__ == "__main__":
    name_arg = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--name=")), None)
    for s in [int(a) for a in sys.argv[1:] if not a.startswith("--")] or [5]:
        build(s, gear_pieces="--pieces" in sys.argv, map_name=name_arg)
