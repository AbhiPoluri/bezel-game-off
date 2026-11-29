class_name CityDeco
extends Node3D
## Non-colliding dressing written by the level generator. items: [{kind, pos, size, color?,
## rot?}] where kind is:
##   "solid"  a box in the world's concrete material (ribs, beams, pipes, gantries)
##   "cyl"    a cylinder, size = (radius, height, 0), rot = degrees (x, y, z)
##   "hazard" a yellow/black striped box (ledge lips)
##   "shaft"  a light shaft cone from pos downward, size = (top r, length, bottom r)
##   "core"   a big glowing light source, size.x = radius
##   "lamp"   a small bright panel (a fitting, not a line), size = box; strength > 0 adds an
##            omni light of that energy under it
##   "prop"   an Oddlings Studio prop: name = assets/props/city/<name>.glb, size.x = scale

@export var items: Array = []
## Draw distance for everything here (m; 0 = unlimited). Carved maps (route 2) can't cull what the
## rock hides, so their dressing fades out past this instead.
@export var fade_range := 0.0


func _ready() -> void:
	var solid := ShaderMaterial.new()
	solid.shader = preload("res://shaders/world_npr.gdshader")
	solid.set_shader_parameter("base_color", Color(0.09, 0.095, 0.12))
	solid.set_shader_parameter("line_color", Color(0.08, 0.085, 0.12))
	solid.set_shader_parameter("grid_strength", 0.0)
	solid.set_shader_parameter("detail_tex", preload("res://assets/textures/metal_plates.png"))
	solid.set_shader_parameter("detail_scale", 4.0)
	solid.set_shader_parameter("detail_strength", 0.8)
	var hz := ShaderMaterial.new()
	hz.shader = preload("res://shaders/hazard.gdshader")
	var scenes := {}
	for it in items:
		if String(it["kind"]) == "prop":
			var pname := String(it["name"])
			if not scenes.has(pname):
				var path := "res://assets/props/city/%s.glb" % pname
				scenes[pname] = load(path) if ResourceLoader.exists(path) else null
			if scenes[pname] == null:
				continue
			var inst: Node3D = (scenes[pname] as PackedScene).instantiate()
			_matte(inst)
			inst.position = it["pos"]
			inst.rotation_degrees = it.get("rot", Vector3.ZERO)
			inst.scale = Vector3.ONE * float((it["size"] as Vector3).x if (it["size"] as Vector3).x > 0 else 1.0)
			add_child(inst)
			if fade_range > 0.0:
				for gm in inst.find_children("*", "GeometryInstance3D", true, false):
					(gm as GeometryInstance3D).visibility_range_end = fade_range
			if it.get("collide", false):
				_collider(inst)
			if pname == "floodlight":
				Viewmodel.world_lamps.append({"pos": inst.global_position + Vector3.UP * 3.1, "color": Color(1.0, 0.9, 0.75), "energy": 1.8, "radius": 14.0})
			continue
		var mi := MeshInstance3D.new()
		mi.position = it["pos"]
		var rot: Vector3 = it.get("rot", Vector3.ZERO)
		mi.rotation_degrees = rot
		var size: Vector3 = it["size"]
		var col: Color = it.get("color", Color(0.85, 0.9, 1.0))
		match String(it["kind"]):
			"solid":
				var bm := BoxMesh.new()
				bm.size = size
				mi.mesh = bm
				mi.material_override = DimLayer.surface_material("plates", size * 0.5)
			"cyl":
				var cm := CylinderMesh.new()
				cm.top_radius = size.x
				cm.bottom_radius = size.x
				cm.height = size.y
				cm.radial_segments = 12
				mi.mesh = cm
				mi.material_override = DimLayer.surface_material("plates", Vector3.ZERO)
			"hazard":
				var hb := BoxMesh.new()
				hb.size = size
				mi.mesh = hb
				mi.material_override = hz
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			"shaft":
				var sm := CylinderMesh.new()
				sm.top_radius = size.x
				sm.bottom_radius = size.z
				sm.height = size.y
				sm.cap_top = false
				sm.cap_bottom = false
				sm.radial_segments = 24
				mi.mesh = sm
				mi.position -= Basis.from_euler(mi.rotation_degrees * (PI / 180.0)).y * size.y * 0.5  # hangs down its own axis
				var m := ShaderMaterial.new()
				m.shader = preload("res://shaders/light_shaft.gdshader")
				m.set_shader_parameter("color", col)
				m.set_shader_parameter("strength", float(it.get("strength", 0.3)))
				mi.material_override = m
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			"core":
				var sp := SphereMesh.new()
				sp.radius = size.x
				sp.height = size.x * 2.0
				mi.mesh = sp
				var g := ShaderMaterial.new()
				g.shader = preload("res://shaders/glow_core.gdshader")
				g.set_shader_parameter("color", col)
				mi.material_override = g
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			"lamp":
				var lb := BoxMesh.new()
				lb.size = size
				mi.mesh = lb
				_fitting(Transform3D(Basis.from_euler(mi.rotation_degrees * (PI / 180.0)), mi.position), size)
				var lm := StandardMaterial3D.new()
				lm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
				lm.albedo_color = col * 2.2
				mi.material_override = lm
				Viewmodel.world_lamps.append({"pos": global_transform * (it["pos"] as Vector3), "color": col, "energy": 1.6, "radius": 9.0})
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				var energy := float(it.get("strength", 0.0))
				if energy > 0.0:
					# A real light under the fitting (interiors were lit by the panels' look alone).
					# No shadows: cheap on the web, and the Compatibility renderer caps lights per
					# mesh at 8, so a run of these is spaced to stay under that per surface.
					var ol := OmniLight3D.new()
					ol.position = it["pos"] - Vector3(0, 0.4, 0)
					ol.light_color = col
					ol.light_energy = energy
					ol.omni_range = 11.0
					ol.omni_attenuation = 1.2
					ol.shadow_enabled = false
					if fade_range > 0.0:
						ol.distance_fade_enabled = true
						ol.distance_fade_begin = fade_range * 0.7
						ol.distance_fade_length = fade_range * 0.3
					add_child(ol)
		if fade_range > 0.0:
			mi.visibility_range_end = fade_range
		add_child(mi)
	_build_fittings()


