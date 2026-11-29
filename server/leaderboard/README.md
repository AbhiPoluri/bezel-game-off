# Bezel leaderboard API

A board for every level (any level path: Overpass, the 1047 cities, the tutorial when it lands):
every name's best run, fastest first, with the ghosts of the top 10 kept.

| | |
|---|---|
| `POST /run` | `{level, name, ticks, ghost, client_version}` → `{ok, rank, total, best, improved, top}` |
| `GET /board?level=…&limit=10[&name=…]` | `{level, total, top: [{rank, name, ticks}], you: {rank, ticks}}` |
| `GET /ghost?level=…&rank=1` | `{level, rank, name, ticks, ghost}` (the best-ranked kept ghost at or below `rank`) |

Checks on `POST /run`:
- `level`: a `res://….tscn|.json` path
- `name`: 1–16 printable characters (the game sends `Name#tag`)
- `ticks`: an integer, 3 s to 1 h at 120 Hz, and at least half the level's par when it has one (`lib/pars.json`, from `data/routes.json`: re-run `make_pars.py` when the routes change)
- `ghost`: base64, at most 64 KB (the game's are about 4 KB a minute)
- body: at most 80 KB
- rate: 12 runs a minute per IP

CORS allows itch.io (`*.itch.io`, `*.itch.zone`, `*.hwcdn.net`), localhost and LAN addresses. Add more with `LB_ORIGINS=https://a,https://b`.

No secrets in the client: the game only ever calls these three endpoints. A board can be gamed by anyone who forges a request (there is no run verification). The checks above keep out junk, not a determined cheater.

## Three ways to run it

**Vercel** (the hosted one): `api/lb.js` + `lib/`, with boards and ghosts in a private Vercel Blob store. Boards are read uncached, so a fresh run shows at once.

```sh
cd server/leaderboard
npx vercel link                      # a new project, e.g. bezel-leaderboard
# Storage → Create → Blob (private), connect it to the project (adds BLOB_READ_WRITE_TOKEN)
npx vercel deploy --prod
python3 -I test_api.py https://<project>.vercel.app
```

Then put the URL in `data/leaderboard.json` (`"api": "https://<project>.vercel.app"`) and export the web build.

Writes are read-modify-write on one JSON blob per level. Two runs posted to the same level in the same instant can lose one; at jam scale that's fine.

**Standalone** (any box with Node 20+ or Python 3.9+; boards in a folder):

```sh
node server/leaderboard/local.js --port 8787 --data lb-data
python3 -I server/leaderboard/serve.py --port 8787 --data lb-data
```

**The LAN dev server**: `tools/dev_server.py` serves the same endpoints under `/lb` (boards in `build/lb-data`). A web build opened from it uses that board automatically.

## The game's side

- `scripts/net/boards.gd`: the `Boards` autoload. It holds your name, your local bests and ghosts, the uploads and the board cache.
- The API it calls: `--lb-api=<url>` or `BEZEL_LB_API`, else `data/leaderboard.json`. In a browser on a LAN address it uses `<origin>/lb`. Empty means offline.
- `user://profile.json` holds your name and tag. Each level's best and its ghost are in `user://ghosts/<md5 of the level path>.json`.

`test_api.py <base url>` runs the end-to-end check (submit, board, placement, ghost, the rejections, CORS) on a throwaway level.
