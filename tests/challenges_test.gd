extends Node
## Weekly challenges (scripts/modes/challenges.gd) and the Daily streak's cases (Boards.streak_reward):
## the week's three rotate by the week number (the same for everyone, three kinds, at most one social),
## progress counts each thing once, a challenge pays once, two devices' progress merges (union, newer
## week, an account copy without it), and days 3, 7 and 14 of the Daily's run pay a case once each.
## Daily Endless's days in a row come from the account like the Daily city's. The real saves are put
## back after.
##   godot --headless --path . res://tests/test_main.tscn -- --test=challenges

const Challenges := preload("res://scripts/modes/challenges.gd")
const EndlessStore := preload("res://scripts/modes/endless_store.gd")

var t := T.new("challenges")
var _keep := {}


func _keep_file(p: String) -> void:
	_keep[p] = FileAccess.get_file_as_string(p) if FileAccess.file_exists(p) else null


func _restore() -> void:
	for p in _keep:
		if _keep[p] == null:
			if FileAccess.file_exists(p):
				DirAccess.remove_absolute(ProjectSettings.globalize_path(p))
		else:
			var f := FileAccess.open(p, FileAccess.WRITE)
			f.store_string(String(_keep[p]))
			f.close()


## A week (from 2900 on) whose picks hold `id`.
func _week_with(id: String) -> int:
	for w in range(2900, 3400):
		if Challenges.picks(w).any(func(c): return String(c["id"]) == id):
			return w
	return -1


func _fresh() -> void:
	Cosmetics.cases = 0
	Cosmetics.earned = {}
	Cosmetics.weekly = {"w": -1, "p": {}}