# ---- Light fittings ------------------------------------------------------------------------------
# Owner: "make better models for the lights". Every lamp was a bare glowing box. Each now gets a
# fitting by its shape: a long strip becomes a fluorescent batten (steel housing, side lips, end
# caps, a louvre grid under the tube); a small lamp a caged bulkhead (hood, guard bars); a flat
# panel (light box, ticket window) a steel frame. Floor paint built as lamps is left alone. All the
# housing parts are unit boxes, batched into one MultiMesh per 40 m cell (a draw call a cell, and
# each cell still fades with distance).

const FIT_CELL := 40.0
var _fit_parts := {}  # Vector2i cell -> Array[Transform3D]


func _part(lamp: Transform3D, centre: Vector3, size: Vector3) -> void:
	var xf := Transform3D(lamp.basis * Basis.from_scale(size), lamp * centre)
	var c := Vector2i(floori(xf.origin.x / FIT_CELL), floori(xf.origin.z / FIT_CELL))
	if not _fit_parts.has(c):
		_fit_parts[c] = []
	_fit_parts[c].append(xf)


func _fitting(lamp: Transform3D, sz: Vector3) -> void:
	var h := sz * 0.5
	if sz.y <= 0.035:
		return  # floor paint, puddles: not a fitting
	var long_x := sz.x >= sz.z
	var L := maxf(sz.x, sz.z)
	var W := minf(sz.x, sz.z)
	if W <= 0.06 and sz.y >= 0.3:
		# A flat panel: a steel frame round it, a back box behind it.
		var fx := sz.x <= 0.06  # thin across x: the panel faces along x
		var t := 0.06
		var span := sz.z if fx else sz.x
		for sgn in [-1.0, 1.0]:
			_part(lamp, Vector3(0, sgn * (h.y + t * 0.5), 0), Vector3(W + 0.06, t, span + 2 * t) if fx else Vector3(span + 2 * t, t, W + 0.06))
			_part(lamp, Vector3(0, 0, sgn * (h.z + t * 0.5)) if fx else Vector3(sgn * (h.x + t * 0.5), 0, 0), Vector3(W + 0.06, sz.y, t) if fx else Vector3(t, sz.y, W + 0.06))
		return
	if sz.y <= 0.13 and L >= 1.0:
		# A fluorescent batten: housing over the tube, lips down its sides, end caps, louvres.
		var lw := W + 0.12
		var ll := L + 0.14
		_part(lamp, Vector3(0, h.y + 0.045, 0), Vector3(ll, 0.09, lw) if long_x else Vector3(lw, 0.09, ll))
		for sgn in [-1.0, 1.0]:
			var lip_c := Vector3(0, -0.005, sgn * (W * 0.5 + 0.03)) if long_x else Vector3(sgn * (W * 0.5 + 0.03), -0.005, 0)
			_part(lamp, lip_c, Vector3(ll, sz.y + 0.05, 0.03) if long_x else Vector3(0.03, sz.y + 0.05, ll))
			var cap_c := Vector3(sgn * (L * 0.5 + 0.045), 0, 0) if long_x else Vector3(0, 0, sgn * (L * 0.5 + 0.045))
			_part(lamp, cap_c, Vector3(0.07, sz.y + 0.07, lw) if long_x else Vector3(lw, sz.y + 0.07, 0.07))
		var n := int(L / 0.3)
		for k in range(1, n):
			var a := -L * 0.5 + L * float(k) / float(n)
			_part(lamp, Vector3(a, -h.y - 0.012, 0) if long_x else Vector3(0, -h.y - 0.012, a), Vector3(0.018, 0.024, W + 0.02) if long_x else Vector3(W + 0.02, 0.024, 0.018))
		return
	if L <= 0.6 and L >= 0.2:
		# A bulkhead: a hood over it, a backplate, guard bars across its face.
		_part(lamp, Vector3(0, h.y + 0.04, 0), Vector3(sz.x + 0.12, 0.08, sz.z + 0.12))
		for sgn in [-1.0, 1.0]:
			_part(lamp, Vector3(sgn * (h.x + 0.04), 0, 0), Vector3(0.025, sz.y + 0.08, sz.z + 0.1))
		for k in 3:
			var a := -h.z + sz.z * (k + 1) / 4.0
			_part(lamp, Vector3(0, -h.y - 0.015, a), Vector3(sz.x + 0.08, 0.025, 0.025))
		_part(lamp, Vector3(0, -h.y - 0.015, 0), Vector3(0.025, 0.025, sz.z + 0.06))


