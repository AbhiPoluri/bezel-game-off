extends Node
## Escape (scripts/modes/escape.gd): who gets away. The route bot (tests/lib/route_bot.gd, pure pursuit
## along each city's recorded line) runs cities at a few skill levels with the chaser's logic
## (scripts/modes/escape_chase.gd) stepped live, one tick at a time, exactly as the game steps it:
##   ace        the exact line, jumps at the lip, shifts up when the watch bleeds
##   sloppy     jumps 0.7-2.8 m early, a little wobble, shifts late
##   steady     never shifts unless the line asks for a gear (no shift costs, slower)
##   good       the ace, frozen 0.35 s at the foot of each wall it climbs and after each landing: a strong player
##   hesitant   the same, frozen 0.7 s (no speed lost in a freeze: see _run)
##   timid      the same, frozen 1.3 s
## Prints one ESCAPE line per run and writes every run's distance curve and shift times to
## <out>/sweep.json (the pace was tuned on these). Nothing real is touched (boards off, scratch ghosts).
##   godot --headless --path . res://tests/escape_sweep.tscn -- --cities=10000,8148 --policies=ace,hesitant [--out=<dir>]

const Chase := preload("res://scripts/modes/escape_chase.gd")
const PAUSE := {"good": 0.35, "hesitant": 0.7, "timid": 1.3}

var _shifts := 0
var _level: Level