func _ready() -> void:
	# (nothing goes to an account: no name, no server)
	Boards.api = "http://127.0.0.1:9"
	Boards.set("_profile", {})
	_keep_file(Cosmetics.FILE)
	_keep_file(Boards.STREAK_FILE)
	_keep_file(Menu.SAVED_CITIES)
	_keep_file(Level.WINGS_FILE)
	EndlessStore.streak_file = "user://test_endless_streak.json"
	_keep_file(EndlessStore.streak_file)

	# ---- the week and its three
	t.check("Monday to Sunday is one week", Challenges.week_of("2026-11-23") == Challenges.week_of("2026-11-29"), "")
	t.check("the next Monday is the next week", Challenges.week_of("2026-11-30") == Challenges.week_of("2026-11-23") + 1, "")
	Challenges.date_override = "2026-11-23"
	t.check("Monday: 7 days left", Challenges.days_left() == 7, str(Challenges.days_left()))
	Challenges.date_override = "2026-11-29"
	t.check("Sunday: the last day", Challenges.days_left() == 1, str(Challenges.days_left()))
	Challenges.date_override = ""
	var sets := {}
	var seen := {}
	var ok_shape := true
	for w in range(2900, 3100):
		var p := Challenges.picks(w)
		var cats := {}
		var social := 0
		for c in p:
			cats[c["cat"]] = true
			social += 1 if bool(c.get("social", false)) else 0
			seen[c["id"]] = true
		if p.size() != 3 or cats.size() != 3 or social > 1:
			ok_shape = false
		sets[str(p.map(func(c): return c["id"]))] = true
	t.check("every week: three, of three kinds, at most one needing others", ok_shape, "")
	t.check("the same week picks the same three", str(Challenges.picks(2916)) == str(Challenges.picks(2916)), "")
	t.check("weeks rotate (200 weeks, many different sets)", sets.size() > 60, str(sets.size()))
	t.check("every challenge in the pool comes up", seen.size() == Challenges.POOL.size(), "%d of %d" % [seen.size(), Challenges.POOL.size()])
	t.check("next week's three aren't this week's", str(Challenges.picks(2916)) != str(Challenges.picks(2917)), "")

	# ---- progress and paying once: two 1v1 wins
	_fresh()
	var w := _week_with("versus_2")
	Challenges.week_override = w
	var vs: Dictionary = Challenges.POOL.filter(func(c): return c["id"] == "versus_2")[0]
	Challenges.note("versus", {"id": "m1"})
	t.check("a 1v1 win: 1 of 2, nothing paid", Challenges.progress(vs) == 1 and Cosmetics.cases == 0, "%d %d" % [Challenges.progress(vs), Cosmetics.cases])
	Challenges.note("versus", {"id": "m1"})
	t.check("the same match again doesn't count", Challenges.progress(vs) == 1, str(Challenges.progress(vs)))
	var paid := Challenges.note("versus", {"id": "m2"})
	t.check("a second win: done, paid %d cases" % Challenges.CASES, paid == ["versus_2"] and Cosmetics.cases == Challenges.CASES and Challenges.claimed(vs), "%s %d" % [paid, Cosmetics.cases])
	Challenges.note("versus", {"id": "m3"})
	Challenges.settle()
	t.check("paid once (a third win, a second settle)", Cosmetics.cases == Challenges.CASES, str(Cosmetics.cases))
	t.check("a line says Done", Challenges.lines().any(func(l): return l["id"] == "versus_2" and l["prog"] == "Done"), str(Challenges.lines()))
	t.check("the save holds the week", (Cosmetics.data()["wk"] as Dictionary).get("w") == w, str(Cosmetics.data()["wk"]))
	Challenges.week_override = w + 1
	t.check("next week starts from nothing", Challenges.progress(vs) == 0, "")

	# ---- a Vertical city with 3 shifts or fewer
	_fresh()
	Challenges.week_override = _week_with("vertical_3")
	var vt: Dictionary = Challenges.POOL.filter(func(c): return c["id"] == "vertical_3")[0]
	var vert := "res://data/maps/city_10000_gear.json"
	var flat := ""
	for n in [10001, 10002, 10003, 10004, 10005, 10006, 10008, 10009]:
		var pth := "res://data/maps/city_%d_gear.json" % n
		if not CityTags.has(pth, "Vertical"):
			flat = pth
			break
	t.check("city 10000 is a Vertical city (the test's pick)", CityTags.has(vert, "Vertical"), str(CityTags.of(vert)))
	Challenges.note("finish", {"path": vert, "shifts": 4})
	t.check("4 shifts doesn't count", Challenges.progress(vt) == 0, "")
	Challenges.note("finish", {"path": flat, "shifts": 1})
	t.check("a city that isn't Vertical doesn't count", Challenges.progress(vt) == 0, flat)
	Challenges.note("twist", {"path": vert, "twist": "ice"})
	t.check("a twist run isn't a plain finish", Challenges.progress(vt) == 0, "")
	Challenges.note("finish", {"path": vert, "shifts": 3})
	t.check("3 shifts on a Vertical city: done and paid", Challenges.done(vt) and Cosmetics.cases == Challenges.CASES, str(Cosmetics.cases))

	# ---- a distance keeps the best
	_fresh()
	Challenges.week_override = _week_with("endless_800")
	var en: Dictionary = Challenges.POOL.filter(func(c): return c["id"] == "endless_800")[0]
	Challenges.note("endless", {"dist": 512.4, "redline": false, "daily": false})
	Challenges.note("endless", {"dist": 300.0, "redline": false, "daily": false})
	t.check("Endless: the best distance so far (512 of 800)", Challenges.progress(en) == 512 and Challenges.lines().any(func(l): return l["prog"] == "512 / 800 m"), str(Challenges.lines()))
	Challenges.note("endless", {"dist": 801.0, "redline": true, "daily": true, "date": "2026-11-24"})
	t.check("801 m: done", Challenges.done(en) and Cosmetics.cases == Challenges.CASES, str(Cosmetics.cases))

	# ---- two devices
	_fresh()
	w = _week_with("versus_2")
	Challenges.week_override = w
	Cosmetics.cases = 3
	Cosmetics.weekly = {"w": w, "p": {"versus_2": ["here1"]}}
	Cosmetics.merge({"owned": [], "equipped": {}, "cases": 3, "scrap": 0, "earned": {}, "opened": 0, "wk": {"w": w, "p": {"versus_2": ["there1"]}}})
	t.check("merged: a win from each device is two", Challenges.progress(vs) == 2, str(Cosmetics.weekly))
	await get_tree().process_frame
	t.check("...so it pays on the merge", Challenges.claimed(vs) and Cosmetics.cases == 3 + Challenges.CASES, str(Cosmetics.cases))
	# the other device already claimed it: no second payment
	_fresh()
	Cosmetics.cases = 5
	Cosmetics.weekly = {"w": w, "p": {"versus_2": ["here1"]}}
	Cosmetics.merge({"owned": [], "equipped": {}, "cases": 5, "scrap": 0, "earned": {Challenges.claim_key(vs): true}, "opened": 0,
		"wk": {"w": w, "p": {"versus_2": ["there1", "there2"]}}})
	await get_tree().process_frame
	t.check("claimed on the other device: not paid again here", Cosmetics.cases == 5 and Challenges.done(vs), str(Cosmetics.cases))
	# an account copy from an older week, or none at all (an old server), doesn't wipe this week's
	_fresh()
	Cosmetics.weekly = {"w": w, "p": {"versus_2": ["here1"]}}
	Cosmetics.merge({"owned": [], "equipped": {}, "cases": 0, "scrap": 0, "earned": {}, "opened": 0, "wk": {"w": w - 1, "p": {"versus_2": ["old1", "old2"]}}})
	t.check("an older week's copy: this week's stays", Challenges.progress(vs) == 1 and int(Cosmetics.weekly["w"]) == w, str(Cosmetics.weekly))
	Cosmetics.merge({"owned": [], "equipped": {}, "cases": 0, "scrap": 0, "earned": {}, "opened": 0})
	t.check("an account copy without the week's (old server): this device's stays", Challenges.progress(vs) == 1, str(Cosmetics.weekly))
	var m := Challenges.merge({"w": w, "p": {"endless_800": ["d300"]}}, {"w": w, "p": {"endless_800": ["d650"]}})
	t.check("a distance merges to the best", m["p"]["endless_800"] == ["d650"], str(m))
	t.check("junk merges to nothing", Challenges.clean("junk")["w"] == -1 and Challenges.clean({"w": 3, "p": 7})["w"] == -1, "")
	Challenges.week_override = -1

	# ---- the Daily's run of days: a case on days 3, 7 and 14
	_fresh()
	DirAccess.remove_absolute(ProjectSettings.globalize_path(Boards.STREAK_FILE))
	t.check("no run yet: Day 3 is next", Boards.streak_next("2026-11-01") == "Day 3: a case", Boards.streak_next("2026-11-01"))
	for d in ["2026-11-01", "2026-11-02"]:
		Boards.played_daily(d)
	t.check("two days: nothing yet", Cosmetics.cases == 0, str(Cosmetics.cases))
	t.check("...Day 3 is next", Boards.streak_next("2026-11-02") == "Day 3: a case" and Boards.streak_next("2026-11-03") == "Day 3: a case", Boards.streak_next("2026-11-03"))
	Boards.played_daily("2026-11-03")
	t.check("day 3: a case", Cosmetics.cases == 1 and Cosmetics.earned.has("streak:3:2026-11-03"), str(Cosmetics.earned))
	Boards.played_daily("2026-11-03")
	t.check("day 3 again the same day: not again", Cosmetics.cases == 1, str(Cosmetics.cases))
	t.check("...Day 7 is next", Boards.streak_next("2026-11-03") == "Day 7: a case", Boards.streak_next("2026-11-03"))
	for i in range(4, 8):
		Boards.played_daily("2026-11-%02d" % i)
	t.check("day 7: another", Cosmetics.cases == 2 and Cosmetics.earned.has("streak:7:2026-11-07"), str(Cosmetics.cases))
	for i in range(8, 15):
		Boards.played_daily("2026-11-%02d" % i)
	t.check("day 14: a third, and nothing after", Cosmetics.cases == 3 and Boards.streak_next("2026-11-14") == "", "%d '%s'" % [Cosmetics.cases, Boards.streak_next("2026-11-14")])
	for i in range(15, 22):
		Boards.played_daily("2026-11-%02d" % i)
	t.check("days 15 to 21 pay nothing", Cosmetics.cases == 3, str(Cosmetics.cases))
	# a day missed: the run starts again, and its day 3 pays again
	for d in ["2026-11-25", "2026-11-26", "2026-11-27"]:
		Boards.played_daily(d)
	t.check("a new run of days: its day 3 pays", Cosmetics.cases == 4 and Cosmetics.earned.has("streak:3:2026-11-27"), str(Cosmetics.cases))
	# the account's run of days reaching day 3 on another device the same day: one case
	t.check("the same milestone and day from two devices pays once", not Boards.streak_reward(3, "2026-11-27") and Cosmetics.cases == 4, "")

	# ---- Daily Endless's days in a row ride the account save
	DirAccess.remove_absolute(ProjectSettings.globalize_path(EndlessStore.streak_file))
	EndlessStore.mark_daily_played("2026-11-20", 400.0)
	t.check("this device's Daily Endless days go up with the save", Boards.call("_local_save").get("edaily") == {"last": "2026-11-20", "count": 1}, str(Boards.call("_local_save").get("edaily")))
	Boards.call("_write_local_save", {"saved": Menu.saved_cities(), "wings": {}, "edaily": {"last": "2026-11-23", "count": 6}})
	t.check("the account's later run comes down", EndlessStore.streak_days("2026-11-23") == 6 and EndlessStore.day_best("2026-11-20") == 400.0, str(EndlessStore.streak()))
	Boards.call("_write_local_save", {"saved": Menu.saved_cities(), "wings": {}, "edaily": {"last": "2026-11-21", "count": 9}})
	t.check("an older run from the account doesn't wind it back", EndlessStore.streak_days("2026-11-23") == 6, str(EndlessStore.streak()))

	_restore()
	EndlessStore.streak_file = EndlessStore.STREAK_FILE
	Cosmetics.call("_load")
	t.finish(get_tree())
