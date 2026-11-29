extends Node
## Frames of a weekly challenge done in a real run (not a test): city 8148 (a Slides city), this
## week's picks pretending to hold "Finish 3 Slides cities" with two done; the route bot runs the city
## to its finish; the level's own finish counts it, pays the cases and the toast sits over the results.
## Also the pause menu (the HUD faded under it) and the Locker's This week after.
## Nothing real is kept: the bests, the Locker and the ghosts go back (or to scratch files).
##   godot --path . --resolution 1280x720 --fixed-fps 120 res://tests/capture_weekly.tscn [-- --out=<dir>]

const Challenges := preload("res://scripts/modes/challenges.gd")

var out := "res://qa/out/weekly"


func _shot(name: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("SHOT ", name)


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""  # (offline: nothing goes to a board or an account)
	Boards.ghost_dir = "user://capture_weekly_%d" % OS.get_process_id()
	var keep := {}
	for f in [Cosmetics.FILE, RunStats.BESTS]:
		keep[f] = FileAccess.get_file_as_string(f) if FileAccess.file_exists(f) else null
	# this week, pretending: Finish 3 Slides cities, two done
	var w := -1
	for k in range(2900, 3400):
		if Challenges.picks(k).any(func(c): return c["id"] == "slides_3"):
			w = k
			break
	Challenges.week_override = w
	Cosmetics.weekly = {"w": w, "p": {"slides_3": ["res://data/maps/city_9255_gear.json", "res://data/maps/city_10308_gear.json"]}}
	Cosmetics.earned.erase(Challenges.claim_key({"id": "slides_3"}))
	var cases0 := Cosmetics.cases

	var name := "city_8148_gear"
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	Menu.booted = true
	var level := MapBuilder.build(JSON.parse_string(mtext))
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(30)
	print("TAGS ", CityTags.of(mpath))
	# the pause menu over a run: the HUD fades out under it
	level.restart()
	await _frames(30)
	await _shot("1_run_hud")
	level.menu.open_pause()
	await _frames(20)
	await _shot("2_pause_no_hud")
	level.menu.resume()
	await _frames(20)
	await _shot("3_resumed_hud_back")
	# the bot runs the city to its finish
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	bot.probe = false
	var res: Dictionary = await bot.run_frames(routes["r1"])
	print("RUN %s %.2f s  shifts %d" % ["DONE" if res["done"] else "----", res["secs"], level.stats.manual_shifts])
	await _frames(12)
	await _shot("4_finish_line")
	for i in 90:
		await get_tree().process_frame
		if level.menu.mode == Menu.Mode.RESULTS:
			break
	await _frames(10)
	await _shot("5_results_toast")
	var c: Dictionary = Challenges.POOL.filter(func(x): return x["id"] == "slides_3")[0]
	print("WEEKLY slides_3 progress %d of %d  claimed %s  cases +%d" % [Challenges.progress(c), int(c["n"]), Challenges.claimed(c), Cosmetics.cases - cases0])
	level.menu.open_locker()
	await _frames(30)
	await _shot("6_locker_this_week")
	# put it all back
	Challenges.week_override = -1
	for f in keep:
		if keep[f] == null:
			if FileAccess.file_exists(f):
				DirAccess.remove_absolute(ProjectSettings.globalize_path(f))
		else:
			var fh := FileAccess.open(f, FileAccess.WRITE)
			fh.store_string(String(keep[f]))
			fh.close()
	Cosmetics.call("_load")
	get_tree().quit()
