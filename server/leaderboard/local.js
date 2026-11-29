// The same API as a plain Node server (no dependencies): boards in a folder on disk.
//   node server/leaderboard/local.js [--port 8787] [--data lb-data]
import { maskOut } from "./lib/names.js";
import http from "node:http";
import { handle, corsHeaders, HttpError, MAX_BODY } from "./lib/board.js";
import { fileStore, supaStore } from "./lib/store.js";

const arg = (k, d) => {
  const i = process.argv.indexOf(k);
  return i > 0 ? process.argv[i + 1] : d;
};
const port = parseInt(arg("--port", process.env.PORT || "8787"), 10);
const store = process.env.SUPABASE_URL && process.env.SUPABASE_KEY ? supaStore() : fileStore(arg("--data", process.env.LB_DATA || "lb-data"));

http
  .createServer(async (req, res) => {
    const url = new URL(req.url, "http://x");
    const cors = corsHeaders(req.headers.origin);
    if (req.method === "OPTIONS") {
      res.writeHead(204, cors);
      return res.end();
    }
    let status = 200;
    let out;
    try {
      let body = null;
      if (req.method === "POST") {
        let text = "";
        for await (const c of req) {
          text += c;
          if (text.length > MAX_BODY) throw new HttpError(413, "too big");
        }
        try {
          body = JSON.parse(text);
        } catch {
          throw new HttpError(400, "not JSON");
        }
      }
      out = await handle(store, req.method, url.pathname.replace(/^\/lb/, "") || "/", url.searchParams, body, req.socket.remoteAddress || "?");
    } catch (e) {
      status = e instanceof HttpError ? e.status : 500;
      out = { ok: false, error: e instanceof HttpError ? e.message : "server error" };
      if (status === 500) console.error(e);
    }
    res.writeHead(status, { ...cors, "Content-Type": "application/json", "Cache-Control": "no-store" });
    res.end(JSON.stringify(maskOut(out)));
  })
  .listen(port, () => console.log(`bezel leaderboard on http://0.0.0.0:${port}`));
