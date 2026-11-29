extends RefCounted
## Shader warm-up (owner 2026-11-20: "a wierd hitch ... whenever u shift for the first time").
## The Compatibility renderer compiles a shader the first time something draws with it, and a
## first shift draws a lot for the first time: the shift wave's ring, the morphs' gear ghosts, the
## watch coming up into view for the bezel twist (224 ms on 8148). So while the level loads, a
## tiny copy of each such mesh (same mesh, same material, so the same shader variant) is drawn
## right in front of the camera for a few frames, then freed.

const FRAMES := 8  ## (twice through the four light mixes, for the last copies revealed)
const SCALE := 0.0005  ## a copy is a speck: drawn (so compiled), not seen
const LAYER := 1 << 19      ## the copies' render layer (Level masks its camera to it while loading)
const PER_FRAME := 5   ## spread cold-boot shader compiles across frames so the browser tab doesn't freeze

## Session-wide set of shader-variant keys already warmed (GLSL programs stay cached in
## RenderingServer across level loads, so re-warming them on city #2+ only adds load time).
static var _warmed := {}
static var _pending := 0  ## active warm-up coroutines (Level waits for _pending == 0 before lifting Loading)


## The cities' shaders, once a session (Level._prewarm_city): a city that ships in every build,
## started out of sight under the boot loading screen so its warm-up runs, then freed.
const SAMPLE_CITY := "res://data/maps/city_8202_gear.json"
static var city_warmed := false


## Boot timing lines (WARM, BOOT, LOADING): WARM_DEBUG in the environment, or ?bootlog on the page.
static var _log := -1


static func logging() -> bool:
	if _log < 0:
		_log = 1 if OS.has_environment("WARM_DEBUG") or (OS.has_feature("web") and str(JavaScriptBridge.eval("location.search", true)).contains("bootlog")) else 0
	return _log == 1


## The boot (owner 2026-11-29: "speed up boot times, 3 times faster"): the title comes up before its
## shaders are made and they're made behind it ("lazy", Level._warm_title_bg), the sample city warms
## in the background ("bg", Level._prewarm_city_bg), and the warm-ups wait fewer frames ("trim").
## Desktop 5.7 -> 1.9 s to the title, browser 4.1-4.9 -> 1.5-1.7 s. BOOT_OLD in the environment or
## ?bootold on the page boots the old way (everything under the loading screen), to compare.
static var _old := -1


static func trial(_name: String) -> bool:
	if _old < 0:
		_old = 1 if OS.has_environment("BOOT_OLD") or (OS.has_feature("web") and str(JavaScriptBridge.eval("location.search", true)).contains("bootold")) else 0
	return _old == 0


static func is_busy() -> bool:
	return _pending > 0


