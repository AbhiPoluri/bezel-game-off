extends Node
## The Piston (tools/procgen/pieces/piston.py), played: each variant's fixture map
## (tools/gen_piston_fixture.py, data/maps/gear_piston_<variant>.json, not in the menu). The ace
## takes the fast line (Rush to the lip, jump, Drift once airborne: the pad rises under the clamped
## arc) and finishes; the hold control (the same line, Rush held through the piece) fails or loses
## at least 1 s; the safe line (the side deck and its stair) finishes. Then a sweep: the same jump
## with the downshift put in 0..N ticks after takeoff, where each one lands (the upward carry).
## PISTON=column runs one variant.

var t := T.new("gear_piston")


func _ready() -> void:
	var only := OS.get_environment("PISTON")
	for v in ["column", "rail"]:
		if only != "" and only != v:
			continue
		await _variant(v)
	t.finish(get_tree())


func _variant(v: String) -> void:
	var nm := "gear_piston_" + v
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % nm))
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % nm))
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var g: Node = level.get_node_or_null("GearRules")
	t.check("%s: city rules with the pad and its %s" % [v, "ram" if v == "column" else "knee"], g != null and g.has_mode("city") and g.morphs.size() == 2)
	var ace := await _run(level, sim, routes["fast"], "ace", "%s ace" % v)
	t.check("%s: the ace finishes the fast line" % v, ace["done"], str(ace["secs"]))
	t.check("%s: the ace was in Rush at the lip and shifted to Drift in the air" % v, ace["air_shift"], str(ace["shifts"]))
	var hold := await _run(level, sim, routes["fast"], "hold", "%s hold" % v)
	t.check("%s: holding Rush through the piece fails or loses >= 1 s" % v, not hold["done"] or hold["secs"] >= ace["secs"] + 1.0,
		"ace %.2f hold %s %.2f" % [ace["secs"], hold["done"], hold["secs"]])
	var safe := await _run(level, sim, routes["safe"], "ace", "%s safe" % v)
	t.check("%s: the safe line finishes" % v, safe["done"], str(safe["secs"]))
	# (the fixture's way round is short: a deck and one climb; real sites must save >= 1 s on the plan)
	t.check("%s: the piston line saves >= 1.0 s on the safe line (the acceptance bar)" % v, ace["done"] and safe["done"] and ace["secs"] <= safe["secs"] - 1.0,
		"ace %.2f safe %.2f" % [ace["secs"], safe["secs"]])
	var n_ok := 0
	var n_sl := 8
	for seed in n_sl:
		var sl := await _run(level, sim, routes["fast"], "sloppy", "%s sloppy %d" % [v, seed], seed)
		if sl["done"]:
			n_ok += 1
	print("   SLOPPY %s: %d/%d finished" % [v, n_ok, n_sl])
	t.check("%s: the sloppy bot finishes the fast line at least half the time" % v, n_ok * 2 >= n_sl, "%d/%d" % [n_ok, n_sl])
	# The sweep: Rush at the lip, the downshift k ticks after takeoff.
	var caught := 0
	var carried := 0
	var lat := []
	for k in [1, 6, 12, 18, 24, 30, 36, 42, 48, 54, 60, 72, 84, 96]:
		var r := await _jump(level, sim, routes["fast"], int(routes["_meta"]["air_from"]), k)
		print("   SWEEP %s shift +%3d ticks (%.2f s): %s land z %.2f y %.2f  lifted %.2f m  hs %.1f dim %d" % [v, k, k / 120.0,
			"CAUGHT" if r["caught"] else "fell  ", r["z"], r["y"], r["lift"], r["hs"], r["dim"]], "  takeoff hs ", r["hs_takeoff"])
		if r["caught"]:
			caught += 1
			lat.append(k)
			if r["lift"] > 0.05:
				carried += 1
	print("   SWEEP %s: caught %d (latest +%s ticks), %d of them lifted by the rising pad" % [v, caught, str(lat.max() if lat.size() else -1), carried])
	t.check("%s: a downshift from takeoff to at least 0.3 s into the air is caught" % v, lat.has(1) and lat.has(36), str(lat))
	var no := await _jump(level, sim, routes["fast"], int(routes["_meta"]["air_from"]), -1)
	t.check("%s: no shift at all (Rush): the pad stays down, you don't reach the sill" % v, not no["caught"], str(no))
	await _free(level)


