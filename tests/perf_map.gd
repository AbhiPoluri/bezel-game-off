extends Node
func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/route2.json"))
	Menu.booted = true
	Level.pre_seen[String(m.get("story", ""))] = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	lv.player.manual = true
	await get_tree().create_timer(1.0).timeout
	var spots := [["halden", Vector3(-30, -7.44, -104), 1.2], ["kerr_lo", Vector3(72, -19.44, -130), 3.14], ["throat", Vector3(68, -20.64, -226), 3.14], ["depot", Vector3(-60, -19.44, -256), 3.14], ["hall", Vector3(0, 0, -30), 0.0]]
	for sp in spots:
		lv.player.reset_full(sp[1], sp[2], 0)
		for i in 30:
			await get_tree().process_frame
		var t0 := Time.get_ticks_usec()
		var worst := 0
		var last := t0
		for i in 120:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxi(worst, now - last)
			last = now
		print("PERF %-8s avg %.1f ms  worst %.1f ms  draw calls %d" % [sp[0], (Time.get_ticks_usec() - t0) / 120000.0, worst / 1000.0, Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)])
	get_tree().quit()
