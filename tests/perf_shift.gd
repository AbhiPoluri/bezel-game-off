extends Node
## First-shift hitch probe: build a map with its presentation, settle, then shift up and down a
## few times, printing the worst frame after each shift (owner 2026-11-20: "a wierd hitch ...
## whenever u shift for the first time"). --skip=<csv> stops node scripts by file name first.
##   godot --path . --resolution 1280x720 res://tests/perf_shift.tscn -- --map=city_8148_gear
func _ready() -> void:
	var map_name := "city_8148_gear"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
	var mp := "res://data/maps/%s.json" % map_name
	var m = JSON.parse_string(FileAccess.get_file_as_string(mp) if FileAccess.file_exists(mp) \
			else FileAccess.get_file_as_bytes(mp + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8())
	Menu.booted = true
	Level.pre_seen[String(m.get("story", ""))] = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	lv.player.manual = true
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var r1: Array = (JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % map_name)) as Dictionary)["r1"]
	var w: Array = r1[mini(30, r1.size() - 1)]
	lv.player.reset_full(Vector3(w[0], w[1], w[2]), 0.0, 0)
	lv.player.move_state = Player.Move.GROUND
	for i in 240:
		await get_tree().process_frame
	var skip := ""
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--skip="):
			skip = a.substr(7)
	for c in Dims.shifted.get_connections():
		var cb: Callable = c["callable"]
		var ob = cb.get_object()
		var who := "%s.%s" % [(ob.get_script() as Script).resource_path.get_file() if ob and ob.get_script() else str(ob), cb.get_method()]
		print("LISTENER ", who)
		if skip != "" and who in skip.split(","):
			Dims.shifted.disconnect(cb)
			print("  (skipped)")
	for step in [[1, 0], [2, 1], [1, 2], [0, 1], [1, 0], [2, 1], [3, 2], [2, 3]]:
		var worst := 0
		var last := Time.get_ticks_usec()
		Dims.state.dim = step[0]
		var tn := Time.get_ticks_usec()
		Dims.notify(DimState.Event.MANUAL_UP if step[0] > step[1] else DimState.Event.MANUAL_DOWN, step[1])
		var notify_ms := (Time.get_ticks_usec() - tn) / 1000.0
		var wi := -1
		for i in 45:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			if now - last > worst:
				worst = now - last
				wi = i
			last = now
		print("PERFSHIFT %d->%d worst %.1f ms at frame %d  (notify %.1f ms)" % [step[1], step[0], worst / 1000.0, wi, notify_ms])
		for i in 30:
			await get_tree().process_frame
	get_tree().quit()
