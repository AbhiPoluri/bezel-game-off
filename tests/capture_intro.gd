extends Node
## The route 1 escape intro, frame by frame (not a test): godot --path . res://tests/capture_intro.tscn
var level: Level

func _shot(n: String) -> void:
	get_viewport().get_texture().get_image().save_png("res://qa/out/intro/%s.png" % n)

func _ready() -> void:
	DirAccess.make_dir_recursive_absolute("res://qa/out/intro")
	Level.intro_seen = false
	level = load("res://levels/route1.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	level.player.pitch = deg_to_rad(4)
	for t in [[1.5, "a_stationary"], [5.0, "b_wren"], [9.4, "c_limiter"], [13.5, "d_open"]]:
		while level._intro_t < float(t[0]) and level._intro_on:
			await get_tree().process_frame
		if not level._intro_on:
			for i in 60:
				await get_tree().process_frame
		_shot(t[1])
	# Outside, turn round: the depot behind you, the beacon, the drones coming.
	level.player.reset_full(Vector3(0, 0.05, -6), PI, 0)
	level.player.pitch = deg_to_rad(10)
	for i in 90:
		await get_tree().process_frame
	_shot("e_behind_you")
	level.player.reset_full(Vector3(0, 3.05, -66), 0.0, 0)
	level.player.pitch = deg_to_rad(-2)
	for i in 120:
		await get_tree().process_frame
	_shot("f_drone_overhead")
	get_tree().quit()
