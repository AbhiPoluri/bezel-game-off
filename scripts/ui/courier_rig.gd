class_name CourierRig
extends RefCounted
## The player model (assets/characters/mannequin.glb: the owner's mannequin with fingered
## hands and shoes added by tools/blender/build_mannequin.py) posed from code. Limb solves where the arm and hand frames go; this pushes those frames
## onto the skeleton and curls each finger. Mesh groups (head, body, arm_l, arm_r, leg_l,
## leg_r) can be shown or hidden per view.
##
## Bones run along +Y with Z on the back of the hand (legs: Z forward, foot: Z up). A Limb
## frame runs along -Z with +Y up, so a Limb basis (x, y, z) maps to a bone basis (x, -z, y).

const PATH := "res://assets/characters/mannequin.glb"
const COURIER_PATH := "res://assets/characters/courier.glb"
const COURIER_V2_PATH := "res://assets/characters/courier_v2.glb"
const COURIER_SDF_PATH := "res://assets/characters/courier_sdf.glb"
## The courier's atlas (tools/blender/courier_bake.py), by shader parameter.
const COURIER_MAPS := {
	"detail_map": "res://assets/characters/courier_tex/courier_detail.png",
	"normal_map": "res://assets/characters/courier_tex/courier_normal.png",
	"orm_map": "res://assets/characters/courier_tex/courier_orm.png",
}
const COURIER_V2_MAPS := {
	"detail_map": "res://assets/characters/courier_v2_tex/courier_detail.png",
	"normal_map": "res://assets/characters/courier_v2_tex/courier_normal.png",
	"orm_map": "res://assets/characters/courier_v2_tex/courier_orm.png",
}
const COURIER_SDF_MAPS := {
	"detail_map": "res://assets/characters/courier_sdf_tex/courier_detail.png",
	"normal_map": "res://assets/characters/courier_sdf_tex/courier_normal.png",
	"orm_map": "res://assets/characters/courier_sdf_tex/courier_orm.png",
}
const DIGITS := ["Thumb", "Index", "Middle", "Ring", "Little"]
const SEGS := {"Thumb": ["Metacarpal", "Proximal", "Distal"], "_": ["Proximal", "Intermediate", "Distal"]}
## Curl per segment at curl = 1, radians: knuckle, middle, tip (thumb: base, middle, tip).
const CURL_MAX := {"Thumb": [0.55, 0.7, 0.8], "_": [1.45, 1.6, 1.15]}

var root: Node3D
var skel: Skeleton3D
var meshes := {}  ## group -> MeshInstance3D
static var _courier_cache := {}
var _rest_rot := {}  ## bone index -> rest rotation (Quaternion)
var _limb_bones := {}  ## "Left"/"Right" + "_arm"/"_leg" -> PackedInt32Array(3)
var _finger_bones := {}  ## "Left"/"Right" -> Array of 5 x PackedInt32Array(3)
var _tip_bones := {}  ## side + digit -> bone index
const _FAN_VALS := [0.0, 1.0, 0.0, -1.0, -2.0]  ## matches DIGITS order: Thumb, Index, Middle, Ring, Little


static func model_path() -> String:
	# Courier V1 by default (owner 2026-11-20: "need the new player model too", then "switch to
	# courier v1, v2 is too detailed"); BEZEL_COURIER=2 the V2 chassis, =3 the SDF dummy, =0 the mannequin.
	var mode := OS.get_environment("BEZEL_COURIER") if OS.has_environment("BEZEL_COURIER") else "1"
	if mode == "3" and ResourceLoader.exists(COURIER_SDF_PATH):
		return COURIER_SDF_PATH
	if mode == "2" and ResourceLoader.exists(COURIER_V2_PATH):
		return COURIER_V2_PATH
	if mode == "1" and ResourceLoader.exists(COURIER_PATH):
		return COURIER_PATH
	return PATH


static func is_courier() -> bool:
	var p := model_path()
	return p == COURIER_PATH or p == COURIER_V2_PATH or p == COURIER_SDF_PATH


static func available() -> bool:
	return ResourceLoader.exists(model_path())


