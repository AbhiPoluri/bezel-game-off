extends Node
## Screenshots of the city sample (not a test): godot --path . res://tests/capture_city.tscn
var level: Level
const SHOTS := [  # name, position, yaw, pitch, dim
	["01_rooftop", Vector3(1.5, 0.05, 7), 25.0, 4.0, 0],
	["02_props", Vector3(0, 0.05, -2), 140.0, -8.0, 0],
	["03_powerlines", Vector3(-2, 0.05, -12), 60.0, 10.0, 0],
	["04_gap_wires", Vector3(1.5, 0.05, -24), -5.0, 14.0, 0],
	["05_hall", Vector3(1.0, 0.05, -51), 10.0, 6.0, 0],
	["06_ramp_poles", Vector3(0, 0.05, -73), 0.0, 2.0, 0],
	["07_tunnel", Vector3(2.5, -10.67, -150), 20.0, 0.0, 0],
	["08_subway_car", Vector3(0.5, -10.67, -160), 40.0, -4.0, 0],
	["09_drift", Vector3(-2, 0.05, -12), 60.0, 10.0, 1],
	["10_redline", Vector3(1.5, 0.05, -24), -5.0, 14.0, 3],
]

func _ready() -> void:
	level = load("res://levels/city_sample.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	var clean := OS.has_environment("CLEAN_SHOTS")  # backgrounds for UI mockups: no HUD
	if clean and level.hud:
		level.hud.visible = false
	DirAccess.make_dir_recursive_absolute("res://qa/out/city_shots")
	DirAccess.make_dir_recursive_absolute("res://qa/out/clean_shots")
	await get_tree().create_timer(0.5).timeout
	if OS.has_environment("HUD_DEMO") and level.hud:
		level.hud.watch("dispatch", "PC-417. Street lanes close to Pacers at 22:00. Rooftop access only.")
		level.hud.watch("wren", "Don't stop. Whatever it tells you, don't stop.")
		for n in ["vault", "ledge pop", "ledge pop", "wall-run"]:
			level.hud._feed_push(n)
		level.hud.set_split_text("Checkpoint 3 of 5")
		level.player.flow = 0.64
	for s in SHOTS:
		level.player.reset_full(s[1], deg_to_rad(s[2]), s[4])
		Dims.reset(s[4])
		level.player.pitch = deg_to_rad(s[3])
		for i in 20:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png(("res://qa/out/clean_shots/%s.png" if clean else "res://qa/out/city_shots/%s.png") % s[0])
	get_tree().quit()
