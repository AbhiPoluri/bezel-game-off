"""Charts of the movement envelope (data/procgen/envelope.json, written by tests/envelope_test.gd)
as one HTML page of inline SVG: qa/out/envelope/index.html. No plotting library (the machine's
matplotlib is broken against its numpy); every chart is drawn here.

    python3 -I tools/envelope_report.py
"""
import html
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
ENV = json.loads((ROOT / "data/procgen/envelope.json").read_text())
OUT = ROOT / "qa/out/envelope"

INK, BONE, GRID, MUTED = "#0e0f11", "#e6e4de", "#2a2c30", "#8a8c90"
SERIES = ["#7ee8dc", "#ffd21f", "#8f55ff", "#e01a2b", "#e6e4de", "#5aa0ff", "#ff8a3d", "#9be36b"]


def reach(traj, dy):
    best = -1.0
    for a, b in zip(traj, traj[1:]):
        if a[1] >= dy > b[1]:
            f = (a[1] - dy) / max(a[1] - b[1], 1e-4)
            best = a[0] + (b[0] - a[0]) * f
    return best


class Chart:
    def __init__(self, title, xlab, ylab, x0, x1, y0, y1, w=560, h=300):
        self.t, self.xl, self.yl = title, xlab, ylab
        self.x0, self.x1, self.y0, self.y1 = x0, x1, y0, y1
        self.w, self.h, self.m = w, h, (46, 16, 30, 38)  # left, right, top, bottom
        self.parts, self.legend = [], []

    def X(self, x):
        l, r = self.m[0], self.w - self.m[1]
        return l + (x - self.x0) / (self.x1 - self.x0) * (r - l)

    def Y(self, y):
        t, b = self.m[2], self.h - self.m[3]
        return b - (y - self.y0) / (self.y1 - self.y0) * (b - t)

    def line(self, pts, color, dash=False, width=1.6, label=None):
        pts = [(x, y) for x, y in pts if self.x0 <= x <= self.x1 and self.y0 - 1e-6 <= y <= self.y1 + 1e-6]
        if len(pts) < 2:
            return
        d = " ".join(f"{self.X(x):.1f},{self.Y(y):.1f}" for x, y in pts)
        self.parts.append(f'<polyline points="{d}" fill="none" stroke="{color}" stroke-width="{width}"'
                          + (' stroke-dasharray="5 4"' if dash else "") + "/>")
        if label:
            self.legend.append((label, color, dash))

    def dots(self, pts, color, label=None, r=3.2):
        for x, y in pts:
            if self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1:
                self.parts.append(f'<circle cx="{self.X(x):.1f}" cy="{self.Y(y):.1f}" r="{r}" fill="{color}"/>')
        if label:
            self.legend.append((label, color, False))

    def hline(self, y, text):
        self.parts.append(f'<line x1="{self.m[0]}" x2="{self.w - self.m[1]}" y1="{self.Y(y):.1f}" y2="{self.Y(y):.1f}" stroke="{MUTED}" stroke-dasharray="2 4"/>')
        self.parts.append(f'<text x="{self.w - self.m[1] - 4}" y="{self.Y(y) - 4:.1f}" fill="{MUTED}" font-size="10" text-anchor="end">{html.escape(text)}</text>')

    def svg(self):
        g = []
        for k in range(6):
            xv = self.x0 + (self.x1 - self.x0) * k / 5
            yv = self.y0 + (self.y1 - self.y0) * k / 5
            g.append(f'<line x1="{self.X(xv):.1f}" x2="{self.X(xv):.1f}" y1="{self.m[2]}" y2="{self.h - self.m[3]}" stroke="{GRID}"/>')
            g.append(f'<line x1="{self.m[0]}" x2="{self.w - self.m[1]}" y1="{self.Y(yv):.1f}" y2="{self.Y(yv):.1f}" stroke="{GRID}"/>')
            g.append(f'<text x="{self.X(xv):.1f}" y="{self.h - self.m[3] + 14}" fill="{MUTED}" font-size="10" text-anchor="middle">{xv:g}</text>')
            g.append(f'<text x="{self.m[0] - 6}" y="{self.Y(yv) + 3:.1f}" fill="{MUTED}" font-size="10" text-anchor="end">{yv:g}</text>')
        g.append(f'<text x="{(self.m[0] + self.w - self.m[1]) / 2}" y="{self.h - 6}" fill="{MUTED}" font-size="11" text-anchor="middle">{html.escape(self.xl)}</text>')
        g.append(f'<text x="12" y="{(self.m[2] + self.h - self.m[3]) / 2}" fill="{MUTED}" font-size="11" text-anchor="middle" transform="rotate(-90 12 {(self.m[2] + self.h - self.m[3]) / 2})">{html.escape(self.yl)}</text>')
        leg = "".join(f'<span class="k"><i style="background:{c};{"opacity:.6" if d else ""}"></i>{html.escape(l)}</span>' for l, c, d in self.legend)
        return (f'<figure><figcaption>{html.escape(self.t)}</figcaption>'
                f'<svg viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}">{"".join(g)}{"".join(self.parts)}</svg>'
                f'<div class="legend">{leg}</div></figure>')


