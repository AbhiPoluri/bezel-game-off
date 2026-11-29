"""Web export with only what the menu reaches (owner 2026-11-20: "optimize the build size").

    python3 -I tools/web_export.py [--out build/web]
    python3 -I tools/web_export.py --itch      # build/itch + build/bezel_itch.zip, checked against itch's limits

Writes data/maps/<name>.json.gz for every map routes.json lists in the menu ("menu": tutorial or
city), points the Web preset's include filter at exactly those (plus data's own top-level json
and the story), exports, then removes the .gz files. MapIO reads <name>.json.gz when the .json
isn't there (the pack has only the .gz). Godot's filters match * across folders, so "data/*.json"
pulled in all 97 map files (105 MB of a 138 MB pack).
"""
import gzip
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
## the noir jazz set (owner: "drop the jazz track"): the web build plays the concrete score only
JAZZ = ["assets/music/" + n + ".ogg" for n in ("menu_night_shift", "run_still", "run_drift", "run_rush", "run_redline")]
## what the web menu can't reach: the prop library (only older routes place props; no city or
## Overpass does) and the levels off the menu (with them, their trains, depots and drones)
UNREACHED = ["assets/props/city/*", "levels/city_sample.tscn", "levels/demo_level.tscn", "levels/route1.tscn",
             "levels/shift_gym.tscn", "levels/test_level.tscn"]
PACK_CITIES = 16  ## cities packed into index.pck (as .bzm); the rest ride beside the page and are fetched when
                  ## picked (owner 2026-11-22: the first load took a minute; all 1049 packed was 75 MB of it)
BUNDLE = 8  ## cities per on-demand bundle file (~600 KB)
GODOT = "godot"


