// Where boards and ghosts live: Vercel Blob (a private store, read uncached so a board is never
// stale) when BLOB_READ_WRITE_TOKEN is set, else a folder on disk (LB_DATA, default ./lb-data).
import { mkdir, readFile, rm, writeFile, rename, readdir, stat } from "node:fs/promises";
import { dirname, join } from "node:path";
import { boardPath, ghostPath, claimPath, savePath } from "./board.js";

export function blobStore() {
  let sdk;
  const lib = async () => (sdk ??= await import("@vercel/blob"));
  const read = async (p) => {
    const { get } = await lib();
    const r = await get(p, { access: "private", useCache: false });
    if (!r || r.statusCode !== 200) return null;
    return await new Response(r.stream).text();
  };
  const write = async (p, text, type) => {
    const { put } = await lib();
    await put(p, text, { access: "private", allowOverwrite: true, addRandomSuffix: false, contentType: type, cacheControlMaxAge: 60 });
  };
  return {
    async getBoard(level) {
      const t = await read(boardPath(level));
      return t ? JSON.parse(t) : null;
    },
    putBoard: (b) => write(boardPath(b.level), JSON.stringify(b), "application/json"),
    getGhost: (level, name) => read(ghostPath(level, name)),
    putGhost: (level, name, g) => write(ghostPath(level, name), g, "text/plain"),
    async delGhost(level, name) {
      const { del } = await lib();
      await del(ghostPath(level, name));
    },
    // (generic, for matches: lib/match.js)
    async getJSON(p) {
      const t = await read(p);
      return t ? JSON.parse(t) : null;
    },
    putJSON: (p, o) => write(p, JSON.stringify(o), "application/json"),
    getText: (p) => read(p),
    putText: (p, t) => write(p, t, "text/plain"),
    async createJSON(p, o) {
      const { put } = await lib();
      try {
        await put(p, JSON.stringify(o), { access: "private", allowOverwrite: false, addRandomSuffix: false, contentType: "application/json" });
        return true;
      } catch {
        return false; // (it's there already: someone else made it first)
      }
    },
    async listJSON(prefix) {
      const { list } = await lib();
      const out = [];
      let cursor;
      do {
        const r = await list({ prefix, limit: 1000, cursor });
        const texts = await Promise.all(r.blobs.map((b) => read(b.pathname)));
        for (const t of texts) if (t) out.push(JSON.parse(t));
        cursor = r.hasMore ? r.cursor : undefined;
      } while (cursor);
      return out;
    },
    async del(p) {
      const { del } = await lib();
      await del(p);
    },
    async getClaim(name) {
      const t = await read(claimPath(name));
      return t ? JSON.parse(t) : null;
    },
    putClaim: (c) => write(claimPath(c.name), JSON.stringify(c), "application/json"),
    async getSave(name) {
      const t = await read(savePath(name));
      return t ? JSON.parse(t) : null;
    },
    putSave: (r) => write(savePath(r.name), JSON.stringify(r), "application/json"),
  };
}

export function fileStore(root = process.env.LB_DATA || "lb-data") {
  const read = (p) => readFile(join(root, p), "utf8").catch(() => null);
  const write = async (p, text) => {
    const f = join(root, p);
    await mkdir(dirname(f), { recursive: true });
    await writeFile(f + ".tmp", text);
    await rename(f + ".tmp", f);
  };
  return {
    async getBoard(level) {
      const t = await read(boardPath(level));
      return t ? JSON.parse(t) : null;
    },
    putBoard: (b) => write(boardPath(b.level), JSON.stringify(b)),
    getGhost: (level, name) => read(ghostPath(level, name)),
    putGhost: (level, name, g) => write(ghostPath(level, name), g),
    delGhost: (level, name) => rm(join(root, ghostPath(level, name)), { force: true }),
    async getJSON(p) {
      const t = await read(p);
      return t ? JSON.parse(t) : null;
    },
    putJSON: (p, o) => write(p, JSON.stringify(o)),
    getText: (p) => read(p),
    putText: (p, t) => write(p, t),
    async createJSON(p, o) {
      const f = join(root, p);
      await mkdir(dirname(f), { recursive: true });
      try {
        await writeFile(f, JSON.stringify(o), { flag: "wx" });
        return true;
      } catch {
        return false;
      }
    },
    async listJSON(prefix) {
      const dir = join(root, prefix);
      const names = await readdir(dir).catch(() => []);
      const out = [];
      for (const n of names) {
        const t = await read(join(prefix, n));
        if (t) out.push(JSON.parse(t));
      }
      return out;
    },
    // every file directly under a prefix: {path: text} (as the Supabase store's, for the local server)
    async listRaw(prefix, skip = "") {
      const names = await readdir(join(root, prefix), { withFileTypes: true }).catch(() => []);
      const out = {};
      for (const d of names) {
        if (!d.isFile() || (skip && (prefix + d.name).includes(skip))) continue;
        const t = await read(join(prefix, d.name));
        if (t) out[prefix + d.name] = t;
      }
      return out;
    },
    del: (p) => rm(join(root, p), { force: true }),
    // every file under a prefix last written more than `ms` ago, gone (old matches)
    async dropOlder(prefix, ms) {
      const walk = async (rel) => {
        for (const d of await readdir(join(root, rel), { withFileTypes: true }).catch(() => [])) {
          const p = rel + d.name;
          if (d.isDirectory()) await walk(p + "/");
          else if (Date.now() - (await stat(join(root, p))).mtimeMs > ms) await rm(join(root, p), { force: true });
        }
      };
      await walk(prefix);
    },
    async getClaim(name) {
      const t = await read(claimPath(name));
      return t ? JSON.parse(t) : null;
    },
    putClaim: (c) => write(claimPath(c.name), JSON.stringify(c)),
    async getSave(name) {
      const t = await read(savePath(name));
      return t ? JSON.parse(t) : null;
    },
    putSave: (r) => write(savePath(r.name), JSON.stringify(r)),
  };
}

