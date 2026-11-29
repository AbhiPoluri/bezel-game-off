extends Node
## Screenshots of the leaderboards and ghosts (not a test), windowed, on city 8148:
##   godot --path . res://tests/capture_ghosts.tscn -- --lb-home=<scratch dir> [--lb-api=http://127.0.0.1:8787]
## The bot runs r_safe, then r1 (a new best). Shots in qa/out/ghosts/: 01 the first finish asking
## for a name, 02 the results board once the name is in (against --lb-api's board), 03 a run racing
## two ghosts (the world's best: r1, teal; your best: r_safe, bone) a few seconds in.
## Use --lb-home: it keeps the profile and ghosts out of the real user:// ones.

const OUT := "res://qa/out/ghosts"
var level: Level


func _shot(n: String) -> void:
	for i in 6:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [OUT, n])
	print("SHOT ", ProjectSettings.globalize_path("%s/%s.png" % [OUT, n]))


func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(OUT)
	# (the runs' bests go to user://bests.json: put it back as it was at the end)
	var had := FileAccess.file_exists(RunStats.BESTS)
	var bests_before := FileAccess.get_file_as_string(RunStats.BESTS) if had else ""
	var name := "city_8148_gear"
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var m: Dictionary = JSON.parse_string(mtext)
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	level = MapBuilder.build(m)
	level.map_path = mpath
	add_child(level)
	var gr: GhostRun = level.find_children("*", "GhostRun", false, false)[0]
	var sim := Sim.new(get_tree()).use_player(level.player)
	await get_tree().create_timer(3.0).timeout  # (the loading screen and the shader warm-up)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	var a: Dictionary = await bot.run_frames(routes["r_safe"])
	print("RUN r_safe %.2f s" % a["secs"])
	var safe := Boards.local_best(mpath)
	await get_tree().create_timer(1.5).timeout
	await _shot("01_first_finish_name")
	level.menu.resume()
	var b: Dictionary = await bot.run_frames(routes["r1"])
	print("RUN r1 %.2f s" % b["secs"])
	var r1 := Boards.local_best(mpath)
	await get_tree().create_timer(1.2).timeout
	if not Boards.has_name():
		Boards.pick_name("Wren")
	for i in 60:  # the board comes back from the API
		await get_tree().create_timer(0.1).timeout
		if not Boards.busy(mpath) and not Boards.board_for(mpath).is_empty():
			break
	await get_tree().create_timer(0.4).timeout
	await _shot("02_results_board")
	level.menu.resume()
	# Racing: the world's best is r1 (as if someone else ran it), your best r_safe.
	Boards._world[mpath] = {"name": "Kestrel#q7m2", "ticks": int(r1["ticks"]), "ghost": GhostCodec.decode(String(r1["ghost"]))}
	Boards._save_best(safe)
	gr._load_mine()
	gr._on_world(mpath)
	level.restart()
	await get_tree().process_frame
	level._await_move = false
	level._await_start = false
	level._timing = true
	var secs := float(OS.get_environment("GHOST_SHOT_S")) if OS.has_environment("GHOST_SHOT_S") else 0.9
	sim.run(int(secs * 120.0), func(_p, _k): return PlayerInput.new())
	for i in 30:
		await get_tree().process_frame
	await _shot("03_racing_ghosts")
	sim.run(int(secs * 120.0), func(_p, _k): return PlayerInput.new())  # (and as far again on)
	for i in 30:
		await get_tree().process_frame
	await _shot("04_racing_ghosts_later")
	if had:
		FileAccess.open(RunStats.BESTS, FileAccess.WRITE).store_string(bests_before)
	else:
		DirAccess.remove_absolute(RunStats.BESTS)
	get_tree().quit()
