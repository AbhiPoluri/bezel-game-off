extends Node
## The score card's measurements (docs/PROCGEN_ARCHITECTURE.md section 2): every route of a course
## run by the bot with a probed trace, the edge scan, the build cost. Written to
## qa/out/score/<map>.json; tools/score_card.py turns that into the card against
## docs/PROCGEN_BENCHMARK.md. SCORE_MAP picks the course (default the_slot); its routes come from
## tests/<map>_routes.json ("_meta" holds the route tiers and declared puzzles).

var t := T.new("score")


func _ready() -> void:
	var name := OS.get_environment("SCORE_MAP") if OS.has_environment("SCORE_MAP") else "the_slot"
	var mpath := "res://data/maps/%s.json" % name
	# (the Studio cities are committed gzipped)
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var m: Dictionary = JSON.parse_string(mtext)
	# SCORE_ROUTES_FILE=<path> reads the routes from there instead (a scratch variant of a routes file).
	var rpath := OS.get_environment("SCORE_ROUTES_FILE") if OS.has_environment("SCORE_ROUTES_FILE") else "res://tests/%s_routes.json" % name
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(rpath))
	var t0 := Time.get_ticks_usec()
	var level := MapBuilder.build(m)
	var build_ms := (Time.get_ticks_usec() - t0) / 1000.0
	level.headless = not OS.has_environment("SCORE_VISUAL")  # (SCORE_VISUAL: the level as the game builds it: HUD, warm-ups)
	level.map_path = "res://data/maps/%s.json" % name  # (so the level finds its par and style par)
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	# Maps with morphs (Gear Beats pieces, gear demo B) are run one physics frame per tick: a moved
	# body only collides where it went after the physics server steps (RouteBot.run_frames).
	var cfg = m.get("gear_config", {})
	var morphs: Array = (cfg.get("morphs", []) if cfg is Dictionary else []) as Array
	var frames := (not morphs.is_empty() or OS.get_environment("SCORE_FRAMES") == "1") and OS.get_environment("SCORE_FRAMES") != "0"   # SCORE_FRAMES=0: the old unframed run, for comparison; =1: frame-step any map
	# SCORE_ROUTES="r1,r_safe" runs only those routes (empty: all).
	var only_r := OS.get_environment("SCORE_ROUTES").split(",", false)
	var out := {"map": name, "build_ms": snappedf(build_ms, 0.1), "pieces": (m["pieces"] as Array).size(),
		"meta": routes.get("_meta", {}), "routes": {}}
	var ace := OS.get_environment("SCORE_ACE") != "0"   # SCORE_ACE=0: policies only
	for r in routes:
		if String(r).begins_with("_") or not ace or (not only_r.is_empty() and not only_r.has(String(r))):
			continue
		var res: Dictionary = (await bot.run_frames(routes[r])) if frames else bot.run(routes[r])
		var gr := level.find_children("*", "", true, false).filter(func(n): return n.get("flings") != null)
		print("ROUTE %-14s %s %6.2f s  wp %d/%d  samples %d  morph moves %d  flings %d" % [r, "DONE" if res["done"] else "----", res["secs"], res["wp"], res["of"],
			(res["trace"] as Array).size(), (res.get("morph_events", []) as Array).size(), int(gr[0].flings) if not gr.is_empty() else 0])
		out["routes"][r] = res
		t.check("%s: the bot finishes alive" % r, res["done"], "")
	# The other Player policies (SCORE_POLICIES="sloppy:3,steady:1"): trials per route, no traces.
	var pol_env := OS.get_environment("SCORE_POLICIES") if OS.has_environment("SCORE_POLICIES") else ""
	out["policies"] = {}
	for spec in pol_env.split(",", false):
		var parts := String(spec).split(":")
		var pname := parts[0]
		var n := int(parts[1]) if parts.size() > 1 else 1
		out["policies"][pname] = {}
		for r in routes:
			if String(r).begins_with("_") or (not only_r.is_empty() and not only_r.has(String(r))):
				continue
			var runs := []
			for k in n:
				bot.policy = pname
				bot.rng.seed = hash("%s:%s:%d" % [pname, r, k])
				var res2: Dictionary = (await bot.run_frames(routes[r], 30)) if frames else bot.run(routes[r], 30)
				print("POLICY %-7s %-10s #%d %s %6.2f s  wp %d/%d%s" % [pname, r, k, "DONE" if res2["done"] else "----", res2["secs"], res2["wp"], res2["of"],
					("  held %s" % str(res2["held"])) if pname == "hold" else ""])
				var row := {"done": res2["done"], "secs": res2["secs"], "wp": res2["wp"], "of": res2["of"]}
				if pname == "hold":
					row["held"] = res2["held"]
					row["piece"] = bot.only_piece
					row["morph_moves"] = (res2.get("morph_events", []) as Array).size()
				runs.append(row)
			out["policies"][pname][r] = runs
		bot.policy = "ace"
	# Solid: the edge scan (tests/edges_test.gd's, on this map). SCORE_EDGES=0 skips it: on a
	# generated city it rays the whole 800 m box and took ~10 min of a bot run (the gear city
	# pipeline doesn't read it; perf 2026-11-20).
	var skip_edges := OS.get_environment("SCORE_EDGES") == "0"
	var bounds := AABB()
	var first := true
	var bands := {}
	for p in m["pieces"]:
		if String(p.get("kind", "")) in ["block", "cyl", "extrude", "sweep", "loft"]:
			var b := MapBuilder._solid_aabb(p)
			bounds = b if first else bounds.merge(b)
			first = false
			if int(p.get("band", -1)) >= 0:
				bands[int(p["band"])] = true
	var masks := []
	for d in (bands.keys() if not bands.is_empty() else [0]):
		masks.append(Dims.mask_for(d))
	var scan := EdgeScan.new()
	if not skip_edges:
		scan.scan(level.get_world_3d().direct_space_state, bounds.grow(1.0), masks)
		scan.check_ends(m["pieces"], masks)
	var edges := []
	for it in EdgeScan.near_routes(scan.issues, routes):
		edges.append({"kind": it["kind"], "pos": [snappedf(it["pos"].x, 0.1), snappedf(it["pos"].y, 0.1), snappedf(it["pos"].z, 0.1)], "note": it["note"]})
	out["edges"] = edges
	# The map's gear pieces, for the kit counts.
	var gear := []
	for p in m["pieces"]:
		if int(p.get("band", -1)) >= 0 and String(p.get("kind", "")) in ["block", "cyl", "extrude", "sweep", "loft"]:
			gear.append({"id": p["id"], "band": p["band"], "kind": p["kind"]})
	# Morphs (gear_config.morphs) aren't pieces: listed by id with their pose gears.
	for mo in morphs:
		gear.append({"id": "morph_%s" % String(mo.get("id", "")), "kind": "morph", "poses": (mo.get("poses", {}) as Dictionary).keys()})
	out["gear_pieces"] = gear
	DirAccess.make_dir_recursive_absolute("res://qa/out/score")
	# SCORE_OUT=<res:// path> writes the measurements there instead (several runs of one map:
	# tools/procgen/measure_pieces.py).
	var out_path := OS.get_environment("SCORE_OUT") if OS.has_environment("SCORE_OUT") else "res://qa/out/score/%s.json" % name
	var f := FileAccess.open(out_path, FileAccess.WRITE)
	f.store_string(JSON.stringify(out))
	f.close()
	t.check("measurements written", true, "")
	t.finish(get_tree())
