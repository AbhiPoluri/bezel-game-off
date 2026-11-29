extends Node
## Screenshots of each demo-level section (not a test). Windowed:
## godot --path . res://tests/capture_demo.tscn   -> qa/out/demo_shots/<n>.png

var level: Level
const SHOTS := [  # name, position, yaw (deg), pitch (deg)
	["A_start", Vector3(0, 0.05, 4), 0.0, -4.0],
	["B_climb", Vector3(0, 0.05, -22), 0.0, 6.0],
	["C_wallrun", Vector3(2.5, 3.05, -41), 8.0, -6.0],
	["D_slide", Vector3(0, 3.05, -68), 0.0, -14.0],
	["D_bridge", Vector3(0, -4.39, -100), 0.0, -4.0],
	["E_chain", Vector3(1.0, -4.39, -126), 10.0, -4.0],
	["F_ramp", Vector3(0, -4.39, -177), 0.0, -12.0],
	["F_goal", Vector3(0, -21.2, -252), 0.0, 0.0],
]


func _ready() -> void:
	level = load("res://levels/demo_level.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	DirAccess.make_dir_recursive_absolute("res://qa/out/demo_shots")
	await get_tree().create_timer(0.5).timeout
	for s in SHOTS:
		var dim := 1 if s[0] == "D_bridge" else 0
		level.player.reset_full(s[1], deg_to_rad(s[2]), dim)
		Dims.reset(dim)
		level.player.pitch = deg_to_rad(s[3])
		for i in 20:
			await get_tree().process_frame
		var img := get_viewport().get_texture().get_image()
		img.save_png("res://qa/out/demo_shots/%s.png" % s[0])
	get_tree().quit()
