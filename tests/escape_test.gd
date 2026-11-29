extends Node
## Escape (scripts/modes/escape.gd; owner 2026-11-24): the chaser's logic and its place in a run.
##   pace       it rolls at its base, a notch faster for every shift, never past its top
##   head start it waits WAKE s of the run's clock (and never moves while the clock doesn't), from LEAD m
##              behind the start
##   catch      a runner who stops is caught; doubling back into it catches you too
##   escape     a runner faster than it gets away; the gap is how far ahead; it never falls more than
##              LEASH m behind
##   shifts     the same 10 m/s runner gets away with no shifts and is caught after four (the cost)
##   your route it follows the trail you ran (round a corner, not across it)
##   in a city  the pick only applies to the place it was armed for (never Endless, never off-city); the
##              run's node steps it on the player's tick, counts manual shifts, ends the run when caught,
##              and a restart puts it back; the record keeps getting away over being caught
##   godot --headless --path . res://tests/test_main.tscn -- --test=escape

const Chase := preload("res://scripts/modes/escape_chase.gd")
const Escape := preload("res://scripts/modes/escape.gd")
const Run := preload("res://scripts/modes/escape_run.gd")
const DT := 1.0 / 120.0
var t := T.new("escape")


## Runs a runner along `path_fn(time) -> Vector3` for `secs` with the clock on; returns the chase.
func _drive(ch, path_fn: Callable, secs: float, shifts_at := []) -> void:
	var k := 0
	while k < int(secs * 120.0):
		var tm := k * DT
		for s in shifts_at:
			if absf(float(s) - tm) < DT * 0.5:
				ch.on_shift()
		ch.step(path_fn.call(tm), true, DT)
		k += 1
		if ch.over():
			return