func _run(level: Level, sim: Sim, wps: Array, policy: String, label: String, seed := -1) -> Dictionary:
	var bot := RouteBot.new(level, sim)
	bot.probe = false
	bot.auto_up = true      # as generated cities run it (routes _meta auto_up)
	bot.policy = policy
	if seed >= 0:
		bot.rng.seed = seed
	var r: Dictionary = await bot.run_frames(wps)
	# the gear at takeoff and after: find the jump (Rush, on the floor -> air) and the next shift
	var shifts := []
	var prev := -1
	var was_floor := true
	var took_rush := false
	var air_shift := false
	var in_air := false
	for s in r["trace"]:
		if prev != -1 and int(s["dim"]) != prev:
			shifts.append([s["t"], prev, int(s["dim"]), "air" if not s["fl"] else "floor", s["z"]])
			if prev == 2 and int(s["dim"]) == 1 and not s["fl"] and float(s["z"]) < 1.0 and float(s["z"]) > -17.0:
				air_shift = true
		if was_floor and not s["fl"] and int(s["dim"]) == 2 and float(s["y"]) > -0.5 and float(s["z"]) < 3.0:
			took_rush = true
			in_air = true
		if s["fl"]:
			in_air = false
		was_floor = s["fl"]
		prev = int(s["dim"])
	if OS.has_environment("PISTON_TRACE") and label.ends_with(OS.get_environment("PISTON_TRACE")):
		for smp in r["trace"]:
			if int(smp["k"] if smp.has("k") else 0) == 0 and fmod(float(smp["t"]), 0.1) < 0.026:
				print("  t %5.2f (%.1f, %.1f, %.1f) hs %.1f vy %.1f dim %d st %d fl %s %s" % [smp["t"], smp["x"], smp["y"], smp["z"], smp["hs"], smp["vy"], smp["dim"], smp["st"], smp["fl"], smp["tech"]])
	var last: Dictionary = r["trace"][-1] if not (r["trace"] as Array).is_empty() else {}
	print("ROUTE %-18s %s %6.2f s  wp %d/%d  end (%.1f, %.1f, %.1f) dim %d  shifts %s  held %s" % [label, "DONE" if r["done"] else "----",
		r["secs"], r["wp"], r["of"], last.get("x", 0.0), last.get("y", 0.0), last.get("z", 0.0), last.get("dim", -1), str(shifts), str(r["held"])])
	r["shifts"] = shifts
	r["air_shift"] = air_shift
	return r


## The fast line from the spawn, the bot driving, except that from the air waypoint on it shifts
## nothing itself: the downshift goes in k ticks after takeoff (k < 0: never, Rush held).
## Caught = standing at B's floor height past the lip; lift = how far the pad raised you.
func _jump(level: Level, sim: Sim, wps0: Array, air_from: int, k: int) -> Dictionary:
	var sill: float = float(wps0[air_from][1])   # the air waypoint sits at B's floor
	var wps := []
	for i in wps0.size():
		var w: Array = (wps0[i] as Array).duplicate(true)
		if i >= air_from:
			(w[3] as Dictionary).erase("gear")
		wps.append(w)
	var bot := RouteBot.new(level, sim)
	bot.probe = false
	var p := level.player
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	for i in 3:
		await get_tree().physics_frame
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var take := -1
	var n := 0
	var lift := 0.0
	var hs_take := 0.0
	var res := {}
	while n < 120 * 30:
		n += 1
		var inp: PlayerInput = bot._bot(p, wps, st)
		if take >= 0:
			inp.shift = -1 if (k >= 0 and n - take == k and Dims.dim() == 2) else 0
		var y0 := p.global_position.y
		p.tick(inp, Sim.DT)
		if take < 0 and not p.on_floor and p.global_position.z < 2.0 and p.global_position.y > -1.0:
			take = n
			hs_take = p.hspeed
		if take >= 0 and p.global_position.y > y0 + 0.001 and p.velocity.y <= 0.01:
			lift += p.global_position.y - y0
		await get_tree().physics_frame
		var done := take >= 0 and p.on_floor and p.global_position.z < -3.0
		if done or p.deaths > 0 or p.global_position.y < -20.0 or (take >= 0 and n - take > 600):
			res = {"caught": done and absf(p.global_position.y - sill) < 0.3, "z": snappedf(p.global_position.z, 0.01),
				"y": snappedf(p.global_position.y, 0.01), "lift": snappedf(lift, 0.01), "hs": snappedf(p.hspeed, 0.1), "dim": Dims.dim(),
				"hs_takeoff": snappedf(hs_take, 0.1), "dim_takeoff_rush": take >= 0}
			break
	return res


func _free(level: Node) -> void:
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