func _ready() -> void:
	var out := "res://qa/out/escape"
	var cities := ["10000", "8148", "8153", "8154", "8155", "8156", "8158"]
	var policies := ["ace", "hesitant", "timid", "sloppy", "steady"]
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--cities="):
			cities = Array(a.substr(9).split(","))
		elif a.begins_with("--policies="):
			policies = Array(a.substr(11).split(","))
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	Boards.ghost_dir = "user://escape_sweep_%d" % OS.get_process_id()
	Menu.booted = true
	Dims.shifted.connect(_on_shift)
	var all := []
	for city in cities:
		var name := "city_%s_gear" % city
		var mpath := "res://data/maps/%s.json" % name
		var rpath := "res://tests/%s_routes.json" % name
		if not FileAccess.file_exists(rpath):
			print("ESCAPE skip %s: no route" % city)
			continue
		var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
				else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(rpath))
		var level := MapBuilder.build(JSON.parse_string(mtext))
		level.map_path = mpath
		level.headless = true
		add_child(level)
		_level = level
		var sim := Sim.new(get_tree()).use_player(level.player)
		await sim.settle(30)
		var par := level.par()
		for pol in policies:
			var bot := RouteBot.new(level, sim)
			bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
			bot.probe = false
			bot.policy = pol if pol in ["ace", "sloppy", "steady"] else "ace"
			bot.rng.seed = 7
			var r := await _run(level, sim, bot, routes["r1"], float(PAUSE.get(pol, 0.0)))
			r["city"] = city
			r["policy"] = pol
			r["par"] = par
			all.append(r)
			print("ESCAPE %-6s %-8s %-8s run %6.1f s  trail %6.0f m (%4.1f m/s)  shifts %2d  pauses %2d  |  %-7s gap %5.1f m  closest %5.1f m  at %5.1f s  pace %4.1f" % [
				city, pol, r["run"], r["secs"], r["trail"], r["trail"] / maxf(r["secs"], 0.1), r["shifts"], r["pauses"],
				r["chase"], r["gap"], r["closest"], r["chase_t"], r["pace"]])
		level.queue_free()
		await get_tree().process_frame
		await get_tree().process_frame
	var f := FileAccess.open(out + "/sweep.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(all))
	f.close()
	print("ESCAPE wrote %s/sweep.json (%d runs)" % [out, all.size()])
	get_tree().quit()


func _on_shift(_d: int, _p: int, e: int) -> void:
	if _level and bool(_level.get("_timing")) and (e == DimState.Event.MANUAL_UP or e == DimState.Event.MANUAL_DOWN):
		_shifts += 1


## One bot run, a physics frame per tick (gear cities move pieces), the chaser stepped after each tick.
## The bot runs on past a catch (to see where it would have finished); the chase's verdict is the catch.
func _run(level: Level, sim: Sim, bot: RouteBot, wps: Array, pause: float) -> Dictionary:
	var p := level.player
	var tree := get_tree()
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	for k in 3:
		await tree.physics_frame
	bot.set("_last", -100)
	var st: Dictionary = bot.call("_fresh")
	p.last_tech = ""
	_shifts = 0
	var ch := Chase.new()
	var w0: Array = wps[0]
	var back := p.global_position - Vector3(w0[0], p.global_position.y, w0[2])  # (it wakes behind the start, away from the line)
	ch.reset(p.global_position, back)
	var shadow := Chase.new()  # (a chaser that never moves: the runner's own trail and clock, past a catch)
	shadow.base = 0.0
	shadow.notch = 0.0
	shadow.can_catch = false
	shadow.reset(p.global_position)
	var seen := 0
	var curve := []  # [t, trail m] every 0.1 s of clock
	var shift_t := []
	var last_i := 0
	var n := 0
	var caught_t := -1.0
	var was_air := false
	var paused := {}
	var pauses := 0
	while n < 120 * 150:
		n += 1
		var inp: PlayerInput = bot.call("_step", p, wps, st, 6)
		# hesitation: at the foot of each wall it climbs and after each landing, the runner stands there
		# for the pause, and the chaser's clock runs on. The sim isn't ticked meanwhile, so the runner
		# loses no speed or flow (a real stop drains the flow every later gap is sized for, and the bot
		# falls instead of running slower): kinder than a real hesitation, so a catch here is a fair one.
		var i := int(st["i"])
		if pause > 0.0 and p.on_floor and not paused.has(i) and i < wps.size():
			var w: Array = wps[i]
			var f: Dictionary = w[3] if w.size() > 3 and w[3] is Dictionary else {}
			var foot: bool = f.get("climb", false) and Vector2(w[0] - p.global_position.x, w[2] - p.global_position.z).length() < 4.5
			if foot or (was_air and i != last_i):
				paused[i] = true
				pauses += 1
				for h in int(pause * 120):
					ch.step(p.global_position, true)
					if ch.state == Chase.S.CAUGHT and caught_t < 0.0:
						caught_t = ch.t
					shadow.step(p.global_position, true)
					if int(round(shadow.t * 120.0)) % 12 == 0:
						curve.append([snappedf(shadow.t, 0.01), snappedf(shadow.you_d, 0.1)])
		if p.on_floor:
			last_i = i
		was_air = not p.on_floor
		p.tick(inp, Sim.DT)
		await tree.physics_frame
		var timing := bool(level.get("_timing"))
		while seen < _shifts:
			seen += 1
			ch.on_shift()
			shift_t.append(snappedf(shadow.t, 0.01))
		if not level.running and not ch.over():
			ch.finish()
		ch.step(p.global_position, timing and level.running)
		shadow.step(p.global_position, timing and level.running)
		if ch.state == Chase.S.CAUGHT and caught_t < 0.0:
			caught_t = ch.t
		if timing and level.running and int(round(shadow.t * 120.0)) % 12 == 0:
			curve.append([snappedf(shadow.t, 0.01), snappedf(shadow.you_d, 0.1)])
		if bot.call("_over", p, st):
			break
	var res: Dictionary = bot.call("_result", p, n, wps, st)
	if OS.get_environment("ESC_DEBUG") != "":
		print("  end at %.1f s wp %d/%d pos %s death %s" % [ch.t, int(st["i"]), wps.size(), p.global_position, p.last_death_reason])
	var run := "done" if res["done"] else ("fell" if int(res["deaths"]) > 0 else "stalled")
	var verdict := "escaped" if ch.state == Chase.S.ESCAPED else ("caught" if caught_t >= 0.0 else "-")
	return {"run": run, "secs": snappedf(shadow.t, 0.01), "trail": snappedf(shadow.you_d, 0.1), "shifts": _shifts,
		"chase": verdict, "gap": snappedf(ch.gap_end, 0.1), "closest": snappedf(ch.closest if ch.closest < INF else 0.0, 0.1),
		"chase_t": snappedf(caught_t if caught_t >= 0.0 else ch.t, 0.01), "pace": snappedf(ch.speed(), 0.01),
		"curve": curve, "shift_t": shift_t, "pauses": pauses, "wp": res["wp"], "of": res["of"]}

