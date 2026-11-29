extends Node
## Screenshots of the weather (not a test; scripts/world/weather.gd): one city under each, from the
## same two spots (the start, and further along the route looking across the roofs).
##   godot --path . --resolution 1280x720 res://tests/capture_weather.tscn [-- --city=8148 --out=<dir>]

func _ready() -> void:
	var city := "8148"
	var out := "res://qa/out/weather"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--city="):
			city = a.substr(7)
		elif a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	Menu.booted = true
	var name := "city_%s_gear" % city
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	var r1: Array = routes["r1"]
	# (the start, and the route's highest point looking along it: a long view where haze shows)
	var hi: Array = r1[0]
	for w in r1:
		if float(w[1]) > float(hi[1]):
			hi = w
	var spots := [r1[0], hi]
	var kinds: Array = Weather.KINDS.keys()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--kinds="):
			kinds = Array(a.substr(8).split(","))
	for kind in kinds:
		OS.set_environment("BEZEL_WEATHER", kind)
		var lv := MapBuilder.build(JSON.parse_string(mtext))
		lv.map_path = mpath
		add_child(lv)
		lv.player.manual = true
		if lv.hud:
			lv.hud.visible = false
		if lv.menu:
			lv.menu.call("_close")
		get_tree().paused = false
		for si in spots.size():
			var w: Array = spots[si]
			var nx: Array = r1[mini(r1.find(w) + 3, r1.size() - 1)]
			var yaw := atan2(-(float(nx[0]) - float(w[0])), -(float(nx[2]) - float(w[2])))
			lv.player.reset_full(Vector3(float(w[0]), float(w[1]) + 0.05, float(w[2])), yaw, 0)
			lv.player.pitch = deg_to_rad(-6.0 if si == 0 else 2.0)
			for i in 90:
				await get_tree().process_frame
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/%s_%d.png" % [out, kind, si])
			print("SHOT %s %d (%s)" % [kind, si, lv.weather])
		lv.queue_free()
		for i in 3:
			await get_tree().process_frame
	get_tree().quit()
