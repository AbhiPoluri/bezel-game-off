extends Node
## Screenshots of the map editor with data/maps/sandbox.json (not a test).
func _ready() -> void:
	var ed: MapEditor = (load("res://scenes/map_editor.tscn") as PackedScene).instantiate()
	add_child(ed)
	await get_tree().process_frame
	await ed.open_map("sandbox")
	DirAccess.make_dir_recursive_absolute("res://qa/out/editor_shots")
	ed.cam.position = Vector3(26, 22, 6)
	ed._yaw = deg_to_rad(35)
	ed._pitch = -0.55
	for i in 20:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/editor_shots/e1_overview.png")
	ed.select("p9")
	for i in 10:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/editor_shots/e2_train_selected.png")
	ed.select("p7")
	ed.cam.position = Vector3(8, 6, -62)
	ed._yaw = deg_to_rad(60)
	ed._pitch = -0.3
	for i in 10:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/editor_shots/e3_block_selected.png")
	ed.ui.toggle_help()
	for i in 5:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/editor_shots/e4_help.png")
	ed.ui.toggle_help()
	ed.play(false)
	for i in 40:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/editor_shots/e5_playing.png")
	get_tree().quit()
