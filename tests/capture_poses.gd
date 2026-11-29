extends Node
## Pose gallery (not a test). Plays each move on a visible arena with the full viewmodel and
## logs which ticks belong to which shot, for tools/pose_sheet.py.
## godot --path . --write-movie qa/out/poses/f.png --fixed-fps 30 res://tests/capture_poses.tscn
## BEZEL_CHASE=1: third person instead. A side-on camera follows the player, the whole body is
## drawn (normally only the legs are), no HUD or first-person arms, and a few more shots
## (crouch walk, run to a stop, drops onto the ground). For checking the body animation.
## BEZEL_CAM_FILE=<json>: with BEZEL_CHASE, a fixed camera per shot instead of following:
## [[[eye x,y,z], [target x,y,z]], ...] in shot order (tools/anim_compare.py writes it).

var p: Player
var arena: Arena
var shots: Array = []
var cur := -1
var shot_tick := 0
var log := []
var chase: Camera3D
var fixed_cams: Array = []
var body: BodyRig


func _ready() -> void:
	arena = Arena.new()
	arena.visible_meshes = true
	add_child(arena)
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(400, 1, 400))
	arena.box(-1, Vector3(2.0, 4, -20), Vector3(1, 8, 80))  # wall-run wall on the right of x=0
	arena.box(-1, Vector3(-40, 1.6, -3), Vector3(6, 3.2, 6))  # 3.2 m ledge (climb + mantle)
	arena.box(-1, Vector3(40, 0.35, -6), Vector3(6, 0.7, 2))  # vault box
	arena.box(-1, Vector3(90, 1.5, 0), Vector3(4, 3, 4))  # 3 m block to run off (a landing, seen from the eye)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("#16242e")
	env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.environment.ambient_light_color = Color("#9fc9c8")
	env.environment.ambient_light_energy = 0.4
	add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 30, 0)
	sun.shadow_enabled = true
	add_child(sun)

	p = load("res://scenes/player.tscn").instantiate()
	add_child(p)
	if OS.has_environment("BEZEL_CHASE"):
		arena.box(-1, Vector3(70, 3, 0), Vector3(4, 6, 4))  # 6 m tower to drop off
		chase = Camera3D.new()
		chase.fov = 50.0
		add_child(chase)
		chase.current = true
		if OS.has_environment("BEZEL_CAM_FILE"):
			fixed_cams = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("BEZEL_CAM_FILE")))
		if BodyRig.available():
			body = BodyRig.new()
			body.player = p
			p.add_child(body)
			if OS.has_environment("BEZEL_STEP_LOG"):
				body.connect("foot_planted", func(side, speed): print("STEP %s t%d side=%d v=%.1f st=%d" % [shots[cur][0].substr(0, 14), shot_tick, side, speed, p.move_state]))
			for m in body.find_children("*", "MeshInstance3D", true, false):
				var mi := m as MeshInstance3D
				if mi.name != "shadow":
					mi.visible = true
					mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_setup_shots()
		return
	var hud := Hud.new()
	hud.player = p
	add_child(hud)
	var vm := Viewmodel.new()
	vm.player = p
	add_child(vm)
	var fx := FeelFx.new()
	fx.player = p
	fx.streak_min = float(OS.get_environment("STREAK_MIN")) if OS.has_environment("STREAK_MIN") else fx.streak_min
	add_child(fx)
	if BodyRig.available() and not OS.has_environment("BEZEL_NO_BODY"):
		var fp_body := BodyRig.new()
		fp_body.player = p
		p.add_child(fp_body)
		if OS.has_environment("BEZEL_STEP_LOG"):
			fp_body.connect("foot_planted", func(side, speed): print("STEP %s t%d side=%d v=%.1f st=%d" % [shots[cur][0].substr(0, 14), shot_tick, side, speed, p.move_state]))
			p.landed.connect(func(impact): print("LAND %s t%d impact=%.1f" % [shots[cur][0].substr(0, 14), shot_tick, impact]))
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

	_setup_shots()