## Copies of the GeometryInstance3Ds under root (the hidden ones only, unless all), drawn in
## front of cam. Skinned meshes are skipped (their copy would need the skeleton).
static func warm(root: Node, cam: Camera3D, all := false) -> int:
	if root == null or cam == null or not cam.is_inside_tree():
		return 0
	var vp := cam.get_viewport()
	var has_omni := false
	var has_spot := false
	for l in root.find_children("*", "Light3D", true, false):
		if l.get_viewport() != vp:
			continue
		if l is OmniLight3D:
			has_omni = true
		elif l is SpotLight3D:
			has_spot = true
		if has_omni and has_spot:
			break
	var light_sig := "%d%d" % [int(has_omni), int(has_spot)]
	var holder := Node3D.new()
	holder.name = "ShaderWarm"
	holder.position = Vector3(0, 0, -0.6)
	var seen := {}
	var proxies: Array[GeometryInstance3D] = []
	var skinned := []
	var n := 0
	for g in root.find_children("*", "GeometryInstance3D", true, false):
		var gi := g as GeometryInstance3D
		if gi.get_viewport() != vp or gi.get_parent() == cam or (not all and gi.is_visible_in_tree()):
			continue
		if gi is MeshInstance3D and (gi as MeshInstance3D).mesh == null:
			continue
		if gi is CSGShape3D:
			continue  # (band pieces: DimLayer warms its own)
		var base_key := _key(gi)
		if base_key == "":
			continue
		var full_key := light_sig + "|" + str(int(gi.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)) + "|" + base_key
		if gi is MeshInstance3D and ((gi as MeshInstance3D).skin != null or String((gi as MeshInstance3D).skeleton) not in ["", ".."]):
			# A skinned mesh (the runner's arms, which hang out of view until the bezel twist
			# brings a hand up): no copy, but culled as if always on screen for a few frames,
			# so it's drawn (and its shader compiled) where it is.
			var sk_key := "sk|" + full_key
			if _warmed.has(sk_key) or seen.has(sk_key):
				continue
			seen[sk_key] = true
			_warmed[sk_key] = true
			skinned.append([gi, gi.extra_cull_margin, _unhide(gi, root)])
			gi.extra_cull_margin = 16384.0
			n += 1
			continue
		if _warmed.has(full_key) or seen.has(full_key):
			continue
		seen[full_key] = true
		_warmed[full_key] = true
		var c := _make_proxy(gi)
		if c == null:
			continue
		c.visible = false
		c.transform = Transform3D(Basis().scaled(Vector3.ONE * SCALE), Vector3(randf_range(-0.01, 0.01), randf_range(-0.01, 0.01), 0))
		c.visibility_range_end = 0.0
		c.layers |= LAYER
		# (its own shadow setting: a copy that casts compiles the shadow pass's variant too;
		# with them all off, each first shadow in a new area stalled a frame mid-run)
		holder.add_child(c)
		proxies.append(c)
		n += 1
	if n == 0:
		holder.free()
		return 0
	cam.add_child(holder)
	_lights(holder, has_omni, has_spot)
	_reveal_and_free(holder, proxies, skinned, int(root.get_meta("warm_per", PER_FRAME)), root.get_meta("warm_gate", Callable()))
	return n


## Lightweight proxy for warm-up: for a MultiMeshInstance3D (which can hold thousands of
## instances), use a 1-instance MultiMesh with the exact same format and mesh so the same
## instanced shader variant compiles without drawing 1,000+ specks per frame.
static func _make_proxy(gi: GeometryInstance3D) -> GeometryInstance3D:
	if gi is MultiMeshInstance3D:
		var src_mm := (gi as MultiMeshInstance3D).multimesh
		if src_mm == null or src_mm.mesh == null:
			return null
		var mm := MultiMesh.new()
		mm.transform_format = src_mm.transform_format
		mm.use_colors = src_mm.use_colors
		mm.use_custom_data = src_mm.use_custom_data
		mm.mesh = src_mm.mesh
		mm.instance_count = 1
		if src_mm.transform_format == MultiMesh.TRANSFORM_3D:
			mm.set_instance_transform(0, Transform3D.IDENTITY)
		else:
			mm.set_instance_transform_2d(0, Transform2D.IDENTITY)
		if src_mm.use_colors:
			mm.set_instance_color(0, Color.WHITE)
		if src_mm.use_custom_data:
			mm.set_instance_custom_data(0, Color(-1.0, -1.0, -1.0, 1.0))
		var mmi := MultiMeshInstance3D.new()
		mmi.multimesh = mm
		mmi.material_override = gi.material_override
		mmi.material_overlay = gi.material_overlay
		mmi.cast_shadow = gi.cast_shadow
		return mmi
	var c := gi.duplicate(0) as GeometryInstance3D
	for ch in c.get_children():
		ch.free()
	return c


