extends Node
## Same-frame screenshots of cities for before/after comparisons (not a test), windowed:
##   godot --fixed-fps 60 --path . res://tests/capture_compare.tscn -- --out=<dir> [--city=city_8148_gear]
## For each city the bot runs r1 and a shot is taken at fixed frames, so two builds of the game
## line up shot for shot (the 3D frame plus HUD; screen-reading overlays aren't in it).

const CITIES := ["city_8148_gear", "city_8214_gear"]
const FRAMES := [90, 300, 600, 900]


func _ready() -> void:
	var out := "res://qa/out/compare"
	var cities: Array = CITIES
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		if a.begins_with("--city="):
			cities = [a.substr(7)]
	DirAccess.make_dir_recursive_absolute(out)
	for name in cities:
		var mpath := "res://data/maps/%s.json" % name
		var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
				else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var level: Level = MapBuilder.build(JSON.parse_string(mtext))
		level.map_path = mpath
		add_child(level)
		var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
		var sim := Sim.new(get_tree()).use_player(level.player)
		await get_tree().create_timer(3.0).timeout
		var bot := RouteBot.new(level, sim)
		bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
		bot.run_frames(routes["r1"])
		var f := 0
		for target in FRAMES:
			while f < target:
				await get_tree().process_frame
				f += 1
			get_viewport().get_texture().get_image().save_png("%s/%s_%04d.png" % [out, name, target])
			print("SHOT ", name, " ", target)
		level.queue_free()
		await get_tree().process_frame
		await get_tree().process_frame
	get_tree().quit()
