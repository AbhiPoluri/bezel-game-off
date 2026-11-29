extends Node
## The gear direction demos (tools/gen_gear_demos.py, data/maps/gear_<a..d>.json): a bot finishes
## each demo's lines alive, the mechanic is what makes the fast line fast (the same line without
## it fails or is slower), and the new rules stay inside the demos. GEAR_DEMO=a runs one.

var t := T.new("gear_demos")


func _ready() -> void:
	var only := OS.get_environment("GEAR_DEMO")
	if OS.has_environment("GEAR_SLOPPY"):
		await _tolerance()
		t.finish(get_tree())
		return
	if only == "":
		# The menu's path: MapIO loads the file as the Routes menu does; the rules survive it.
		var io := MapIO.new()
		add_child(io)
		for nm in ["gear_a", "gear_b", "gear_c", "gear_d"]:
			var mm: Dictionary = await io.load_map(nm)
			var lv := MapBuilder.build(mm)
			lv.headless = true
			add_child(lv)
			await get_tree().physics_frame
			var gr: Node = lv.get_node_or_null("GearRules")
			var want: String = {"gear_a": "bodies", "gear_b": "city", "gear_c": "risk", "gear_d": "midmove"}[nm]
			t.check("menu path (MapIO): %s loads with its %s rules" % [nm, want], gr != null and gr.mode == want \
				and (nm != "gear_b" or gr.morphs.size() == 8), str(gr.mode if gr else "none"))
			await _free(lv)
		io.queue_free()
		var routes = JSON.parse_string(FileAccess.get_file_as_string("res://data/routes.json"))
		var names: Array = routes.map(func(r): return String(r["name"]))
		t.check("the Routes menu lists Gear demo A..D", names.has("Gear demo A: gears change you") and names.has("Gear demo B: gears change the city")
			and names.has("Gear demo C: high gear is the risk") and names.has("Gear demo D: shift mid-move"), str(names.size()))
	for d in ["a", "b", "c", "d"]:
		if only != "" and only != d:
			continue
		await call("_demo_" + d)
	t.finish(get_tree())


func _load(name: String) -> Array:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % name))
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	return [level, sim, routes]


## RouteBot's driving, one physics frame per tick: demo B's structures move, and a moved body
## only collides where it went after the physics server steps (CSG and Jolt both).
func _bot_frames(level: Level, sim: Sim, wps: Array, label: String) -> Dictionary:
	var bot := RouteBot.new(level, sim)
	if sloppy_seed >= 0:
		bot.policy = "sloppy"
		bot.rng.seed = sloppy_seed
	var p := level.player
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	for k in 3:
		await get_tree().physics_frame
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": []}
	var n := 0
	while n < 120 * 120:
		n += 1
		p.tick(bot._bot(p, wps, st), Sim.DT)
		if OS.has_environment("GEAR_TRACE") and n % 30 == 0:
			print("  t %5.2f pos %s hs %.1f vy %.1f dim %d st %d wp %d" % [n / 120.0, p.global_position.snapped(Vector3.ONE * 0.1), p.hspeed, p.velocity.y, Dims.dim(), p.move_state, st["i"]])
		await get_tree().physics_frame
		if not level.running or p.deaths > 0 or int(st["stall"]) > 120 * 5:
			break
	var r := {"done": not level.running and p.deaths == 0, "secs": snappedf(n / 120.0, 0.01), "deaths": p.deaths, "wp": st["i"], "of": wps.size()}
	print("ROUTE %-24s %s %6.2f s  deaths %d  wp %d/%d  end %s dim %d %s" % [label, "DONE" if r["done"] else "----",
		r["secs"], r["deaths"], r["wp"], r["of"], p.global_position.snapped(Vector3.ONE * 0.1), Dims.dim(), p.last_death_reason])
	return r


func _free(level: Node) -> void:
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame


var sloppy_seed := -1


