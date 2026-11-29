extends Node
## Photo mode's help at a few window sizes (not a test; owner 2026-11-29: the top line didn't fit).
##   HOME=<throwaway> godot --path . res://tests/capture_photo.tscn   -> qa/out/photo/<w>x<h>.png

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute("res://qa/out/photo")
	Menu.booted = true
	Boards.api = "http://127.0.0.1:9"
	var mpath := "res://data/maps/city_8148_gear.json"
	var lv: Level = MapBuilder.build(JSON.parse_string(FileAccess.get_file_as_string(mpath)))
	lv.map_path = mpath
	add_child(lv)
	lv.player.manual = true
	await _frames(30)
	lv.menu.open_pause()
	await _frames(5)
	lv.menu.open_photo()
	for sz in [Vector2i(1920, 1080), Vector2i(1280, 720), Vector2i(960, 540), Vector2i(800, 600)]:
		DisplayServer.window_set_size(sz)
		await _frames(20)
		get_viewport().get_texture().get_image().save_png("res://qa/out/photo/%dx%d.png" % [sz.x, sz.y])
		print("shot ", sz)
	print("PHOTO CAPTURES DONE")
	get_tree().quit()


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame
