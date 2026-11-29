extends Node
## The dive's hold and opening (not a test; owner 2026-11-29: an animated bezel on the zoom when you
## select): frames while the ring turns, then as the glass opens.
##   HOME=<throwaway> godot --path . res://tests/capture_dive.tscn   -> qa/out/dive_hold/<ms>.png

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DisplayServer.window_set_size(Vector2i(1920, 1080))
	DirAccess.make_dir_recursive_absolute("res://qa/out/dive_hold")
	var lv: Node = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await get_tree().create_timer(0.5).timeout
	var ld := get_node("/root/Loading")
	await ld.begin("City 7")  # (the hold lasts while the loading screen is up)
	BezelDive.begin(get_tree(), Tuning.band_color(1), "City 7", 300.0, 0.85, true)
	var t0 := Time.get_ticks_msec()
	for at in [0.1, 0.45, 0.8, 1.6, 2.15]:
		if at > 1.5 and ld.is_up():
			ld.finish()
		while (Time.get_ticks_msec() - t0) / 1000.0 < at:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png("res://qa/out/dive_hold/%04d.png" % int(at * 1000))
		print("shot ", at)
	print("DIVE CAPTURES DONE")
	get_tree().quit()