func _bot(level: Level, sim: Sim, wps: Array, label: String) -> Dictionary:
	var bot := RouteBot.new(level, sim)
	bot.probe = false
	if sloppy_seed >= 0:
		bot.policy = "sloppy"
		bot.rng.seed = sloppy_seed
	var r := bot.run(wps)
	if OS.has_environment("GEAR_TRACE"):
		var k := 0
		for smp in r["trace"]:
			k += 1
			if k % 20 == 0 or String(smp["tech"]) != "":
				print("  t %5.2f pos (%.1f, %.1f, %.1f) hs %.1f vy %.1f dim %d st %d %s" % [smp["t"], smp["x"], smp["y"], smp["z"], smp["hs"], smp["vy"], smp["dim"], smp["st"], smp["tech"]])
	var last: Dictionary = r["trace"][-1] if not (r["trace"] as Array).is_empty() else {}
	print("ROUTE %-24s %s %6.2f s  deaths %d  wp %d/%d  end (%.1f, %.1f, %.1f) dim %d" % [label, "DONE" if r["done"] else "----",
		r["secs"], r["deaths"], r["wp"], r["of"], last.get("x", 0.0), last.get("y", 0.0), last.get("z", 0.0), last.get("dim", -1)])
	return r


func _demo_a() -> void:
	var L := await _load("gear_a")
	var level: Level = L[0]
	var sim: Sim = L[1]
	var routes: Dictionary = L[2]
	t.check("A: the map turned on the bodies rules", level.get_node_or_null("GearRules") != null and level.get_node("GearRules").mode == "bodies")
	var fast := _bot(level, sim, routes["fast"], "A fast")
	t.check("A: the fast line (each gear's body in turn) finishes alive", fast["done"], str(fast["secs"]))
	var safe := _bot(level, sim, routes["safe"], "A safe (never shift)")
	t.check("A: the safe line (never shift: catch decks and steps) finishes alive", safe["done"], str(safe["secs"]))
	var drift := _bot(level, sim, routes["drift"], "A drift (stay in Drift)")
	t.check("A: staying in Drift (the stair detours) finishes alive", drift["done"], str(drift["secs"]))
	t.check("A: choosing each body is fastest", fast["done"] and fast["secs"] < safe["secs"] - 3.0 and fast["secs"] < drift["secs"] - 3.0,
		"fast %.1f safe %.1f drift %.1f" % [fast["secs"], safe["secs"], drift["secs"]])
	# Negative controls: each body can't do another's move.
	t.check("A: Drift can't climb the grip wall", not await _climb_at(level, sim, 1), "")
	t.check("A: Still can climb the grip wall", await _climb_at(level, sim, 0), "")
	t.check("A: Still drops short of the glide gap", not await _gap_at(level, sim, 0), "")
	t.check("A: Rush drops short of the glide gap", not await _gap_at(level, sim, 2), "")
	t.check("A: Drift floats the glide gap", await _gap_at(level, sim, 1), "")
	await _free(level)


## Run at R1's wall in gear d at that body's pace, holding jump: does it get onto the roof?
func _climb_at(level: Level, sim: Sim, d: int) -> bool:
	level.restart()
	var spd: float = [10.0, 13.0, 17.0][d]
	sim.place(Vector3(0, 0.05, -28.0), 0.0, Vector3(0, 0, -spd), d)
	Dims.reset(d)
	var top := {"ok": false}
	sim.run(480, func(pl, _k):
		var dz: float = pl.global_position.z + 40.0
		return PlayerInput.make(0, 1, (dz < 2.0 and dz > -0.5) or pl.move_state == Player.Move.CLIMB, false, 0, 0.0),
		func(pl):
			top["ok"] = top["ok"] or (pl.on_floor and pl.global_position.y > 5.5)
			return top["ok"] or pl.global_position.z < -48.0 or pl.deaths > 0)
	return top["ok"]