func _setup_shots() -> void:
	var fwd := func(_pl, _k): return PlayerInput.make(0, 1)
	shots = [
		["idle", Vector3(-10, 0.05, 30), Vector3.ZERO, 70, func(_pl, _k): return PlayerInput.new()],
		["run", Vector3(-10, 0.05, 30), Vector3.ZERO, 150, fwd],
		["jump", Vector3(-20, 0.05, 30), Vector3.ZERO, 120, func(pl, k): return PlayerInput.make(0, 1, k == 50)],
		["slide", Vector3(-30, 0.05, 30), Vector3.ZERO, 150, func(pl, k): return PlayerInput.make(0, 1, false, k > 45)],
		["bezel twist (shift up while sliding)", Vector3(-30, 0.05, 30), Vector3.ZERO, 150, func(pl, k): return PlayerInput.make(0, 1, false, k > 45, 1 if k == 62 else 0)],
		["bezel jams (too slow)", Vector3(-10, 0.05, 30), Vector3.ZERO, 110, func(pl, k): return PlayerInput.make(0, 0, false, false, 1 if k == 10 else 0)],
		["wall-run (wall on right)", Vector3(1.35, 2.5, 10), Vector3(0, 0, -8), 150, fwd],
		["wall-jump", Vector3(1.35, 2.5, 10), Vector3(0, 0, -8), 110, func(pl, k): return PlayerInput.make(-0.5, 1, k == 50)],
		["climb + mantle 3.2 m", Vector3(-40, 0.05, 6), Vector3.ZERO, 200, func(pl, k): return PlayerInput.make(0, 1, pl.global_position.z < 1.6 and pl.on_floor)],
		["vault 0.7 m", Vector3(40, 0.05, 6), Vector3.ZERO, 110, fwd],
		# Body awareness: look down (first tick pitches the view ~60 degrees down).
		["look down: stand", Vector3(-60, 0.05, 30), Vector3.ZERO, 50, func(pl, k): return _look_down(PlayerInput.new(), k)],
		["look down: run", Vector3(-60, 0.05, 30), Vector3.ZERO, 120, func(pl, k): return _look_down(PlayerInput.make(0, 1), k)],
		["look down: crouch", Vector3(-70, 0.05, 30), Vector3.ZERO, 60, func(pl, k): return _look_down(PlayerInput.make(0, 0, false, true), k)],
		["look down: slide", Vector3(-80, 0.05, 30), Vector3.ZERO, 150, func(pl, k): return _look_down(PlayerInput.make(0, 1, false, k > 45), k)],
		["look down: run off 3 m (landing)", Vector3(90, 3.05, 1.6), Vector3.ZERO, 130, func(pl, k): return _look_down(PlayerInput.make(0, 1), k)],
		["vault 0.7 m (first person, closer start)", Vector3(40, 0.05, -0.5), Vector3.ZERO, 120, fwd],
	]
	if chase:
		shots = shots.slice(0, 10)
		shots += [
			["crouch walk", Vector3(-90, 0.05, 30), Vector3.ZERO, 120, func(pl, k): return PlayerInput.make(0, 1 if k > 20 else 0, false, true)],
			["run, then stop", Vector3(-100, 0.05, 30), Vector3.ZERO, 170, func(pl, k): return PlayerInput.make(0, 1 if k < 90 else 0)],
			["walk off 6 m, standing (hard landing)", Vector3(70, 6.05, 1.2), Vector3.ZERO, 180, func(pl, k): return PlayerInput.make(0, 1 if k < 18 else 0)],
			["run off 6 m (big landing)", Vector3(70, 6.05, 1.9), Vector3.ZERO, 200, func(pl, k): return PlayerInput.make(0, 1 if k < 160 else 0)],
			["vault 0.7 m (closer start)", Vector3(40, 0.05, -0.5), Vector3.ZERO, 120, fwd],
			["slide styles 2, 3", Vector3(-110, 0.05, 30), Vector3.ZERO, 260, func(pl, k): return PlayerInput.make(0, 1, false, (k > 45 and k < 110) or k > 170)],
		]
		# Runtime IK (scripts/player/limb_ik.gd): feet on stairs and on a ledge's edge.
		for i in 6:   # 0.2 m stairs, 0.32 m goings, up toward -Z from z = 20
			arena.box(-1, Vector3(-120, (0.2 * (i + 1)) * 0.5, 20.0 - 0.32 * i), Vector3(3, 0.2 * (i + 1), 0.32))
		arena.box(-1, Vector3(-120, 0.6, 18.4 - 4.0), Vector3(3, 1.2, 8.0))   # the landing at the top
		arena.box(-1, Vector3(-130, 0.25, 20), Vector3(3, 0.5, 3))   # a 0.5 m block to stand on the edge of
		shots += [
			["stand on stairs (IK)", Vector3(-120, 1.0, 19.0), Vector3.ZERO, 90, func(_pl, _k): return PlayerInput.new()],
			["walk up stairs (IK)", Vector3(-120, 0.05, 21.0), Vector3.ZERO, 120, func(_pl, k): return PlayerInput.make(0, 0.35 if k > 10 else 0)],
			["stand on an edge, one foot off (IK)", Vector3(-130.0, 0.55, 18.62), Vector3.ZERO, 90, func(_pl, _k): return PlayerInput.new()],
		]
	if OS.has_environment("BEZEL_SHOT_FILTER"):
		var keep := OS.get_environment("BEZEL_SHOT_FILTER").split(",")
		shots = shots.filter(func(sh): return Array(keep).any(func(w): return String(sh[0]).contains(w)))
	p.input_source = _feed
	p.ticked.connect(_on_tick)
	_next_shot()


