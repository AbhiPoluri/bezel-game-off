extends Node
## Screenshots of the retro filters and the edge glitch (not a test), windowed, on city 8148:
##   godot --path . res://tests/capture_retro.tscn
## qa/out/retro/: one shot per filter mid-route, then the glitch vignette at near-top strength
## and at full bleed. Leaves video/filter as it found it.

const OUT := "res://qa/out/retro"


func _shot(n: String) -> void:
	for i in 8:
		await get_tree().process_frame
	# (the screen itself: the viewport texture misses the screen-reading canvas passes)
	var img := DisplayServer.screen_get_image(DisplayServer.window_get_current_screen())
	var sp := DisplayServer.screen_get_position(DisplayServer.window_get_current_screen())
	var sc := float(img.get_width()) / float(DisplayServer.screen_get_size(DisplayServer.window_get_current_screen()).x)
	var wp := DisplayServer.window_get_position() - sp
	var ws := DisplayServer.window_get_size()
	if img and not img.is_empty():
		img = img.get_region(Rect2i(Vector2i(Vector2(wp) * sc), Vector2i(Vector2(ws) * sc)))
		img.resize(1280, 720)
		img.save_png("%s/%s.png" % [OUT, n])
	else:
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [OUT, n])
	print("SHOT ", n)


func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(OUT)
	var before := String(Settings.get_value("video/filter"))
	var name := "city_8148_gear"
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
	# run a few seconds of the route so the frame has the city in motion, then freeze it
	bot.run_frames(routes["r1"])
	await get_tree().create_timer(4.0).timeout
	get_tree().paused = true
	level.process_mode = Node.PROCESS_MODE_DISABLED
	for m in Retro.MODES:
		Settings.set_value("video/filter", m)
		await _shot("filter_" + m)
	Settings.set_value("video/filter", "none")
	var hud: Node = level.find_children("*", "CanvasLayer", true, false).filter(func(n): return n.get("_mat") != null and n.get("_bleed_rect") != null)[0]
	hud.process_mode = Node.PROCESS_MODE_DISABLED
	for b in [0.6, 1.0]:
		hud._bleed_rect.visible = true
		hud._mat.set_shader_parameter("bleed", b)
		hud._mat.set_shader_parameter("pulse", 0.0)
		hud._mat.set_shader_parameter("tint", Tuning.band_color(2))
		await _shot("glitch_%d" % int(b * 100))
	Settings.set_value("video/filter", before)
	get_tree().quit()
