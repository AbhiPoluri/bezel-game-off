extends Node3D
## The plain-material card (mobile-renderer branch): spheres in the city's plain StandardMaterial3Ds
## (rails, posts, lamp housings, the watch's steel) under a shadowed moon, the night environment's
## tonemap and glow, a box casting a shadow across them. PLAIN=1 swaps them to shaders/bz_plain as the
## level does on Mobile (RenderMatch.plain). Saves CAPTURE_OUT/plain.png.
##   godot --path . --resolution 1280x720 res://tests/colorcal/plain_card.tscn

const MATS := [[Color("525457"), 0.4, 0.5], [Color("0f1011"), 0.0, 1.0], [Color("33363b"), 0.55, 0.5],
	[Color("9ea3ad"), 0.9, 0.28], [Color("2b2e36"), 0.1, 0.6], [Color("ebebe6"), 0.0, 0.6], [Color("ffffff"), 0.0, 1.0], [Color("e01a2b"), 0.0, 0.6]]


func _ready() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.03, 0.035, 0.05)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.35, 0.42, 0.55)
	env.ambient_light_energy = 0.2
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	env.tonemap_exposure = 0.72
	env.glow_enabled = true
	env.glow_intensity = 0.35
	env.glow_hdr_threshold = 1.2
	RenderMatch.sync(env, null)  # (as the level: Compatibility's glow-on curve, on Mobile)
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-38, -40, 0)
	sun.light_energy = 0.9
	sun.light_color = Color(0.75, 0.85, 1.0)
	sun.shadow_enabled = OS.get_environment("NOSHADOW") == ""
	sun.directional_shadow_max_distance = 70.0
	add_child(sun)
	RenderingServer.global_shader_parameter_set("bz_moon_soft", Vector4(0, 0, 1.0 if sun.shadow_enabled else 0.0, env.tonemap_exposure))
	RenderMatch.ambient(env)
	var cam := Camera3D.new()
	cam.position = Vector3(0, 1.2, 7.5)
	cam.rotation_degrees.x = -8
	add_child(cam)
	for i in MATS.size():
		var m := StandardMaterial3D.new()
		m.albedo_color = MATS[i][0]
		m.metallic = MATS[i][1]
		m.roughness = MATS[i][2]
		var s := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.6
		sm.height = 1.2
		s.mesh = sm
		s.material_override = RenderMatch.plain(m) if OS.get_environment("PLAIN") != "" else m
		s.position = Vector3(-3.15 + (i % 4) * 2.1, 1.6 - int(i / 4) * 1.5, 0)
		add_child(s)
	var box := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(0.3, 4, 0.3)
	box.mesh = bm
	box.position = Vector3(1.5, 1, 2.5)
	add_child(box)
	var floor := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(20, 20)
	floor.mesh = pm
	var fm := StandardMaterial3D.new()
	fm.albedo_color = Color(0.3, 0.3, 0.32)
	floor.material_override = RenderMatch.plain(fm) if OS.get_environment("PLAIN") != "" else fm
	floor.position.y = -0.6
	add_child(floor)
	for k in 20:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(OS.get_environment("CAPTURE_OUT") + "/plain.png")
	get_tree().quit()