func _init(parent: Node3D) -> void:
	root = (load(model_path()) as PackedScene).instantiate()
	parent.add_child(root)
	skel = root.find_children("*", "Skeleton3D", true, false)[0]
	for m in root.find_children("*", "MeshInstance3D", true, false):
		meshes[m.name] = m
	apply_npr(root, true, 0.0025)
	for i in skel.get_bone_count():
		_rest_rot[i] = skel.get_bone_rest(i).basis.get_rotation_quaternion()
	for side in ["Left", "Right"]:
		_limb_bones[side + "_arm"] = PackedInt32Array([
			skel.find_bone(side + "UpperArm"),
			skel.find_bone(side + "LowerArm"),
			skel.find_bone(side + "Hand"),
		])
		_limb_bones[side + "_leg"] = PackedInt32Array([
			skel.find_bone(side + "UpperLeg"),
			skel.find_bone(side + "LowerLeg"),
			skel.find_bone(side + "Foot"),
		])
		var f_side: Array = []
		for d in DIGITS.size():
			var digit: String = DIGITS[d]
			var segs: Array = SEGS["Thumb" if digit == "Thumb" else "_"]
			f_side.append(PackedInt32Array([
				skel.find_bone(side + digit + segs[0]),
				skel.find_bone(side + digit + segs[1]),
				skel.find_bone(side + digit + segs[2]),
			]))
			_tip_bones[side + digit] = skel.find_bone(side + digit + "Distal")
		_finger_bones[side] = f_side


## Swap the imported flat materials for the painterly character shader (plus a thin ink
## outline pass), keeping each surface's colour.
static func apply_npr(node: Node, outline := true, outline_width := 0.004) -> void:
	var shader: Shader = preload("res://shaders/character_npr.gdshader")
	var ink: Shader = preload("res://shaders/character_outline.gdshader")
	# The courier has a baked texture atlas and its own variant of the shader (same light).
	var tex := {}
	var mp := model_path()
	if mp == COURIER_PATH or mp == COURIER_V2_PATH or mp == COURIER_SDF_PATH:
		var maps := COURIER_SDF_MAPS if mp == COURIER_SDF_PATH else (COURIER_V2_MAPS if mp == COURIER_V2_PATH else COURIER_MAPS)
		if not _courier_cache.has(mp):
			var all_present := true
			for k in maps:
				if not ResourceLoader.exists(maps[k]):
					all_present = false
			if all_present:
				var ct := {}
				for k in maps:
					ct[k] = load(maps[k])
				_courier_cache[mp] = [load("res://shaders/courier.gdshader"), ct]
			else:
				_courier_cache[mp] = []
		var cached: Array = _courier_cache[mp]
		if not cached.is_empty():
			shader = cached[0]
			tex = cached[1]
	for m in node.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		if String(mi.name).begins_with("arm_"):
			mask_hands(mi)  # (before the materials: a new mesh drops the overrides)
		for i in mi.mesh.get_surface_count():
			var src := mi.get_active_material(i)
			var col := Color(0.8, 0.8, 0.8)
			if src is BaseMaterial3D:
				col = (src as BaseMaterial3D).albedo_color
			var mat := ShaderMaterial.new()
			mat.shader = shader
			mat.set_shader_parameter("albedo", col)
			if mp == COURIER_SDF_PATH:
				mat.set_shader_parameter("clean", false)
			for k in tex:
				mat.set_shader_parameter(k, tex[k])
			if outline:
				var o := ShaderMaterial.new()
				o.shader = ink
				o.set_shader_parameter("width", outline_width)
				mat.next_pass = o
			mi.set_surface_override_material(i, mat)


static var _masked := {}  ## source mesh -> the copy with a hand mask