## One copy per shader / feature combination (a ShaderMaterial counts by its shader; a
## BaseMaterial3D counts by its shader-compilation flags, not its RID, since two
## StandardMaterial3Ds differing only in albedo/roughness/emission colour share one GLSL program).
static func _mat_key(m: Material) -> String:
	if m == null:
		return "-"
	if m is ShaderMaterial:
		var sh := (m as ShaderMaterial).shader
		var k := "s" + str(sh.get_rid()) if sh else "-"
		if m.next_pass:
			k += "+" + _mat_key(m.next_pass)
		return k
	if m is BaseMaterial3D:
		var b := m as BaseMaterial3D
		var k := "b%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d_%d" % [
			b.shading_mode, b.transparency, b.blend_mode, b.cull_mode,
			b.billboard_mode, b.depth_draw_mode,
			int(b.no_depth_test), int(b.disable_fog), int(b.disable_ambient_light),
			int(b.vertex_color_use_as_albedo), int(b.albedo_texture != null),
			int(b.emission_enabled), int(b.normal_enabled), int(b.rim_enabled),
			int(b.roughness_texture != null), int(b.metallic_texture != null)]
		if b.next_pass:
			k += "+" + _mat_key(b.next_pass)
		return k
	return str(m.get_rid())



static func _mesh_fmt(mesh: Mesh) -> String:
	if mesh == null or mesh.get_surface_count() == 0:
		return "0"
	if mesh is ArrayMesh:
		var f: int = (mesh as ArrayMesh).surface_get_format(0)
		# Only attributes that affect GLSL shader compilation (color, bones, weights, tangents).
		const MASK := Mesh.ARRAY_FORMAT_COLOR | Mesh.ARRAY_FORMAT_BONES | Mesh.ARRAY_FORMAT_WEIGHTS | Mesh.ARRAY_FORMAT_TANGENT | Mesh.ARRAY_FORMAT_NORMAL
		return str(f & MASK)
	return "prim"

static func _key(gi: GeometryInstance3D) -> String:
	var parts := [gi.get_class(), _mat_key(gi.material_override), _mat_key(gi.material_overlay)]
	if gi is MeshInstance3D:
		var mi := gi as MeshInstance3D
		parts.append(_mesh_fmt(mi.mesh))
		for i in mi.get_surface_override_material_count():
			parts.append(_mat_key(mi.get_surface_override_material(i)))
		if mi.get_surface_override_material_count() == 0 or mi.material_override == null:
			for i in mi.mesh.get_surface_count():
				parts.append(_mat_key(mi.mesh.surface_get_material(i)))
	elif gi is MultiMeshInstance3D:
		var mm := (gi as MultiMeshInstance3D).multimesh
		if mm == null or mm.mesh == null:
			return ""
		parts.append(_mesh_fmt(mm.mesh))
		parts.append("%d_%d" % [int(mm.use_colors), int(mm.use_custom_data)])
	elif gi is CPUParticles3D:
		var pm := (gi as CPUParticles3D).mesh
		if pm == null:
			return ""
		parts.append(_mesh_fmt(pm))
		for i in pm.get_surface_count():
			parts.append(_mat_key(pm.surface_get_material(i)))
	return "|".join(parts)


## per: copies revealed a frame; gate: while it returns false, wait (a background warm-up keeps
## out of the way while you use the menus).
static func _reveal_and_free(holder: Node3D, proxies: Array[GeometryInstance3D], skinned: Array, per := PER_FRAME, gate := Callable()) -> void:
	_pending += 1
	var tree := holder.get_tree()
	# Let the base scene's first frame finish before adding warm-up compiles, then reveal
	# PER_FRAME proxies per frame so cold boot doesn't stall a single frame for 2.5+ s.
	var i := 0
	var f := 0
	while i < proxies.size():
		await tree.process_frame
		if not is_instance_valid(holder):
			_pending = maxi(_pending - 1, 0)
			return
		if gate.is_valid() and not bool(gate.call()):
			continue
		_light_mix(holder, f)
		f += 1
		var end := mini(i + per, proxies.size())
		while i < end:
			var p := proxies[i]
			if is_instance_valid(p):
				p.visible = true
				if p is CPUParticles3D:
					(p as CPUParticles3D).emitting = true
					(p as CPUParticles3D).preprocess = 0.5
			i += 1
	for _k in (4 if trial("trim") else FRAMES):
		await tree.process_frame
		if is_instance_valid(holder):
			_light_mix(holder, f)
		f += 1
	if is_instance_valid(holder):
		holder.queue_free()
	for sk in skinned:
		if is_instance_valid(sk[0]):
			(sk[0] as GeometryInstance3D).extra_cull_margin = sk[1]
		for n in sk[2]:
			if is_instance_valid(n):
				(n as Node3D).visible = false
	_pending = maxi(_pending - 1, 0)


