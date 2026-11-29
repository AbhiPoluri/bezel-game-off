extends RefCounted
## (preloaded where it's used: `const Challenges := preload("res://scripts/modes/challenges.gd")`)
## Weekly challenges (approved 2026-11-24: "three a week, like 'finish a Vertical city with 3 shifts
## or fewer' or 'win two 1v1s', each paying cases, rotating automatically").
##
## - Three a week from a fixed POOL, picked from the week's number (weeks start Monday, Pacific, as
##   the Daily's days do), so everyone has the same three with no server.
## - Never two of one kind in a week, and at most one that needs other people (1v1, co-op,
##   Knockout), so a week can always be done alone but one.
## - Progress is a small set of things done per challenge (a city's path, a day, a match id), kept in
##   the Cosmetics save as "wk": {w: week, p: {id: [tokens]}}. Two devices merge by union (the same
##   week) or the newer week, so a 1v1 won on each of two computers counts twice and nothing is
##   counted twice. Distance challenges keep the best distance (a token "d<metres>").
## - Done = paid at once (Cosmetics.earn, key "wk:<week>:<id>": once, on any device), with a toast.

const CASES := 2  ## each challenge pays this many cases
const MAX_TOKENS := 12  ## per challenge (more than any target)

## id: what it asks (kind, words, target). cat: no two of one cat in a week. social: needs others.
## (shift counts measured with tests/challenge_shifts, the route bot holding its shifts back after N,
## a wasteful player: it upshifts early. At 3, 1 of 6 Vertical cities finish (9389); at 5, 1 of 8 cities;
## at 6, 0 of 8; at 10, 4 of 8. The owner's "3 shifts or fewer" on a Vertical city stays as asked.)
const POOL := [
	{"id": "vertical_3", "cat": "shift", "text": "Finish a Vertical city with 3 shifts or fewer", "n": 1},
	{"id": "few_10", "cat": "shift", "text": "Finish 2 cities with 10 shifts or fewer", "n": 2},
	{"id": "limit_10", "cat": "shift", "text": "Finish a city with a shift limit of 10 or less", "n": 1},
	{"id": "wallrun_3", "cat": "city", "text": "Finish 3 Wall-runs cities", "n": 3},
	{"id": "longjump_3", "cat": "city", "text": "Finish 3 Long jumps cities", "n": 3},
	{"id": "climb_3", "cat": "city", "text": "Finish 3 Climbing cities", "n": 3},
	{"id": "slides_3", "cat": "city", "text": "Finish 3 Slides cities", "n": 3},
	{"id": "new_3", "cat": "city", "text": "Clear 3 new cities", "n": 3},
	{"id": "beat_2", "cat": "city", "text": "Beat your best on 2 cities", "n": 2},
	{"id": "daily_3", "cat": "daily", "text": "Run the Daily city on 3 days", "n": 3},
	{"id": "dendless_2", "cat": "daily", "text": "Run Daily Endless on 2 days", "n": 2},
	{"id": "endless_800", "cat": "endless", "text": "Reach 800 m in Endless", "n": 800, "unit": "m"},
	{"id": "redline_500", "cat": "endless", "text": "Reach 500 m in Redline or bust", "n": 500, "unit": "m"},
	{"id": "set_1", "cat": "b2b", "text": "Finish a back-to-back set", "n": 1},
	{"id": "versus_2", "cat": "social", "text": "Win two 1v1s", "n": 2, "social": true},
	{"id": "coop_2", "cat": "social", "text": "Run co-op with friends on 2 days", "n": 2, "social": true},
	{"id": "knockout_1", "cat": "social", "text": "Win a Knockout", "n": 1, "social": true},
]

static var week_override := -1  ## (tests: pretend it's this week)
static var date_override := ""  ## (tests: pretend it's this Pacific date)


# ---- the week ------------------------------------------------------------------------------------

## Today in Pacific time (the Daily's own day when it's known), "YYYY-MM-DD".
static func today() -> String:
	if date_override != "":
		return date_override
	var b := _boards()
	if b:
		var d = b.get("daily")
		if d is Dictionary and String(d.get("today", "")) != "":
			return String(d["today"])
	return Time.get_date_string_from_unix_time(int(Time.get_unix_time_from_system() - 8.0 * 3600.0))


## Days since 1970-01-01 of a date.
static func _day(date: String) -> int:
	return int(floor(Time.get_unix_time_from_datetime_string(date + "T12:00:00") / 86400.0))


## The week a date is in: weeks counted from Monday 1970-01-05.
static func week_of(date: String) -> int:
	return int(floor((_day(date) - 4) / 7.0))


static func week() -> int:
	return week_override if week_override >= 0 else week_of(today())


## Days left in this week, today included (1 on Sunday).
static func days_left() -> int:
	return 7 - posmod(_day(today()) - 4, 7)


## The week's three, in POOL's order (solo first: the social one is last in POOL).
static func picks(w := -1) -> Array:
	if w < 0:
		w = week()
	var order := range(POOL.size())
	var h := ("bezel-week:%d" % w).sha256_buffer()
	for i in range(order.size() - 1, 0, -1):  # (Fisher-Yates on the hash's bytes)
		var j := (int(h[i % h.size()]) * 256 + int(h[(i * 7 + 3) % h.size()])) % (i + 1)
		var t = order[i]
		order[i] = order[j]
		order[j] = t
	var out := []
	var cats := {}
	var social := false
	for i in order:
		var c: Dictionary = POOL[i]
		if cats.has(c["cat"]) or (bool(c.get("social", false)) and social):
			continue
		cats[c["cat"]] = true
		social = social or bool(c.get("social", false))
		out.append(i)
		if out.size() == 3:
			break
	out.sort()
	return out.map(func(i): return POOL[i])


# ---- progress ------------------------------------------------------------------------------------

## This week's store (Cosmetics.weekly), a fresh one when the week's moved on.
static func _store() -> Dictionary:
	var cos := _cos()
	if cos == null:
		return {"w": week(), "p": {}}
	var wk: Dictionary = cos.get("weekly")
	if int(wk.get("w", -1)) != week():
		wk = {"w": week(), "p": {}}
		cos.set("weekly", wk)
	return wk


static func progress(c: Dictionary, wk := {}) -> int:
	if wk.is_empty():
		wk = _store()
	if int(wk.get("w", -1)) != week():
		return 0
	var toks: Array = (wk.get("p", {}) as Dictionary).get(String(c["id"]), [])
	if c.has("unit"):
		var best := 0
		for t in toks:
			if String(t).begins_with("d"):
				best = maxi(best, int(String(t).substr(1)))
		return mini(best, int(c["n"]))
	return mini(toks.size(), int(c["n"]))


static func done(c: Dictionary) -> bool:
	return progress(c) >= int(c["n"])


static func claim_key(c: Dictionary, w := -1) -> String:
	return "wk:%d:%s" % [week() if w < 0 else w, String(c["id"])]


static func claimed(c: Dictionary) -> bool:
	var cos := _cos()
	return cos != null and (cos.get("earned") as Dictionary).has(claim_key(c))


## For the Locker's panel: [{text, have, n, done, line}] this week.
static func lines() -> Array:
	var out := []
	for c in picks():
		var have := progress(c)
		var n := int(c["n"])
		var prog := ""
		if have >= n:
			prog = "Done"
		elif c.has("unit"):
			prog = "%d / %d %s" % [have, n, String(c["unit"])]
		elif n > 1:
			prog = "%d / %d" % [have, n]
		else:
			prog = ""
		out.append({"id": c["id"], "text": c["text"], "have": have, "n": n, "done": have >= n, "prog": prog})
	return out


## Something happened that a challenge might count. kind and info:
##   finish  {path, shifts, cap (shift limit, 0 none), new (first clear), faster (beat your best)}
##   twist   {path, twist}
##   set     {paths}           daily {date}        endless {dist, redline, daily, date}
##   versus  {id}              coop {code, date}   knockout {id}
## Returns the ids that were just completed (and paid).
static func note(kind: String, info: Dictionary) -> Array:
	var wk := _store()
	var p: Dictionary = wk["p"]
	var changed := false
	for c in picks():
		var tok := _token(c, kind, info)
		if tok == "":
			continue
		var id := String(c["id"])
		var toks: Array = p.get(id, [])
		if c.has("unit"):
			if int(tok.substr(1)) <= progress(c, wk):
				continue
			toks = [tok]  # (only the best distance is kept)
		elif toks.has(tok) or toks.size() >= MAX_TOKENS:
			continue
		else:
			toks.append(tok)
		p[id] = toks
		changed = true
	if changed:
		var cos := _cos()
		if cos:
			cos.call("_save")
	return settle()


## Pay every one of this week's that's done and not paid yet (after a note, and after the account's
## copy merged in). Returns the ids paid.
static func settle() -> Array:
	var cos := _cos()
	var paid := []
	if cos == null:
		return paid
	for c in picks():
		if done(c) and bool(cos.call("earn", claim_key(c), CASES, String(c["text"]))):
			paid.append(String(c["id"]))
	return paid


