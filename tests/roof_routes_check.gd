extends Node
## Roof collision vs the routes (owner 2026-11-22: "need to add collision to all roof objects"): the
## bot runs each city's r1 and prints its time; run once with BEZEL_ROOF_SOLID=0 and once without to
## see whether a now-solid roof piece blocks or slows a route. Not a pass/fail test.
##   BEZEL_ROOF_SOLID=0 godot --headless --fixed-fps 120 --path . res://tests/roof_routes_check.tscn -- --cities=8148,8395
func _ready() -> void:
	var names := ["city_8148_gear"]
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--cities="):
			names = Array(a.substr(9).split(",")).map(func(c): return _map_name(c))
	Boards.api = ""
	Menu.booted = true
	for name in names:
		if name == "":
			continue
		var mpath := "res://data/maps/%s.json" % name
		var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
				else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var m: Dictionary = JSON.parse_string(mtext)
		var rp := "res://tests/%s_routes.json" % name
		if not FileAccess.file_exists(rp):
			print("ROOFCHK %s no routes" % name)
			continue
		var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(rp))
		var level := MapBuilder.build(m)
		level.headless = true
		level.map_path = mpath
		add_child(level)
		var solid := 0
		for b in level.find_children("dress_body", "StaticBody3D", true, false):
			solid += (b as StaticBody3D).get_shape_owners().size()
		var sim := Sim.new(get_tree()).use_player(level.player)
		await sim.settle(20)
		var bot := RouteBot.new(level, sim)
		bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
		var res: Dictionary = await bot.run_frames(routes["r1"])
		print("ROOFCHK %s roof_solid=%s dress_shapes=%d r1 %s %.2f s" % [name, MapBuilder.ROOF_SOLID, solid, "DONE" if res["done"] else "FAIL", res["secs"]])
		if not res["done"]:
			# what stopped it: the newly solid roof pieces near where the bot ended up
			var at := level.player.global_position
			print("ROOFCHK   stuck at %s" % at)
			for pc in m.get("pieces", []):
				if String(pc.get("kind", "")) != "deco":
					continue
				var sz := MapData.v3(MapData.get_v(pc, "size", [1, 1, 1]))
				var thin := minf(sz.x, minf(sz.y, sz.z)) < MapBuilder.DECO_SOLID_MIN
				var c := MapData.v3(pc.get("pos"))
				if c.distance_to(at) < 6.0 and MapBuilder.on_roof(pc, MapBuilder._roofs):
					print("ROOFCHK   near: %s size %s at %s thin %s dist %.1f" % [pc.get("id"), sz, c, thin, c.distance_to(at)])
		level.queue_free()
		await get_tree().process_frame
	get_tree().quit()


## A city's map with a checked route: its gear map, or whichever variant has a routes file (8131 is
## only a blend). "" (and a ROOFCHK line saying so) when there's none: no hang on a missing map.
func _map_name(c: String) -> String:
	for v in ["gear", "blend", "gear_red", "blend_red"]:
		var n := "city_%s_%s" % [c, v]
		if FileAccess.file_exists("res://tests/%s_routes.json" % n) and (FileAccess.file_exists("res://data/maps/%s.json" % n) or FileAccess.file_exists("res://data/maps/%s.json.gz" % n)):
			return n
	print("ROOFCHK city_%s_gear no map with a route" % c)
	return ""
