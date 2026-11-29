extends Node
## Screenshots of the shift gym (not a test): godot --path . res://tests/capture_gym.tscn
var level: Level
const SHOTS := [  # name, position, yaw, pitch, dim
	["g1_gearbox", Vector3(1.5, 0.05, -40), 0.0, 2.0, 0],
	["g2_brake_bridge_rush", Vector3(1.0, 0.05, -98), 0.0, -8.0, 2],
	["g2_brake_bridge_still", Vector3(1.0, 0.05, -98), 0.0, -8.0, 0],
	["g3_midair", Vector3(1.0, 0.05, -140), 0.0, -6.0, 0],
	["g3_drop", Vector3(1.0, 0.05, -168), 0.0, -14.0, 1],
	["g4_tempo_lane", Vector3(1.0, -3.95, -226), 0.0, 4.0, 1],
	["g5_phase_pop", Vector3(1.5, -3.95, -318), 0.0, 14.0, 0],
]

func _ready() -> void:
	level = load("res://levels/shift_gym.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	var clean := OS.has_environment("CLEAN_SHOTS")  # backgrounds for UI mockups: no HUD
	if clean and level.hud:
		level.hud.visible = false
	DirAccess.make_dir_recursive_absolute("res://qa/out/gym_shots")
	DirAccess.make_dir_recursive_absolute("res://qa/out/clean_shots")
	await get_tree().create_timer(0.5).timeout
	for s in SHOTS:
		level.player.reset_full(s[1], deg_to_rad(s[2]), s[4])
		Dims.reset(s[4])
		level.player.pitch = deg_to_rad(s[3])
		for i in 20:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png(("res://qa/out/clean_shots/%s.png" if clean else "res://qa/out/gym_shots/%s.png") % s[0])
	get_tree().quit()