## Gloves (scripts/cosmetics): a copy of an arm mesh with CUSTOM0 r = how much a vertex goes with the
## hand and fingers, g = with the fingertips (the distal bones), from its skin weights. Built once a
## mesh; the courier shader puts the glove there.
static func mask_hands(mi: MeshInstance3D) -> void:
	var src: Mesh = mi.mesh
	if src == null or not (src is ArrayMesh):
		return
	if _masked.has(src):
		mi.mesh = _masked[src]
		return
	var skel := mi.get_node_or_null(mi.skeleton) as Skeleton3D
	var out := ArrayMesh.new()
	for si in src.get_surface_count():
		var arrays: Array = src.surface_get_arrays(si)
		var bones = arrays[Mesh.ARRAY_BONES]
		var weights = arrays[Mesh.ARRAY_WEIGHTS]
		var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var n := verts.size()
		# (floats: under the Compatibility renderer an RGBA8 CUSTOM0 reached the shader with only r set,
		# g and b read 0, so every glove vertex took zone 0, the cuff's near-black)
		var mask := PackedFloat32Array()
		mask.resize(n * 4)
		# the zone one-hot too (CUSTOM1: zones 0-3, CUSTOM2: 4-6): interpolated, the shader's strongest
		# zone splits a triangle on a straight line (a smooth zone index between palm 2 and grip 5 passed
		# through 3 and 4; a flat one stair-stepped along the triangles)
		var oh_a := PackedFloat32Array()
		oh_a.resize(n * 4)
		var oh_b := PackedFloat32Array()
		oh_b.resize(n * 4)
		if bones != null and weights != null and skel:
			var per := (bones as PackedInt32Array).size() / maxi(n, 1)
			# zones (a designed glove, owner 2026-11-24: "these seem like they were just made, not designed"):
			# by the strongest bone and which side of the hand: 0 cuff, 1 back, 2 palm, 3 knuckles, 4 finger
			# back, 5 finger grip side, 6 fingertip. CUSTOM0.b = zone / 8 (for tools); the shader reads the one-hot.
			for v in n:
				var hand := 0.0
				var tip := 0.0
				var best_w := 0.0
				var best_name := ""
				var best_bi := -1
				for j in per:
					var w: float = weights[v * per + j]
					if w <= 0.0:
						continue
					var bi: int = bones[v * per + j]
					var bname := ""
					if mi.skin and bi < mi.skin.get_bind_count():
						bname = String(mi.skin.get_bind_name(bi)) if String(mi.skin.get_bind_name(bi)) != "" else skel.get_bone_name(mi.skin.get_bind_bone(bi))
					else:
						bname = skel.get_bone_name(bi)
					var in_hand := bname.ends_with("Hand") or DIGITS.any(func(d): return bname.contains(d))
					if in_hand:
						hand += w
						if bname.ends_with("Distal"):
							tip += w
					if w > best_w:
						best_w = w
						best_name = bname
						best_bi = bi
				var zone := 0
				if hand > 0.05 and best_bi >= 0:
					var local: Vector3 = verts[v]
					if mi.skin and best_bi < mi.skin.get_bind_count():
						local = mi.skin.get_bind_pose(best_bi) * verts[v]
					var back := local.z > 0.0
					if best_name.ends_with("Hand"):
						var side := best_name.trim_suffix("Hand")
						var mid := skel.find_bone(side + "MiddleProximal")
						var hand_len := skel.get_bone_rest(mid).origin.length() if mid >= 0 else 0.085
						if local.y < hand_len * 0.22:
							zone = 0
						elif back and local.y > hand_len * 0.72:
							zone = 3
						else:
							zone = 1 if back else 2
					elif best_name.ends_with("Distal"):
						zone = 6
					elif best_name.contains("Thumb") and best_name.ends_with("Metacarpal"):
						zone = 1 if back else 2
					else:
						zone = 4 if back else 5
				mask[v * 4] = clampf(hand, 0.0, 1.0)
				mask[v * 4 + 1] = clampf(tip, 0.0, 1.0)
				mask[v * 4 + 2] = zone / 8.0
				mask[v * 4 + 3] = 1.0
				if zone < 4:
					oh_a[v * 4 + zone] = 1.0
				else:
					oh_b[v * 4 + zone - 4] = 1.0
		arrays[Mesh.ARRAY_CUSTOM0] = mask
		arrays[Mesh.ARRAY_CUSTOM1] = oh_a
		arrays[Mesh.ARRAY_CUSTOM2] = oh_b
		var flags: int = (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT) \
				| (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM1_SHIFT) \
				| (Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM2_SHIFT) | (src.surface_get_format(si) & Mesh.ARRAY_FLAG_USE_8_BONE_WEIGHTS)
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, [], {}, flags)
		out.surface_set_material(si, src.surface_get_material(si))
		out.surface_set_name(si, src.surface_get_name(si))
	_masked[src] = out
	mi.mesh = out


## Put a glove on (Cosmetics.ITEMS entry; {} bare hands) on every courier surface under `node`.
static func set_glove(node: Node, g: Dictionary) -> void:
	for m in node.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		for i in mi.mesh.get_surface_count():
			var mat := mi.get_surface_override_material(i) as ShaderMaterial
			if mat == null:
				continue
			mat.set_shader_parameter("glove_on", not g.is_empty())
			if not g.is_empty():
				mat.set_shader_parameter("glove_cut", bool(g.get("cut", false)))
				mat.set_shader_parameter("glove_zones", g.has("z"))
				if g.has("z"):
					var cols: Array[Color] = []
					var pats := PackedInt32Array()
					for k in 7:
						cols.append(Color(String(g["z"][k])))
						pats.append(int(g["p"][k]))
					mat.set_shader_parameter("zone_col", cols)
					mat.set_shader_parameter("zone_pat", pats)
					mat.set_shader_parameter("stitch_col", g["stitch"])
					var gz := PackedFloat32Array([0, 0, 0, 0, 0, 0, 0])
					for zi in g.get("glow", []):
						gz[int(zi)] = 1.0
					mat.set_shader_parameter("zone_glow", gz)
					mat.set_shader_parameter("stitch_glow", 1.0 if g.get("glow_stitch", false) else 0.0)
				else:
					mat.set_shader_parameter("glove_a", g["a"])
					mat.set_shader_parameter("glove_b", g["b"])
					mat.set_shader_parameter("glove_pattern", int(g["pattern"]))


