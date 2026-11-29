"""Release Bezel (owner 2026-11-22: "a client for people to download", "need to be able to release
updates and it auto detects and updates in the desktop client"): the web build and the desktop
client's game pack together (web and desktop players meet in 1v1 and co-op, so they ship as one),
the manifest the launcher and the game check, and with --launchers the launcher downloads; then the
playtest site is put together and, with --deploy, deployed.

    python3 -I tools/client_release.py [--launchers] [--deploy] [--notes "..."]

Writes build/client/pub/ (served as /client/ on the site):
  latest.json                      {version, pack, sha256, size, min_launcher, notes, at}
  bezel-<sha>.pck                  the game (only the newest is kept)
  downloads/Bezel-{mac,windows,linux}.zip   the launchers (--launchers; they rarely change)
The launcher (client/launcher) has the site and its own LAUNCHER_VERSION baked in; bump that and
min_launcher together when an old launcher can't run a new pack (a new engine version).
"""
import argparse
import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PUB = ROOT / "build/client/pub"
LAUNCHER = ROOT / "client/launcher"
SITE = "https://bezel-playtest.vercel.app"
MIN_LAUNCHER = 1
GODOT = "godot"


def launchers():
    out = ROOT / "build/client"
    dl = PUB / "downloads"
    dl.mkdir(parents=True, exist_ok=True)
    for name, preset, path in (("mac", "macOS", out / "Bezel-mac.zip"), ("windows", "Windows", out / "win/Bezel.exe"),
                               ("linux", "Linux", out / "linux/Bezel.x86_64")):
        if path.parent != out:
            shutil.rmtree(path.parent, ignore_errors=True)
            path.parent.mkdir(parents=True)
        r = subprocess.run(["perl", "-e", "alarm 900; exec @ARGV", GODOT, "--headless", "--path", str(LAUNCHER),
                            "--export-release", preset, str(path)], capture_output=True, text=True)
        if r.returncode or not path.exists():
            print(f"launcher {name}: export failed\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
            continue
        z = dl / f"Bezel-{name}.zip"
        if name == "mac":
            shutil.copy(path, z)
        else:
            z.unlink(missing_ok=True)
            shutil.make_archive(str(z.with_suffix("")), "zip", path.parent)
        print(f"launcher {name}: {z.stat().st_size / 1e6:.0f} MB")


# Desktop co-op's WebRTC library per system (addons/webrtc_native; the game fetches its own once,
# scripts/net/client.gd): a zip of what goes beside the game program, the same bytes every release
# (fixed dates) so its name and sha256 only change with the library.
RTC_LIB = ROOT / "addons/webrtc_native/lib"
RTC_SYSTEMS = {"macos": "libwebrtc_native.macos.template_release.universal.framework",
               "windows": "libwebrtc_native.windows.template_release.x86_64.dll",
               "linux": "libwebrtc_native.linux.template_release.x86_64.so"}


def webrtc_libs():
    import io
    import zipfile
    out = {}
    for old in PUB.glob("webrtc-*.zip"):
        old.unlink()
    for system, name in RTC_SYSTEMS.items():
        src = RTC_LIB / name
        files = sorted(p for p in src.rglob("*") if p.is_file()) if src.is_dir() else [src]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in files:
                info = zipfile.ZipInfo(str(p.relative_to(RTC_LIB)), date_time=(2026, 1, 1, 0, 0, 0))
                info.external_attr = 0o644 << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, p.read_bytes())
        data = buf.getvalue()
        sha = hashlib.sha256(data).hexdigest()
        fn = f"webrtc-{system}-{sha[:12]}.zip"
        (PUB / fn).write_bytes(data)
        out[system] = {"file": "client/" + fn, "sha256": sha, "size": len(data)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--launchers", action="store_true", help="also export the launcher downloads")
    ap.add_argument("--deploy", action="store_true", help="put the site together and deploy it")
    ap.add_argument("--notes", default="")
    ap.add_argument("--skip-web", action="store_true", help="(testing) leave build/web as it is")
    a = ap.parse_args()
    sys.path.insert(0, str(ROOT / "tools"))
    import web_export
    version = int(datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M"))
    if not a.skip_web:
        web_export.main("build/web")
    PUB.mkdir(parents=True, exist_ok=True)
    tmp = ROOT / "build/client/game.pck"
    tmp.unlink(missing_ok=True)
    web_export.main("build/client/_web", lb_api=SITE, desktop_pack=str(tmp), client={"version": version, "site": SITE})
    if not tmp.exists():
        raise SystemExit("no desktop pack")
    data = tmp.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    name = f"bezel-{sha[:12]}.pck"
    for old in PUB.glob("bezel-*.pck"):
        old.unlink()
    shutil.move(str(tmp), PUB / name)
    man = {"version": version, "pack": "client/" + name, "sha256": sha, "size": len(data),
           "min_launcher": MIN_LAUNCHER, "notes": a.notes, "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "libs": webrtc_libs()}
    (PUB / "latest.json").write_text(json.dumps(man, indent=2) + "\n")
    print(f"release {version}: {name} ({len(data) / 1e6:.1f} MB)")
    if a.launchers:
        launchers()
    if a.deploy:
        subprocess.run([sys.executable, "-I", str(ROOT / "server/playtest/build.py")], check=True)
        r = subprocess.run(["vercel", "deploy", "--prod", "--yes"], cwd=ROOT / "build/playtest", capture_output=True, text=True)
        print("\n".join(ln for ln in (r.stdout + r.stderr).splitlines() if "Aliased" in ln or "rror" in ln))


if __name__ == "__main__":
    main()