func _next_shot() -> void:
	cur += 1
	if cur >= shots.size():
		var f := FileAccess.open("res://qa/out/poses_log.json", FileAccess.WRITE)
		f.store_string(JSON.stringify(log))
		get_tree().quit()
		return
	var s: Array = shots[cur]
	p.reset_full(s[1], 0.0)
	p.velocity = s[2]
	shot_tick = 0
	log.append({"label": s[0], "start_tick": Engine.get_physics_frames(), "ticks": s[3]})


func _feed() -> PlayerInput:
	if cur >= shots.size():
		return PlayerInput.new()
	return shots[cur][4].call(p, shot_tick)


func _process(_dt: float) -> void:
	if chase and cur >= 0 and cur < fixed_cams.size():
		var c: Array = fixed_cams[cur]
		chase.global_position = Vector3(c[0][0], c[0][1], c[0][2])
		chase.look_at(Vector3(c[1][0], c[1][1], c[1][2]))
	elif chase:
		var at := p.global_position + Vector3(0, 0.9, 0)
		chase.global_position = at + Vector3(-3.6, 0.5, 1.7)
		chase.look_at(at)


func _on_tick(_pl: Player) -> void:
	if body and OS.has_environment("BEZEL_CHASE_LOG"):
		print("POSE %s t%d st=%d cr=%s v=%.1f clip=%s hipsY=%.2f mt=%.2f" % [shots[cur][0].substr(0, 10), shot_tick,
				p.move_state, p.crouched, p.hspeed, body._key, body._out_h.y, p.mantle_t])
		print("PATH %d %.3f %.3f %.3f %d %d" % [cur, p.global_position.x, p.global_position.y, p.global_position.z, p.move_state, shot_tick])
	shot_tick += 1
	if shot_tick >= shots[cur][3]:
		_next_shot()


func _look_down(inp: PlayerInput, k: int) -> PlayerInput:
	if k == 0:
		inp.look_pitch = int(1.05 * PlayerInput.LOOK_Q)
	return inp
