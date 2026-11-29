// Names, censored (owner 2026-11-30: "need to add auto censorship to names"). A name is folded
// before it's checked: lower case, look-alike characters to letters (0 o, 1 i, 3 e, 4 a, 5 s,
// 7 t, @ a, $ s, ...), accents off, everything but letters dropped, runs of a letter to one.
// Then:
//   - ANY: a word that's never all right inside a name (slurs, the strongest swearing): blocked
//     wherever it appears, so "xXfuckXx" and "f.u.c.k" are caught;
//   - WHOLE: words that turn up inside harmless ones (ass in "class", tit in "title", cum in
//     "cucumber"): blocked only as the whole name or a whole piece of it (split on what isn't a letter).
// blocked(name) says whether a new name may be claimed or post; shown(name) is what to show for
// a name already stored ("*****" when blocked). scripts/net/name_filter.gd is the same list.

const ANY = [
  "fuck", "fuk", "fck", "shit", "cunt", "nigger", "nigga", "faggot", "fagot", "retard", "molest", "paedo",
  "nazi", "hitler", "kkk", "whore", "slut", "bitch", "bastard", "dildo", "porn", "pussy", "penis", "vagina", "jizz",
  "boob", "tits", "titty", "twat", "wank", "chink", "kike", "wetback", "tranny", "beaner", "raghead",
  "towelhead", "negro", "killyourself", "suicide", "incest", "bestiality", "hentai", "blowjob", "handjob", "rimjob",
  "orgasm", "horny", "ejaculat", "masturbat", "jerkoff", "motherfuck", "asshole", "arsehole", "dumbass", "jackass",
  "shithead", "dickhead", "douche", "skank", "jihad", "swastika", "goatse", "lolicon", "cocksuck", "bigdick",
];
// (whole pieces only: each is inside harmless words, "grape", "torpedo", "canal", "manuscript", "spicy",
// "raccoon", "crisis", "lolipop", "Nigeria", "fuchsia", "Dickens", "peacock", "cucumber", "class", "title")
const WHOLE = ["ass", "arse", "tit", "sex", "sexy", "cum", "hoe", "fap", "nig", "niger", "kys", "jap", "gay", "homo", "piss",
  "rape", "raper", "pedo", "pedophile", "anal", "anus", "spic", "coon", "isis", "loli", "shota", "fuc", "dick", "cock",
  "nude", "naked", "heil", "fag", "dyke", "gook", "erect", "clit", "cumshot", "nazis", "rapist", "semen"];
// (known words with one of ANY inside, taken out before ANY is looked for)
const ALLOW = ["scunthorpe", "shiitake", "matsushita", "penistone", "cockburn", "dickens", "hancock", "shitake", "titusville", "sussex", "essex", "middlesex"];

const LOOK = { "0": "o", "1": "i", "!": "i", "|": "i", "3": "e", "4": "a", "@": "a", "5": "s", "$": "s", "7": "t", "+": "t", "8": "b", "9": "g", "6": "g", "2": "z" };

function fold(s) {
  const lower = s.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "");
  let out = "";
  for (const ch of lower) out += LOOK[ch] ?? ch;
  return out;
}

const squash = (s) => s.replace(/[^a-z-]/g, "").replace(/(.)\1+/g, "$1");

export function blocked(name) {
  if (typeof name !== "string" || name === "") return false;
  // (pieces: split where it isn't a letter and where a capital starts a word, "BigDick" -> big, dick)
  const cut = name.replace(/([a-z])([A-Z])/g, "$1 $2");
  const f = fold(name);
  let letters = f.replace(/[^a-z]/g, "");
  for (const a of ALLOW) letters = letters.replaceAll(a, "-");
  const sq = squash(letters);  // ("fuuuck" -> "fuck")
  for (const w of ANY) {
    if (letters.includes(w) || sq.includes(w)) return true;
  }
  const pieces = new Set([letters.replace(/-/g, ""), sq.replace(/-/g, "")]);
  for (const p of fold(cut).split(/[^a-z]+/)) {
    if (p) {
      pieces.add(p);
      pieces.add(squash(p));
    }
  }
  for (const w of WHOLE) {
    if (pieces.has(w) || pieces.has(w + "s") || pieces.has(w + "z")) return true;
  }
  return false;
}

export function shown(name) {
  if (typeof name !== "string") return name;
  return blocked(name.split("#")[0]) ? "*".repeat(Math.min([...name.split("#")[0]].length, 8)) : name;
}

// (keys never touched: codes, tokens, ghosts, the relay's credentials and signalling)
const KEEP = /^(id|code|token|ghost|g|pass|password|credential|username|urls|sdp|candidate|ice|signal|data|key|hash|salt|level|city|path|date|today|kind|mode|style|op|error)$/i;

// A response's short strings (names, and nothing as long as a ghost or a path is touched) through shown().
export function maskOut(v) {
  if (typeof v === "string") return v.length <= 24 && !v.includes("/") ? shown(v) : v;
  if (Array.isArray(v)) return v.map(maskOut);
  if (v && typeof v === "object") {
    const o = {};
    for (const [k, x] of Object.entries(v)) o[k] = KEEP.test(k) ? x : maskOut(x);
    return o;
  }
  return v;
}