def charts():
    out = []
    K = ENV["jumps"]["kinds"]
    # 1. Flights.
    c = Chart("Flights off a lip: running jump (solid) and slide long jump (dashed), by takeoff speed", "distance from the lip (m)", "height (m)", 0, 18, -6, 1.5)
    for k, v in enumerate(["8.0", "10.0", "12.0", "14.0", "16.0", "20.0"]):
        col = SERIES[k % len(SERIES)]
        c.line(K["jump"][v]["traj"], col, label=f"{K['jump'][v]['v']:.0f} m/s")
        c.line(K["long"][v]["traj"], col, dash=True)
    c.hline(0, "lip height")
    out.append(c.svg())
    # 2. Reach at a landing height.
    c = Chart("Gap you can clear (landing level with the lip, and 2 m lower) by takeoff speed", "takeoff speed (m/s)", "reach (m)", 6, 20, 0, 16)
    for kind, dash in (("jump", False), ("long", True)):
        for dy, col in ((0.0, SERIES[0]), (-2.0, SERIES[1])):
            pts = [(K[kind][v]["v"], reach(K[kind][v]["traj"], dy)) for v in K[kind] if reach(K[kind][v]["traj"], dy) > 0]
            c.line(sorted(pts), col, dash=dash, label=f"{kind}, landing {dy:+.0f} m")
    out.append(c.svg())
    # 3. Build-up.
    b = ENV["build_up"]
    c = Chart("Speed from a standstill on the flat (flow building)", "distance (m)", "speed (m/s)", 0, 160, 0, 18)
    c.line([(r[1], r[2]) for r in b["rows"]], SERIES[4], label="run")
    for band in ENV["bands"][1:3]:
        c.hline(band["min"], f"{band['name']} min {band['min']}")
    out.append(c.svg())
    # 4. Slopes downhill.
    S = ENV["slopes"]["angles"]
    c = Chart("Downhill from 8 m/s: running (solid) and sliding (dashed)", "distance down the slope (m)", "speed (m/s)", 0, 150, 0, 30)
    for k, a in enumerate(S):
        c.line(S[a]["down_run"], SERIES[k], label=f"{float(a):g} deg")
        c.line(S[a]["down_slide"], SERIES[k], dash=True)
    for band in ENV["bands"][1:]:
        c.hline(band["min"], f"{band['name']} {band['min']}")
    out.append(c.svg())
    # 5. Wall-runs.
    W = ENV["wallruns"]["runs"]
    c = Chart("Wall-run length (20 deg entry) and the steepest entry that still catches", "entry speed (m/s)", "metres / degrees x 0.5", 6, 16, 0, 35)
    c.line([(float(v), W[v]["20.0"]["length"]) for v in W], SERIES[1], label="run length (m)")
    steep = []
    for v in W:
        ok = [float(a) for a in W[v] if W[v][a]["caught"]]
        steep.append((float(v), max(ok) * 0.5 if ok else 0))
    c.line(steep, SERIES[0], dash=True, label="steepest catch (deg / 2)")
    c.line([(float(v), W[v]["20.0"]["v_exit"]) for v in W], SERIES[4], label="exit speed (m/s)")
    out.append(c.svg())
    # 6. Wall jumps.
    J = ENV["walljumps"]["looks"]
    c = Chart("Wall jump off an 11 m/s wall-run, by where you look (top view: out from the wall vs along it)", "along the wall (m)", "out from the wall (m)", 0, 12, -1, 7)
    for k, look in enumerate(J):
        c.line([(-p[1], -p[0]) for p in J[look]["traj"]], SERIES[k], label=f"look {float(look):g} deg away")
    out.append(c.svg())
    # 7. Climbs.
    C = ENV["climbs"]["runs"]
    pop = ENV["constants"]["ledge_pop_reach"]
    c = Chart("Climbing a wall: how high the feet get, and the highest lip you can pop over", "run-up speed (m/s)", "height (m)", 4, 14, 0, 7)
    c.line([(float(v), C[v]["feet_height"]) for v in C], SERIES[2], label="feet")
    c.line([(float(v), C[v]["feet_height"] + pop) for v in C], SERIES[1], dash=True, label=f"lip in reach (+{pop} m pop)")
    out.append(c.svg())
    # 8. Braking.
    B = ENV["braking"]["from"]
    c = Chart("Distance to get under 9.5 m/s on the flat", "speed (m/s)", "metres", 10, 20, 0, 45)
    for k, mode in enumerate(["coast", "back", "slide"]):
        c.line([(float(v), B[v][mode]["d_under_9_5"]) for v in B], SERIES[k], label=mode)
    out.append(c.svg())
    # 9. Landings.
    L = ENV["landings"]["angles"]
    c = Chart("Landing at 10 m/s from a drop: speed 0.25 s after touching down, by the ground's slope", "drop (m)", "speed (m/s)", 0, 12, 0, 18)
    for k, a in enumerate(L):
        c.line([(float(h), L[a][h]["v_after_0_25s"]) for h in L[a]], SERIES[k], label=f"{float(a):g} deg")
    out.append(c.svg())
    # 10. Turns.
    T = ENV["turns"]["ground"]
    c = Chart("Turning on the ground: share of speed kept by turn radius", "radius (m)", "speed kept", 0, 30, 0.5, 1.05)
    for k, v in enumerate(T):
        c.line(sorted((r["radius"], r["kept"]) for r in T[v].values()), SERIES[k], label=f"{float(v):g} m/s")
    out.append(c.svg())
    return out


