"""Co-op in real browsers (owner 2026-11-22: "peer to peer co-op", "it can be more than 2"): a web
export with tests/coop_web.tscn as its main scene, served on localhost, a local board server, and
three Chrome windows: one starts a session on a city, two join with its code. Each must connect
directly to the other two (WebRTC) and see their runners' positions. Same machine only: it can't
show whether two home networks connect (that needs two real players).

    python3 -I tools/coop_web_test.py [--skip-export] [--players 3]

Needs Chrome and the global playwright package (npm i -g playwright). Builds into build/web_coop.
"""
import argparse
import http.server
import os
import pathlib
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = "build/web_coop"
GODOT = "godot"

JS = r"""
const { chromium } = require(process.env.PW);
(async () => {
  const b = await chromium.launch({ channel: 'chrome', headless: false,
    args: ['--window-size=700,450', '--autoplay-policy=no-user-gesture-required', '--disable-background-timer-throttling',
           '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows'] });
  const n = Number(process.env.PLAYERS);
  const pages = [];
  const open = async (q) => {
    const ctx = await b.newContext({ viewport: process.env.SHOTS ? { width: 1280, height: 720 } : { width: 640, height: 360 } });
    const p = await ctx.newPage();
    p.on('console', m => { const t = m.text(); if (t.includes('COOPWEB') || t.includes('ERROR') || t.includes('COOP ')) console.log(t); });
    await p.goto(process.env.BASE + '/index.html?' + q);
    pages.push(p);
    return p;
  };
  const lb = '&lb=' + encodeURIComponent(process.env.LB) + '&n=' + (n - 1 + Number(process.env.DESKTOP || 0)) + (process.env.SHOTS ? '&pause=1' : '');
  const tag = process.env.TAG;
  const host = await open('role=host&name=H' + tag + lb);
  await host.waitForFunction(() => window.coopCode !== undefined || window.coopDone !== undefined, null, { timeout: 300000, polling: 500 });
  const code = await host.evaluate(() => window.coopCode);
  console.log('COOPWEB-TEST code ' + code);
  for (let i = 1; i < n; i++) await open('role=join&code=' + code + '&name=J' + i + tag + lb);
  const res = await Promise.all(pages.map(p => p.waitForFunction(() => window.coopDone !== undefined, null, { timeout: 300000, polling: 500 })
    .then(() => p.evaluate(() => window.coopDone)).catch(() => 'timeout')));
  console.log('COOPWEB-TEST results ' + res.join(','));
  if (process.env.SHOTS) {
    // (each page's pause menu, friends still connected: host first, then the guests)
    for (let i = 0; i < pages.length; i++) {
      const f = process.env.SHOTS + '/coop_pause_' + (i === 0 ? 'host' : 'guest' + i) + '.png';
      await pages[i].screenshot({ path: f });
      console.log('COOPWEB-TEST shot ' + f);
    }
  }
  await b.close();
  process.exit(res.every(r => r === 'ok') ? 0 : 1);
})();
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-export", action="store_true")
    ap.add_argument("--players", type=int, default=3)
    ap.add_argument("--desktop", action="store_true", help="one more player: the desktop game (headless, this Mac's editor build)")
    ap.add_argument("--shots", default="", help="a folder: each page opens its pause menu once connected, screenshotted at 1280x720")
    ap.add_argument("--port", type=int, default=8772)
    ap.add_argument("--lb-port", type=int, default=18799)
    a = ap.parse_args()
    a.shots = os.path.abspath(a.shots) if a.shots else ""  # (before the chdir into the build)
    if not a.skip_export:
        sys.path.insert(0, str(ROOT / "tools"))
        import web_export
        web_export.main(OUT, bench=True, main_scene="res://tests/coop_web.tscn")
    data = tempfile.mkdtemp(prefix="coopweb_")
    lb_log = open(pathlib.Path(data) / "lb.log", "w")
    print(f"board server log: {pathlib.Path(data) / 'lb.log'}", flush=True)
    lb = subprocess.Popen(["node", str(ROOT / "server/leaderboard/local.js"), "--port", str(a.lb_port), "--data", data],
                          stdout=lb_log, stderr=subprocess.STDOUT)
    os.chdir(ROOT / OUT)
    socketserver.TCPServer.allow_reuse_address = True
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", a.port), http.server.SimpleHTTPRequestHandler)
    srv.RequestHandlerClass.log_message = lambda *x: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    js = ROOT / OUT / "_coop.js"
    js.write_text(JS)
    pw = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip() + "/playwright"
    time.sleep(1.0)
    try:
        tag = str(int(time.time()) % 100000)
        env = dict(os.environ, PW=pw, BASE=f"http://127.0.0.1:{a.port}", LB=f"http://127.0.0.1:{a.lb_port}",
                   PLAYERS=str(a.players), TAG=tag, DESKTOP="1" if a.desktop else "0",
                   SHOTS=a.shots)
        js_run = subprocess.Popen(["node", str(js)], env=env, stdout=subprocess.PIPE, text=True)
        desk = None
        desk_out = []
        for line in js_run.stdout:
            print(line, end="", flush=True)
            if a.desktop and desk is None and line.startswith("COOPWEB-TEST code "):
                code = line.split()[-1]
                desk = subprocess.Popen([GODOT, "--headless", "--path", str(ROOT), "res://tests/coop_web.tscn", "--",
                                         "--role=join", f"--code={code}", f"--name=D{tag}", f"--lb=http://127.0.0.1:{a.lb_port}",
                                         f"--n={a.players}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                threading.Thread(target=lambda: desk_out.extend(desk.stdout), daemon=True).start()
        rc = js_run.wait(timeout=900)
        if desk is not None:
            try:
                desk.wait(timeout=60)
            except subprocess.TimeoutExpired:
                desk.kill()
            for ln in desk_out:
                if "COOPWEB" in ln or "COOP " in ln:
                    print("[desktop] " + ln, end="")
            if not any(f"COOPWEB D{tag} OK" in ln for ln in desk_out):
                rc = 1
        print("COOP WEB TEST", "PASSED" if rc == 0 else "FAILED")
        sys.exit(rc)
    finally:
        srv.shutdown()
        lb.terminate()
        js.unlink()
        shutil.rmtree(data, ignore_errors=True)


if __name__ == "__main__":
    main()
