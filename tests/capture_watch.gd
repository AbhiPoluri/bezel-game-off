extends Node3D
## The watch dial in three states, face on (not a test): godot --path . res://tests/capture_watch.tscn
const STATES := [[0, 0.6, 0.0], [1, 1.12, 0.6], [3, 0.53, 0.0], [2, 0.3, 0.0]]  # dim, lap, crack

func _ready() -> void:
	var cam := Camera3D.new()
	cam.projection = Camera3D.PROJECTION_ORTHOGONAL
	cam.size = 1.3
	cam.position = Vector3(0, 0, 3)
	add_child(cam)
	var env := WorldEnvironment.new()
	env.environment = Environment.new()
	env.environment.background_mode = Environment.BG_COLOR
	env.environment.background_color = Color("#141518")
	add_child(env)
	var cols: Array[Color] = []
	for d in 4:
		cols.append(Tuning.band_color(d))
	for i in STATES.size():
		var s: Array = STATES[i]
		var m := ShaderMaterial.new()
		m.shader = preload("res://shaders/watch_dial.gdshader")
		m.set_shader_parameter("band_col", cols)
		m.set_shader_parameter("cur_dim", s[0])
		m.set_shader_parameter("lap", s[1])
		m.set_shader_parameter("crack", s[2])
		var q := MeshInstance3D.new()
		q.mesh = QuadMesh.new()
		(q.mesh as QuadMesh).size = Vector2(0.5, 0.5)
		q.material_override = m
		q.position = Vector3(-0.84 + i * 0.56, 0, 0)
		add_child(q)
	for i in 6:
		await get_tree().process_frame
	DirAccess.make_dir_recursive_absolute("res://qa/out/menus")
	get_viewport().get_texture().get_image().save_png("res://qa/out/menus/5_watch_dial.png")
	get_tree().quit()
