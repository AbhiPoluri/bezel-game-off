class_name RenderMatch
## The Mobile renderer, made to look as the game did on Compatibility (the mobile-renderer branch,
## 2026-11-30). Compatibility with glow on (every quality but the lowest) renders to a buffer and
## tonemaps in a post pass, and that pass lands each colour lower than Mobile does: about 10 levels
## of 255 off the mids, less near white. Measured from probe captures of the same frames on both
## (scratchpad mob/G_gnosh_g vs Y_sh_m, five views, every pixel): input level -> what Compatibility
## showed, the median per 8 levels. On Mobile the environment's colour correction maps it the same
## way (a 256 x 1 LUT, free in the tonemap pass). Nothing on Compatibility.

const CURVE := [[0, 0], [16, 4], [24, 12], [32, 21], [40, 32], [48, 39], [56, 47], [64, 55], [72, 62],
	[80, 70], [88, 78], [96, 84], [104, 93], [112, 100], [120, 106], [128, 113], [136, 121], [144, 129],
	[152, 136], [160, 142], [168, 151], [176, 159], [184, 167], [192, 174], [200, 182], [208, 191],
	[216, 202], [224, 212], [232, 222], [244, 238], [255, 255]]

## What the ink pass writes, as Compatibility showed it: the darks crushed (below 16 of 255 to black),
## the mids a level or two up. Measured with the ink's grey ramp (post_ink cal_ramp, both renderers):
## the level the ink writes -> the level Mobile must write to show what Compatibility did.
const OUT_CURVE := [[0, 0], [14, 0], [16, 2], [20, 8], [24, 15], [32, 24], [40, 34], [48, 45], [56, 55],
	[64, 64], [96, 97], [128, 130], [160, 162], [192, 193], [224, 225], [255, 255]]

static var _lut: ImageTexture
static var _out_lut: ImageTexture


static func active() -> bool:
	return RenderingServer.get_current_rendering_method() != "gl_compatibility"


static func lut() -> ImageTexture:
	if _lut == null:
		_lut = _bake(CURVE)
	return _lut


static func out_lut() -> ImageTexture:
	if _out_lut == null:
		_out_lut = _bake(OUT_CURVE)
	return _out_lut


## A curve's knots, 0..255 -> 0..255, as a 256 x 1 texture (linear between knots, float for the darks).
static func _bake(curve: Array) -> ImageTexture:
	var img := Image.create(256, 1, false, Image.FORMAT_RGBF)  # (all three channels: the environment's colour correction reads each from its own)
	var k := 0
	for x in 256:
		while k < curve.size() - 2 and x > curve[k + 1][0]:
			k += 1
		var a: Array = curve[k]
		var b: Array = curve[k + 1]
		var t := float(x - a[0]) / float(b[0] - a[0])
		var v := lerpf(a[1], b[1], clampf(t, 0.0, 1.0)) / 255.0
		img.set_pixel(x, 0, Color(v, v, v))
	return ImageTexture.create_from_image(img)


## The world's environment and its ink pass (shaders/post_ink): Compatibility's lower scene is what
## the ink read, and its output wasn't lowered again (a constant grey from it lands the same on both),
## so with the ink on the curve goes on the ink's screen read; with it off Mobile matches as it is (measured).
static func sync(env: Environment, ink: GeometryInstance3D) -> void:
	if not active():
		return
	var ink_on := ink != null and ink.visible
	if env:
		# (ink off: no curve. The 1-channel LUT this used read green and blue as 0, 50-70 levels dark;
		# fixed, the curve still landed 9-11 under Compatibility, and none lands within 2: probe --off=ink)
		env.adjustment_enabled = false
	if ink and ink.material_override is ShaderMaterial:
		var m := ink.material_override as ShaderMaterial
		m.set_shader_parameter("match_lut", lut())
		m.set_shader_parameter("match_out_lut", out_lut())
		m.set_shader_parameter("match_on", 1 if ink_on else 0)


## A model in a world of its own, lit by its own lights, none casting shadows (the first-person arms):
## Compatibility drew those in the base pass, so its materials skip the moon's pass sum (own_lights in
## shaders/courier and character_npr) whatever bz_moon_soft says about the level's moon.
static func own_lights(root: Node) -> void:
	for g in root.find_children("*", "GeometryInstance3D", true, false):
		var mats: Array[Material] = [(g as GeometryInstance3D).material_override]
		if g is MeshInstance3D and (g as MeshInstance3D).mesh:
			for i in (g as MeshInstance3D).mesh.get_surface_count():
				mats.append((g as MeshInstance3D).get_surface_override_material(i))
		for m in mats:
			while m is ShaderMaterial:
				var sm := m as ShaderMaterial
				if sm.shader and sm.shader.get_shader_uniform_list().any(func(u): return u["name"] == "own_lights"):
					sm.set_shader_parameter("own_lights", true)
				m = sm.next_pass


