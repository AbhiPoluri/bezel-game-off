extends Node
## Frames of a map mid-move (not a test), for the gear demos: like capture_map, but each shot can
## start moving, turn the bezel and run some ticks first, so a structure caught mid-shift or a
## wall-run mid-snap is in frame.
##   godot --path . res://tests/capture_gear.tscn -- --map=<name> --shots=<file.json> [--out=<dir>]
## shot: {"name", "pos": eye [x, y, z], "yaw", "pitch", "dim", "vel": [x, y, z], "hold": [move_x, move_y],
##        "shift": +1/-1 (on the first tick), "ticks": n (after the shift), "hud": bool, "noarms": bool,
##        "jump_ticks": [k, ...] (jump held on those ticks), "shift_ticks": {"k": +1/-1}}
func _ready() -> void:
	var map_name := ""
	var shots_path := ""
	var out := "res://qa/out/gear_shots"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
		elif a.begins_with("--shots="):
			shots_path = a.substr(8)
		elif a.begins_with("--out="):
			out = a.substr(6)
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % map_name))
	var shots = JSON.parse_string(FileAccess.get_file_as_string(shots_path))
	Menu.booted = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	var p := lv.player
	p.manual = true
	DirAccess.make_dir_recursive_absolute(out)
	await get_tree().create_timer(0.6).timeout
	for s in shots:
		var dim := int(s.get("dim", 0))
		lv.restart()
		Dims.reset(dim)
		p.reset_full(MapData.v3(s["pos"]) - Vector3(0, 1.62, 0), deg_to_rad(float(s.get("yaw", 0.0))), dim)
		p.pitch = deg_to_rad(float(s.get("pitch", 0.0)))
		p.velocity = MapData.v3(s.get("vel", [0, 0, 0]))
		if s.has("flow"):
			p.flow = float(s["flow"])
		for k in 3:
			await get_tree().physics_frame
		var hold: Array = s.get("hold", [0, 0])
		var n := int(s.get("ticks", 0))
		var jumps: Array = s.get("jump_ticks", [])
		var shifts: Dictionary = s.get("shift_ticks", {})
		for k in n + (1 if s.has("shift") else 0):
			var sh := int(s.get("shift", 0)) if k == 0 else 0
			if shifts.has(str(k)):
				sh = int(shifts[str(k)])
			p.tick(PlayerInput.make(float(hold[0]), float(hold[1]), jumps.has(k), false, sh, 0.0), 1.0 / 120.0)
			await get_tree().physics_frame
		if lv.hud:
			lv.hud.visible = bool(s.get("hud", false))
		if lv.viewmodel:
			lv.viewmodel.visible = not bool(s.get("noarms", false))
		for i in 4:
			await get_tree().process_frame
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, s["name"]])
	get_tree().quit()