## What a challenge takes from an event: a token ("" it doesn't count).
static func _token(c: Dictionary, kind: String, info: Dictionary) -> String:
	var path := String(info.get("path", ""))
	var city := path.contains("/city_")
	match String(c["id"]):
		"vertical_3":
			return path if kind == "finish" and city and CityTags.has(path, "Vertical") and int(info.get("shifts", 99)) <= 3 else ""
		"few_10":
			return path if kind == "finish" and city and int(info.get("shifts", 99)) <= 10 else ""
		"limit_10":
			return path if kind == "finish" and int(info.get("cap", 0)) > 0 and int(info.get("cap", 0)) <= 10 else ""
		"wallrun_3":
			return path if kind == "finish" and city and CityTags.has(path, "Wall-runs") else ""
		"longjump_3":
			return path if kind == "finish" and city and CityTags.has(path, "Long jumps") else ""
		"climb_3":
			return path if kind == "finish" and city and CityTags.has(path, "Climbing") else ""
		"slides_3":
			return path if kind == "finish" and city and CityTags.has(path, "Slides") else ""
		"new_3":
			return path if kind == "finish" and city and bool(info.get("new", false)) else ""
		"beat_2":
			return path if kind == "finish" and bool(info.get("faster", false)) else ""
		"daily_3":
			return String(info.get("date", "")) if kind == "daily" else ""
		"dendless_2":
			return String(info.get("date", "")) if kind == "endless" and bool(info.get("daily", false)) else ""
		"endless_800":
			return "d%d" % int(info.get("dist", 0.0)) if kind == "endless" else ""
		"redline_500":
			return "d%d" % int(info.get("dist", 0.0)) if kind == "endless" and bool(info.get("redline", false)) else ""
		"twist_2":
			return path + "|" + String(info.get("twist", "")) if kind == "twist" and String(info.get("twist", "")) != "" else ""
		"blackout_1":
			return path if kind == "twist" and String(info.get("twist", "")) == "blackout" else ""
		"set_1":
			return "%x" % hash("|".join(info.get("paths", []))) if kind == "set" else ""
		"versus_2":
			return String(info.get("id", "")) if kind == "versus" else ""
		"coop_2":
			return String(info.get("date", today())) if kind == "coop" else ""
		"knockout_1":
			return String(info.get("id", "ko")) if kind == "knockout" else ""
	return ""


# ---- merging two copies (Cosmetics.merge) -------------------------------------------------------

## The account's "wk" and this device's: the newer week wins; the same week, each challenge's
## tokens are the union (a distance challenge keeps the best).
static func merge(a, b) -> Dictionary:
	var x: Dictionary = clean(a)
	var y: Dictionary = clean(b)
	if int(x["w"]) != int(y["w"]):
		return x if int(x["w"]) > int(y["w"]) else y
	var p := {}
	for id in (x["p"] as Dictionary).keys() + (y["p"] as Dictionary).keys():
		var all: Array = (x["p"] as Dictionary).get(id, []) + (y["p"] as Dictionary).get(id, [])
		var u := []
		for t in all:
			if not u.has(t):
				u.append(t)
		if u.any(func(t): return String(t).begins_with("d")) and u.all(func(t): return String(t).begins_with("d")):
			u.sort_custom(func(s, t): return int(String(s).substr(1)) > int(String(t).substr(1)))
			u = [u[0]]
		p[id] = u.slice(0, MAX_TOKENS)
	return {"w": int(x["w"]), "p": p}


## A "wk" from a file or the account, checked for shape ({w: -1, p: {}} when it isn't one).
static func clean(v) -> Dictionary:
	if not (v is Dictionary) or not (v.get("p") is Dictionary):
		return {"w": -1, "p": {}}
	var p := {}
	for id in (v["p"] as Dictionary):
		if v["p"][id] is Array:
			p[String(id)] = (v["p"][id] as Array).map(func(t): return String(t)).slice(0, MAX_TOKENS)
	return {"w": int(v.get("w", -1)), "p": p}


# ---- the autoloads (looked up, so this works in tests and the editor) ---------------------------

static func _cos() -> Node:
	var t := Engine.get_main_loop() as SceneTree
	return t.root.get_node_or_null(^"Cosmetics") if t else null


static func _boards() -> Node:
	var t := Engine.get_main_loop() as SceneTree
	return t.root.get_node_or_null(^"Boards") if t else null