## Jump R1's far edge in gear d at that body's pace: does it land on R2?
func _gap_at(level: Level, sim: Sim, d: int) -> bool:
	level.restart()
	var spd: float = [10.0, 14.0, 18.0][d]
	sim.place(Vector3(0, 6.05, -62.0), 0.0, Vector3(0, 0, -spd), d)
	Dims.reset(d)
	var res := {"landed": 0.0}
	sim.run(600, func(pl, _k):
		return PlayerInput.make(0, 1, pl.on_floor and pl.global_position.z < -77.0, false, 0, 0.0),
		func(pl):
			if pl.on_floor and pl.global_position.z < -79.0:
				res["landed"] = pl.global_position.y
				return true
			return pl.deaths > 0)
	return float(res["landed"]) > 3.5


func _demo_b() -> void:
	var L := await _load("gear_b")
	var level: Level = L[0]
	var sim: Sim = L[1]
	var routes: Dictionary = L[2]
	var g: Node = level.get_node_or_null("GearRules")
	t.check("B: the map turned on the city rules with its morphs", g != null and g.mode == "city" and g.morphs.size() == 8, str(g.morphs.size() if g else -1))
	var fast := await _bot_frames(level, sim, routes["fast"], "B fast")
	t.check("B: the fast line (threading the gears) finishes alive", fast["done"], str(fast["secs"]))
	var safe := await _bot_frames(level, sim, routes["safe"], "B safe (never shift)")
	t.check("B: the safe line (never shift) finishes alive", safe["done"], str(safe["secs"]))
	t.check("B: threading the gears is faster", fast["done"] and safe["done"] and fast["secs"] < safe["secs"] - 3.0,
		"fast %.1f safe %.1f" % [fast["secs"], safe["secs"]])
	# The elevator: stand on the tall tower in Drift, turn down, ride it down to its 1 m top.
	level.restart()
	sim.place(Vector3(0, 8.05, -95.0), 0.0, Vector3.ZERO, 1)
	for k in 3:
		await get_tree().physics_frame
	var shifted := false
	var top := 0.0
	for k in 120:
		p_tick(level, PlayerInput.make(0, 0, false, false, 0 if shifted or k < 10 else -1, 0.0))
		shifted = shifted or Dims.dim() == 0
		top = level.player.global_position.y
		await get_tree().physics_frame
	t.check("B: standing on the tower as it sinks carries you down with it", shifted and top > 0.9 and top < 1.3 and level.player.deaths == 0, "y %.2f dim %d" % [top, Dims.dim()])
	# The jam: hanging where a Rush slab slides in, turning up is refused.
	level.restart()
	sim.place(Vector3(0, 7.3, -234.0), 0.0, Vector3(0, 0, -14.0), 1)
	for k in 3:
		await get_tree().physics_frame
	level.player.velocity = Vector3(0, 0, -14.0)
	p_tick(level, PlayerInput.make(0, 1, false, false, 1, 0.0))
	t.check("B: a slab won't slide through you: the bezel jams", Dims.dim() == 1 and level.player.last_event == DimState.Event.REFUSED, "dim %d event %d" % [Dims.dim(), level.player.last_event])
	await _free(level)


func p_tick(level: Level, inp: PlayerInput) -> void:
	level.player.tick(inp, Sim.DT)