func _ready() -> void:
	# ---- pace ----
	var ch := Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	t.in_range("base pace", ch.speed(), 9.49, 9.51, " m/s")
	ch.on_shift()
	ch.on_shift()
	t.in_range("two shifts: two notches", ch.speed(), ch.base + 2 * ch.notch - 0.01, ch.base + 2 * ch.notch + 0.01, " m/s")
	for i in 20:
		ch.on_shift()
	t.in_range("never past its top", ch.speed(), ch.top - 0.01, ch.top + 0.01, " m/s")

	# ---- head start: nothing while the clock's off, then WAKE s of clock ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	for k in 600:
		ch.step(Vector3.ZERO, false)
	t.check("clock off: it waits", ch.state == Chase.S.WAITING and ch.t == 0.0)
	for k in int((Chase.WAKE - 0.05) * 120):
		ch.step(Vector3.ZERO, true)
	t.check("still waiting just before WAKE s", ch.state == Chase.S.WAITING)
	t.in_range("it wakes LEAD m behind the start", ch.gap(), Chase.LEAD - 0.01, Chase.LEAD + 0.01, " m")

	# ---- catch: stand still at the start ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	_drive(ch, func(_tm): return Vector3.ZERO, 20.0)
	var want := Chase.WAKE + (Chase.LEAD - Chase.CATCH) / ch.base
	t.check("standing still: caught", ch.state == Chase.S.CAUGHT)
	t.in_range("...when it covers the head start", ch.t, want - 0.02, want + 0.02, " s")

	# ---- escape: a runner at 12 m/s up the line, 400 m ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	_drive(ch, func(tm): return Vector3(0, 0, -12.0 * tm), 400.0 / 12.0)
	ch.finish()
	t.check("12 m/s for 400 m: escaped", ch.state == Chase.S.ESCAPED, "closest %.1f m, ahead %.1f m" % [ch.closest, ch.gap_end])
	t.check("...ahead at the line, never closer than at the start", ch.gap_end > 30.0 and ch.closest >= Chase.LEAD + 12.0 * Chase.WAKE - 1.0)
	# leash: a runner at 20 m/s never gets more than LEASH m ahead
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	var most := 0.0
	for k in 120 * 30:
		ch.step(Vector3(0, 0, -20.0 * k * DT), true)
		if ch.state == Chase.S.ROLLING:
			most = maxf(most, ch.gap())
	t.in_range("leash: never more than LEASH m behind", most, Chase.LEASH - 0.5, Chase.LEASH + 0.5, " m")

	# ---- shifts cost: the same 10 m/s runner, no shifts vs four early ----
	var a := Chase.new()
	a.reset(Vector3.ZERO, Vector3.BACK)
	_drive(a, func(tm): return Vector3(0, 0, -10.0 * tm), 60.0)
	var b := Chase.new()
	b.reset(Vector3.ZERO, Vector3.BACK)
	_drive(b, func(tm): return Vector3(0, 0, -10.0 * tm), 60.0, [1.0, 2.0, 3.0, 5.0])
	t.check("10 m/s, no shifts: never caught in a minute", a.state == Chase.S.ROLLING, "gap %.1f m" % a.gap())
	t.check("10 m/s, four shifts: caught (%.1f m/s against 10)" % b.speed(), b.state == Chase.S.CAUGHT, "at %.1f s" % b.t)

	# ---- your route: an L (40 m north, then 40 m east); it turns the corner ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	var ell := func(tm: float) -> Vector3:
		var d := 10.0 * tm
		return Vector3(0, 0, -d) if d <= 40.0 else Vector3(d - 40.0, 0, -40.0)
	_drive(ch, ell, 8.0)
	var corner_d := Chase.LEAD + 40.0
	var at_corner: Vector3 = ch.at(corner_d)
	var past: Vector3 = ch.at(corner_d + 10.0)
	t.check("the trail turns where you turned", at_corner.distance_to(Vector3(0, 0, -40)) < 0.8 and past.distance_to(Vector3(10, 0, -40)) < 0.8,
		"corner %s, 10 m on %s" % [at_corner, past])
	t.in_range("gap is along your route, not straight", ch.gap(), 0.0, 1000.0)
	t.check("its heading after the corner is east", ch.heading(corner_d + 10.0).dot(Vector3.RIGHT) > 0.9)

	# ---- doubling back into it ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	var back := func(tm: float) -> Vector3:
		return Vector3(0, 0, -minf(9.0 * tm, 50.0)) if tm < 6.0 else Vector3(0, 0, -50.0 + 12.0 * (tm - 6.0))
	_drive(ch, back, 20.0)
	t.check("running back into it: caught", ch.state == Chase.S.CAUGHT, "at %.1f s, gap along the trail %.1f m" % [ch.t, ch.gap()])

	# ---- a switchback: 60 m north, a step east, back south past its own trail; it passes 1.5 m from you
	# but 60 m behind along your route: no catch (long cities do this) ----
	ch = Chase.new()
	ch.reset(Vector3.ZERO, Vector3.BACK)
	var sw := func(tm: float) -> Vector3:
		if tm < 5.0:
			return Vector3(0, 0, -12.0 * tm)
		if tm < 5.125:
			return Vector3(12.0 * (tm - 5.0), 0, -60.0)
		return Vector3(1.5, 0, -60.0 + 12.0 * (tm - 5.125))
	var near := INF
	var gap_near := 0.0
	for k in 120 * 9:
		var pos: Vector3 = sw.call(k * DT)
		ch.step(pos, true)
		if ch.state == Chase.S.ROLLING and pos.distance_to(ch.wall_pos()) < near:
			near = pos.distance_to(ch.wall_pos())
			gap_near = ch.gap()
	t.check("a switchback past its own trail: no catch", ch.state == Chase.S.ROLLING and near < Chase.TOUCH and gap_near > Chase.TOUCH_GAP,
		"passed %.1f m from it, %.0f m behind along the route" % [near, gap_near])

	# ---- the record: getting away beats being caught; more ahead; nearer the end ----
	t.check("record: escaped beats caught", Run.better({"escaped": true, "gap": 2.0}, {"escaped": false, "left": 1.0}))
	t.check("record: caught never beats escaped", not Run.better({"escaped": false, "left": 1.0}, {"escaped": true, "gap": 2.0}))
	t.check("record: the faster escape", Run.better({"escaped": true, "gap": 80.0, "secs": 40.0}, {"escaped": true, "gap": 80.0, "secs": 41.5}))
	t.check("record: not a slower one", not Run.better({"escaped": true, "gap": 80.0, "secs": 45.0}, {"escaped": true, "gap": 80.0, "secs": 41.5}))
	t.check("record: nearer the end", Run.better({"escaped": false, "left": 100.0}, {"escaped": false, "left": 200.0}))
	t.check("record: first one counts", Run.better({"escaped": false, "left": 300.0}, {}))

	await _in_city()
	t.finish(get_tree())