// Supabase Postgres (owner 2026-11-22: the Blob store hit the free plan's operations cap and was
// suspended; "could we use a supabase db"): one table, public.kv (path primary key, body text), each
// row one of the files the other stores keep. SUPABASE_URL and SUPABASE_KEY (the project's
// publishable key; it lives only in this function's environment). STORE_PREFIX namespaces a test
// run's rows.
export function supaStore(url = process.env.SUPABASE_URL, apiKey = process.env.SUPABASE_KEY, prefix = process.env.STORE_PREFIX || "") {
  const base = url.replace(/\/$/, "") + "/rest/v1/kv";
  // (the database only answers requests carrying the server's own secret: its access rule checks the
  // header's sha256, so the publishable key alone reads and writes nothing; security audit 2026-11-23)
  const H = { apikey: apiKey, "Content-Type": "application/json", "x-bezel-server": process.env.SUPABASE_SERVER_SECRET || "" };
  const q = (p) => encodeURIComponent(prefix + p);
  const call = async (u, init = {}) => {
    const r = await fetch(u, { ...init, headers: { ...H, ...(init.headers || {}) } });
    if (!r.ok) throw new Error(`supabase ${r.status}: ${(await r.text()).slice(0, 200)}`);
    return r;
  };
  const read = async (p) => {
    const rows = await (await call(`${base}?path=eq.${q(p)}&select=body`)).json();
    return rows.length ? rows[0].body : null;
  };
  const write = async (p, text) => {
    await call(base, { method: "POST", headers: { Prefer: "resolution=merge-duplicates,return=minimal" },
      body: JSON.stringify({ path: prefix + p, body: text, at: new Date().toISOString() }) });
  };
  const create = async (p, text) => {
    const r = await call(base, { method: "POST", headers: { Prefer: "resolution=ignore-duplicates,return=representation" },
      body: JSON.stringify({ path: prefix + p, body: text }) });
    return (await r.json()).length > 0; // (nothing back: the row was there already)
  };
  // (skip: paths containing it are left out, in the query itself: a match's replays aren't sent with each poll)
  const esc = (t) => t.replace(/[%_*]/g, (c) => "\\" + c);
  const list = async (pre, skip = "") => {
    const like = esc(prefix + pre) + "*";
    const not = skip ? `&path=not.like.${encodeURIComponent("*" + esc(skip) + "*")}` : "";
    const rows = await (await call(`${base}?path=like.${encodeURIComponent(like)}${not}&select=path,body`)).json();
    return rows.map((r) => [r.path.slice(prefix.length), r.body]);
  };
  const del = async (p) => {
    await call(`${base}?path=eq.${q(p)}`, { method: "DELETE" });
  };
  const json = (t) => (t ? JSON.parse(t) : null);
  // (one request, nothing sent back: every row under the prefix last written before the cutoff)
  const dropOlder = async (pre, ms) => {
    const like = esc(prefix + pre) + "*";
    await call(`${base}?path=like.${encodeURIComponent(like)}&at=lt.${encodeURIComponent(new Date(Date.now() - ms).toISOString())}`, { method: "DELETE" });
  };
  return {
    getBoard: async (level) => json(await read(boardPath(level))),
    putBoard: (b) => write(boardPath(b.level), JSON.stringify(b)),
    getGhost: (level, name) => read(ghostPath(level, name)),
    putGhost: (level, name, g) => write(ghostPath(level, name), g),
    delGhost: (level, name) => del(ghostPath(level, name)),
    getClaim: async (name) => json(await read(claimPath(name))),
    putClaim: (c) => write(claimPath(c.name), JSON.stringify(c)),
    getSave: async (name) => json(await read(savePath(name))),
    putSave: (r) => write(savePath(r.name), JSON.stringify(r)),
    getJSON: async (p) => json(await read(p)),
    putJSON: (p, o) => write(p, JSON.stringify(o)),
    getText: (p) => read(p),
    putText: (p, t) => write(p, t),
    createJSON: (p, o) => create(p, JSON.stringify(o)),
    listJSON: async (pre) => (await list(pre)).map(([, b]) => JSON.parse(b)),
    // every file under a prefix in one query: {path: text} (a match's whole state for one poll)
    listRaw: async (pre, skip = "") => Object.fromEntries(await list(pre, skip)),
    dropOlder,
    del,
  };
}

export const defaultStore = () =>
  process.env.SUPABASE_URL && process.env.SUPABASE_KEY ? supaStore() : process.env.BLOB_READ_WRITE_TOKEN ? blobStore() : fileStore();
