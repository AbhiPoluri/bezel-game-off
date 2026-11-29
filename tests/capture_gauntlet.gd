extends Node
## Screenshots of the Gauntlet's guidance (not a test): the breakdown on entry, the kiosk beacons,
## a lesson's trail and its step marks, the edge arrow.
##   godot --path . --resolution 1280x720 res://tests/capture_gauntlet.tscn [-- --out=<dir>]

func _ready() -> void:
	var out := "res://qa/out/gauntlet_guide"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/gauntlet.json"))
	Menu.booted = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	lv.player.manual = true
	var g := lv.get_node("Gauntlet")
	var shots := [
		["01_entry", [0.0, 1.75, 7.0], 0.0, 0.0, func(): pass],
		["01b_list", [0.0, 1.75, 7.0], 0.0, 0.0, func(): g.call("_intro_line", 1)],
		["02_kiosks", [0.0, 1.75, 6.0], 0.0, 4.0, func():
			g.call("_intro_line", 99)
			g.call("_brief_close")],
		["03_started", [4.44, 1.75, -9.52], 34.4, -14.0, func(): g.call("start", "legs")],
		["04_lip", [0.0, 1.75, -24.0], 0.0, -8.0, func(): g.call("_step", "w_legs")],
		["05_climb", [0.0, 1.75, -61.0], 0.0, 2.0, func(): g.call("_step", "w_legs_wall")],
		["05b_react", [0.0, 1.75, -61.0], 0.0, 2.0, func(): g.call("_react", "vault")],
		["06_behind", [0.0, 1.75, -61.0], 180.0, 0.0, func(): pass],
		["07_walls", [25.98, 1.75, -15.0], -60.0, 0.0, func():
			g.call("start", "walls")
			g.call("_step", "w_walls_pit")],
	]
	for s in shots:
		(s[4] as Callable).call()
		lv.player.reset_full(Vector3(s[1][0], s[1][1] - 1.7, s[1][2]), deg_to_rad(float(s[2])), 0)
		lv.player.pitch = deg_to_rad(float(s[3]))
		lv.player.move_state = Player.Move.GROUND
		lv.player.velocity = Vector3.ZERO
		await get_tree().create_timer(1.0 if String(s[0]).ends_with("react") else 3.2).timeout
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, s[0]])
	get_tree().quit()
