class_name Hat
extends Node3D
## A hat on a runner's head (scripts/cosmetics; owner 2026-11-24: "lets just make really cool gloves
## and hats", "cat ears and fun stuff like that"). The model (assets/cosmetics/hats/<model>.glb) has its
## origin at the courier's Head bone, so it sits on a BoneAttachment3D there at zero offset. Its moving
## parts come alive: the propeller spins (faster as you run), antennae and the pompom wobble on a
## spring, cat ears twitch now and then, the halo floats. Parts made of the "glow" material light up in
## the gear you're in (bz_gear_glow), the rarest only.

const DIR := "res://assets/cosmetics/hats/%s.glb"

var id := ""
var _parts := {}  ## name -> [Node3D, rest Transform3D]
var _t := 0.0
var _wob := {}  ## name -> [angle Vector2, velocity Vector2]
var _twitch := 0.0
var _next_twitch := 2.0
var _last_pos := Vector3.ZERO
var _vel := Vector3.ZERO
var _fade := 1.0


## Put hat `item_id` (Cosmetics.ITEMS) on `skel`'s Head bone. Returns it (free it with free_hat()).
static func make(item_id: String, skel: Skeleton3D) -> Hat:
	var info: Dictionary = Cosmetics.ITEMS.get(item_id, {})
	if info.is_empty() or skel == null or skel.find_bone("Head") < 0:
		return null
	var path := DIR % String(info["model"])
	if not ResourceLoader.exists(path):
		return null
	var att := BoneAttachment3D.new()
	att.bone_name = "Head"
	skel.add_child(att)
	var h := Hat.new()
	h.id = item_id
	att.add_child(h)
	var inst := (load(path) as PackedScene).instantiate() as Node3D
	h.add_child(inst)
	h._setup(inst)
	return h


func free_hat() -> void:
	var p := get_parent()
	if p is BoneAttachment3D:
		p.queue_free()
	else:
		queue_free()


static var _glow_shader: Shader


func _setup(inst: Node3D) -> void:
	for n in ["prop", "bob_l", "bob_r", "ear_l", "ear_r", "pom", "ring"]:
		var p := inst.find_child(n, true, false) as Node3D
		if p:
			_parts[n] = [p, p.transform]
			_wob[n] = [Vector2.ZERO, Vector2.ZERO]
	for mi in inst.find_children("*", "MeshInstance3D", true, false):
		var m := mi as MeshInstance3D
		m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for si in m.mesh.get_surface_count():
			var mat := m.mesh.surface_get_material(si)
			if mat and mat.resource_name.begins_with("glow"):
				if _glow_shader == null:
					_glow_shader = load("res://shaders/hat_glow.gdshader")
				var g := ShaderMaterial.new()
				g.shader = _glow_shader
				m.set_surface_override_material(si, g)
				_mats.append(g)
			elif mat is BaseMaterial3D:
				# (its own copy: the hat fades with its runner by its materials' alpha; the
				# Compatibility renderer ignores GeometryInstance3D.transparency)
				var d := (mat as BaseMaterial3D).duplicate() as BaseMaterial3D
				m.set_surface_override_material(si, d)
				_mats.append(d)


## A runner's fade (0..1): the hat goes with it (out near the camera with the body).
var _mats: Array = []


func set_fade(f: float) -> void:
	if absf(f - _fade) < 0.01:
		return
	_fade = f
	visible = f > 0.01
	for mt in _mats:
		if mt is BaseMaterial3D:
			var bm := mt as BaseMaterial3D
			bm.transparency = BaseMaterial3D.TRANSPARENCY_DISABLED if f >= 0.99 else BaseMaterial3D.TRANSPARENCY_ALPHA
			bm.albedo_color.a = f
		elif mt is ShaderMaterial:
			(mt as ShaderMaterial).set_shader_parameter("fade", f)


func _process(dt: float) -> void:
	if dt <= 0.0:
		return
	_t += dt
	var p := global_position
	var v := (p - _last_pos) / dt if _last_pos != Vector3.ZERO else Vector3.ZERO
	_last_pos = p
	var acc := (v - _vel) / dt
	_vel = _vel.lerp(v, 1.0 - exp(-12.0 * dt))
	var speed := Vector2(_vel.x, _vel.z).length()
	# the propeller: a lazy turn standing, a blur running
	if _parts.has("prop"):
		var pr: Array = _parts["prop"]
		(pr[0] as Node3D).rotate_object_local(Vector3.UP, dt * (3.0 + speed * 4.0))
	# springy bits lag behind the head (a damped spring pushed by its acceleration)
	var push := (global_transform.basis.inverse() * acc) * 0.004
	for n in ["bob_l", "bob_r", "pom"]:
		if not _parts.has(n):
			continue
		var w: Array = _wob[n]
		var a: Vector2 = w[0]
		var vv: Vector2 = w[1]
		vv += (-a * 90.0 - vv * 7.0) * dt + Vector2(-push.z, push.x) * (1.4 if n == "pom" else 1.0)
		a += vv * dt
		a = a.limit_length(0.6)
		_wob[n] = [a, vv]
		var pt: Array = _parts[n]
		var rest: Transform3D = pt[1]
		(pt[0] as Node3D).transform = rest * Transform3D(Basis.from_euler(Vector3(a.x, 0, a.y)), Vector3.ZERO)
	# cat ears: a quick flick now and then
	_next_twitch -= dt
	if _next_twitch <= 0.0:
		_twitch = 0.0
		_next_twitch = randf_range(1.5, 4.5)
	if _twitch >= 0.0:
		_twitch += dt
		if _twitch > 0.35:
			_twitch = -1.0
	var tw := sin(clampf(_twitch, 0.0, 0.35) / 0.35 * PI) * 0.35 if _twitch >= 0.0 else 0.0
	for n in ["ear_l", "ear_r"]:
		if _parts.has(n):
			var pt: Array = _parts[n]
			var rest: Transform3D = pt[1]
			var side := -1.0 if n == "ear_l" else 1.0
			(pt[0] as Node3D).transform = rest * Transform3D(Basis.from_euler(Vector3(-tw * 0.6, 0, tw * side)), Vector3.ZERO)
	# the halo floats and turns
	if _parts.has("ring"):
		var pt: Array = _parts["ring"]
		var rest: Transform3D = pt[1]
		(pt[0] as Node3D).transform = Transform3D(rest.basis.rotated(Vector3.UP, _t * 0.8), rest.origin + Vector3(0, 0.008 * sin(_t * 2.2), 0))
