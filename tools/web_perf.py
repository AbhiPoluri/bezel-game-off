"""Browser benchmark (owner 2026-11-22: "optimise browser performance"): a web export with the perf
probe (tests/perf_web.gd), served on localhost and run in Google Chrome on the GPU, uncapped.

    python3 -I tools/web_perf.py [--maps city_8148_gear,city_8214_gear] [--skip-export] [--args "noshadow&scale=0.75"]

Prints the PERFWEB lines (frame time, draws, primitives at spots along r1) per map. Needs Chrome and
the global playwright package (npm i -g playwright). Builds into build/web_perf (not the real build).
"""
import argparse
import http.server
import json
import os
import pathlib
import shutil
import socketserver
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = "build/web_perf"
BENCH = ROOT / "data" / "bench"

JS = r"""
const { chromium } = require(process.env.PW);
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: false,
    args: (process.env.VSYNC ? [] : ['--disable-frame-rate-limit', '--disable-gpu-vsync']).concat(['--window-size=1300,800', '--autoplay-policy=no-user-gesture-required']) });
  const p = await b.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: Number(process.env.DPR || 1) });  // DPR=2: a Retina screen's pixels
  p.on('console', m => { const t = m.text(); if (t.includes('PERFWEB') || t.includes('ERROR')) console.log(t); });
  if (process.env.THROTTLE) {  // a slower PC: Chrome's CPU throttle (DevTools' "4x slowdown")
    const cdp = await p.context().newCDPSession(p);
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: Number(process.env.THROTTLE) });
  }
  await p.goto(process.env.URL);
  await p.waitForFunction(() => window.bezelPerf !== undefined, null, { timeout: 600000, polling: 1000 });
  if (process.env.SHOT) await p.screenshot({ path: process.env.SHOT });  // the last spot, as the page shows it
  await b.close();
})();
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--maps", default="city_8148_gear")
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--args", default="", help="extra perf_web query args, e.g. noshadow&scale=0.75")
    ap.add_argument("--port", type=int, default=8771)
    ap.add_argument("--throttle", type=float, default=0, help="slow Chrome's CPU this many times (a weaker PC)")
    ap.add_argument("--vsync", action="store_true", help="keep the browser's vsync (a player's frame pacing; hitch hunts: --args bot=r1)")
    a = ap.parse_args()
    maps = a.maps.split(",")
    if not a.skip_export:
        BENCH.mkdir(parents=True, exist_ok=True)
        for m in maps:
            shutil.copy(ROOT / "tests" / f"{m}_routes.json", BENCH / f"{m}_routes.json")
        sys.path.insert(0, str(ROOT / "tools"))
        import web_export
        try:
            web_export.main(OUT, bench=True)
        finally:
            shutil.rmtree(BENCH, ignore_errors=True)
    os.chdir(ROOT / OUT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.TCPServer(("127.0.0.1", a.port), http.server.SimpleHTTPRequestHandler)
    srv.RequestHandlerClass.log_message = lambda *x: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    js = ROOT / OUT / "_bench.js"
    js.write_text(JS)
    pw = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() + "/playwright"
    try:
        for m in maps:
            q = f"map={m}" + (("&" + a.args) if a.args else "")
            env = dict(os.environ, PW=pw, URL=f"http://127.0.0.1:{a.port}/index.html?{q}", **({"VSYNC": "1"} if a.vsync else {}), **({"THROTTLE": str(a.throttle)} if a.throttle else {}))
            subprocess.run(["node", str(js)], env=env, timeout=900)
    finally:
        srv.shutdown()
        js.unlink()


if __name__ == "__main__":
    main()
