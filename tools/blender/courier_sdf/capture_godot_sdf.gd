extends Node
## Lightweight Godot pose & first-person capture for courier_sdf comparison.
## Captures exact single-frame JPEGs (run, slide, wall-run, mid-mantle, first-person look-down,
## and first-person bezel twist showing finger curl + watch-dock seat) against a dark
## concrete arena so readability and non-glow matte-satin finish are verified in-engine.
##
## Usage:
##   BEZEL_COURIER=3 BEZEL_OUT=qa/out/courier_sdf/_gd_sdf godot --path . --resolution 960x640 \
##       res://tools/blender/courier_sdf/capture_godot_sdf.tscn

var out_dir := "qa/out/courier_sdf/_gd_sdf"
var p: Player
var body: BodyRig
var vm: Viewmodel
var chase: Camera3D
var shots: Array = []
var cur := -1
var shot_tick := 0
var captured := false


func _ready() -> void:
	if OS.has_environment("BEZEL_OUT"):
		out_dir = OS.get_environment("BEZEL_OUT")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://" + out_dir))

	var arena := Arena.new()
	arena.visible_meshes = true
	add_child(arena)
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(400, 1, 400))
	arena.box(-1, Vector3(2.0, 4, -20), Vector3(1, 8, 80))   # wall-run wall on right
	arena.box(-1, Vector3(-40, 1.6, -3), Vector3(6, 3.2, 6)) # 3.2 m climb + mantle ledge

	# Dark concrete city lighting aimed so front-3/4 and wall-run wall are both crisply lit
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("#131820")
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color("#869bb0")
	env.environment.ambient_light_energy = 0.55
	add_child(env)

	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-42, -135, 0)  # lights the front (-Z) and left (-X) faces cleanly!
	sun.light_energy = 1.25
	sun.shadow_enabled = true
	add_child(sun)

	p = load("res://scenes/player.tscn").instantiate()
	add_child(p)
	body = BodyRig.new()
	body.player = p
	p.add_child(body)

	vm = Viewmodel.new()
	vm.player = p
	add_child(vm)

	chase = Camera3D.new()
	chase.fov = 45.0
	add_child(chase)

	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	var fwd := func(_pl, _k): return PlayerInput.make(0, 1)

	# [name, first_person, pos, vel, cap_tick, cam_offset, input_fn, extra_trigger]
	shots = [
		["pose_run", false, Vector3(-10, 0.05, 30), Vector3.ZERO, 96, Vector3(-1.9, 0.35, -1.65), fwd, ""],
		["pose_slide", false, Vector3(-30, 0.05, 30), Vector3.ZERO, 76, Vector3(-1.9, 0.25, -1.55),
			func(_pl, k): return PlayerInput.make(0, 1, false, k > 45), ""],
		["pose_wallrun", false, Vector3(1.35, 2.5, 10), Vector3(0, 0, -8), 40, Vector3(-2.1, 0.35, -1.55), fwd, ""],
		["pose_mantle", false, Vector3(-40, 0.05, 6), Vector3.ZERO, 180, Vector3(-2.1, 0.40, -1.35),
			func(pl, _k): return PlayerInput.make(0, 1, pl.global_position.z < 1.6 and pl.on_floor), "mantle"],
		["fp_lookdown", true, Vector3(-60, 0.05, 30), Vector3.ZERO, 68, Vector3.ZERO,
			func(_pl, k): return _look_down(PlayerInput.make(0, 1), k), ""],
		["fp_watch_twist", true, Vector3(-10, 0.05, 30), Vector3.ZERO, 36, Vector3.ZERO,
			func(_pl, k): return PlayerInput.make(0, 1, false, false, 1 if k == 10 else 0), ""],
	]

	p.input_source = _feed
	p.ticked.connect(_on_tick)
	_next_shot()


func _set_mode(fp: bool) -> void:
	vm.visible = fp
	body.set_seen(not fp)
	if fp:
		for cam in p.find_children("*", "Camera3D", true, false):
			(cam as Camera3D).current = true
			break
	else:
		chase.current = true


func _next_shot() -> void:
	cur += 1
	if cur >= shots.size():
		print("CAPTURE_SDF_DONE:", out_dir)
		get_tree().quit()
		return
	var s: Array = shots[cur]
	_set_mode(bool(s[1]))
	p.reset_full(s[2], 0.0)
	p.velocity = s[3]
	shot_tick = 0
	captured = false


func _feed() -> PlayerInput:
	if cur < 0 or cur >= shots.size():
		return PlayerInput.new()
	return shots[cur][6].call(p, shot_tick)


func _process(_dt: float) -> void:
	if cur < 0 or cur >= shots.size():
		return
	var s: Array = shots[cur]
	if not bool(s[1]):
		var at := p.global_position + Vector3(0, 0.90, 0)
		chase.global_position = at + (s[5] as Vector3)
		chase.look_at(at)


func _on_tick(_pl: Player) -> void:
	if cur < 0 or cur >= shots.size():
		return
	var s: Array = shots[cur]
	shot_tick += 1
	if captured:
		return
	var trig := String(s[7])
	var ready := false
	if trig == "mantle":
		ready = (p.move_state == Player.Move.MANTLE and p.mantle_t >= 0.42) or shot_tick >= int(s[4])
	else:
		ready = shot_tick >= int(s[4])
	if ready:
		captured = true
		_grab(String(s[0]))


func _grab(tag: String) -> void:
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	var path := ProjectSettings.globalize_path("res://" + out_dir + "/" + tag + ".jpg")
	img.save_jpg(path, 0.88)
	print("SAVED_SHOT:", tag, "state=", p.move_state, "tick=", shot_tick, "path=", path)
	_next_shot()


func _look_down(inp: PlayerInput, k: int) -> PlayerInput:
	if k == 0:
		inp.look_pitch = int(1.08 * PlayerInput.LOOK_Q)
	return inp
