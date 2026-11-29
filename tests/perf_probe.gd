extends Node
## Frame time, worst frame and draw calls at five spots on Route 1 (not a test):
##   godot --path . res://tests/perf_probe.tscn
func _ready() -> void:
	Level.intro_seen = true
	var level: Level = load("res://levels/route1.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	await level._warm_route()
	for spot in [Vector3(0,0.05,-6), Vector3(0,3.05,-66), Vector3(0,1.55,-110), Vector3(-4.5,-2.39,-240), Vector3(0,-19.7,-390)]:
		level.player.reset_full(spot, 0.0, 0)
		for i in 30:
			await get_tree().process_frame
		var t0 := Time.get_ticks_usec()
		var worst := 0
		var last := t0
		for i in 60:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxi(worst, now - last)
			last = now
		print("PERF z%.0f frame %.1fms worst %.1fms draws %d objs %d" % [spot.z, (Time.get_ticks_usec() - t0) / 60000.0, worst / 1000.0,
			Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME), Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME)])
	print("PERF lights ", get_tree().root.find_children("*", "Light3D", true, false).size())
	get_tree().quit()
