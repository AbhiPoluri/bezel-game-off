"""Gate G2 drawings: each M2 district (qa/out/procgen/m2/seed_<n>.json) in plan and from the side,
with its structure scored by the score card's own graph measures (tools/score_card.py) on the
laid-out routes. Writes qa/out/procgen/m2/index.html.

    python3 -I tools/procgen/drawings.py
"""
import html
import importlib.util
import json
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
M2 = ROOT / "qa/out/procgen/m2"
spec = importlib.util.spec_from_file_location("score_card", ROOT / "tools/score_card.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)

INK, BONE, GRID, MUTED = "#0e0f11", "#e6e4de", "#2a2c30", "#8a8c90"
TIER = {"shared": "#e6e4de", "speed": "#8f55ff", "safe": "#7ee8dc", "bside": "#ffd21f"}


def structure(d):
    R = {k: {"done": True, "trace": [{"x": p[0], "y": p[1], "z": p[2]} for p in r["line"]]} for k, r in d["routes"].items()}
    g = sc.graph(R)
    times = sorted(r["secs"] for r in d["routes"].values())
    tiers = {r["tier"]: r["secs"] for r in sorted(d["routes"].values(), key=lambda r: -r["secs"])}
    fast = times[0]
    x0, x1, z0, z1, _, _ = bounds(d)
    fp = (x1 - x0, z1 - z0)
    rows = [
        ("Routes", len(R), len(R) >= 6, ">= 6"),
        ("Splits", g["splits"], g["splits"] >= 3, ">= 3"),
        ("Nesting", g["nesting"], g["nesting"] >= 2, ">= 2"),
        ("Rejoins", g["rejoins"], g["rejoins"] >= 2, ">= 2"),
        ("Over/under crossings", g["crossings"], g["crossings"] >= 1, ">= 1"),
        ("Height range (m)", g["height_range"], g["height_range"] >= 15, ">= 15"),
        ("Divergence at splits (deg, least)", g["divergence_min"], g["divergence_min"] >= 45, ">= 45"),
        ("Fastest route (s)", fast, 30 <= fast <= 55, "30-55"),
        ("Footprint (m)", f"{fp[0]:.0f} x {fp[1]:.0f}", max(fp) <= 155, "<= 155 a side"),
        ("Loop-backs (passes over itself)", d.get("loopbacks", 0), d.get("loopbacks", 0) >= 2, ">= 2"),
        ("Slowest over fastest", f"{(times[-1] / fast - 1) * 100:.0f}%", times[-1] <= fast * 1.6, "<= 60%"),
        ("Within 15% of the fastest", sum(1 for t in times[1:] if t <= fast * 1.15), sum(1 for t in times[1:] if t <= fast * 1.15) >= 2, ">= 2"),
    ]
    if "speed" in tiers and "safe" in tiers:
        gain = (tiers["safe"] - tiers["speed"]) / tiers["safe"]
        rows.append(("Speed line faster than the safe line", f"{gain * 100:.0f}%", 0.15 <= gain <= 0.30, "15-30%"))
    return rows, g


def bounds(d):
    pts = [q for e in d["edges"].values() for q in e["line"]]
    xs, zs, ys = [q[0] for q in pts], [q[2] for q in pts], [q[1] for q in pts]
    return min(xs), max(xs), min(zs), max(zs), min(ys), max(ys)


def plan_svg(d, W=520, H=520):
    x0, x1, z0, z1, ylo, yhi = bounds(d)
    k = min((W - 40) / (x1 - x0), (H - 40) / (z1 - z0))
    X = lambda x: 20 + (x - x0) * k
    Z = lambda z: 20 + (z - z0) * k
    parts = []
    for g in range(int(x0 // 20) * 20, int(x1) + 20, 20):
        parts.append(f'<line x1="{X(g):.0f}" x2="{X(g):.0f}" y1="{Z(z0):.0f}" y2="{Z(z1):.0f}" stroke="{GRID}" stroke-dasharray="2 4"/>')
    for g in range(int(z0 // 20) * 20, int(z1) + 20, 20):
        parts.append(f'<line x1="{X(x0):.0f}" x2="{X(x1):.0f}" y1="{Z(g):.0f}" y2="{Z(g):.0f}" stroke="{GRID}" stroke-dasharray="2 4"/>')
    parts.append(f'<text x="{W - 8}" y="{H - 6}" fill="{MUTED}" font-size="9" text-anchor="end">grid 20 m · {x1 - x0:.0f} x {z1 - z0:.0f} m</text>')
    # Draw low routes first so high ones pass over them; line width grows with height.
    segs = []
    for e in d["edges"].values():
        pts = e["line"]
        for a, b in zip(pts[::2], pts[2::2]):
            segs.append(((a[1] + b[1]) / 2, a, b, e["tier"]))
    segs.sort(key=lambda q: q[0])
    for y, a, b, tier in segs:
        w = 1.2 + max(0.0, (y - ylo) / max(1.0, yhi - ylo) * 4.0)
        parts.append(f'<line x1="{X(a[0]):.1f}" y1="{Z(a[2]):.1f}" x2="{X(b[0]):.1f}" y2="{Z(b[2]):.1f}" stroke="{INK}" stroke-width="{w + 3:.1f}" stroke-linecap="round"/>')
        parts.append(f'<line x1="{X(a[0]):.1f}" y1="{Z(a[2]):.1f}" x2="{X(b[0]):.1f}" y2="{Z(b[2]):.1f}" stroke="{TIER[tier]}" stroke-width="{w:.1f}" stroke-linecap="round"/>')
    for hid, h in d["hubs"].items():
        parts.append(f'<circle cx="{X(h["x"]):.1f}" cy="{Z(h["z"]):.1f}" r="6" fill="{INK}" stroke="{BONE}" stroke-width="1.5"/>')
        parts.append(f'<text x="{X(h["x"]) + 9:.1f}" y="{Z(h["z"]) + 3:.1f}" fill="{BONE}" font-size="10">{html.escape(h["kind"])} {h["y"]:+.0f}</text>')
    return f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}">{"".join(parts)}</svg>'


def side_svg(d, W=640, H=230):
    _, _, _, _, ylo, yhi = bounds(d)
    ylo, yhi = ylo - 3, yhi + 3
    L = max(max(e["prog"]) for e in d["edges"].values())
    sz = (W - 50) / L
    sy = (H - 30) / (yhi - ylo)
    Px = lambda s: 40 + s * sz
    Y = lambda y: H - 18 - (y - ylo) * sy
    parts = []
    for y in range(int(ylo // 10) * 10, int(yhi) + 1, 10):
        parts.append(f'<line x1="40" x2="{W}" y1="{Y(y):.0f}" y2="{Y(y):.0f}" stroke="{GRID}" stroke-dasharray="2 4"/>')
        parts.append(f'<text x="2" y="{Y(y) + 3:.0f}" fill="{MUTED}" font-size="9">{y:+d} m</text>')
    for e in d["edges"].values():
        pts = " ".join(f"{Px(s):.1f},{Y(p[1]):.1f}" for s, p in list(zip(e["prog"], e["line"]))[::2])
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{TIER[e["tier"]]}" stroke-width="1.8"/>')
    for h in d["hubs"].values():
        parts.append(f'<circle cx="{Px(h["p"]):.1f}" cy="{Y(h["y"]):.1f}" r="4" fill="{INK}" stroke="{BONE}"/>')
    parts.append(f'<text x="{W - 4}" y="{H - 4}" fill="{MUTED}" font-size="9" text-anchor="end">height along the way (entry left, exit right; m along the district)</text>')
    return f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}">{"".join(parts)}</svg>'


def main():
    cards = []
    total = 0
    for f in sorted(M2.glob("seed_*.json"), key=lambda p: int(p.stem.split("_")[1])):
        d = json.loads(f.read_text())
        rows, g = structure(d)
        met = sum(1 for r in rows if r[2])
        total += 1
        table = "".join(f'<tr><td>{html.escape(r[0])}</td><td>{html.escape(str(r[1]))}</td><td>{html.escape(r[3])}</td>'
                        f'<td class="{"ok" if r[2] else "miss"}">{"ok" if r[2] else "miss"}</td></tr>' for r in rows)
        routes = "".join(f'<tr><td>{k}</td><td style="color:{TIER.get(r["tier"], BONE)}">{r["tier"]}</td><td>{r["secs"]}</td></tr>'
                         for k, r in sorted(d["routes"].items(), key=lambda kv: kv[1]["secs"]))
        cards.append(f'''<section><h2>Seed {d["seed"]} · {d.get("family", "")} {"" if d["ok"] else "(rejected: routes clash)"} <span>{met}/{len(rows)} structure targets</span></h2>
<div class="row"><div>{plan_svg(d)}</div><div>{side_svg(d)}<table>{table}</table><table class="r">{routes}</table>
<details><summary>grammar log</summary><pre>{html.escape(chr(10).join(d["log"]))}</pre></details></div></div></section>''')
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Bezel M2 districts</title><style>
body{{background:{INK};color:{BONE};font:13px/1.4 Inter,system-ui,sans-serif;margin:28px;max-width:1180px}}
h1{{font-size:22px;font-weight:600;margin:0}} h2{{font-size:15px;font-weight:600}} h2 span{{color:{MUTED};font-weight:400;margin-left:10px}}
section{{border-top:1px solid {GRID};padding-top:6px;margin-top:18px}} .row{{display:flex;gap:22px;align-items:flex-start}}
table{{border-collapse:collapse;margin-top:10px;font-size:12px}} td{{padding:2px 10px 2px 0;color:{BONE}}} .ok{{color:#7ee8dc}} .miss{{color:#e01a2b;font-weight:600}}
table.r{{display:inline-table;margin-left:0}} pre{{color:{MUTED};font-size:11px}} .key span{{margin-right:14px}}</style></head><body>
<h1>M2: generated districts, routes only (gate G2)</h1>
<p style="color:{MUTED}">Plan (line width = height; high routes drawn over low ones) and height along the way of each district's routes, before any geometry. Districts fold back over themselves inside a ~120 m box. Structure scored with the score card's graph code on the laid-out lines; times from the bot's measured average speeds.</p>
<p class="key">{"".join(f'<span style="color:{c}">&#9632; {t}</span>' for t, c in TIER.items())}</p>
{"".join(cards)}</body></html>"""
    (M2 / "index.html").write_text(page)
    print("wrote", M2 / "index.html", total, "districts")


if __name__ == "__main__":
    main()
