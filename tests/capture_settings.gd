extends Node
## The settings pages (not a test): qa/out/settings/<n>.png at 1280x720.
##   godot --path . --resolution 1280x720 res://tests/capture_settings.tscn

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute("res://qa/out/settings")
	Boards.api = "http://127.0.0.1:9"
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	lv.player.manual = true
	await get_tree().create_timer(0.8).timeout
	var m: Menu = lv.menu
	for p in SettingsScreen.PAGES.size():
		m.open_settings(p)
		for i in 30:
			await get_tree().process_frame
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("res://qa/out/settings/%d.png" % p)
		print("SHOT settings ", p)
	get_tree().quit()