def findings():
    K = ENV["jumps"]["kinds"]
    items = []
    j10, l10 = reach(K["jump"]["10.0"]["traj"], 0), reach(K["long"]["10.0"]["traj"], 0)
    items.append(f"The slide long jump is lower (apex {K['long']['10.0']['apex']} m vs {K['jump']['10.0']['apex']} m) and, on the level, shorter "
                 f"than a running jump ({l10:.1f} m vs {j10:.1f} m at 10 m/s). It only goes further on drops of 2 m or more at 8-10 m/s. "
                 "The generator treats it as a drop move, not a gap move.")
    items.append("With free_down on, a downshift works at any speed, so a 'shed speed to enter' puzzle is not enforced by speed: "
                 "speed only gates shifting up (band minimum) and collapse (under the minimum for "
                 f"{ENV['gear_rules']['collapse_time']} s).")
    B = ENV["braking"]["from"]["16.0"]
    items.append(f"Letting go of forward brakes hard: 16 m/s to under 9.5 m/s in {B['coast']['d_under_9_5']} m; holding back {B['back']['d_under_9_5']} m; "
                 f"a slide carries it {B['slide']['d_under_9_5']} m.")
    W = ENV["wallruns"]["runs"]
    V = ENV["wallruns"]["by_vy"]["11.0"]
    items.append(f"Wall-runs catch up to 50 deg off the wall (not 60), last {W['10.0']['20.0']['time']} s and run {W['10.0']['20.0']['length']} m at 10 m/s "
                 f"({W['16.0']['20.0']['length']} m at 16). They rise {V['7.0']['rise']} m if you arrive still going up (a fresh jump), only "
                 f"{V['-3.0']['rise']} m arriving level or falling: brackets and exits are placed from that.")
    T = ENV["turns"]["ground"]
    items.append(f"Turning on the ground costs no speed (kept {min(r['kept'] for v in T for r in T[v].values()):.2f} or more, down to a "
                 f"{min(r['radius'] for r in T['14.0'].values())} m radius at 14 m/s): bends limit only how fast you can steer.")
    S = ENV["slopes"]["angles"]
    items.append(f"Only slides on steep slopes reach Redline: sliding down 25 deg tops out near {max(p[1] for p in S['25.0']['down_slide']):.0f} m/s, "
                 f"17 deg near {max(p[1] for p in S['17.0']['down_slide']):.0f}; running down any slope tops out near "
                 f"{max(p[1] for p in S['25.0']['down_run']):.0f}.")
    return items


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Bezel movement envelope</title>
<style>body{{background:{INK};color:{BONE};font:14px/1.45 Inter,system-ui,sans-serif;margin:32px;max-width:1220px}}
h1{{font-weight:600;font-size:22px;margin:0 0 4px}} p.sub{{color:{MUTED};margin:0 0 20px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(580px,1fr));gap:22px}}
figure{{margin:0;background:#16171a;border:1px solid {GRID};padding:12px 12px 8px}} figcaption{{font-size:13px;margin:0 0 6px}}
.legend{{display:flex;flex-wrap:wrap;gap:12px;font-size:11px;color:{MUTED};margin-top:4px}} .k i{{display:inline-block;width:14px;height:3px;margin-right:5px;vertical-align:middle}}
ul{{padding-left:18px}} li{{margin:6px 0}}</style></head><body>
<h1>Movement envelope (M1)</h1><p class="sub">Measured on the real player by tests/envelope_test.gd, data in data/procgen/envelope.json. The generator sizes every gap, wall and turn from these, with a margin per route tier.</p>
<h3>What the measurements say</h3><ul>{"".join(f"<li>{html.escape(i)}</li>" for i in findings())}</ul>
<div class="grid">{"".join(charts())}</div></body></html>"""
    (OUT / "index.html").write_text(page)
    print("wrote", OUT / "index.html")


if __name__ == "__main__":
    main()