func _demo_c() -> void:
	var L := await _load("gear_c")
	var level: Level = L[0]
	var sim: Sim = L[1]
	var routes: Dictionary = L[2]
	var g: Node = level.get_node_or_null("GearRules")
	t.check("C: the map turned on the risk rules", g != null and g.mode == "risk")
	var rush := _bot(level, sim, routes["rush"], "C rush (stay high)")
	print("   drops %d, best line %.1f s" % [g.drops, g.best_line])
	t.check("C: staying on the Rush beams finishes alive", rush["done"], str(rush["secs"]))
	var drift := _bot(level, sim, routes["drift"], "C drift (the deck)")
	t.check("C: the Drift deck finishes alive", drift["done"], str(drift["secs"]))
	var still := _bot(level, sim, routes["still"], "C still (the street)")
	t.check("C: the street (never shift) finishes alive", still["done"], str(still["secs"]))
	t.check("C: higher is faster: Rush < Drift < Still", rush["done"] and drift["done"] and still["done"] \
			and rush["secs"] < drift["secs"] - 2.0 and drift["secs"] < still["secs"] - 2.0,
			"rush %.1f drift %.1f still %.1f" % [rush["secs"], drift["secs"], still["secs"]])
	# Mistakes drop you a gear onto the line below, alive.
	var lip := await _risk_run(level, sim, Vector3(1.0, 8.05, -100.0), 160, false)
	print("   lip, no jump: ", lip)
	t.check("C: run into a lip on the Rush beam: down to Drift, onto the deck, alive",
		lip["dim"] == 1 and lip["drops"] == 1 and lip["alive"] and absf(lip["y"] - 4.0) < 0.3, str(lip))
	var off := await _risk_run(level, sim, Vector3(0.0, 8.05, -80.0), 160, false)
	print("   beam end, no jump: ", off)
	t.check("C: run off a beam's end: down to Drift, onto the deck, alive",
		off["dim"] == 1 and off["drops"] == 1 and off["alive"] and absf(off["y"] - 4.0) < 0.3, str(off))
	# Control: the same stumble with the risk rules off keeps the gear (they're what drops you).
	g.mode = ""
	var ctl := await _risk_run(level, sim, Vector3(1.0, 8.05, -100.0), 80, false)
	g.mode = "risk"
	t.check("C: control: with the rules off the same bonk keeps you in Rush (for now)", ctl["dim"] == 2 and ctl["drops"] == 0 and ctl["z"] < -110.0, str(ctl))
	var rec := _bot(level, sim, routes["recover"], "C recover (lose it, win it back)")
	print("   drops %d, best line %.1f s" % [g.drops, g.best_line])
	t.check("C: lose the line at the first gantry, win it back up the Rush ramp, finish: costs time, beats the deck",
		rec["done"] and g.drops >= 1 and rec["secs"] > rush["secs"] + 1.0 and rec["secs"] < drift["secs"], "%.1f s, drops %d" % [rec["secs"], g.drops])
	await _free(level)


## Run from `at` in Rush at 17.5 m/s for n ticks, pushing on, no jumps: where do you end up?
func _risk_run(level: Level, sim: Sim, at: Vector3, n: int, jump: bool) -> Dictionary:
	level.restart()
	sim.place(at, 0.0, Vector3(0, 0, -17.5), 2)
	Dims.reset(2)
	var g: Node = level.get_node("GearRules")
	g.drops = 0
	sim.run(n, func(_p, _k): return PlayerInput.make(0, 1, jump, false, 0, 0.0))
	var p := level.player
	return {"dim": Dims.dim(), "drops": g.drops, "alive": p.deaths == 0, "y": snappedf(p.global_position.y, 0.01),
		"z": snappedf(p.global_position.z, 0.1), "hs": snappedf(p.hspeed, 0.1)}


var _last_sh := -100


func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count - _last_sh < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	_last_sh = pl.tick_count
	return 1 if want > d else -1


## Demo D's line, scripted (wall-runs need a lean the route bot doesn't do): up to Drift on the
## start roof, onto the first wall, shift at each seam to snap across, down onto R1, then the drop
## chain, shifting in each fall. snap=false: never shift on the walls. chain=false: never shift
## in the drops.
var d_jitter := 0.0  ## m added to every shift point of D's scripted line (a human's timing)


func _run_d(level: Level, sim: Sim, snap := true, chain := true) -> Dictionary:
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	_last_sh = -100
	var g: Node = level.get_node("GearRules")
	var st := {"ran": false, "max_chain": 0, "min_y_braid": 99.0, "walls": 0, "prev_wall": false}
	var ticks := sim.run(120 * 60, func(pl, _k):
		var z: float = pl.global_position.z
		var x: float = pl.global_position.x
		var on_wall: bool = pl.move_state == Player.Move.WALLRUN
		if on_wall and not st["prev_wall"]:
			st["walls"] += 1
		st["prev_wall"] = on_wall
		st["max_chain"] = maxi(int(st["max_chain"]), int(g.chain))
		var want := 1
		var jump := false
		var mx := 0.0
		var yaw := 0.0
		if z > -40.0:
			# Run-up along the wall's line; up to Drift; jump beside the wall leaning in.
			mx = clampf((3.3 - x) * 0.8, -1.0, 1.0) if z > -34.0 else 0.35
			jump = pl.on_floor and z < -35.5
			want = 1 if z < -10.0 else 0
		elif z > -100.0:
			if snap:
				var j := d_jitter
				want = 1 if z > -48.0 - j else (0 if z > -64.0 - j else (1 if z > -80.0 - j else 0))
			else:
				want = 1
			st["min_y_braid"] = minf(float(st["min_y_braid"]), pl.global_position.y)
		elif z < -234.0:
			# The cross braid: run-up along R2's right side, jump leaning onto the right (Drift) wall,
			# then shift at each seam to snap across.
			if z > -239.0:
				mx = 0.4
				jump = pl.on_floor and z < -236.0
			if snap:
				var j2 := d_jitter
				want = 1 if z > -250.0 - j2 else (0 if z > -264.0 - j2 else (1 if z > -278.0 - j2 else 0))
			else:
				want = 1
			if z < -296.0:
				mx = clampf((4.0 - x) * 0.6, -1.0, 1.0)
		else:
			mx = clampf((2.0 - x) * 0.6, -1.0, 1.0)
			if z < -205.0:
				mx = clampf((4.45 - x) * 0.8, -1.0, 1.0)
			want = Dims.dim()
			if chain:
				# Off each pad's edge, turn to the next pad's gear (Drift, Still, Drift, Still, Drift).
				for k in 5:
					var edge := -152.0 - 9.5 * k - 0.8  # clear of the edge: in the air
					if z < edge and z > edge - 9.5:
						want = 1 if k % 2 == 0 else 0
		if OS.has_environment("GEAR_TRACE") and z < -140.0 and _k % 6 == 0:
			print("  D z%.1f x%.1f y%.2f hs%.1f vy%.1f dim%d floor%s chain%d" % [z, x, pl.global_position.y, pl.hspeed, pl.velocity.y, Dims.dim(), pl.on_floor, g.chain])
		# Face down the line (-z).
		yaw = -clampf(wrapf(0.0 - pl.yaw, -PI, PI), -0.09, 0.09)
		return PlayerInput.make(mx, 1, jump, false, _toward(pl, want), yaw), func(pl):
		return not level.running or pl.deaths > 0 or pl.global_position.y < -20.0)
	var p := level.player
	return {"done": not level.running and p.deaths == 0, "secs": snappedf(ticks / 120.0, 0.01), "snaps": g.snaps,
		"chain": st["max_chain"], "walls": st["walls"], "braid_low": snappedf(float(st["min_y_braid"]), 0.1),
		"end": p.global_position.snapped(Vector3.ONE * 0.1), "dim": Dims.dim()}


