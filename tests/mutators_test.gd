extends Node
## Twists (scripts/modes/mutators.gd; owner 2026-11-24): each one changes what it says and nothing else,
## off is exactly off (the player's numbers as they were, restart after restart), Double speed runs the
## same 1/120 s step twice as often (and stops under pause and when the level goes), No wall-runs only
## goes where the known line has none, the pick only applies to the place it was run for (never a 1v1,
## co-op free run, the Daily or Back to back), and a twist finish keeps nothing but its own best (no
## best, board time or "cleared"). No screen picks one now: a few easter-egg cities always run one
## (data/twist_cities.json, Mutators.egg), and those runs count as plain ones.
##   godot --headless --path . res://tests/test_main.tscn -- --test=mutators

const Mutators := preload("res://scripts/modes/mutators.gd")
var t := T.new("mutators")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _backup(path: String) -> Variant:
	return FileAccess.get_file_as_string(path) if FileAccess.file_exists(path) else null


func _restore(path: String, v: Variant) -> void:
	if v == null:
		if FileAccess.file_exists(path):
			DirAccess.remove_absolute(path)
	else:
		var f := FileAccess.open(path, FileAccess.WRITE)
		f.store_string(String(v))
		f.close()


## Highest the feet get after a standing jump (2 s of ticks, from the spot it starts on).
func _jump_apex(p: Player, lv: Level) -> float:
	lv.restart()
	var y0 := p.global_position.y
	for k in 30:
		p.tick(PlayerInput.new(), 1.0 / 120.0)
	y0 = p.global_position.y
	var top := y0
	for k in 240:
		var i := PlayerInput.new()
		i.jump = k < 3
		p.tick(i, 1.0 / 120.0)
		top = maxf(top, p.global_position.y)
	return top - y0


## Speed after a second of running from standing.
func _run_speed(p: Player, lv: Level, secs := 0.5) -> float:
	lv.restart()
	for k in 30:
		p.tick(PlayerInput.new(), 1.0 / 120.0)
	for k in int(secs * 120):
		var i := PlayerInput.new()
		i.move_y = PlayerInput.MOVE_Q
		p.tick(i, 1.0 / 120.0)
	return p.hspeed


