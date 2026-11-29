class_name GhostRunner
extends Node3D
## One ghost in the world: the courier, translucent and tinted, posed from the body clips
## (assets/characters/anims/body_clips.json, the ones BodyRig plays) by what the ghost was doing,
## with a small name tag. Presentation only: no collision, no physics, nothing the sim reads.

static var _scene: PackedScene  ## its own copy of the courier (meshes not shared with the body or the arms)

var tint := Color("#e6e4de")
var tag := ""
var model: Node3D
var skel: Skeleton3D
var _label: Label3D
var _mat: ShaderMaterial
var _bidx := PackedInt32Array()
var _nb := 0
var _hips := -1
var _hips_rest := Vector3.ZERO
var _qa: Array[Quaternion] = []
var _out: Array[Quaternion] = []
var _from: Array[Quaternion] = []
var _out_h := Vector3.ZERO
var _from_h := Vector3.ZERO
var _key := ""
var _t := 0.0
var _fade := 1.0
var _cycle := 0.0
var _vis := 0.0  ## 0..1 shown (fades in and out)
var want_visible := true
var _ik: LimbIK = null  ## feet onto the ground, palms onto ledges (BEZEL_NO_IK=1: off)
var _lip := Vector3.ZERO
var _last_vel := Vector3.ZERO
var _lip_over := Vector3.ZERO
var tag_line := 0  ## which line its tag sits on (0 lowest): two ghosts together stay readable


func _ready() -> void:
	if _scene == null:
		_scene = ResourceLoader.load(CourierRig.model_path(), "", ResourceLoader.CACHE_MODE_IGNORE_DEEP) as PackedScene
	model = _scene.instantiate()
	add_child(model)
	model.rotation.y = PI  # the model faces +Z; a runner faces -Z
	_mat = ShaderMaterial.new()
	_mat.shader = preload("res://shaders/ghost_runner.gdshader")
	_mat.set_shader_parameter("tint", tint)
	for m in model.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		if String(mi.name).begins_with("arm_"):
			CourierRig.mask_hands(mi)  # (a friend's gloves show on the hands)
		mi.material_override = _mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	skel = model.find_children("*", "Skeleton3D", true, false)[0]
	_hips = skel.find_bone("Hips")
	if _hips >= 0:
		_hips_rest = skel.get_bone_rest(_hips).origin
	if not OS.has_environment("BEZEL_NO_IK"):
		_ik = LimbIK.new(skel)
	if BodyRig._load_clips():
		for n in BodyRig._clip_bones:
			_bidx.append(skel.find_bone(n))
		_nb = _bidx.size()
		for a in [_qa, _out, _from]:
			a.resize(_nb)
			a.fill(Quaternion.IDENTITY)
	_label = Label3D.new()
	_label.text = tag
	_label.font = Fonts.mono(500)
	_label.font_size = 28
	_label.pixel_size = 0.0016
	_label.fixed_size = true
	_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	_label.modulate = Color(tint, 0.75)
	_label.outline_size = 0
	_label.position = Vector3(0, 2.15, 0)
	_label.offset = Vector2(0, 36 * tag_line)  # (screen-space with fixed_size: a line up at any distance)
	_label.no_depth_test = false
	add_child(_label)
	visible = false


## A new colour (a replay's ghost in the gear it's in).
func set_tint(c: Color) -> void:
	if c == tint:
		return
	tint = c
	if _mat:
		_mat.set_shader_parameter("tint", c)
	if _label:
		_label.modulate = Color(c, _label.modulate.a)


var _hat: Hat


## A runner's cosmetics ({glove, hat, ...} ids, scripts/cosmetics): the gloves' colour on the hands,
## the hat on the head.
func set_cosmetics(eq: Dictionary) -> void:
	if _mat == null:
		return
	var g: Dictionary = Cosmetics.ITEMS.get(String(eq.get("glove", "")), {})
	_mat.set_shader_parameter("glove_on", not g.is_empty() and String(g.get("kind", "")) == "glove")
	if not g.is_empty() and String(g.get("kind", "")) == "glove":
		_mat.set_shader_parameter("glove_a", Cosmetics.glove_ab(g)[0])
	var hid := String(eq.get("hat", ""))
	if _hat and _hat.id != hid:
		_hat.free_hat()
		_hat = null
	if _hat == null and hid != "" and skel:
		_hat = Hat.make(hid, skel)