func _demo_d() -> void:
	var L := await _load("gear_d")
	var level: Level = L[0]
	var sim: Sim = L[1]
	var g: Node = level.get_node_or_null("GearRules")
	t.check("D: the map turned on the mid-move rules", g != null and g.mode == "midmove")
	var full := await _run_d(level, sim)
	print("ROUTE D full line: ", full)
	t.check("D: the full line (snap braid + hop chain) finishes alive", full["done"], str(full))
	t.check("D: wall snaps in both braids (3 along, 3 across), never dropping to a deck", full["snaps"] >= 6 and full["braid_low"] > -6.0, str(full))
	t.check("D: the drop chain counts five shifts in a row", full["chain"] >= 5, str(full))
	var safe := _bot(level, sim, L[2]["safe"], "D safe (never shift)")
	t.check("D: the safe line (never shift: decks and steps) finishes alive", safe["done"], str(safe["secs"]))
	t.check("D: shifting mid-move is faster", full["done"] and safe["done"] and full["secs"] < safe["secs"] - 5.0, "full %.1f safe %.1f" % [full["secs"], safe["secs"]])
	var nosnap := await _run_d(level, sim, false, true)
	print("ROUTE D no snap: ", nosnap)
	t.check("D: not shifting on the walls drops you to the deck", nosnap["braid_low"] < -10.0, str(nosnap))
	var nochain := await _run_d(level, sim, true, false)
	print("ROUTE D no chain: ", nochain)
	t.check("D: not shifting in the drops loses the pads", not nochain["done"] and nochain["end"].y < -12.0, str(nochain))
	# Control: with the snap rule off the same shifts on the wall don't carry you across.
	g.mode = ""
	var ctl := await _run_d(level, sim)
	g.mode = "midmove"
	print("ROUTE D rules off: ", ctl)
	t.check("D: control: with the rules off, shifting on the wall drops you (the snap is the rule)", ctl["snaps"] == 0 and ctl["braid_low"] < -10.0, str(ctl))
	# Stacked modes (Gear Beats piece cities run "city+midmove"): the set parses, and "" clears it.
	g.mode = "city+midmove"
	var both: bool = g.has_mode("city") and g.has_mode("midmove") and not g.has_mode("risk")
	g.mode = ""
	var none: bool = not g.has_mode("city") and not g.has_mode("midmove")
	g.mode = "midmove"
	t.check("modes stack with '+' and clear with \"\"", both and none and g.has_mode("midmove"), "")
	await _free(level)


## How forgiving the fast lines are (GEAR_SLOPPY=1, not part of the suite): the route bot's
## "sloppy" player (jumps 0.7-2.8 m early, steering wobble, late shifts) on A and C, and D's
## scripted line with every shift point moved by -1.5..+1.5 m.
func _tolerance() -> void:
	for spec in [["gear_a", "fast"], ["gear_c", "rush"], ["gear_b", ""]]:
		var L := await _load(spec[0])
		var ok := 0
		var n := 10
		var times := []
		for seed in n:
			sloppy_seed = seed
			var r: Dictionary
			if spec[0] == "gear_b":
				var bot_r := await _bot_frames_sloppy(L[0], L[1], L[2]["fast"], seed)
				r = bot_r
			else:
				r = _bot(L[0], L[1], L[2][spec[1]], "%s sloppy %d" % [spec[0], seed])
			if r["done"]:
				ok += 1
				times.append(r["secs"])
		sloppy_seed = -1
		print("TOLERANCE %s: sloppy bot finished %d/%d  %s" % [spec[0], ok, n, str(times)])
		await _free(L[0])
	var L := await _load("gear_d")
	var ok := 0
	var res := []
	for j in [-1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5]:
		d_jitter = j
		var r := await _run_d(L[0], L[1])
		res.append("%+.1f:%s" % [j, "ok" if r["done"] else "x"])
		if r["done"]:
			ok += 1
	d_jitter = 0.0
	print("TOLERANCE gear_d: shift points moved -1.5..+1.5 m: %d/7  %s" % [ok, " ".join(res)])
	await _free(L[0])
	t.check("tolerance ran", true)


func _bot_frames_sloppy(level: Level, sim: Sim, wps: Array, seed: int) -> Dictionary:
	sloppy_seed = seed
	return await _bot_frames(level, sim, wps, "gear_b sloppy %d" % seed)