func show_only(groups: Array) -> void:
	for g in meshes:
		(meshes[g] as MeshInstance3D).visible = g in groups


func set_visible(group: String, on: bool) -> void:
	if meshes.has(group):
		(meshes[group] as MeshInstance3D).visible = on


func bone_length(name: String) -> float:
	var i := skel.find_bone(name)
	for c in skel.get_bone_children(i):
		return skel.get_bone_rest(c).origin.length()
	return 0.0


## Skeleton-space transform of a node placed by a Limb (its -Z along the segment).
func _limb_to_bone(frame: Node3D) -> Transform3D:
	var t := skel.global_transform.affine_inverse() * frame.global_transform
	var b := t.basis.orthonormalized()
	return Transform3D(Basis(b.x, -b.z, b.y), t.origin)


## Pose an arm ("Left"/"Right") or leg from a solved Limb. Arms: UpperArm, LowerArm, Hand.
## Legs: UpperLeg, LowerLeg, Foot.
func pose_limb(side: String, limb: Limb, leg := false) -> void:
	var ids: PackedInt32Array = _limb_bones[side + ("_leg" if leg else "_arm")]
	skel.set_bone_global_pose(ids[0], _limb_to_bone(limb.upper))
	skel.set_bone_global_pose(ids[1], _limb_to_bone(limb.lower))
	skel.set_bone_global_pose(ids[2], _limb_to_bone(limb.end))


## World position of a fingertip: the distal bone's end. side "Left"/"Right", digit "Thumb",
## "Index", ... Lengths match tools/blender/build_mannequin.py.
const DISTAL_LEN := {"Thumb": 0.024, "Index": 0.02, "Middle": 0.022, "Ring": 0.021, "Little": 0.017}


func tip(side: String, digit: String) -> Vector3:
	var i: int = _tip_bones[side + digit]
	var g := skel.get_bone_global_pose(i)
	return skel.global_transform * (g.origin + g.basis.y.normalized() * DISTAL_LEN[digit])


## curls: [thumb, index, middle, ring, little], 0 open .. 1 closed.
## close: 0 keeps the model's resting finger splay, 1 brings the fingers together (relaxed
## hands read as a blade, not a claw; docs/ANIMATION_REFERENCE.md).
## Per finger step at close = 1. Negative closes the model's fingers together (an A/B capture
## showed +12 splays them into a claw).
const SPREAD_DEG := -12.0


## Thumb opposition (held-item tricks): the thumb's base swings across the palm about this axis
## (its local frame), up to THUMB_OPP_MAX radians at opp = 1.
static var thumb_opp_axis := Vector3(0, -1, -1).normalized()  ## (measured: tests/capture_cosmetics.gd --thumbtest)
const THUMB_OPP_MAX := 0.9


## extra (held-item tricks, optional): "spread": [5] degrees added per digit at the knuckle
## (+ toward the thumb side), "opp": 0..1 thumb opposition (across the palm toward the fingertips).
func pose_fingers(side: String, curls: Array, close := 0.75, extra := {}) -> void:
	var f_side: Array = _finger_bones[side]
	var spread_x: Array = extra.get("spread", [])
	var opp := float(extra.get("opp", 0.0))
	var sgn := 1.0 if side == "Right" else -1.0
	var spread_base := deg_to_rad(SPREAD_DEG) * close * sgn
	for d in 5:
		var mx: Array = CURL_MAX["Thumb" if d == 0 else "_"]
		var c := clampf(float(curls[d]), 0.0, 1.0)
		var ids: PackedInt32Array = f_side[d]
		for s in 3:
			var i := ids[s]
			# Curl toward the palm: about the bone's local X, taking +Y toward -Z.
			var q: Quaternion = (_rest_rot[i] as Quaternion) * Quaternion(Vector3.RIGHT, -c * float(mx[s]))
			if s == 0 and d != 0:
				# Spread about the palm normal, each finger toward the middle one.
				q = q * Quaternion(Vector3.BACK, spread_base * _FAN_VALS[d])
			if s == 0 and spread_x.size() == 5:
				q = q * Quaternion(Vector3.BACK, deg_to_rad(float(spread_x[d])) * sgn)
			if s == 0 and d == 0 and opp != 0.0:
				q = q * Quaternion(thumb_opp_axis.normalized(), opp * THUMB_OPP_MAX * (1.0 if side == "Right" else -1.0))
			skel.set_bone_pose_rotation(i, q)
