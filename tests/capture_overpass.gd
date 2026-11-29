extends Node
## Screenshots of Overpass (not a test): godot --path . res://tests/capture_overpass.tscn
var level: Level
const SHOTS := [  # name, position, yaw, pitch, dim
	["o1_three_lines", Vector3(1.0, 0.05, -4), 12.0, 6.0, 1],
	["o1_rush_roofs", Vector3(-5.0, 4.05, -62), 0.0, 4.0, 2],
	["o2_handoff", Vector3(0.0, 0.05, -122), 0.0, -6.0, 1],
	["o3_braid", Vector3(0.0, 0.05, -200), 0.0, -8.0, 1],
	["o4_wall_braid", Vector3(1.5, 0.05, -284), -12.0, 4.0, 1],
	["o5_pop_stairs", Vector3(0.0, 0.05, -342), 0.0, 10.0, 1],
]

func _ready() -> void:
	level = load("res://levels/overpass.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	var clean := OS.has_environment("CLEAN_SHOTS")  # backgrounds for UI mockups: no HUD
	if clean and level.hud:
		level.hud.visible = false
	DirAccess.make_dir_recursive_absolute("res://qa/out/overpass_shots")
	DirAccess.make_dir_recursive_absolute("res://qa/out/clean_shots")
	await get_tree().create_timer(0.5).timeout
	for s in SHOTS:
		level.player.reset_full(s[1], deg_to_rad(s[2]), s[4])
		Dims.reset(s[4])
		level.player.pitch = deg_to_rad(s[3])
		for i in 20:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png(("res://qa/out/clean_shots/%s.png" if clean else "res://qa/out/overpass_shots/%s.png") % s[0])
	get_tree().quit()