def main(out, bench=False, lb_api=None, main_scene=None, desktop_pack=None, client=None):
    """desktop_pack: write the desktop client's game pack there instead of the web build (the same
    files; owner 2026-11-22: "a client for people to download"); client: its data/client.json."""
    rs = json.loads((ROOT / "data/routes.json").read_text())
    menu = [r for r in rs if r.get("menu") in ("tutorial", "city", "parked") and r["path"].endswith(".json")]
    # Only the first PACK_CITIES cities ride in the pack; the rest (owner: "make like 1000 maps")
    # go beside the page as citymaps/<name>.json.gz and MapIO fetches one when it's picked.
    cities = [r for r in menu if r.get("menu") != "tutorial"]
    packed = {r["path"] for r in menu if r.get("menu") == "tutorial"}
    remote = [r["path"] for r in cities[PACK_CITIES:]]
    # every packed city rides as its compact .bzm (tools/map_pack.py: ~80 KB instead of ~220 KB gzipped)
    sys.path.insert(0, str(ROOT / "tools"))
    import map_pack
    print("bzm: wrote", map_pack.build_all(), "of", len(map_pack.city_paths()))
    bzms = ["data/bzm/" + pathlib.Path(r["path"]).stem + ".bzm" for r in cities[:PACK_CITIES]]
    maps = sorted(p.replace("res://", "") for p in packed)
    gz = []
    kept_gz = []
    for m in maps:
        src = ROOT / m
        dst = src.with_name(src.name + ".gz")
        if src.exists():
            dst.write_bytes(gzip.compress(src.read_bytes(), 9, mtime=0))
            gz.append(dst)
        elif dst.exists():
            kept_gz.append(dst)  # committed gzipped (the Studio batches): packed as is, kept
        else:
            print("missing", m)
    cm = ROOT / out / "citymaps"
    cm.mkdir(parents=True, exist_ok=True)
    for old in cm.glob("*"):
        old.unlink()
    # The cities ride in bundles of BUNDLE .bzm files each (owner 2026-11-22: itch.io takes at most
    # 1000 files in a web build; one file per city was 1033): citymaps/b<k>.bin is the bzms end to
    # end, citymaps/index.json maps a city to [bundle, offset, length]. MapIO._fetch_city loads
    # the index once, then a city's bundle (kept for the session), and decodes its slice.
    # (not .gz: the playtest site's build leaves those out)
    index, buf, k = {}, bytearray(), 0

    def flush():
        nonlocal buf, k
        if buf:
            (cm / f"b{k}.bin").write_bytes(bytes(buf))
            buf, k = bytearray(), k + 1

    for p in remote:
        b = ROOT / "data/bzm" / (pathlib.Path(p).stem + ".bzm")
        if not b.exists():
            print("missing", p)
            continue
        data = b.read_bytes()
        index[b.stem] = [f"b{k}.bin", len(buf), len(data)]
        buf += data
        if sum(1 for v in index.values() if v[0] == f"b{k}.bin") >= BUNDLE:
            flush()
    flush()
    (cm / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    tops = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "data").glob("*.json"))
    # an art style's manifest for every menu map that has one (docs/ART_HOOK.md): its chunks,
    # materials and textures are resources the manifest names, so all_resources packs those
    arts = []
    for m in maps:
        if not (ROOT / m).exists():
            continue
        art = json.loads((ROOT / m).read_text()).get("art")
        if isinstance(art, dict) and art.get("dir"):
            arts.append(art["dir"].replace("res://", "").rstrip("/") + "/manifest.json")
    inc = tops + ["data/story/*.json"] + [g.relative_to(ROOT).as_posix() for g in gz + kept_gz] + bzms + \
        ["data/endless/*.json.gz"] + ["assets/ui/*.txt", "assets/characters/anims/*.json"] + sorted(set(arts))  # (Endless's city chunks)
    if bench:  # tools/web_perf.py: the perf probe and its routes ride along
        inc += ["data/bench/*.json"]
    pp = ROOT / "export_presets.cfg"
    cfg = pp.read_text()
    cfg2 = re.sub(r'(?m)^include_filter=".*"$', 'include_filter="' + ", ".join(inc) + '"', cfg)  # (every preset: Web and Desktop)
    if bench:
        # (every preset: Web and Desktop, so a desktop bench pack has the probe too)
        cfg2 = cfg2.replace('exclude_filter="tests/*, ', 'exclude_filter="tests/*.json, tests/*.png, tests/*.txt, ')
        cfg2 = cfg2.replace(', qa/*, ', ', qa/out/*, qa/gear_demos/*, ')  # (the bot's oracles, qa/oracles.gd)
    # (.json files are resources to Godot, so "all_resources" packs every map: exclude them, the
    # .gz copies are what ship)
    # (and the V2 courier: only BEZEL_COURIER=2 picks it, which a browser can't set)
    # (and the parked noir / synthwave art kits, owner 2026-11-20: "didnt land"; 25 MB of them rode along)
    cfg2 = re.sub(r'(?m)^exclude_filter="', 'exclude_filter="data/maps/*.json, assets/characters/courier_v2.glb, '
                  'assets/characters/courier_v2_tex/*, assets/art/*, ' + ", ".join(JAZZ + UNREACHED) + ', ', cfg2)
    pp.write_text(cfg2)
    proj = ROOT / "project.godot"
    proj_txt = proj.read_text()
    if bench:  # the probe is the bench build's main scene
        proj.write_text(proj_txt.replace('run/main_scene="res://levels/overpass.tscn"', 'run/main_scene="%s"' % (main_scene or "res://tests/perf_web.tscn"), 1))
    lbf = ROOT / "data/leaderboard.json"
    lb_txt = lbf.read_text()
    if lb_api:  # (the itch.io build: its page isn't the board's origin, so the board is named outright)
        lb = json.loads(lb_txt)
        lb["api"] = lb_api
        lbf.write_text(json.dumps(lb, indent=2) + "\n")
    cj = ROOT / "data/client.json"
    if client is not None:
        cj.write_text(json.dumps(client, indent=2) + "\n")
    try:
        (ROOT / out).mkdir(parents=True, exist_ok=True)
        if desktop_pack:
            cmd = ["--export-pack", "Desktop", str(desktop_pack)]
        else:
            cmd = ["--export-release", "Web", str(ROOT / out / "index.html")]
        r = subprocess.run(["perl", "-e", "alarm 900; exec @ARGV", GODOT, "--headless", "--path", str(ROOT)] + cmd,
                           capture_output=True, text=True)
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
    finally:
        pp.write_text(cfg)
        proj.write_text(proj_txt)
        lbf.write_text(lb_txt)
        cj.unlink(missing_ok=True)
        for g in gz:
            g.unlink()
    if desktop_pack:
        dp = pathlib.Path(desktop_pack)
        print(f"desktop pack {dp.stat().st_size / 1e6:.1f} MB" if dp.exists() else "no desktop pack")
        return
    # a note under the loading bar (owner 2026-11-22: "the browser hung on first load"): a first visit
    # downloads the game and then sets up graphics, and the page can't redraw while it does; the
    # note is up from the start, so it's on screen through the pause (it goes with the bar)
    page = ROOT / out / "index.html"
    if page.exists():
        html = page.read_text()
        note = ('<div id="bz-note" style="position:absolute;left:0;right:0;bottom:calc(10% - 70px);margin:0 auto;'
                'width:min(560px,90vw);text-align:center;font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif;'
                'color:rgba(255,255,255,0.78)">First time here? Loading takes a moment, and the game may freeze for a '
                "few seconds while it sets up your graphics. That's normal. Next time it starts faster.</div>")
        anchor = '<progress id="status-progress"></progress>'
        if anchor in html and "bz-note" not in html:
            page.write_text(html.replace(anchor, anchor + note, 1))
    # Raw mouse in Chromium (owner 2026-11-25: a friend on Windows, Chrome, Razer Viper Mini at
    # 1000 Hz, "mice getting stuck and having choppy movement"). The engine asks for pointer lock
    # plainly, so the browser hands it Windows' accelerated, coalesced movement, which is where
    # 1000 Hz mice stutter and spike. This asks for unadjustedMovement (raw input) first and falls
    # back to a plain lock where it isn't supported (Firefox, Safari). And a lock refused because
    # it came too soon after Esc (Chrome waits about a second, and refuses at once) is tried once
    # more a second later instead of leaving the mouse free, where it "gets stuck" at the screen
    # edge. Only an instant refusal is retried: a lock the player broke with Esc stays broken.
    if page.exists():
        html = page.read_text()
        shim = ("<script id=\"bz-mouse\">(function(){var P=Element.prototype,orig=P.requestPointerLock;"
                "if(!orig||P.__bz)return;P.__bz=1;window.bzMouse={raw:false,retries:0};"
                "P.requestPointerLock=function(o){var el=this,t0=performance.now(),plain=function(){return orig.call(el);},r;"
                "try{r=orig.call(el,Object.assign({},o||{},{unadjustedMovement:true}));}catch(e){return plain();}"
                "if(r&&r.then){r.then(function(){window.bzMouse.raw=true;window.bzMouse.retries=0;},function(e){"
                "if(e&&e.name==='NotSupportedError'){window.bzMouse.raw=false;var q=plain();if(q&&q.catch)q.catch(function(){});}"
                "else if(window.bzMouse.retries<1){window.bzMouse.retries++;setTimeout(function(){"
                "if(document.pointerLockElement!==el)P.requestPointerLock.call(el,o);},1100);}"
                "else{window.bzMouse.retries=0;}});}return r;};})();</script>")
        if "bz-mouse" not in html and "<head>" in html:
            page.write_text(html.replace("<head>", "<head>" + shim, 1))
    # precompressed copies the dev server sends to browsers that take gzip (the engine: 39.5 -> 10 MB)
    # The game's pack gets a name of its own each build (owner 2026-11-22: "still showing the old"):
    # a browser that kept an older index.pck (the engine fetches it itself, so a hard refresh
    # doesn't reach it) can't reuse a name it has never seen. The page names it in GODOT_CONFIG.
    pck = ROOT / out / "index.pck"
    for old in (ROOT / out).glob("index-*.pck*"):
        old.unlink()
    if pck.exists() and page.exists():
        import hashlib
        tag = hashlib.sha1(pck.read_bytes()).hexdigest()[:10]
        named = ROOT / out / f"index-{tag}.pck"
        pck.rename(named)
        html = page.read_text()
        html = html.replace('"fileSizes":{"index.pck":', f'"fileSizes":{{"{named.name}":', 1)
        html = html.replace('"executable":"index",', f'"executable":"index","mainPack":"{named.name}",', 1)
        page.write_text(html)
        pck = named
    for name in ("index.wasm", "index.js", pck.name):
        f = ROOT / out / name
        if f.exists():
            (ROOT / out / (name + ".gz")).write_bytes(gzip.compress(f.read_bytes(), 9, mtime=0))
    for stale in ("index.pck.gz",):
        (ROOT / out / stale).unlink(missing_ok=True)
    print(f"{len(maps)} maps + {len(bzms)} cities packed, {len(remote)} on demand; pck {pck.stat().st_size / 1e6:.1f} MB" if pck.exists() else "no pck")


