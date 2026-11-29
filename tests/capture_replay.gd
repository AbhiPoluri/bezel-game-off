extends Node
## Screenshots of the replay view (not a test): the bot runs two lines through city 8148 (r1 and
## r_safe) recorded as ghosts (into a scratch folder: nothing real is touched), then ReplayView plays
## them together in each camera.
##   godot --path . --resolution 1280x720 --fixed-fps 120 res://tests/capture_replay.tscn [-- --out=<dir>]

func _ready() -> void:
	var out := "res://qa/out/replay"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--hat="):
			Cosmetics.owned[a.substr(6)] = true
			Cosmetics.equipped["hat"] = a.substr(6)
		elif a.begins_with("--glove="):
			Cosmetics.owned[a.substr(8)] = true
			Cosmetics.equipped["glove"] = a.substr(8)
		elif a.begins_with("--trail="):
			# (a trail cosmetic on "You": in memory only, nothing saved)
			Cosmetics.owned[a.substr(8)] = true
			Cosmetics.equipped["trail"] = a.substr(8)
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	var name := "city_8148_gear"
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var m: Dictionary = JSON.parse_string(mtext)
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	Menu.booted = true
	var level := MapBuilder.build(m)
	level.headless = true
	level.map_path = mpath
	add_child(level)
	var gr := GhostRun.new()
	gr.level = level
	level.add_child(gr)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	var ghosts := []
	for r in ["r1", "r_safe"]:
		Boards.ghost_dir = "user://capture_replay_%d_%s" % [OS.get_process_id(), r]
		var res: Dictionary = await bot.run_frames(routes[r])
		print("RUN %s %s %.2f s" % [r, "DONE" if res["done"] else "----", res["secs"]])
		var best := Boards.local_best(mpath)
		ghosts.append(GhostCodec.decode(String(best.get("ghost", ""))))
	level.headless = false
	var rv := ReplayView.new()
	rv.level = level
	rv.runners = [{"name": "You", "ghost": ghosts[0], "color": GhostRun.MINE}, {"name": "Rival", "ghost": ghosts[1], "color": GhostRun.WORLD}]
	level.add_child(rv)
	var shots := [["1_chase_start", 0, 0, 240.0], ["2_chase_mid", 0, 0, 2400.0], ["3_chase_rival", 1, 0, 2400.0],
		["4_wide", 0, 1, 2400.0], ["5_overhead", 0, 2, 7000.0]]
	for s in shots:
		rv.follow = s[1]
		rv.cam_mode = s[2]
		rv.t = s[3]
		rv.paused = true
		for i in 40:
			await get_tree().process_frame
		await RenderingServer.frame_post_draw
		for i in 2:
			var sm := GhostCodec.sample(ghosts[i], float(s[3]))
			print("SHOT %s runner %d pos %s yaw %.2f state %d" % [s[0], i, sm.get("pos"), sm.get("yaw", 0.0), int(sm.get("state", 0))])
		print("SHOT %s cam %s" % [s[0], get_viewport().get_camera_3d().global_position])
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, s[0]])
	# turned by hand (drag): round to the runner's side and a little higher
	rv.cam_mode = 0
	rv.follow = 0
	rv.t = 2400.0
	rv.orbit = 1.6
	rv.tilt = 0.35
	for i in 60:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/6_chase_turned.png" % out)
	print("SHOT 6_chase_turned cam %s" % get_viewport().get_camera_3d().global_position)
	get_tree().quit()