## A finish with Escape on, with the menu there as in the game: only the Escape record moves (no best, board
## time, replay or ghost), and its result page opens. The files it could touch are put back.
func _off_boards(lv: Level, path: String) -> void:
	var keep := {}
	for f in [RunStats.BESTS, Run.BEST_FILE]:
		keep[f] = FileAccess.get_file_as_string(f) if FileAccess.file_exists(f) else null
	if FileAccess.file_exists(Run.BEST_FILE):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(Run.BEST_FILE))
	if lv.menu == null:
		var mm := Menu.new()
		mm.level = lv
		lv.add_child(mm)
		lv.menu = mm
		await get_tree().process_frame
	lv.headless = false
	var replay_before = Replays.last.duplicate()
	var best_before := RunStats.best_for(path)
	lv.restart()
	var p := lv.player
	for k in 3:
		var i := PlayerInput.new()
		i.move_y = PlayerInput.MOVE_Q
		p.tick(i, DT)
	var goal: Node3D = null
	for tr in lv.triggers:
		if tr.kind == "goal":
			goal = tr
	p.global_position = goal.global_position + Vector3(0, 0.3, 0)
	for k in 4:
		if lv.running:
			p.tick(PlayerInput.new(), DT)
	var rec := Run.best(path)
	t.check("a finish with Escape on: escaped, the Escape record kept", bool(rec.get("escaped", false)), str(rec))
	t.check("...no best or board time", RunStats.best_for(path) == best_before, "%d -> %d" % [best_before, RunStats.best_for(path)])
	t.check("...no replay", Replays.last == replay_before)
	await get_tree().create_timer(1.0).timeout  # (the result opens 0.7 s after the line)
	t.check("...and its own result page", bool(lv.menu._results.get("escape", false)) and bool(lv.menu._results.get("escaped", false)))
	lv.menu.call("resume")
	lv.headless = true
	for f in keep:
		if keep[f] == null:
			if FileAccess.file_exists(f):
				DirAccess.remove_absolute(ProjectSettings.globalize_path(f))
		else:
			var fh := FileAccess.open(f, FileAccess.WRITE)
			fh.store_string(String(keep[f]))
			fh.close()


## A real city: the pick and arming, the node on the tick, a catch ending the run, a restart.
func _in_city() -> void:
	Boards.api = ""
	Boards.ghost_dir = "user://escape_test_%d" % OS.get_process_id()
	Menu.booted = true
	t.check("allowed: random city and cities only", Escape.allowed("random:city") and Escape.allowed("res://data/maps/city_10000_gear.json")
		and not Escape.allowed("res://levels/overpass.tscn") and not Escape.allowed("endless://run"))
	var mpath := "res://data/maps/city_10000_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var lv := MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	lv.headless = true
	add_child(lv)
	var sim := Sim.new(get_tree()).use_player(lv.player)
	await sim.settle(20)
	var p := lv.player
	Escape.pick = false
	lv.restart()
	t.check("not picked: no Escape", not Escape.on() and lv.get_node_or_null("Escape") == null)
	Escape.pick = true
	Escape.arm("res://data/maps/city_99_gear.json")
	lv.restart()
	t.check("picked for another place: no Escape here", not Escape.on())
	Escape.arm(mpath)
	lv.restart()
	var run = lv.get_node_or_null("Escape")
	t.check("picked and armed here: Escape on, its node in the level", Escape.on() and run != null)
	await get_tree().process_frame
	var ch = run.get("chase")
	# start the clock with a step, then a manual shift up from a run-up, then stand still
	sim.place(lv.get_node("Spawn").global_position, p.yaw, Vector3.ZERO, 0)
	lv.restart()
	ch = run.get("chase")
	for k in 3:
		var i := PlayerInput.new()
		i.move_y = PlayerInput.MOVE_Q
		p.tick(i, DT)
	t.check("the clock started on the first step", bool(lv._timing))
	var s0: int = ch.shifts
	var up := PlayerInput.new()
	up.shift = 1
	p.velocity = Vector3(0, 0, -11.0)  # (a shift up needs the speed for the gear above)
	p.tick(up, DT)
	await get_tree().process_frame
	t.check("a manual shift is a notch", int(ch.shifts) == s0 + 1, "shifts %d, gear %d" % [ch.shifts, Dims.dim()])
	var n := 0
	while lv.running and n < 120 * 15:
		p.tick(PlayerInput.new(), DT)
		n += 1
	t.check("standing there: caught, the run's over", int(ch.state) == Chase.S.CAUGHT and not lv.running, "after %.1f s" % (n / 120.0))
	t.check("caught: the runner's stopped", not p.is_physics_processing())
	lv.restart()
	ch = run.get("chase")
	t.check("restart: the chase starts over", int(ch.state) == Chase.S.WAITING and int(ch.shifts) == 0 and lv.running and p.is_physics_processing())
	await _off_boards(lv, mpath)
	Escape.pick = false
	lv.restart()
	await get_tree().process_frame
	t.check("picked off: Escape gone on the next run", not Escape.on() and lv.get_node_or_null("Escape") == null)
	Escape.armed = ""
	lv.queue_free()
	await get_tree().process_frame