func set_tag(t: String) -> void:
	tag = t
	if _label:
		_label.text = t


## Pose the ghost: s is GhostCodec.sample(); cam the camera (for the fade); dt the frame time.
func show_at(s: Dictionary, cam: Camera3D, dt: float) -> void:
	_vis = move_toward(_vis, 1.0 if want_visible and not s.is_empty() else 0.0, dt / 0.25)
	visible = _vis > 0.001
	if s.is_empty():
		if _hat:
			_hat.set_fade(_vis)
		return
	global_position = s["pos"]
	rotation = Vector3(0, s["yaw"], 0)
	if _hat:
		# the hat fades as the body does: out near the camera (a friend close by in first person; the
		# body's shader fades by distance), so it never floats there on its own
		var hf := _vis
		if cam:
			var d := cam.global_position.distance_to(global_position + Vector3(0, 1.6, 0))
			var nv = _mat.get_shader_parameter("near_fade")
			var fv = _mat.get_shader_parameter("far_fade")
			var nf: float = nv if nv != null else 1.0  # (the shader's defaults when never set)
			var ff: float = fv if fv != null else 4.0
			hf *= smoothstep(nf, maxf(ff, nf + 0.01), d)
		_hat.set_fade(hf)
	_mat.set_shader_parameter("fade", _vis)
	if _label and cam:
		var d := cam.global_position.distance_to(global_position)
		_label.modulate.a = 0.75 * _vis * clampf((d - 2.0) / 3.0, 0.0, 1.0) * clampf((90.0 - d) / 30.0, 0.0, 1.0)
	if visible and _nb > 0:
		_pose(s, dt)


func _sample(name: String, f: float, loop: bool) -> Vector3:
	var c: Dictionary = BodyRig._clips[name]
	var n: int = c["n"]
	var i0: int
	var i1: int
	if loop:
		f = fposmod(f, float(n))
		i0 = int(f)
		i1 = (i0 + 1) % n
	else:
		f = clampf(f, 0.0, float(n - 1))
		i0 = int(f)
		i1 = mini(i0 + 1, n - 1)
	var w := f - float(i0)
	var a: PackedFloat32Array = c["flat"]
	var st := 3 + 4 * _nb
	var o0 := i0 * st
	var o1 := i1 * st
	for b in _nb:
		var p0 := o0 + 3 + 4 * b
		var p1 := o1 + 3 + 4 * b
		_qa[b] = Quaternion(a[p0], a[p0 + 1], a[p0 + 2], a[p0 + 3]).normalized().slerp(
			Quaternion(a[p1], a[p1 + 1], a[p1 + 2], a[p1 + 3]).normalized(), w)
	return Vector3(lerpf(a[o0], a[o1], w), lerpf(a[o0 + 1], a[o1 + 1], w), lerpf(a[o0 + 2], a[o1 + 2], w))


func _frames(name: String) -> float:
	return float(BodyRig._clips[name]["n"])


