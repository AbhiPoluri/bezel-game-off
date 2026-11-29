"""Put the playtest site together in build/playtest (owner 2026-11-21: "a playtesting page so i
can send to some friends"): the landing page and feedback form (server/playtest/public), the web
build under /play, and the leaderboard API (server/leaderboard) beside the feedback function, so
the game's boards ("api": "same" in data/leaderboard.json) are the page's own origin.

    python3 -I tools/web_export.py            # build/web first
    python3 -I server/playtest/build.py
    cd build/playtest && vercel deploy --prod
"""
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "server/playtest"
LB = ROOT / "server/leaderboard"
WEB = ROOT / "build/web"
OUT = ROOT / "build/playtest"


def main():
    if not list(WEB.glob("index*.pck")):
        raise SystemExit("no build/web: run tools/web_export.py first")
    keep = OUT / ".vercel"  # the linked project survives a rebuild
    saved = None
    if keep.exists():
        saved = ROOT / "build/.playtest_vercel"
        shutil.rmtree(saved, ignore_errors=True)
        shutil.move(str(keep), saved)
    shutil.rmtree(OUT, ignore_errors=True)
    shutil.copytree(SRC / "public", OUT / "public")
    # the game, minus the .gz copies the LAN dev server uses (Vercel compresses on its own)
    shutil.copytree(WEB, OUT / "public/play", ignore=shutil.ignore_patterns("*.gz"))
    # the desktop client's files (tools/client_release.py): the manifest, the game pack, the downloads
    client = ROOT / "build/client/pub"
    if (client / "latest.json").exists():
        shutil.copytree(client, OUT / "public/client")
    else:
        print("WARNING: no build/client/pub (tools/client_release.py): this deploy has no desktop client files")
    shutil.copytree(SRC / "api", OUT / "api")
    shutil.copy(LB / "api/lb.js", OUT / "api/lb.js")
    shutil.copytree(LB / "lib", OUT / "lib")
    for f in ("vercel.json", "package.json"):
        shutil.copy(SRC / f, OUT / f)
    if saved:
        shutil.move(str(saved), keep)
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"build/playtest: {size:.0f} MB")


if __name__ == "__main__":
    main()