ITCH_LB = "https://bezel-playtest.vercel.app"  ## the hosted board (it answers itch.io's origins: server/leaderboard CORS)
ITCH_LIMITS = {"files": 1000, "total": 500e6, "file": 200e6, "path": 240}  ## itch.io/docs/creators/html5


def itch(out="build/itch", zip_path="build/bezel_itch.zip"):
    """The itch.io upload (owner 2026-11-22: "will this work for itch"): the web build with the board
    named outright, zipped without the dev server's .gz copies (itch's CDN compresses on its own),
    checked against itch's ZIP limits."""
    import zipfile
    main(out, lb_api=ITCH_LB)
    root = ROOT / out
    files = sorted(f for f in root.rglob("*") if f.is_file() and f.suffix != ".gz")
    zp = ROOT / zip_path
    zp.unlink(missing_ok=True)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            z.write(f, f.relative_to(root).as_posix())
    total = sum(f.stat().st_size for f in files)
    biggest = max(files, key=lambda f: f.stat().st_size)
    longest = max(len(f.relative_to(root).as_posix()) for f in files)
    ok = (len(files) <= ITCH_LIMITS["files"] and total <= ITCH_LIMITS["total"]
          and biggest.stat().st_size <= ITCH_LIMITS["file"] and longest <= ITCH_LIMITS["path"]
          and (root / "index.html").exists())
    print(f"itch zip: {zp.relative_to(ROOT)} {zp.stat().st_size / 1e6:.1f} MB; {len(files)} files (max 1000), "
          f"{total / 1e6:.1f} MB extracted (max 500), biggest {biggest.name} {biggest.stat().st_size / 1e6:.1f} MB "
          f"(max 200), longest path {longest} chars (max 240): {'OK' if ok else 'OVER A LIMIT'}")
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--itch" in a:
        sys.exit(0 if itch() else 1)
    main(a[a.index("--out") + 1] if "--out" in a else "build/web")
