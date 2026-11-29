extends Node
## The Shutters in the game (tools/procgen/pieces/shutters.py; maps from
## tools/procgen/gen_shutters_fx.py in tests/fixtures/, one per variant). For each variant:
##   - the ace runs the fast line, shifting in the air on each hop ({air: true} flags), alive, with
##     "Shift chain" at least 3 (gear_rules city+midmove);
##   - the hold control (RouteBot policy hold: no shift through the piece) fails or loses >= 1.0 s;
##   - the beat only: the metronome (the held hop shifted too) fails or loses >= 1.0 s;
##   - the safe line (the catch deck and the stair, auto_up only) finishes alive, slower.
## SHUTTERS_SLOPPY=n adds n sloppy-policy runs per variant (printed, not checked).
## SHUTTERS=beat runs one variant; SHUTTERS_TRACE=fast|safe prints that run's trace.

var t := T.new("shutters")


func _ready() -> void:
	var only := OS.get_environment("SHUTTERS")
	for v in ["climb", "cascade", "beat"]:
		if only != "" and only != v:
			continue
		await _variant(v)
	t.finish(get_tree())


func _variant(v: String) -> void:
	var name := "shutters_fx_%s" % v
	var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fixtures/%s.json" % name))
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fixtures/%s_routes.json" % name))
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var gr: Node = level.get_node("GearRules")
	var meta: Dictionary = routes["_meta"]
	t.check("%s: city+midmove with %d hinged morphs" % [v, gr.morphs.size()], gr.has_mode("city") and gr.has_mode("midmove")
		and gr.morphs.size() == 12 and gr.morphs.all(func(mo): return mo.has("pivot")), str(gr.mode))
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.policy = "ace"
	var fast: Dictionary = await bot.run_frames(routes["fast"])
	var chain: int = gr.best_chain
	print("SHUTTERS %-8s fast %s %6.2f s wp %d/%d chain %d (plan %d shifts, gears %s, arrival %d) morph moves %d" % [v,
		"DONE" if fast["done"] else "----", fast["secs"], fast["wp"], fast["of"], chain, int(meta["shifts"]), str(meta["gears"]),
		int(meta["arrival"]), (fast["morph_events"] as Array).size()])
	if OS.get_environment("SHUTTERS_TRACE") == "fast":
		for s in fast["trace"]:
			if float(s["z"]) < 14.0 and float(s["z"]) > -80.0:
				print("  t%.2f z%.1f x%.1f y%.2f hs%.2f vy%.1f dim%d fl%s" % [s["t"], s["z"], s["x"], s["y"], s["hs"], s["vy"], s["dim"], s["fl"]])
	t.check("%s: the ace finishes the fast line alive" % v, fast["done"], "wp %d/%d" % [fast["wp"], fast["of"]])
	t.check("%s: Shift chain x%d >= 3 (every planned shift in the air)" % [v, chain], chain >= 3 and chain >= int(meta["shifts"]), str(chain))
	bot.policy = "hold"
	var hold: Dictionary = await bot.run_frames(routes["fast"])
	print("SHUTTERS %-8s hold %s %6.2f s wp %d/%d held %s" % [v, "DONE" if hold["done"] else "----", hold["secs"], hold["wp"], hold["of"], str(hold["held"])])
	t.check("%s: holding the gear fails or loses >= 1.0 s" % v, not hold["done"] or float(hold["secs"]) >= float(fast["secs"]) + 1.0,
		"%.2f vs %.2f" % [hold["secs"], fast["secs"]])
	bot.policy = "ace"
	# The beat's second control: the metronome, who shifts on every hop (the held ledge's gear
	# flipped), folds the ledge it lands on.
	var gears: Array = meta["gears"]
	for k in range(1, gears.size()):
		if int(gears[k]) != int(gears[k - 1]):
			continue
		var met: Array = (routes["fast"] as Array).duplicate(true)
		var seen := -1
		for w in met:
			var fl: Dictionary = w[3]
			if fl.get("air", false):
				seen += 1
				if seen == k:
					fl["gear"] = 3 - int(gears[k])
		var mr: Dictionary = await bot.run_frames(met)
		print("SHUTTERS %-8s metronome (shift on held ledge %d) %s %6.2f s wp %d/%d" % [v, k, "DONE" if mr["done"] else "----", mr["secs"], mr["wp"], mr["of"]])
		t.check("%s: shifting on the held hop fails or loses >= 1.0 s (the beat is a decision)" % v,
			not mr["done"] or float(mr["secs"]) >= float(fast["secs"]) + 1.0, "%.2f" % mr["secs"])
	# SHUTTERS_SLOPPY=n: n sloppy runs of the fast line, for the difficulty read (no check)
	var ns := int(OS.get_environment("SHUTTERS_SLOPPY")) if OS.has_environment("SHUTTERS_SLOPPY") else 0
	if ns > 0:
		var ok := 0
		bot.policy = "sloppy"
		for k in ns:
			bot.rng.seed = hash("sloppy:%s:%d" % [v, k])
			var sr: Dictionary = await bot.run_frames(routes["fast"], 30)
			ok += 1 if sr["done"] else 0
		print("SHUTTERS %-8s sloppy %d/%d finish" % [v, ok, ns])
		bot.policy = "ace"
	var safe: Dictionary = await bot.run_frames(routes["safe"])
	if OS.get_environment("SHUTTERS_TRACE") == "safe":
		for s in safe["trace"]:
			print("  s t%.2f z%.1f x%.1f y%.2f hs%.2f vy%.1f dim%d fl%s st%d" % [s["t"], s["z"], s["x"], s["y"], s["hs"], s["vy"], s["dim"], s["fl"], s["st"]])
	print("SHUTTERS %-8s safe %s %6.2f s wp %d/%d (fast saves %.2f s)" % [v, "DONE" if safe["done"] else "----", safe["secs"], safe["wp"], safe["of"],
		float(safe["secs"]) - float(fast["secs"])])
	t.check("%s: the safe line finishes alive" % v, safe["done"], "wp %d/%d" % [safe["wp"], safe["of"]])
	t.check("%s: the shutters are the fast line (saves >= 1.0 s on the safe line)" % v, float(safe["secs"]) >= float(fast["secs"]) + 1.0,
		"%.2f vs %.2f" % [safe["secs"], fast["secs"]])
	level.queue_free()
	await get_tree().physics_frame
	await get_tree().physics_frame
