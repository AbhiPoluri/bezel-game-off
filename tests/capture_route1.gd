extends Node
## Screenshots of Route 1 (not a test): godot --path . res://tests/capture_route1.tscn
var level: Level
const SHOTS := [  # name, position, yaw, pitch, dim
	["r1_start", Vector3(0, 0.05, 6), 0.0, 2.0, 0],
	["r2_climb", Vector3(-1, 0.05, -24), 0.0, 6.0, 0],
	["r3_wallrun_billboard", Vector3(2.5, 3.05, -40), -8.0, 6.0, 0],
	["r4_rooftops", Vector3(0, 3.05, -70), 0.0, -2.0, 0],
	["r5_depot9", Vector3(-2, 1.55, -108), 40.0, 0.0, 0],
	["r5b_depot_door", Vector3(-6, 1.55, -100), 30.0, 2.0, 0],
	["r6_drift_lane", Vector3(0, 1.55, -152), 0.0, -8.0, 0],
	["r7_two_lines", Vector3(-1, -5.89, -210), 6.0, 6.0, 1],
	["r8_handoff", Vector3(-4.5, -2.39, -248), 0.0, -4.0, 1],
	["r9_hill", Vector3(0, -2.89, -292), 0.0, -10.0, 2],
	["r10_mouth", Vector3(0, -19.7, -390), 0.0, 0.0, 2],
]

func _ready() -> void:
	level = load("res://levels/route1.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	var clean := OS.has_environment("CLEAN_SHOTS")  # backgrounds for UI mockups: no HUD
	if clean and level.hud:
		level.hud.visible = false
	DirAccess.make_dir_recursive_absolute("res://qa/out/route1_shots")
	DirAccess.make_dir_recursive_absolute("res://qa/out/clean_shots")
	await get_tree().create_timer(0.5).timeout
	for s in SHOTS:
		level.player.reset_full(s[1], deg_to_rad(s[2]), s[4])
		Dims.reset(s[4])
		level.player.pitch = deg_to_rad(s[3])
		for i in 20:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png(("res://qa/out/clean_shots/%s.png" if clean else "res://qa/out/route1_shots/%s.png") % s[0])
	get_tree().quit()