func _ready() -> void:
	Boards.api = ""
	var keep_bests = _backup(RunStats.BESTS)
	var keep_twist = _backup(Mutators.BEST_FILE)
	_restore(Mutators.BEST_FILE, null)
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	if lv.menu == null:
		var mm := Menu.new()
		mm.level = lv
		lv.add_child(mm)
		lv.menu = mm
		await _frames(2)
	var p := lv.player
	p.manual = true
	var path := lv.route_path()
	# off: nothing changes
	Mutators.pick = ""
	lv.restart()
	var base := {}
	for k in Mutators._keys():
		base[k] = p.get(k)
	t.check("off: no twist on the run", Mutators.current == "" and not Mutators.on(), Mutators.current)
	var apex0 := _jump_apex(p, lv)
	var run0 := _run_speed(p, lv)
	var run0s := _run_speed(p, lv, 0.2)
	# the pick applies only to the place it was run for
	Mutators.pick = "low_grav"
	Mutators.arm("res://levels/somewhere_else.tscn")
	lv.restart()
	t.check("scope: a pick for another place stays off here", Mutators.current == "", Mutators.current)
	Mutators.arm(path)
	lv.restart()
	t.check("scope: run from the Levels screen here, it's on", Mutators.current == "low_grav", Mutators.current)
	var apex := _jump_apex(p, lv)
	t.check("low gravity: a standing jump goes higher (%.2f m vs %.2f m)" % [apex, apex0], apex > apex0 * 1.3, "")
	t.check("low gravity: running is the same", absf(_run_speed(p, lv) - run0) < 0.05, "")
	# restarts don't compound, and off is exactly off
	lv.restart()
	lv.restart()
	t.check("restarts don't compound (air gravity %.3f)" % p.air_gravity_scale, is_equal_approx(p.air_gravity_scale, float(base["air_gravity_scale"]) * 0.72), "")
	Mutators.pick = ""
	lv.restart()
	var same := true
	for k in base:
		same = same and p.get(k) == base[k]
	t.check("off again: every number back as it was", same, "")
	t.check("off again: the same jump", absf(_jump_apex(p, lv) - apex0) < 0.001, "")
	# ice
	Mutators.pick = "ice"
	lv.restart()
	var run_ice := _run_speed(p, lv, 0.2)
	t.check("ice: a fifth of a second of running gets you less speed (%.1f vs %.1f m/s)" % [run_ice, run0s], run_ice < run0s * 0.9, "")
	t.check("ice: about half the grip (eased for the easter-egg cities)", is_equal_approx(p.shoe_grip, float(base["shoe_grip"]) * 0.55), str(p.shoe_grip))
	# no wall-runs
	Mutators.pick = "no_wallrun"
	t.check("no wall-runs: not on a route whose line isn't known", not Mutators.allowed("no_wallrun", path), "")
	var tagged := ""
	var clean := ""
	for n in range(10000, 10300):
		var cp := "res://data/maps/city_%d_gear.json" % n
		if CityTags.of(cp).is_empty() and not CityTags.has(cp, "Wall-runs"):
			if clean == "" and CityTags.has(cp, "Fast") == false and not CityTags.of(cp).is_empty():
				clean = cp
		if tagged == "" and CityTags.has(cp, "Wall-runs"):
			tagged = cp
		if clean == "" and not CityTags.of(cp).is_empty() and not CityTags.has(cp, "Wall-runs"):
			clean = cp
	t.check("no wall-runs: not on a city whose line has one (%s)" % tagged.get_file(), tagged != "" and not Mutators.allowed("no_wallrun", tagged), "")
	t.check("no wall-runs: fine on one without (%s)" % clean.get_file(), clean != "" and Mutators.allowed("no_wallrun", clean), "")
	t.check("no wall-runs: a random city picks one without", Mutators.allowed("no_wallrun", "random:city"), "")
	Mutators._tune(p, "no_wallrun")
	t.check("no wall-runs: a wall you're running along doesn't catch", not p.call("_runnable", Vector3(1, 0, 0), Vector3(0, 0, -9)), "")
	Mutators._tune(p, "")
	t.check("...and with it off, it does", p.call("_runnable", Vector3(1, 0, 0), Vector3(0, 0, -9)), "")
	# tiny
	Mutators.pick = "tiny"
	lv.restart()
	var sh: CylinderShape3D = p.get("_shape")
	t.check("tiny: half the height, a little narrower", is_equal_approx(sh.height, float(base["stand_height"]) * 0.5) and is_equal_approx(sh.radius, float(base["radius"]) * 0.8), "%s %s" % [sh.height, sh.radius])
	t.check("tiny: the eye's at half height", is_equal_approx(p.stand_eye, float(base["stand_eye"]) * 0.5), str(p.stand_eye))
	t.check("tiny: the same reach (mantle %.2f m) and jump" % p.mantle_reach, p.mantle_reach == 2.1 and p.jump_speed_u == 305.0, "")
	Mutators.pick = ""
	lv.restart()
	t.check("tiny off: full size again", is_equal_approx(sh.height, float(base["stand_height"])) and is_equal_approx(sh.radius, float(base["radius"])), "")
	# double speed: the clock, not the numbers
	Mutators.pick = "double"
	lv.restart()
	lv.running = true
	await _frames(3)
	t.check("double speed: the game runs twice as fast, the step the sim takes stays 1/120 s",
		Engine.time_scale == 2.0 and Engine.physics_ticks_per_second == 240, "%s %s" % [Engine.time_scale, Engine.physics_ticks_per_second])
	get_tree().paused = true
	await _frames(2)
	t.check("double speed: normal under a menu or pause", Engine.time_scale == 1.0 and Engine.physics_ticks_per_second == 120, "")
	get_tree().paused = false
	await _frames(2)
	t.check("double speed: back on after", Engine.time_scale == 2.0, "")
	lv.set("_at_title", true)
	await _frames(2)
	t.check("double speed: normal behind the title", Engine.time_scale == 1.0, "")
	lv.set("_at_title", false)
	Mutators.pick = ""
	lv.restart()
	await _frames(2)
	t.check("double speed off: the clock's normal", Engine.time_scale == 1.0 and Engine.physics_ticks_per_second == 120, "")
	# where a twist never goes
	Mutators.pick = "ice"
	Mutators.arm(path)
	BackToBack.cities = [path]
	BackToBack.leg = 0
	t.check("never in Back to back", Mutators.for_level(lv) == "", "")
	BackToBack.stop()
	Coop.use_links({"id": "TWIST", "level": path}, {})
	t.check("never in co-op free run", Mutators.for_level(lv) == "", "")
	Mutators.coop_twist = func(): return "ice"
	t.check("co-op: only a Knockout round's own twist", Mutators.for_level(lv) == "ice", "")
	Mutators.coop_twist = Callable()
	Coop.leave()
	var dkeep: Dictionary = Boards.daily
	Boards.daily = {"level": path, "date": "2026-11-24", "today": "2026-11-24"}
	t.check("never on the Daily", Mutators.for_level(lv) == "", "")
	Boards.daily = dkeep
	# a twist finish: only its own best
	var before := RunStats.best_for(path)
	Mutators.pick = "low_grav"
	lv.restart()
	lv.set("_timing", true)
	lv.run_ticks = 700
	lv.running = false
	lv.call("_on_finished")
	await get_tree().create_timer(0.9).timeout
	t.check("finish: your best here is untouched", RunStats.best_for(path) == before, "%d %d" % [RunStats.best_for(path), before])
	t.check("finish: its best with Low gravity is kept", Mutators.best(path, "low_grav") == 700, str(Mutators.best(path, "low_grav")))
	if lv.menu.mode == Menu.Mode.CARD:
		lv.menu.call("_card_next", true)  # (the demo level's closing card, then the results)
		await _frames(2)
	var labels := lv.menu.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("finish: the results say it's a twist run, off the boards", labels.any(func(x): return String(x).contains("Low gravity · twist runs aren't on the boards")), "")
	# the Levels panel's row
	var m: Menu = lv.menu
	Mutators.pick = ""
	m.call("_open_routes", Menu.Mode.TITLE)
	await _frames(2)
	m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
	m.call("_build_routes")
	await _frames(2)
	labels = m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	# (owner 2026-11-24: "remove the twist option for now": no Twist row; twists are easter-egg cities)
	t.check("Levels: no Twist row any more", not labels.has("Twist") and not (m.call("_place_opts", {"path": Menu.RANDOM_CITY}) as Array).has("twist"), "")
	# easter-egg cities: a listed city always has its twist, and it counts as a plain run
	var eggs = JSON.parse_string(FileAccess.get_file_as_string(Mutators.EGG_FILE))
	var any_egg := ""
	var egg_id := ""
	for id in ["tiny", "ice", "blackout"]:
		if eggs is Dictionary and not (eggs.get(id, []) as Array).is_empty():
			any_egg = String(eggs[id][0])
			egg_id = id
			break
	t.check("eggs: the list has cities for Tiny runner, Ice and Blackout", eggs is Dictionary and ["tiny", "ice", "blackout"].all(func(i): return not (eggs.get(i, []) as Array).is_empty()), str(eggs))
	t.check("eggs: a listed city has its twist; another city has none", Mutators.egg(any_egg) == egg_id and Mutators.egg(path) == "", "%s %s" % [any_egg, Mutators.egg(path)])
	Mutators.pick = ""
	Mutators.armed = ""
	lv.restart()
	get_tree().paused = false
	_restore(RunStats.BESTS, keep_bests)
	_restore(Mutators.BEST_FILE, keep_twist)
	t.finish(get_tree())