static func _free_later(holder: Node3D, skinned: Array) -> void:
	_pending += 1
	var tree := holder.get_tree()
	for i in FRAMES:
		await tree.process_frame
	if is_instance_valid(holder):
		holder.queue_free()
	for sk in skinned:
		if is_instance_valid(sk[0]):
			(sk[0] as GeometryInstance3D).extra_cull_margin = sk[1]
		for n in sk[2]:
			if is_instance_valid(n):
				(n as Node3D).visible = false
	_pending = maxi(_pending - 1, 0)


## A hidden skinned mesh (the runner's arms, put away until you run or twist the bezel) isn't
## drawn however wide its cull margin: it and any hidden parents up to root show for the warm-up's
## frames (their shaders compile behind the loading screen; owner 2026-11-21: "the game is
## hitching a lot", 105-150 ms the first time a hand came into view). Returns what it unhid.
static func _unhide(gi: Node3D, root: Node) -> Array:
	var out := []
	var n: Node = gi
	while n != null and n != root.get_parent():
		if n is Node3D and not (n as Node3D).visible:
			(n as Node3D).visible = true
			out.append(n)
		if n == root:
			break
		n = n.get_parent()
	return out


## Overlay passes: a copy of each sample mesh with each distinct overlay shader on it.
static func warm_overlays(cam: Camera3D, samples: Array, mats: Array) -> int:
	if cam == null or not cam.is_inside_tree() or samples.is_empty():
		return 0
	var holder := Node3D.new()
	holder.name = "ShaderWarmOverlay"
	holder.position = Vector3(0, 0, -0.6)
	var seen := {}
	var n := 0
	for g in samples:
		var gi := g as GeometryInstance3D
		if gi == null:
			continue
		var gk := _key(gi)
		for m in mats:
			var ok := "ov|" + gk + "|" + _mat_key(m)
			if _warmed.has(ok) or seen.has(ok):
				continue
			seen[ok] = true
			_warmed[ok] = true
			var c := _make_proxy(gi)
			if c == null:
				continue
			c.visible = true
			c.transform = Transform3D(Basis().scaled(Vector3.ONE * SCALE), Vector3.ZERO)
			c.visibility_range_end = 0.0
			c.layers |= LAYER
			c.material_overlay = m
			holder.add_child(c)
			n += 1
	if n == 0:
		holder.free()
		return 0
	cam.add_child(holder)
	_free_later(holder, [])
	return n


## An omni and/or a spot right on the copies (only for light types that actually exist in this
## viewport): the Compatibility renderer draws each light on an object in its own pass, a shader
## variant of its own, so a mesh first lit by a street lamp or a beacon compiled mid-run (owner
## 2026-11-20: hitches "not bound to any action in particular").
static func _lights(holder: Node3D, has_omni: bool, has_spot: bool) -> void:
	if has_omni:
		var o := OmniLight3D.new()
		o.omni_range = 1.0
		o.light_energy = 0.01
		o.position = Vector3(0, 0, 0.2)
		holder.add_child(o)
	if has_spot:
		var sp := SpotLight3D.new()
		sp.spot_range = 1.0
		sp.light_energy = 0.01
		sp.position = Vector3(0, 0, 0.3)
		holder.add_child(sp)


## Frame f's lights on the copies: none, the omni, the spot, both, in turn. A mesh's shader has a
## variant for each mix of light types on it, so a copy that only ever saw both left the others
## to compile mid-run, the first time a material was seen under one lamp or none (a 25-45 ms
## frame, the same ones on every first run of a route; owner 2026-11-22: "did u fix the hitching").
static func _light_mix(holder: Node3D, f: int) -> void:
	var m := f % 4
	for l in holder.get_children():
		if l is OmniLight3D:
			(l as Node3D).visible = m == 1 or m == 3
		elif l is SpotLight3D:
			(l as Node3D).visible = m == 2 or m == 3