func _build_fittings() -> void:
	if _fit_parts.is_empty():
		return
	var box := BoxMesh.new()
	box.size = Vector3.ONE
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.2, 0.21, 0.23)
	steel.metallic = 0.55
	steel.roughness = 0.5
	for c in _fit_parts:
		var parts: Array = _fit_parts[c]
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = box
		mm.instance_count = parts.size()
		for i in parts.size():
			mm.set_instance_transform(i, parts[i])
		var mmi := MultiMeshInstance3D.new()
		mmi.name = "Fittings_%d_%d" % [c.x, c.y]
		mmi.multimesh = mm
		mmi.material_override = steel
		mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if fade_range > 0.0:
			mmi.visibility_range_end = fade_range + FIT_CELL * 0.7
		add_child(mmi)
	_fit_parts.clear()


## A box collider around a prop's meshes, on the common layer (solid in every dimension), so
## you can't run through a water tank. Placed after the prop is in the tree.
func _collider(inst: Node3D) -> void:
	var box := AABB()
	var first := true
	for m in inst.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		var bb := inst.global_transform.affine_inverse() * mi.global_transform * mi.get_aabb()
		box = bb if first else box.merge(bb)
		first = false
	if first:
		return
	var body := StaticBody3D.new()
	body.collision_layer = Dims.COMMON_LAYER_BIT
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = box.size
	cs.shape = shape
	cs.position = box.get_center()
	body.add_child(cs)
	inst.add_child(body)


## Oddlings paints metalness into worn patches; under this city's bright haze those patches
## mirror the sky and read as pale camouflage. Keep the painted colour, normals and lamps,
## drop the mirror: metal stays dark here. Shared per source material.
static var _matte_cache := {}


static func _matte(inst: Node) -> void:
	for m in inst.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			var src := mi.mesh.surface_get_material(i)
			if not (src is StandardMaterial3D):
				continue
			if not _matte_cache.has(src):
				var mat := (src as StandardMaterial3D).duplicate() as StandardMaterial3D
				mat.metallic = 0.0
				mat.metallic_texture = null
				mat.roughness = 0.85
				mat.roughness_texture = null
				mat.albedo_color = mat.albedo_color * Color(0.8, 0.8, 0.82)
				_matte_cache[src] = mat
			mi.set_surface_override_material(i, _matte_cache[src])
