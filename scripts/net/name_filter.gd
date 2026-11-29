class_name NameFilter
## Names, censored (owner 2026-11-30: "need to add auto censorship to names"): the same check as the
## boards' server (server/leaderboard/lib/names.js, which refuses a blocked name and masks old ones in
## every answer); here so claiming one says why at once. Keep the lists the same as there
## (tools: the lists were copied from it).

const ANY := ["fuck", "fuk", "fck", "shit", "cunt", "nigger", "nigga", "faggot", "fagot", "retard", "molest", "paedo", "nazi", "hitler", "kkk", "whore", "slut", "bitch", "bastard", "dildo", "porn", "pussy", "penis", "vagina", "jizz", "boob", "tits", "titty", "twat", "wank", "chink", "kike", "wetback", "tranny", "beaner", "raghead", "towelhead", "negro", "killyourself", "suicide", "incest", "bestiality", "hentai", "blowjob", "handjob", "rimjob", "orgasm", "horny", "ejaculat", "masturbat", "jerkoff", "motherfuck", "asshole", "arsehole", "dumbass", "jackass", "shithead", "dickhead", "douche", "skank", "jihad", "swastika", "goatse", "lolicon", "cocksuck", "bigdick"]
const WHOLE := ["ass", "arse", "tit", "sex", "sexy", "cum", "hoe", "fap", "nig", "niger", "kys", "jap", "gay", "homo", "piss", "rape", "raper", "pedo", "pedophile", "anal", "anus", "spic", "coon", "isis", "loli", "shota", "fuc", "dick", "cock", "nude", "naked", "heil", "fag", "dyke", "gook", "erect", "clit", "cumshot", "nazis", "rapist", "semen"]
const ALLOW := ["scunthorpe", "shiitake", "matsushita", "penistone", "cockburn", "dickens", "hancock", "shitake", "titusville", "sussex", "essex", "middlesex"]
const LOOK := {"0": "o", "1": "i", "!": "i", "|": "i", "3": "e", "4": "a", "@": "a", "5": "s", "$": "s", "7": "t", "+": "t", "8": "b", "9": "g", "6": "g", "2": "z"}


static func _fold(s: String) -> String:
	var out := ""
	for ch in s.to_lower():
		var c := String(ch)
		var u := c.unicode_at(0)
		if u >= 0xE0 and u <= 0xFF:  # (accented Latin: the letter under the accent)
			c = "aaaaaaaceeeeiiiidnooooo/ouuuuyty"[u - 0xE0]
		out += String(LOOK.get(c, c))
	return out


static func _letters(s: String, keep_dash := false) -> String:
	var out := ""
	for ch in s:
		var c := String(ch)
		if (c >= "a" and c <= "z") or (keep_dash and c == "-"):
			out += c
	return out


static func _squash(s: String) -> String:
	var out := ""
	for ch in _letters(s, true):
		if out == "" or out[out.length() - 1] != ch:
			out += ch
	return out


static func blocked(name: String) -> bool:
	if name == "":
		return false
	var cut := ""
	for i in name.length():
		var c := name[i]
		if i > 0 and c == c.to_upper() and c != c.to_lower() and name[i - 1] == name[i - 1].to_lower() and name[i - 1] != name[i - 1].to_upper():
			cut += " "
		cut += c
	var letters := _letters(_fold(name))
	for a in ALLOW:
		letters = letters.replace(a, "-")
	var sq := _squash(letters)
	for w in ANY:
		if letters.contains(w) or sq.contains(w):
			return true
	var pieces := {letters.replace("-", ""): true, sq.replace("-", ""): true}
	var f := _fold(cut)
	var cur := ""
	for ch in f + " ":
		var c := String(ch)
		if c >= "a" and c <= "z":
			cur += c
		elif cur != "":
			pieces[cur] = true
			pieces[_squash(cur)] = true
			cur = ""
	for w in WHOLE:
		if pieces.has(w) or pieces.has(w + "s") or pieces.has(w + "z"):
			return true
	return false


## What to show for a name: stars if it's blocked.
static func shown(name: String) -> String:
	var base := name.get_slice("#", 0)
	return "*".repeat(mini(base.length(), 8)) if blocked(base) else name