## The clip for what the ghost was doing (a cut-down BodyRig: no landings or stops, just the
## states), cross-faded; the run loops locked to the ground the ghost covers.
func _pose(s: Dictionary, dt: float) -> void:
	var state: int = s["state"]
	var mv := state & 7
	var crouched := (state & 8) != 0
	var vel: Vector3 = s["vel"]
	_last_vel = vel
	var speed := Vector2(vel.x, vel.z).length()
	var key := "idle"
	var h := Vector3.ZERO
	var run := func(clip: String) -> Vector3:
		var c: Dictionary = BodyRig._clips[clip]
		_cycle = fposmod(_cycle + dt * minf(speed / float(c["stride_m"]), BodyRig.RUN_MAX_HZ), 1.0)
		return _sample(clip, _cycle * _frames(clip), true)
	match mv:
		Player.Move.MANTLE:
			key = "mantle"
			h = _sample(key, minf(_t / 0.34, 1.0) * (_frames(key) - 1.0), false)
		Player.Move.CLIMB:
			key = "climb"
			h = _sample(key, minf(_t / 0.4, 1.0) * (_frames(key) - 1.0), false)
		Player.Move.SLIDE:
			key = "slide_0"
			var f := _t * BodyRig.FPS
			var hold := float(BodyRig._clips[key]["hold_from"])
			if f > hold:
				f = hold + fposmod(f - hold, _frames(key) - 1.0 - hold)
			h = _sample(key, f, false)
		Player.Move.WALLRUN:
			key = "run_fast"
			h = run.call("run_fast")
		Player.Move.AIR:
			if crouched:
				key = "crouch_idle"
				h = _sample(key, _t * BodyRig.FPS, true)
			elif vel.y > 0.5:
				key = "air_up"
				h = _sample(key, clampf(1.0 - vel.y / 6.0, 0.0, 1.0) * (_frames(key) - 1.0), false)
			else:
				key = "land_run"
				h = _sample(key, float(BodyRig._clips[key]["td"]) * 0.5, false)
				h.y = 0.0
		_:
			if crouched:
				key = "crouch_walk" if speed > 0.5 else "crouch_idle"
				h = run.call("crouch_walk") if speed > 0.5 else _sample(key, _t * BodyRig.FPS, true)
			elif speed > 0.4:
				key = "run_fast" if speed > 4.8 else "run_slow"
				h = run.call(key)
			else:
				h = _sample("idle", _t * BodyRig.FPS, true)
	if key != _key:
		for b in _nb:
			_from[b] = _out[b]
		_from_h = _out_h
		_fade = 0.0
		_key = key
		_t = 0.0
	else:
		_t += dt
	_fade = minf(_fade + dt / 0.14, 1.0)
	var e := smoothstep(0.0, 1.0, _fade)
	for b in _nb:
		_out[b] = _from[b].slerp(_qa[b], e) if e < 1.0 else _qa[b]
		if _bidx[b] >= 0:
			skel.set_bone_pose_rotation(_bidx[b], _out[b])
	_out_h = _from_h.lerp(h, e)
	if _hips >= 0:
		skel.set_bone_pose_position(_hips, _hips_rest + _out_h)
	if _ik and _ik.ok:
		_fit_to_world(mv, dt)


## Runtime IK over the clip pose (LimbIK). A ghost has no ledge of its own: on a mantle's first
## frame a ray finds the lip in front of it, and the palms stay there through the pull-up.
func _fit_to_world(mv: int, dt: float) -> void:
	var space := get_world_3d().direct_space_state
	var mask := Dims.mask_for(Dims.dim())
	var v: Vector3 = _last_vel
	_ik.feet(dt, mv == Player.Move.GROUND, Vector2(v.x, v.z).length(), space, mask)
	var grab := 0.0
	if mv == Player.Move.MANTLE:
		if _t == 0.0 or _lip_over == Vector3.ZERO:
			_lip_over = Vector3.ZERO
			var fwd := -global_transform.basis.z
			fwd = Vector3(fwd.x, 0, fwd.z).normalized()
			var p := global_position + fwd * 0.55
			var q := PhysicsRayQueryParameters3D.create(p + Vector3(0, 2.4, 0), p + Vector3(0, 0.3, 0), mask)
			var hit := space.intersect_ray(q)
			if not hit.is_empty() and (hit["normal"] as Vector3).y > 0.7:
				_lip = Vector3(global_position.x, float(hit["position"].y), global_position.z) + fwd * 0.4
				_lip_over = fwd
		if _lip_over != Vector3.ZERO:
			grab = 1.0 - smoothstep(0.5, 0.85, minf(_t / 0.34, 1.0))
	else:
		_lip_over = Vector3.ZERO
	_ik.hands(dt, _lip, _lip_over, grab)