## Plain lit materials (StandardMaterial3D: rails, posts, train and depot parts, lamp housings) under
## the moon, on Mobile: the same material as shaders/bz_plain (Godot's own light maths, plus the moon's
## pass sum as Compatibility drew it), in the level's own viewport only (the arms' and the Locker's
## worlds are lit by their own unshadowed lights). One copy per source material. Each swap is kept as
## (node, slot, source): plain_tick follows a source a script changes (its setters emit nothing) and
## puts the source back the moment it stops being plain (a hat fading turns its alpha on).
## Compatibility (the web) keeps the originals.
static var _plain := {}  ## source StandardMaterial3D -> its ShaderMaterial
static var _plain_seen := {}  ## source -> what it last showed
static var _plain_slots: Array = []  ## [node, slot (-1: material_override), source]
const _PLAIN_SHADER := preload("res://shaders/bz_plain.gdshader")


static func _plain_ok(s: StandardMaterial3D) -> bool:
	return not (s.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED or s.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED
			or s.albedo_texture or s.normal_enabled or s.emission_texture or s.vertex_color_use_as_albedo
			or s.next_pass or s.cull_mode != BaseMaterial3D.CULL_BACK or s.diffuse_mode != BaseMaterial3D.DIFFUSE_BURLEY
			or s.specular_mode != BaseMaterial3D.SPECULAR_SCHLICK_GGX or s.rim_enabled or s.clearcoat_enabled
			or s.anisotropy_enabled or s.ao_enabled or s.backlight_enabled or s.subsurf_scatter_enabled
			or s.billboard_mode != BaseMaterial3D.BILLBOARD_DISABLED or s.grow or s.use_point_size or s.disable_fog
			or s.disable_receive_shadows or s.uv1_triplanar or s.heightmap_enabled or s.detail_enabled
			or s.albedo_color.a < 1.0)


static func plain(m: Material) -> Material:
	if not active() or not (m is StandardMaterial3D) or not _plain_ok(m as StandardMaterial3D):
		return m
	var s := m as StandardMaterial3D
	if _plain.has(s):
		return _plain[s]
	var sm := ShaderMaterial.new()
	sm.shader = _PLAIN_SHADER
	sm.render_priority = s.render_priority
	_plain_sync(s, sm)
	_plain[s] = sm
	return sm


static func plain_tick() -> void:
	var i := _plain_slots.size() - 1
	while i >= 0:
		var r: Array = _plain_slots[i]
		var n = r[0]
		var st: StandardMaterial3D = r[2]
		if not is_instance_valid(n):
			_plain_slots.remove_at(i)
		elif not _plain_ok(st):
			_plain_set(n, r[1], st)  # (no longer plain: the original back)
			_plain_slots.remove_at(i)
		elif _plain_seen.get(st) != _plain_key(st):
			_plain_sync(st, _plain[st])
		i -= 1


static func _plain_key(s: StandardMaterial3D) -> Array:
	return [s.albedo_color, s.emission, s.emission_energy_multiplier, s.metallic, s.roughness, s.metallic_specular, s.emission_enabled]


static func _plain_sync(s: StandardMaterial3D, sm: ShaderMaterial) -> void:
	_plain_seen[s] = _plain_key(s)
	sm.set_shader_parameter("albedo", s.albedo_color)
	sm.set_shader_parameter("metallic", s.metallic)
	sm.set_shader_parameter("roughness", s.roughness)
	sm.set_shader_parameter("specular", s.metallic_specular)
	sm.set_shader_parameter("emission", s.emission if s.emission_enabled else Color.BLACK)
	sm.set_shader_parameter("emission_energy", s.emission_energy_multiplier if s.emission_enabled else 0.0)


static func _plain_set(g: GeometryInstance3D, slot: int, m: Material) -> void:
	if slot < 0:
		g.material_override = m
	else:
		(g as MeshInstance3D).set_surface_override_material(slot, m)


## A level gone: let its materials go.
static func plain_clear() -> void:
	_plain.clear()
	_plain_seen.clear()
	_plain_slots.clear()


## Every plain material under root in root's viewport, swapped (Mobile only).
static func plain_all(root: Node) -> void:
	if not active():
		return
	var vp := root.get_viewport()
	for g in root.find_children("*", "GeometryInstance3D", true, false):
		plain_node(g, vp)


static func plain_node(n: Node, vp: Viewport) -> void:
	var g := n as GeometryInstance3D
	if g == null or not is_instance_valid(g) or not g.is_inside_tree() or g.get_viewport() != vp:
		return
	var slots: Array = [[-1, g.material_override]]
	if g is MeshInstance3D and (g as MeshInstance3D).mesh:
		var mi := g as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			slots.append([i, mi.get_surface_override_material(i) if mi.get_surface_override_material(i) else mi.mesh.surface_get_material(i)])
	for sl in slots:
		var src = sl[1]
		if not (src is StandardMaterial3D):
			continue
		var p := plain(src)
		if p != src:
			_plain_set(g, sl[0], p)
			_plain_slots.append([g, sl[0], src])


## The environment's ambient light for bz_plain's pass sum (linear colour x energy).
static func ambient(env: Environment) -> void:
	if env == null or not active():
		return
	var c := env.ambient_light_color.srgb_to_linear() * env.ambient_light_energy
	RenderingServer.global_shader_parameter_set("bz_env_ambient", Vector4(c.r, c.g, c.b, 0))
