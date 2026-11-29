class_name BackToBack
extends RefCounted
## Back to back (owner 2026-11-23: "back to back sounds awesome"): a set of 3 or 5 random cities (of
## the style picked on Solo's City row) run one after another on one clock. Each city is a normal
## run (its own clock starts when you move, so loading never counts; its time goes on its board as
## usual); the set's clock is the sum. The level shows the set's clock; the last finish opens the
## set's results (Menu.open_results with "b2b"). Bests per set size and style, on this computer.

const COUNTS := [3, 5]

static var count := 3  ## the size picked on the Solo row
static var cities: Array = []  ## the set being run (paths); empty: none
static var style := ""
static var leg := 0  ## which city of the set you're on
static var legs: Array = []  ## ticks for each city done


static func active() -> bool:
	return not cities.is_empty()


## Is this level the set's city you're on now?
static func on(path: String) -> bool:
	return active() and leg < cities.size() and String(cities[leg]) == path


static func start(paths: Array, sty: String) -> void:
	cities = paths.duplicate()
	style = sty
	leg = 0
	legs = []


static func stop() -> void:
	cities = []
	legs = []
	leg = 0


## The clock before the city you're on: the cities done.
static func base() -> int:
	var t := 0
	for x in legs:
		t += int(x)
	return t


## A city of the set finished: true when that was the last.
static func done_leg(ticks: int) -> bool:
	legs.append(ticks)
	leg += 1
	return leg >= cities.size()


static func step_count(d: int) -> void:
	count = COUNTS[wrapi(COUNTS.find(count) + d, 0, COUNTS.size())]


## Bests belong to a set: those cities in that order (owner 2026-11-23: "back to back times should
## be set dependent, not for the whole category"). The recent sets are kept, newest first, so you
## can run one again: [{cities, best, style, at}].
const KEEP := 300  ## sets with a best kept (the oldest go past this)
const SETS_FILE := "user://b2b_sets.json"  ## {bests: {key: {cities, best, style, at}}, saved: [key, newest first]}


static func set_key(paths: Array) -> String:
	return "|".join(paths)


static func _load() -> Dictionary:
	var out := {"bests": {}, "saved": []}
	if not FileAccess.file_exists(SETS_FILE):
		return out
	var d = JSON.parse_string(FileAccess.get_file_as_string(SETS_FILE))
	if d is Dictionary:
		out["bests"] = d.get("bests", {})
		out["saved"] = d.get("saved", [])
	elif d is Array:
		# (the first version kept every set run in a list: their bests stay, none counts as saved)
		for e in d:
			if e is Dictionary:
				out["bests"][set_key(e.get("cities", []))] = e
	return out


static func _store(d: Dictionary) -> void:
	var f := FileAccess.open(SETS_FILE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(d))
		f.close()


## The sets you saved (owner 2026-11-24: "only save set when chosen"), newest first, with their bests.
static func sets() -> Array:
	var d := _load()
	var out := []
	for k in d["saved"]:
		if (d["bests"] as Dictionary).has(k):
			out.append(d["bests"][k])
	return out


static func best_of(paths: Array) -> int:
	return int((_load()["bests"] as Dictionary).get(set_key(paths), {}).get("best", 0))


static func is_saved(paths: Array) -> bool:
	return (_load()["saved"] as Array).has(set_key(paths))


## Save a set (its results' Save set) to run again from Levels; or take it off the list.
static func save_set(paths: Array, on := true) -> void:
	var d := _load()
	var k := set_key(paths)
	(d["saved"] as Array).erase(k)
	if on and (d["bests"] as Dictionary).has(k):
		(d["saved"] as Array).push_front(k)
	_store(d)


## A set's total: kept as its best if it is one. Returns the best before (0: the first time).
static func submit_set(paths: Array, sty: String, total: int) -> int:
	var d := _load()
	var b: Dictionary = d["bests"]
	var k := set_key(paths)
	var prev := int(b.get(k, {}).get("best", 0))
	b[k] = {"cities": paths.duplicate(), "best": total if prev <= 0 else mini(prev, total), "style": sty,
		"at": int(Time.get_unix_time_from_system())}
	if b.size() > KEEP:
		# (the oldest unsaved ones go)
		var ks := b.keys().filter(func(x): return not (d["saved"] as Array).has(x))
		ks.sort_custom(func(a, c): return int(b[a].get("at", 0)) < int(b[c].get("at", 0)))
		for x in ks.slice(0, b.size() - KEEP):
			b.erase(x)
	_store(d)
	return prev
