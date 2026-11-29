extends Node
## Ghosts (scripts/ghost, scripts/net/boards.gd): the codec round-trips; a bot run on city 8148
## records a ghost through GhostRun and keeps it as the best; a second run raced against that
## ghost finishes in the identical time (the ghost never touches the sim), and the ghost ran
## alongside it. Offline (no API), with its own ghost folder, so nothing real is touched.
##   godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=ghost

var t := T.new("ghost")


func _ready() -> void:
	Boards.api = ""
	Boards.ghost_dir = "user://test_ghosts_%d" % OS.get_process_id()
	_codec()
	var name := "city_8148_gear"
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var m: Dictionary = JSON.parse_string(mtext)
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	var level := MapBuilder.build(m)
	level.headless = true
	level.map_path = mpath
	add_child(level)
	var gr := GhostRun.new()  # (the level adds one only with a HUD; here by hand)
	gr.level = level
	level.add_child(gr)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	var r1: Dictionary = await bot.run_frames(routes["r1"])
	print("RUN 1 %s %.2f s" % ["DONE" if r1["done"] else "----", r1["secs"]])
	t.check("run 1 finishes", r1["done"], "")
	var best := Boards.local_best(mpath)
	t.check("the run is kept as the best", int(best.get("ticks", 0)) == level.run_ticks, str(best.get("ticks")))
	var text := String(best.get("ghost", ""))
	var g := GhostCodec.decode(text)
	var n := (g.get("pos", PackedVector3Array()) as PackedVector3Array).size()
	print("GHOST %d samples, %d bytes base64, ticks %d" % [n, text.length(), int(g.get("ticks", 0))])
	t.check("the ghost decodes", n > 0 and int(g["ticks"]) == level.run_ticks, str(n))
	t.check("one sample every %d ticks" % GhostCodec.STEP, absi(n - (level.run_ticks / GhostCodec.STEP + 2)) <= 1, str(n))
	t.check("the ghost fits the API (<= 64 KB)", text.length() <= 65536, str(text.length()))
	var end: Vector3 = (g["pos"] as PackedVector3Array)[n - 1]
	t.check("the ghost ends where the run did", end.distance_to(level.player.global_position) < 0.05, str(end))
	# Race it: the same route again, with the ghost playing.
	var near := []
	var watch := func():
		while level.running or near.is_empty():
			await get_tree().process_frame
			if gr._g_mine and gr._g_mine.visible and level._timing:
				near.append(gr._g_mine.global_position.distance_to(level.player.global_position))
			if near.size() > 100000:
				break
	watch.call()
	var r2: Dictionary = await bot.run_frames(routes["r1"])
	print("RUN 2 %s %.2f s (raced its ghost)" % ["DONE" if r2["done"] else "----", r2["secs"]])
	t.check("identical time against its own ghost", r2["done"] and is_equal_approx(r2["secs"], r1["secs"]), "%s vs %s" % [r2["secs"], r1["secs"]])
	t.check("the ghost ran alongside", near.size() > 100 and near.max() < 3.0, "%d frames, max %.2f m" % [near.size(), near.max() if not near.is_empty() else -1.0])
	var solid := 0
	for c in gr._g_mine.find_children("*", "CollisionObject3D", true, false):
		solid += 1
	t.check("a ghost has no collision", solid == 0, str(solid))
	# clean up the test's ghost folder
	var d := DirAccess.open(Boards.ghost_dir)
	if d:
		for f in d.get_files():
			d.remove(f)
		DirAccess.remove_absolute(Boards.ghost_dir)
	t.finish(get_tree())


func _codec() -> void:
	var g := GhostCodec.make()
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var p := Vector3(120.5, 30.0, -88.25)
	var yaws := PackedFloat32Array()
	var ps := PackedVector3Array()
	var sts := PackedByteArray()
	for i in 600:
		p += Vector3(rng.randf_range(-2.5, 2.5), rng.randf_range(-1.0, 1.0), rng.randf_range(-2.5, 2.5))
		ps.append(p)
		yaws.append(rng.randf_range(-PI, PI))
		sts.append(GhostCodec.state_byte(i % 6, i % 7 == 0))
	g["pos"] = ps
	g["yaw"] = yaws
	g["state"] = sts
	g["ticks"] = 3600
	var d := GhostCodec.decode(GhostCodec.encode(g))
	var ok := d.size() > 0 and (d["pos"] as PackedVector3Array).size() == 600 and int(d["ticks"]) == 3600
	var perr := 0.0
	var yerr := 0.0
	var serr := 0
	if ok:
		for i in 600:
			perr = maxf(perr, ((d["pos"] as PackedVector3Array)[i] - (g["pos"] as PackedVector3Array)[i]).length())
			yerr = maxf(yerr, absf(angle_difference((d["yaw"] as PackedFloat32Array)[i], yaws[i])))
			serr += 1 if (d["state"] as PackedByteArray)[i] != (g["state"] as PackedByteArray)[i] else 0
	t.check("codec round-trips", ok and perr < 0.015 and yerr < 0.013 and serr == 0, "pos %.4f yaw %.4f states %d" % [perr, yerr, serr])
	t.check("codec rejects junk", GhostCodec.decode("bm90IGEgZ2hvc3Q=").is_empty() and GhostCodec.decode("").is_empty(), "")
	var s := GhostCodec.sample(d, 6.0 * 10.5)
	t.check("sample interpolates", s.size() > 0 and (s["pos"] as Vector3).distance_to(((d["pos"] as PackedVector3Array)[10] + (d["pos"] as PackedVector3Array)[11]) * 0.5) < 0.001, str(s))
