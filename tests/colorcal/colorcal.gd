extends Node3D
## Colour calibration card (the mobile-renderer branch, not a test): a row of patches, each a way a
## colour reaches the screen, read at its centre; run once per renderer and compare.
##   godot --path . --rendering-method mobile|gl_compatibility --resolution 1280x720 res://tests/colorcal/colorcal.tscn
## Prints CAL <patch> r g b.

const SH := "res://tests/colorcal/%s.gdshader"
var _cam: Camera3D
var _patches: Array = []


func _patch(name: String, mat: Material, i: int, row: int) -> void:
	var mi := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(1.6, 1.6)
	mi.mesh = q
	mi.material_override = mat
	mi.position = Vector3(-6.3 + (i % 8) * 1.8, 1.8 - row * 1.8, -8.0)
	add_child(mi)
	_patches.append([name, mi])


func _sm(file: String, params := {}) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load(SH % file)
	for k in params:
		m.set_shader_parameter(k, params[k])
	return m


func _ready() -> void:
	var we := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0, 0, 0)
	if OS.has_environment("CAL_BG"):  # (the background's colour: read in an empty corner)
		env.background_color = Color(0.5, 0.5, 0.5)
	if OS.has_environment("CAL_SKY"):
		env.background_mode = Environment.BG_SKY
		env.sky = Sky.new()
		var skm := ShaderMaterial.new()
		skm.shader = load(SH % "sky_const")
		env.sky.sky_material = skm
	if OS.has_environment("CAL_FOG"):  # (fog on everything, its colour 0.5 grey, thick: the black patch goes fog grey)
		env.fog_enabled = true
		env.fog_light_color = Color(0.5, 0.5, 0.5)
		env.fog_density = 0.5
		env.fog_sky_affect = 0.0
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_DISABLED
	we.environment = env
	add_child(we)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(0, 0, 0)  # (straight down the view: it faces the quads)
	sun.light_color = Color(1, 1, 1)
	sun.light_energy = 1.0
	add_child(sun)
	var sun2 := DirectionalLight3D.new()  # (a tinted light: only on the lit2 patch's layer)
	sun2.light_color = Color(0.5, 0.5, 0.5)
	sun2.light_energy = 1.0
	sun2.light_cull_mask = 1 << 5
	add_child(sun2)
	sun.light_cull_mask = ~(1 << 5)
	_cam = Camera3D.new()
	_cam.position = Vector3(0, 0, 0)
	add_child(_cam)
	var img := Image.create(4, 4, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.5, 0.5, 0.5))
	var tex := ImageTexture.create_from_image(img)
	for v in [0.25, 0.5, 0.75]:
		_patch("unshaded_%.2f" % v, _sm("unshaded_const", {"v": v}), _patches.size(), 0)
	_patch("uniform_plain_0.5", _sm("uniform_plain", {"c": Color(0.5, 0.5, 0.5)}), _patches.size(), 0)
	_patch("uniform_src_0.5", _sm("uniform_src", {"c": Color(0.5, 0.5, 0.5)}), _patches.size(), 0)
	_patch("tex_plain_0.5", _sm("tex_plain", {"t": tex}), _patches.size(), 0)
	_patch("tex_src_0.5", _sm("tex_src", {"t": tex}), _patches.size(), 0)
	_patch("emission_0.5", _sm("emission", {"v": 0.5}), 0, 1)
	_patch("lit_white", _sm("lit"), 1, 1)
	var lit2 := _sm("lit")
	_patch("lit_grey_light", lit2, 2, 1)
	(_patches[_patches.size() - 1][1] as MeshInstance3D).layers = 1 << 5
	var std := StandardMaterial3D.new()
	std.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	std.albedo_color = Color(0.5, 0.5, 0.5)
	_patch("std_unshaded_0.5", std, 3, 1)
	var std2 := StandardMaterial3D.new()
	std2.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	std2.albedo_texture = tex
	_patch("std_tex_0.5", std2, 4, 1)
	_patch("fogged_black", _sm("fogged"), 2, 2)
	RenderingServer.global_shader_parameter_set("dl_ambient", Color(0.5, 0.5, 0.5))
	# v2: how emission and lighting combine, a lit albedo, a global colour, vertex colour
	_patch("emit0.25+lit", _sm("emit_lit", {"e": 0.25, "alb": 1.0}), 5, 1)
	_patch("lit_albedo0.5", _sm("emit_lit", {"e": 0.0, "alb": 0.5}), 6, 1)
	_patch("emit0.25+lit_alb0.5", _sm("emit_lit", {"e": 0.25, "alb": 0.5}), 7, 1)
	_patch("global_col_0.5", _sm("global_col"), 0, 2)
	var vq := MeshInstance3D.new()
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for v in [Vector3(-0.8, -0.8, 0), Vector3(0.8, -0.8, 0), Vector3(0.8, 0.8, 0), Vector3(-0.8, -0.8, 0), Vector3(0.8, 0.8, 0), Vector3(-0.8, 0.8, 0)]:
		st.set_color(Color(0.5, 0.5, 0.5))
		st.add_vertex(v)
	vq.mesh = st.commit()
	vq.material_override = _sm("vcol")
	vq.position = Vector3(-6.3 + 1 * 1.8, 1.8 - 2 * 1.8, -8.0)
	add_child(vq)
	_patches.append(["vertex_col_0.5", vq])
	_patch("default_src_0.5", _sm("uniform_default", {"which": 0}), 3, 2)
	_patch("default_plain_0.5", _sm("uniform_default", {"which": 1}), 4, 2)
	_patch("plain_set_vec4_0.5", _sm("uniform_plain", {"c": Vector4(0.5, 0.5, 0.5, 1.0)}), 5, 2)
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	var qm := QuadMesh.new()
	qm.size = Vector2(1.6, 1.6)
	mm.mesh = qm
	mm.instance_count = 1
	mm.set_instance_transform(0, Transform3D.IDENTITY)
	mm.set_instance_color(0, Color(0.5, 0.5, 0.5))
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.material_override = _sm("vcol")
	mmi.position = Vector3(-6.3 + 6 * 1.8, 1.8 - 2 * 1.8, -8.0)
	add_child(mmi)
	_patches.append(["multimesh_col_0.5", mmi])
	for i in 30:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	var im := get_viewport().get_texture().get_image()
	var cn := im.get_pixel(20, im.get_height() - 20)
	print("CAL %-20s %3d %3d %3d" % ["corner(bg/sky)", cn.r8, cn.g8, cn.b8])
	for p in _patches:
		var sp := _cam.unproject_position((p[1] as Node3D).global_position)
		var c := im.get_pixelv(Vector2i(sp))
		print("CAL %-20s %3d %3d %3d" % [p[0], c.r8, c.g8, c.b8])
	get_tree().quit()
