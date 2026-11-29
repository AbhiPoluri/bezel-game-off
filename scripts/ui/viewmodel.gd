class_name Viewmodel
extends CanvasLayer
## First-person body: two arms with the watch on the left wrist, plus legs that show in a
## slide. Drawn in its own 3D world over the game (so it never clips into walls) and driven
## by the player's state. Everything here is presentation: it reads the sim, never writes it.
##
## Animations are poses blended per frame. A pose is a hand (or foot) position in camera space,
## the direction the fingers point (fwd), the back of the hand (up), the elbow pole and a finger
## curl. On the ground, in the air, sliding and on a wall-run (the free hand), the arms come from
## the world body's clips (BodyRig: CMU mocap, MotionBricks, the keyed slides), read off its
## skeleton each frame, so the arm pump is the legs' own. The rest stay authored: hands on real
## surfaces (climb, mantle, the vault plant, the wall-run palm), the bezel twist and shift
## gestures. BEZEL_OLD_ARMS=1 keeps the older authored poses everywhere.

var player: Player

var _vp: SubViewport
var _grade: ShaderMaterial  ## the world's night grade on the arms (shaders/viewmodel_grade.gdshader)
const _GRADE_KEYS := ["ink", "contrast", "band_col", "concrete", "bone", "ramp_lo", "ramp_hi", "ramp_gamma", "ramp_mid",
	"dark_grey", "grade_mix", "tint_shadow", "tint_shadow_amt", "tint_mid", "tint_mid_amt", "tint_high", "tint_high_amt",
	"chroma", "loud_sat", "black_crush"]
var _key: DirectionalLight3D
var _lamp: DirectionalLight3D
var _rim: DirectionalLight3D
var _sky_vis := 1.0
var _lamp_e := 0.0
var _lamp_col := Color.WHITE
var _rig: Node3D
var _vm_cam: Camera3D
var _env: Environment
var arm_l: Limb
var arm_r: Limb
var leg_l: Limb
var leg_r: Limb
var _legs: Node3D
var courier: CourierRig  ## the rigged model; null falls back to the primitive placeholder

# Watch.
var _bezel: Node3D
var _dial_mat: ShaderMaterial
var _lap := 0.0
var _lap_dim := -1
var _watch_root: Node3D
var _wrist_pivot: Node3D
const WATCH_WRIST_SHARE := 0.4  ## how much of the wrist's bend the watch takes (the skin's share there)
## The courier's watch: band radius (wrist ~0.027 + strap thickness) and the case centre's
## height above the forearm axis (band + half the case, 1.45 x 0.011 m, sunk a millimetre).
const WATCH_COURIER_STRAP_R := 0.0295
const WATCH_COURIER_LIFT := 0.037
var _bezel_angle := 0.0
var _bezel_target := 0.0
var _crack := 0.0
var _click: AudioStreamPlayer
var _jam: AudioStreamPlayer

# Animation state.
var _t := 0.0
var _run_phase := 0.0
var _twist := 0.0  ## 1 -> 0 while the right hand turns the bezel
var _twist_dir := 1
var _twist_pending := -1  ## dimension to show on the bezel once the hand turns it
var _jam_t := 0.0
var _twist_from := 0.0   ## bezel angle when the grip closes
var _twist_to := 0.0     ## bezel angle the turn ends on (== from on a jam)
var _twist_clicked := false
var _grip_a_top := 0.0  ## where the index takes the rim (watch-local angle)
var _grip_a_bot := 0.0  ## where the thumb takes it
var _grip_a_right := 0.0
var _grip_fix := Vector3.ZERO  ## measured correction so the fingertips land on the rim
var _grip_roll := 0.0   ## unused: the hand is never rolled (owner: "stop inverting the wrist")
var _grip_top := Vector3.ZERO
var _grip_bot := Vector3.ZERO
var _grip_fwd := Vector3.FORWARD
const TWIST_TIME := 0.7
## One detent per dimension, 40 degrees: about what a wrist turns in one grip.
const BEZEL_STEP := deg_to_rad(40.0)
var _jump_t := 0.0
var _land_t := 0.0
var _land_amt := 0.0
var _walljump_t := 0.0
var _wall_side := 1
var _slide_w := 0.0
var _sway := Vector2.ZERO
## Owner: hands sit naturally out of frame unless you look down. The arm rig stays level with
## the body (counter-rotated by the camera's pitch), so free poses hang just under the frame and
## looking down brings them in. The bezel twist lifts the watch into view, so it turns this off.
var _body_w := 1.0
var _body_pitch := 0.0
# Secondary motion: each hand hangs on a spring driven by how the body accelerates, so hands
# lag and bounce on takeoffs, landings, slide starts and turns (owner: "hands are kinda
# static and weird especially in the jump and slide anim").
var _prev_vel_cam := Vector3.ZERO
var _spr_l := Vector3.ZERO
var _spr_lv := Vector3.ZERO
var _spr_r := Vector3.ZERO
var _spr_rv := Vector3.ZERO
var _life_l := [0.0, 0.0, 0.0, 0.0, 0.0]
var _life_r := [0.0, 0.0, 0.0, 0.0, 0.0]
var _prev_basis := Basis()
var clip_arms := not OS.has_environment("BEZEL_OLD_ARMS")
var _body: BodyRig = null
var _clip_w := 0.0  ## 0..1: how much the arms follow the body's clips (eases across state changes)
var _clip_on := false
## The body's arms on this rig: its swing about the shoulder, scaled and carried forward. The
## viewmodel is drawn through its own 64 deg lens with the shoulders under the eye, and the
## authored poses hold a pumping fist ~0.45 m ahead at shoulder height. The mocap pump peaks
## 0.2 m ahead and 0.13 m below the shoulder. Fitted to the authored front and back of the
## swing, so a sprint's fists reach the bottom of the frame and a walk's stay under it.
const CLIP_ARM_SCALE := 0.85
const CLIP_ARM_OFFSET := Vector3(0, 0.11, -0.27)

const SH_L := Vector3(-0.2, -0.31, 0.05)  # shoulders just under and behind the eye
const SH_R := Vector3(0.2, -0.31, 0.05)
const REACH := 0.5  ## shoulder to wrist with a little bend left in the elbow
const HIP_L := Vector3(-0.11, -0.45, 0.02)
const HIP_R := Vector3(0.11, -0.45, 0.02)


func vm_rig() -> Node3D:
	return _rig


## Studio light for captures (tests/capture_cosmetics.gd): fixed key, fill and rim, a neutral
## grade, nothing copied from the city's sun or lamps.
static var studio := false


func vm_camera() -> Camera3D:
	return _vm_cam


func _ready() -> void:
	layer = 2
	var box := SubViewportContainer.new()
	box.stretch = true
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(box)
	_grade = ShaderMaterial.new()
	_grade.shader = preload("res://shaders/viewmodel_grade.gdshader")
	box.material = _grade
	_vp = SubViewport.new()
	_vp.transparent_bg = true
	_vp.own_world_3d = true
	_vp.msaa_3d = Viewport.MSAA_4X
	_vp.add_to_group(&"bz_vm_viewport")  # (scripts/ui/quality.gd sets its anti-aliasing)
	var q := get_node_or_null(^"/root/Quality")
	if q:
		_vp.msaa_3d = q.call("msaa")
	box.add_child(_vp)

	var cam := Camera3D.new()
	_vm_cam = cam
	cam.fov = 64.0
	cam.near = 0.01
	cam.far = 10.0
	_vp.add_child(cam)
	# Owner: "the character doesn't get affected by the lighting at all". The arms live in their
	# own world, so these lights copy the level's every frame (see _match_world_light): the sun
	# turned into camera space, cut by cover overhead, plus the nearest lamp's light.
	_key = DirectionalLight3D.new()
	_key.rotation_degrees = Vector3(-40, 25, 0)
	_key.light_energy = 1.25
	_vp.add_child(_key)
	_lamp = DirectionalLight3D.new()
	_lamp.light_energy = 0.0
	_vp.add_child(_lamp)
	_rim = DirectionalLight3D.new()
	_rim.rotation_degrees = Vector3(-10, 160, 0)
	_rim.light_energy = 0.5
	_vp.add_child(_rim)
	var we := WorldEnvironment.new()
	_env = Environment.new()
	_env.background_mode = Environment.BG_CLEAR_COLOR
	_env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	_env.ambient_light_color = Color(0.6, 0.65, 0.7)
	_env.ambient_light_energy = 0.7
	we.environment = _env
	_vp.add_child(we)

	_rig = Node3D.new()
	_vp.add_child(_rig)
	_build_body()

	_click = _sfx("res://assets/audio/click.wav", -12.0)
	_jam = _sfx("res://assets/audio/jam.wav", -12.0)
	Dims.shifted.connect(_on_shift)
	Dims.refused.connect(_on_refused)
	Dims.reset_to.connect(_on_dims_reset)  # (a method: a lambda here outlived its level)
	if player:
		player.jumped.connect(_on_jump)
		player.landed.connect(func(impact): _land_t = 1.0; _land_amt = clampf(impact / 12.0, 0.15, 1.0))
		player.wall_started.connect(func(side): _wall_side = side if side != 0 else _wall_side)


var _last_state := 0


func _on_jump() -> void:
	_jump_t = 1.0
	if _was_on_wall():
		_walljump_t = 1.0


func _was_on_wall() -> bool:
	return _last_state == Player.Move.WALLRUN or _last_state == Player.Move.CLIMB


func _sfx(path: String, db: float) -> AudioStreamPlayer:
	var a := AudioStreamPlayer.new()
	if ResourceLoader.exists(path):
		a.stream = load(path)
	a.volume_db = db
	add_child(a)
	return a


static func _mat(c: Color, metal := 0.0, rough := 0.6) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.metallic = metal
	m.roughness = rough
	return m


func _build_body() -> void:
	if CourierRig.available():
		_build_courier()
		_apply_cosmetics()
		Cosmetics.changed.connect(_apply_cosmetics)
		RenderMatch.own_lights(_rig)  # (lit by the lights here, never the moon's shadowed pass)
		return
	var sleeve := _mat(Color(0.13, 0.14, 0.17), 0.0, 0.85)
	var skin := _mat(Color(0.62, 0.45, 0.36), 0.0, 0.65)
	var glove := _mat(Color(0.08, 0.08, 0.09), 0.0, 0.55)
	var pants := _mat(Color(0.18, 0.2, 0.24), 0.0, 0.9)
	var shoe := _mat(Color(0.9, 0.9, 0.92), 0.0, 0.5)

	arm_l = Limb.new(_rig, SH_L, 0.29, 0.27)
	arm_r = Limb.new(_rig, SH_R, 0.29, 0.27)
	for a in [arm_l, arm_r]:
		Limb.segment(a.upper, 0.29, 0.05, 0.044, sleeve)
		Limb.segment(a.lower, 0.27, 0.042, 0.033, skin)
		# Rolled sleeve cuff at the elbow.
		var cuff := CylinderMesh.new()
		cuff.top_radius = 0.047
		cuff.bottom_radius = 0.05
		cuff.height = 0.05
		var ci := MeshInstance3D.new()
		ci.mesh = cuff
		ci.material_override = sleeve
		ci.rotation_degrees.x = -90
		ci.position.z = -0.03
		a.lower.add_child(ci)
	arm_l.build_hand(skin, glove, true)
	arm_r.build_hand(skin, glove, false)
	_build_watch(arm_l.lower)

	_legs = Node3D.new()
	_rig.add_child(_legs)
	leg_l = Limb.new(_legs, HIP_L, 0.46, 0.46)
	leg_r = Limb.new(_legs, HIP_R, 0.46, 0.46)
	for g in [leg_l, leg_r]:
		Limb.segment(g.upper, 0.46, 0.08, 0.065, pants)
		Limb.segment(g.lower, 0.46, 0.062, 0.05, pants)
		var sb := BoxMesh.new()
		sb.size = Vector3(0.1, 0.09, 0.27)
		var si := MeshInstance3D.new()
		si.mesh = sb
		si.material_override = shoe
		si.position = Vector3(0, 0.0, -0.08)
		g.end.add_child(si)
	_legs.visible = false


## The rigged player model: Limb still solves the arms (so every pose above applies), the
## skeleton follows the solved frames, and fingers curl per digit.
var _steel_mat: StandardMaterial3D
var _strap_mat: StandardMaterial3D


## What you've equipped (scripts/cosmetics): gloves on the hands, the watch's case, strap and dial.
## Again whenever it changes.
func _apply_cosmetics() -> void:
	if courier:
		CourierRig.set_glove(courier.root, Cosmetics.glove())
	var w: Dictionary = Cosmetics.watch()
	if _steel_mat:
		_steel_mat.albedo_color = w["case"]
	if _strap_mat:
		_strap_mat.albedo_color = w["strap"]
	if _dial_mat:
		_dial_mat.set_shader_parameter("glow_mul", float(w["dial"]) - 1.0)


## Inspect (owner 2026-11-24: held items dropped, "lets just make really cool gloves"): the watch
## hand comes up and turns to show the glove, palm then back, fingers flexing; the bezel's turn cuts
## it short. GLOVE_SHOW: [t, roll, tilt, yaw, finger curls].
const GLOVE_SHOW := [
	[0.0, 0.0, 0.0, 0.0, [0.25, 0.3, 0.35, 0.4, 0.45]],
	[0.45, -10.0, -8.0, 4.0, [0.12, 0.1, 0.12, 0.15, 0.2]],
	[0.8, -14.0, -4.0, -3.0, [0.5, 0.6, 0.65, 0.7, 0.75]],
	[1.05, -6.0, -10.0, 2.0, [0.1, 0.05, 0.08, 0.12, 0.16]],
	[1.6, 165.0, -6.0, 6.0, [0.15, 0.1, 0.12, 0.15, 0.2]],
	[2.05, 170.0, 4.0, -4.0, [0.3, 0.25, 0.3, 0.35, 0.4]],
	[2.5, 0.0, 0.0, 0.0, [0.25, 0.3, 0.35, 0.4, 0.45]],
]
const INSPECT_TIME := 2.8
var _inspect_t := -1.0  ## s into the inspect (-1: none)
var L_INSPECT := P(Vector3(-0.02, -0.13, -0.33), Vector3(0.7, 0.5, -0.5), Vector3(0.1, -0.35, -0.93), Vector3(-0.8, -0.6, 0.2), 0.25, OPEN)


func _apply_inspect(l: Dictionary, r: Dictionary, _dt: float) -> Array:
	if Input.is_action_just_pressed("inspect") and _twist <= 0.0 and _inspect_t < 0.0:
		_inspect_t = 0.0
	if _inspect_t >= 0.0:
		_inspect_t += _dt
		if _inspect_t >= INSPECT_TIME or _twist > 0.0:
			_inspect_t = -1.0
		else:
			var reach := smoothstep(0.0, 0.4, _inspect_t) * (1.0 - smoothstep(INSPECT_TIME - 0.4, INSPECT_TIME, _inspect_t))
			l = mix(l, _show_hand(L_INSPECT, _inspect_t), reach)
	return [l, r]


## L_INSPECT turned by GLOVE_SHOW at `t`.
func _show_hand(base: Dictionary, t: float) -> Dictionary:
	var a: Array = GLOVE_SHOW[0]
	var b: Array = GLOVE_SHOW[-1]
	for i in range(1, GLOVE_SHOW.size()):
		if t <= float(GLOVE_SHOW[i][0]):
			a = GLOVE_SHOW[i - 1]
			b = GLOVE_SHOW[i]
			break
	var x := smoothstep(float(a[0]), float(b[0]), t) if float(b[0]) > float(a[0]) else 1.0
	var fwd: Vector3 = base["fwd"]
	var up: Vector3 = base["up"]
	var side := fwd.cross(up).normalized()
	var roll := lerpf(a[1], b[1], x) + 4.0 * sin(t * 2.1)
	var tilt := lerpf(a[2], b[2], x) + 3.0 * sin(t * 1.7 + 1.0)
	var yaw := lerpf(a[3], b[3], x)
	var bs := Basis(fwd, deg_to_rad(roll))
	bs = Basis(side, deg_to_rad(tilt)) * bs
	bs = Basis(up, deg_to_rad(yaw)) * bs
	var f := []
	for d in 5:
		f.append(lerpf(a[4][d], b[4][d], x))
	return P(base["pos"] + Vector3(0, 0.006 * sin(t * 1.9), 0), bs * fwd, bs * up, base["pole"], base["curl"], f)


func _build_courier() -> void:
	courier = CourierRig.new(_rig)
	courier.show_only(["arm_l", "arm_r"])
	arm_l = Limb.new(_rig, SH_L, courier.bone_length("LeftUpperArm"), courier.bone_length("LeftLowerArm"))
	arm_r = Limb.new(_rig, SH_R, courier.bone_length("RightUpperArm"), courier.bone_length("RightLowerArm"))
	# The courier's wrist under the watch is a round cuff ~2.7 cm in radius: a band hugging it,
	# with the case sat on the band. The mannequin keeps its own fit.
	# The watch hangs off the skinned forearm bone itself (a BoneAttachment3D), not the Limb
	# frame: the skin draws from the skeleton's pose, which updates on its own schedule, and a
	# watch on the Limb node ran ahead of the drawn arm when the arms moved fast (look down in a
	# slide: it floated a hand's length off the wrist). The child node turns the bone's axes
	# back into a Limb frame's (bone basis (x, -z, y) of the Limb's).
	var bone_at := BoneAttachment3D.new()
	bone_at.bone_name = "LeftLowerArm"
	courier.skel.add_child(bone_at)
	var forearm := Node3D.new()
	forearm.basis = Basis(Vector3(1, 0, 0), Vector3(0, 0, 1), Vector3(0, -1, 0))
	bone_at.add_child(forearm)
	if _courier_model():
		_build_watch(forearm, WATCH_COURIER_LIFT, 1.45, WATCH_COURIER_STRAP_R, 0.02)
	else:
		_build_watch(forearm, 0.046, 1.45)
	_legs = Node3D.new()
	_rig.add_child(_legs)
	var thigh := courier.bone_length("LeftUpperLeg")
	var shin := courier.bone_length("LeftLowerLeg")
	leg_l = Limb.new(_legs, HIP_L, thigh, shin)
	leg_r = Limb.new(_legs, HIP_R, thigh, shin)
	_legs.visible = false


## Watch on the back of the left wrist, face along the forearm's +Y. lift: how far above the
## forearm's centre line the case sits; size: scale of the whole watch.
func _build_watch(forearm: Node3D, lift := 0.038, size := 1.45, strap_r := 0.037, strap_w := 0.022) -> void:
	# The watch hangs from a pivot at the wrist that takes part of the hand's bend each frame
	# (_glue_watch): the sleeve under it is skinned and bends with the hand there, so a watch
	# fixed to the forearm alone slid around on it (owner: "bobbling, glue it to the arm").
	var wrist_z := -(arm_l.len_b if arm_l else 0.25)
	_wrist_pivot = Node3D.new()
	_wrist_pivot.position.z = wrist_z
	forearm.add_child(_wrist_pivot)
	var at := Vector3(0, 0, -0.215 - wrist_z)
	var steel := _mat(Color(0.62, 0.64, 0.68), 0.9, 0.28)
	_steel_mat = steel
	# On the courier the strap is a shade lighter than the black cuff it wraps, so it reads as
	# a band holding the case rather than one black lump with the arm.
	var fitted := _courier_model()
	var strap_m := _mat(Color(0.17, 0.18, 0.21) if fitted else Color(0.07, 0.07, 0.08), 0.1, 0.6)
	_strap_mat = strap_m
	var strap := CylinderMesh.new()
	strap.top_radius = strap_r
	strap.bottom_radius = strap_r
	strap.height = strap_w
	var st := MeshInstance3D.new()
	st.mesh = strap
	st.material_override = strap_m
	st.rotation_degrees.x = -90
	st.position = at
	st.scale = Vector3.ONE * (lift / 0.038) if courier and not fitted else Vector3.ONE
	_wrist_pivot.add_child(st)
	if fitted:
		# Lugs: the strap runs up into the case at 12 and 6 o'clock, so the case reads as held by
		# the band rather than resting on it.
		var case_r := 0.022 * size
		for sgn in [-1.0, 1.0]:
			var lug := BoxMesh.new()
			# Down to 2 cm off the axis: the arm narrows toward the hand, and a shallower lug
			# showed daylight under it there.
			lug.size = Vector3(0.016 * size, lift - 0.02, case_r - strap_w * 0.5 + 0.004)
			var lm := _mesh(lug, strap_m, _wrist_pivot)
			lm.position = at + Vector3(0, (0.02 + lift) * 0.5, sgn * (strap_w * 0.5 + lug.size.z * 0.5 - 0.004))

	_watch_root = Node3D.new()
	_watch_root.position = at + Vector3(0, lift, 0)
	_watch_root.rotation_degrees = Vector3(-90, 0, 0)  # face (+Z) -> forearm +Y
	_watch_root.scale = Vector3.ONE * size
	_wrist_pivot.add_child(_watch_root)
	var face := Node3D.new()
	face.rotation_degrees.z = -90  # 12 o'clock toward the fingers
	_watch_root.add_child(face)

	var case_mesh := CylinderMesh.new()
	case_mesh.top_radius = 0.021
	case_mesh.bottom_radius = 0.022
	case_mesh.height = 0.011
	_mesh(case_mesh, steel, face, Vector3.ZERO, Vector3(90, 0, 0))
	var crown := CylinderMesh.new()
	crown.top_radius = 0.0028
	crown.bottom_radius = 0.0028
	crown.height = 0.006
	_mesh(crown, steel, face, Vector3(0.024, 0, 0), Vector3(0, 0, 90))

	_bezel = Node3D.new()
	_bezel.position.z = 0.0058
	face.add_child(_bezel)
	var ring := TorusMesh.new()
	ring.inner_radius = 0.0178
	ring.outer_radius = 0.0232
	ring.rings = 48
	_mesh(ring, steel, _bezel, Vector3.ZERO, Vector3(90, 0, 0)).scale = Vector3(1, 0.45, 1)
	var tick_st := SurfaceTool.new()
	tick_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var major_box := BoxMesh.new()
	major_box.size = Vector3(0.001, 0.0022, 0.001)
	var minor_box := BoxMesh.new()
	minor_box.size = Vector3(0.0006, 0.0012, 0.001)
	for i in 60:
		var a := TAU * i / 60.0
		var pos := Vector3(sin(a), cos(a), 0) * 0.0205 + Vector3(0, 0, 0.0016)
		tick_st.append_from(major_box if i % 5 == 0 else minor_box, 0, Transform3D(Basis(Vector3.BACK, -a), pos))
	_mesh(tick_st.commit(), _mat(Color(0.92, 0.92, 0.9)), _bezel)
	for d in Tuning.dim_count():
		var a := d * BEZEL_STEP  # turns counter-clockwise to shift up, like a dive bezel
		var pip := BoxMesh.new()
		pip.size = Vector3(0.0042, 0.0034, 0.0024)
		var m := _mat(Tuning.band_color(d))
		m.emission_enabled = true
		m.emission = Tuning.band_color(d)
		m.emission_energy_multiplier = 0.7
		var pm := _mesh(pip, m, _bezel, Vector3(sin(a), cos(a), 0) * 0.0205 + Vector3(0, 0, 0.002))
		pm.rotation.z = -a
	var idx := PrismMesh.new()
	idx.size = Vector3(0.004, 0.003, 0.002)
	_mesh(idx, _mat(Color(1, 1, 1)), face, Vector3(0, 0.0255, 0.004), Vector3(0, 0, 180))

	var dial := QuadMesh.new()
	dial.size = Vector2(0.036, 0.036)
	_dial_mat = ShaderMaterial.new()
	_dial_mat.shader = preload("res://shaders/watch_dial.gdshader")
	var cols: Array[Color] = []
	for d in Tuning.dim_count():
		cols.append(Tuning.band_color(d))
	_dial_mat.set_shader_parameter("band_col", cols)
	_mesh(dial, _dial_mat, face, Vector3(0, 0, 0.0056))


func _mesh(mesh: Mesh, mat: Material, parent: Node3D, pos := Vector3.ZERO, rot := Vector3.ZERO) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot
	parent.add_child(mi)
	return mi


# ======================================================================================
# Events
# ======================================================================================

func _on_shift(dim: int, prev: int, event: int) -> void:
	_glow_flare = 1.0
	if event == DimState.Event.MANUAL_UP or event == DimState.Event.MANUAL_DOWN:
		# The right hand reaches over and turns the bezel; it clicks over mid-twist.
		_twist = 1.0
		_twist_dir = 1 if dim > prev else -1
		_twist_pending = dim
		_twist_from = _bezel_angle
		_twist_to = dim * BEZEL_STEP
		_twist_clicked = false
		_grip_fix = Vector3.ZERO
		_grip_roll = 0.0
	else:
		# Forced or collapsed: the bezel spins on its own.
		_bezel_target = dim * BEZEL_STEP
		_click.pitch_scale = 0.8 + dim * 0.06
		_click.play()
		if event == DimState.Event.FORCED_UP:
			_crack = 1.0


## The escape intro: Wren cuts the limiter. The crystal cracks and the bezel clicks.
func limiter_cut() -> void:
	_crack = 1.0
	_jam_t = 1.0
	if _jam.stream:
		_jam.play()
	if _click.stream:
		_click.play()


func _on_refused(_dim: int) -> void:
	_jam_t = 1.0
	if _twist <= 0.0:
		_twist = 1.0
		_grip_fix = Vector3.ZERO
		_grip_roll = 0.0
		_twist_dir = 1
	_twist_pending = -1
	_twist_from = _bezel_angle
	_twist_to = _bezel_angle  # it won't turn: the hand tries and the bezel pushes back
	_twist_clicked = true
	_jam.play()


# ======================================================================================
# Poses
# ======================================================================================

## fingers: optional per-digit curls [thumb, index, middle, ring, little].
static func P(pos: Vector3, fwd: Vector3, up: Vector3, pole: Vector3, curl: float, fingers: Array = []) -> Dictionary:
	var p := {"pos": pos, "fwd": fwd.normalized(), "up": up.normalized(), "pole": pole, "curl": curl}
	if not fingers.is_empty():
		p["fingers"] = fingers
	return p


static func mix(a: Dictionary, b: Dictionary, k: float) -> Dictionary:
	var fa: Array = Limb.finger_targets(a)
	var fb: Array = Limb.finger_targets(b)
	var f := []
	for i in 5:
		f.append(lerpf(fa[i], fb[i], k))
	return {
		"pos": a["pos"].lerp(b["pos"], k), "fwd": a["fwd"].lerp(b["fwd"], k).normalized(),
		"up": a["up"].lerp(b["up"], k).normalized(), "pole": a["pole"].lerp(b["pole"], k),
		"curl": lerpf(a["curl"], b["curl"], k), "fingers": f,
	}


static func mirror(p: Dictionary) -> Dictionary:
	var f := func(v: Vector3) -> Vector3: return Vector3(-v.x, v.y, v.z)
	var m := {"pos": f.call(p["pos"]), "fwd": f.call(p["fwd"]), "up": f.call(p["up"]), "pole": f.call(p["pole"]), "curl": p["curl"]}
	if p.has("fingers"):
		m["fingers"] = p["fingers"]
	return m


# Finger shapes [thumb, index, middle, ring, little].
const RELAXED := [0.25, 0.3, 0.4, 0.48, 0.55]
const FIST := [0.6, 0.85, 0.9, 0.93, 0.95]
const OPEN := [0.12, 0.12, 0.16, 0.2, 0.25]
const FLAT := [0.05, 0.02, 0.02, 0.06, 0.12]  # palm on a surface (the wall-run hand)
# Reference pass (docs/ANIMATION_REFERENCE.md): hands with nothing to touch are relaxed blades or
# loose fists, palms facing in; they only open flat on contact.
const BLADE := [0.3, 0.18, 0.24, 0.3, 0.38]   # fingers together, a soft curve: reaching, balancing
const LOOSE := [0.5, 0.55, 0.62, 0.68, 0.74]  # running hand
const GRAB := [0.25, 0.42, 0.45, 0.48, 0.52]  # fingers hooked over a lip

# Poses in camera space: hand position, finger direction, back-of-hand direction, elbow pole.
# Resting, both hands sit just below the frame (owner: "hands shouldn't always be in frame");
# sprinting, the fists bob up into the bottom edge. Jumps, slides, wall-runs, climbs and the
# bezel twist bring them up into view. The HUD carries the speed readout meanwhile.
var L_CARRY := P(Vector3(-0.12, -0.43, -0.42), Vector3(0.8, 0.25, -0.55), Vector3(-0.1, 0.6, 0.8), Vector3(-0.6, -0.8, 0.1), 0.4, RELAXED)
var L_GLANCE := P(Vector3(0.02, -0.07, -0.38), Vector3(0.85, 0.35, -0.4), Vector3(-0.15, 0.35, 0.92), Vector3(-0.8, -0.6, 0.2), 0.45, RELAXED)
# Right arm at rest: low on the right, half in frame.
## Standing still (owner 2026-11-20: "the idle stance is still pretty wierd"): the arms hang at
## the sides, hands by the hips, palms in, fingers loosely curled. Out of frame looking ahead,
## beside the legs looking down (the body's idle clip held them out in front of the waist).
var L_HANG := P(Vector3(-0.24, -0.78, -0.03), Vector3(-0.04, -1.0, -0.12), Vector3(-1.0, 0.0, 0.1), Vector3(-0.4, 0.2, 0.9), 0.5, RELAXED)
var R_HANG := P(Vector3(0.24, -0.78, -0.03), Vector3(0.04, -1.0, -0.12), Vector3(1.0, 0.0, 0.1), Vector3(0.4, 0.2, 0.9), 0.5, RELAXED)
var R_REST := P(Vector3(0.24, -0.46, -0.38), Vector3(-0.15, -0.1, -1.0), Vector3(0.85, 0.5, 0.0), Vector3(0.7, -0.7, 0.2), 0.45, RELAXED)
# Running: fists pump on an arc, forward-and-up to back-and-down; only the top of the
# forward swing reaches into frame.
# Fists pump with the thumb on top and the palm facing in (back of the hand outward); the
# forward swing reaches about a quarter of the way up the frame.
var R_RUN_F := P(Vector3(0.13, -0.31, -0.4), Vector3(-0.45, 0.35, -0.8), Vector3(0.85, 0.3, 0.3), Vector3(0.7, -0.7, 0.0), 0.7, LOOSE)
var R_RUN_B := P(Vector3(0.3, -0.56, -0.2), Vector3(0.05, -0.5, -0.85), Vector3(0.9, 0.3, 0.2), Vector3(0.6, -0.6, 0.5), 0.7, LOOSE)
var L_RUN_F := P(Vector3(-0.12, -0.32, -0.4), Vector3(0.5, 0.35, -0.78), Vector3(-0.85, 0.3, 0.3), Vector3(-0.7, -0.7, 0.0), 0.7, LOOSE)
var L_RUN_B := P(Vector3(-0.26, -0.55, -0.3), Vector3(0.45, -0.1, -0.88), Vector3(-0.9, 0.3, 0.2), Vector3(-0.6, -0.6, 0.5), 0.7, LOOSE)
# Jumping: arms drive up on takeoff, open; falling, they come up and out to brace.
# Take-off: both arms drive up and forward together, palms in and a little down. Rising they
# stay up; falling they settle low and out for balance, palms down, fingers soft.
var R_LEAP := P(Vector3(0.13, -0.27, -0.38), Vector3(-0.2, 0.45, -0.87), Vector3(0.7, 0.55, 0.45), Vector3(0.7, -0.7, 0.0), 0.3, BLADE)
var L_LEAP := mirror(R_LEAP)
var R_RISE := P(Vector3(0.2, -0.3, -0.36), Vector3(-0.1, 0.3, -0.95), Vector3(0.7, 0.6, 0.3), Vector3(0.75, -0.65, 0.0), 0.3, BLADE)
var R_FALL := P(Vector3(0.32, -0.31, -0.34), Vector3(0.45, 0.05, -0.89), Vector3(0.3, 0.95, 0.1), Vector3(0.8, -0.5, 0.0), 0.3, BLADE)
var L_FALL := mirror(R_FALL)
# Sliding: the watch arm forward and low for balance, the right hand down by the floor.
var L_SLIDE := P(Vector3(-0.17, -0.3, -0.42), Vector3(0.3, 0.15, -0.94), Vector3(-0.6, 0.65, 0.4), Vector3(-0.8, -0.5, 0.0), 0.3, BLADE)
var R_TRAIL := P(Vector3(0.33, -0.56, -0.2), Vector3(0.25, -0.55, -0.8), Vector3(0.75, 0.55, -0.2), Vector3(0.8, -0.4, 0.3), 0.3, BLADE)
var R_SLIDE := P(Vector3(0.33, -0.4, -0.36), Vector3(0.3, -0.35, -0.88), Vector3(0.1, 0.95, -0.2), Vector3(0.8, -0.3, 0.4), 0.05, FLAT)
var R_WALL := P(Vector3(0.31, -0.01, -0.42), Vector3(0.15, 0.95, -0.3), Vector3(-1.0, 0.0, 0.1), Vector3(0.3, -1.0, 0.5), 0.05, FLAT)
var R_WALLPUSH := P(Vector3(0.36, -0.1, -0.36), Vector3(0.6, 0.6, -0.4), Vector3(-1.0, 0.2, 0.0), Vector3(0.3, -1.0, 0.5), 0.0, [0.0, 0.0, 0.0, 0.0, 0.05])
# Legs in a slide: the leading leg out straight, the other bent under, both in frame.
var FOOT_SLIDE := P(Vector3(-0.09, -0.37, -0.72), Vector3(0.0, 0.3, -1.0), Vector3(0.0, 1.0, 0.3), Vector3(0.0, 1.0, -0.2), 0.0)
var FOOT_TUCK := P(Vector3(0.16, -0.47, -0.5), Vector3(0.15, 0.15, -1.0), Vector3(0.0, 1.0, 0.15), Vector3(0.35, 1.0, -0.1), 0.0)
var FOOT_HIDE := P(Vector3(-0.12, -1.25, 0.1), Vector3(0.0, 0.0, -1.0), Vector3(0.0, 1.0, 0.0), Vector3(0.0, 1.0, -0.3), 0.0)


## A swing between two poses along an arc: the hand rises as it comes forward and drops as it
## goes back, rather than sliding along a straight line.
func _run_pose(front: Dictionary, back: Dictionary, phase: float) -> Dictionary:
	var k := 0.5 + 0.5 * sin(phase)
	var p := mix(back, front, k)
	p["pos"] += Vector3(0, 0.035 * cos(phase) * (1.0 - absf(sin(phase))) + sin(phase * 2.0) * 0.008, 0)
	return p


## World contacts. The arms live in their own world with a fixed 64° lens, while the game camera
## runs 88-110°, so a contact is matched on screen, not in space: project the world point
## through the game camera, then put the hand at that same screen spot at arm's-length depth.
## Returns rig (camera) space.
func _anchor(world: Vector3, dmin := 0.3, dmax := 0.55) -> Vector3:
	var cam := player.camera
	var lp := cam.global_transform.affine_inverse() * world
	var z := maxf(-lp.z, 0.05)
	var k := tan(deg_to_rad(_vm_cam.fov) * 0.5) / tan(deg_to_rad(cam.fov) * 0.5)
	var ray := Vector3(lp.x / z * k, lp.y / z * k, -1.0)
	# Along that screen ray, as far as the arm on that side can actually reach.
	var sh := SH_R if ray.x >= 0.0 else SH_L
	var depth := clampf(z, dmin, dmax)
	for i in 8:
		if (ray * depth).distance_to(sh) <= REACH:
			break
		depth = maxf(depth - 0.03, dmin)
	return Basis(Vector3.RIGHT, _body_pitch).inverse() * (ray * depth)


## A world direction in camera space.
func _cam_dir(v: Vector3) -> Vector3:
	return (Basis(Vector3.RIGHT, _body_pitch).inverse() * (player.camera.global_transform.basis.inverse() * v)).normalized()


func _ray(from: Vector3, to: Vector3) -> Vector3:
	var q := PhysicsRayQueryParameters3D.create(from, to, player.collision_mask, [player.get_rid()])
	var hit := player.get_world_3d().direct_space_state.intersect_ray(q)
	return hit["position"] if hit else Vector3.INF


## A palm flat on a surface: the palm's centre at `contact`, fingers along `along`, back of the
## hand along the surface normal `n` (all world). Elbow pole from `pole` (camera space).
func _palm_on(contact: Vector3, along: Vector3, n: Vector3, pole: Vector3, fingers: Array, dmin := 0.3, dmax := 0.55) -> Dictionary:
	var up := _cam_dir(n)
	var f := _cam_dir(along - n * along.dot(n))
	var pos := _anchor(contact, dmin, dmax) - f * 0.075 + up * 0.012
	return P(pos, f, up, pole, 0.1, fingers)


## Ledge geometry for the current mantle: the lip point on the wall top, and the way over.
func _ledge() -> Array:
	var over := Vector3(player.mantle_to.x - player.mantle_from.x, 0, player.mantle_to.z - player.mantle_from.z)
	over = over.normalized() if over.length() > 0.01 else -player.global_transform.basis.z
	var top := player.mantle_to.y - 0.02
	var lip := Vector3(player.mantle_from.x, top, player.mantle_from.z) + over * 0.36
	var a := Vector3(player.mantle_from.x, top - 0.08, player.mantle_from.z)
	var hit := _ray(a, a + over * 1.2)
	if hit != Vector3.INF:
		lip = Vector3(hit.x, top, hit.z)
	return [lip, over]


## Slow breathing so idle arms aren't frozen.
func _breathe(p: Dictionary, amount := 1.0) -> Dictionary:
	var q := p.duplicate()
	q["pos"] = (p["pos"] as Vector3) + Vector3(sin(_t * 0.9) * 0.003, sin(_t * 1.7) * 0.006, 0) * amount
	return q


func _body_rig() -> BodyRig:
	if _body == null or not is_instance_valid(_body):
		_body = null
		for c in player.get_children():
			if c is BodyRig:
				_body = c
				break
	return _body


## An arm from the body's current pose, on this rig's shoulders and at this arm's reach. The
## back of the hand is held halfway to the authored pose's: mocap wrists roll freely, and a
## rolled wrist turns the watch away (owner: "stop inverting the wrist").
func _clip_arm(side: String, authored: Dictionary, curl: Array, off_k := 1.0) -> Dictionary:
	var b := _body_rig()
	if b == null:
		return {}
	var a := b.arm_target(side)
	if a.is_empty():
		return {}
	var limb := arm_l if side == "Left" else arm_r
	var sh := SH_L if side == "Left" else SH_R
	# (off_k: CLIP_ARM_OFFSET brings the pump into frame on the move; standing, it held the hands
	# out in front of the waist, a zombie reach when you looked down: owner 2026-11-20, "the idle
	# stance is still pretty wierd". Standing, the arms hang where the body's clip has them.)
	var pos := sh + (a["wrist"] as Vector3) * (limb.len_a + limb.len_b) * CLIP_ARM_SCALE + CLIP_ARM_OFFSET * off_k
	var up: Vector3 = (a["up"] as Vector3).lerp((authored["up"] as Vector3).normalized(), 0.5)
	var pole: Vector3 = (a["pole"] as Vector3) + (authored["pole"] as Vector3) * 0.3
	return P(pos, a["fwd"], up, pole, 0.5, curl)


func _targets() -> Array:
	var st := player.move_state if player else Player.Move.GROUND
	var speed := player.hspeed if player else 0.0
	var l := _breathe(L_CARRY)
	var r := _breathe(R_REST)
	var rate := 14.0
	var idle := smoothstep(1.2, 0.3, speed) if st == Player.Move.GROUND and not player.crouched else 0.0
	match st:
		Player.Move.GROUND:
			if idle > 0.0:
				l = mix(l, _breathe(L_HANG), idle)
				r = mix(r, _breathe(R_HANG), idle)
			if speed > 0.6:
				var amt := smoothstep(1.0, 7.5, speed)
				l = mix(l, _run_pose(L_RUN_F, L_RUN_B, _run_phase + PI), amt)
				r = mix(r, _run_pose(R_RUN_F, R_RUN_B, _run_phase), amt)
				rate = 20.0
		Player.Move.AIR:
			# Rising: arms still up from the takeoff. Falling: up and out, bracing.
			var fall := clampf(-player.velocity.y / 5.0, 0.0, 1.0)
			r = mix(R_RISE, R_FALL, fall)
			l = mix(mix(L_CARRY, L_LEAP, 0.5), L_FALL, fall * 0.7)
			rate = 10.0
		Player.Move.SLIDE:
			# Asymmetric (reference: never both hands up): one hand trails by the hip, the other
			# floats forward for balance. Style 1 mirrors it.
			var trail_right := player.slide_style != 1
			# Owner: the floor-contact hand twisted the wrist (the floor beside the hip is out of
			# reach from a level arm). The trailing hand just hangs beside the hip, in line with
			# the forearm, below the frame like the other arms.
			var floor_hand := R_TRAIL if trail_right else mirror(R_TRAIL)
			if trail_right:
				r = floor_hand
				l = L_SLIDE
			else:
				l = floor_hand
				r = mirror(L_SLIDE)
			rate = 14.0
		Player.Move.WALLRUN:
			# Owner, 2026-11-14: the original wall-run read better than the palm-on-the-wall
			# contact version, so this is the original pose (camera-locked, see _body_w).
			var on_right := _wall_side > 0
			var run_r := _run_pose(R_RUN_F, R_RUN_B, _run_phase)
			var run_l := _run_pose(L_RUN_F, L_RUN_B, _run_phase + PI)
			if on_right:
				r = R_WALL
				l = mix(L_CARRY, run_l, 0.6)
			else:
				l = mirror(R_WALL)
				r = run_r
			rate = 16.0
		Player.Move.CLIMB:
			# Hand over hand, palms flat on the wall, fingers up.
			var s := sin(player.wall_time * 15.0)
			var n := player.wall_normal
			var eye := player.camera.global_position
			var hit := _ray(eye, eye - n * 1.2)
			if hit != Vector3.INF:
				var side := n.cross(Vector3.UP)
				r = _palm_on(hit - side * 0.2 + Vector3.UP * (0.12 + 0.2 * s), Vector3.UP, n, Vector3(0.8, -0.6, 0.2), FLAT, 0.3, 0.5)
				l = _palm_on(hit + side * 0.2 + Vector3.UP * (0.12 - 0.2 * s), Vector3.UP, n, Vector3(-0.8, -0.6, 0.2), FLAT, 0.3, 0.5)
			else:
				r = P(Vector3(0.17, -0.04 + 0.13 * s, -0.37), Vector3(0.05, 1, -0.2), Vector3(0, 0.2, 1), Vector3(0.8, -0.6, 0.2), 0.05, FLAT)
				l = P(Vector3(-0.17, -0.04 - 0.13 * s, -0.37), Vector3(-0.05, 1, -0.2), Vector3(0, 0.2, 1), Vector3(-0.8, -0.6, 0.2), 0.05, FLAT)
			rate = 22.0
		Player.Move.MANTLE:
			# Slap both palms on the ledge, then push down past them as the body comes up.
			# Hands slap onto the lip (fingers hooked over), then the press: palms flat on the
			# top while the body rises past them. Placed on the real ledge, so the camera
			# climbing over is what carries them down the screen. Late, they sweep away.
			var t := player.mantle_t
			var lg := _ledge()
			var lip: Vector3 = lg[0]
			var over: Vector3 = lg[1]
			var side := over.cross(Vector3.UP)
			var press := smoothstep(0.15, 0.5, t)
			var fing: Array = []
			for i in 5:
				fing.append(lerpf(GRAB[i], FLAT[i], press))
			var leave := smoothstep(0.82, 1.0, t)
			if player.mantle_vault:
				# Speed vault: one hand plants on top, the other stays out for balance.
				var plant := _palm_on(lip + over * 0.18 + side * 0.06, over, Vector3.UP, Vector3(0.85, -0.3, 0.3), FLAT, 0.3, 0.6)
				r = mix(plant, R_RUN_B, leave)
				l = mix(mirror(R_FALL), L_CARRY, leave)
			else:
				var hr := _palm_on(lip + over * 0.06 + side * 0.24, over, Vector3.UP, Vector3(0.85, -0.3, 0.3), fing, 0.3, 0.6)
				var hl := _palm_on(lip + over * 0.06 - side * 0.24, over, Vector3.UP, Vector3(-0.85, -0.3, 0.3), fing, 0.3, 0.6)
				r = mix(hr, R_RUN_B, leave)
				l = mix(hl, L_CARRY, leave)
			rate = 30.0

	# The body's clips drive the free arms: the pump is the legs' own, and landings, slides and
	# jumps move the arms with the body. Grips on real surfaces stay as authored above.
	_clip_on = false
	var want := clip_arms and (st == Player.Move.GROUND or st == Player.Move.AIR or st == Player.Move.SLIDE
			or st == Player.Move.WALLRUN or (st == Player.Move.MANTLE and player.mantle_vault))
	if want:
		var curl: Array = LOOSE if st == Player.Move.GROUND and speed > 2.5 and not player.crouched \
				else RELAXED if st == Player.Move.GROUND else BLADE
		var off_k := smoothstep(0.6, 5.0, speed) if st == Player.Move.GROUND else 1.0
		var cl := _clip_arm("Left", l, curl, off_k)
		var cr := _clip_arm("Right", r, curl, off_k)
		if not cl.is_empty():
			_clip_on = true
			if st == Player.Move.WALLRUN:
				if _wall_side > 0:
					l = mix(l, cl, _clip_w)
				else:
					r = mix(r, cr, _clip_w)
			elif st == Player.Move.MANTLE:
				l = mix(l, cl, _clip_w)  # the vault: the right hand stays planted on the box
			else:
				l = mix(l, cl, _clip_w * (1.0 - idle))
				r = mix(r, cr, _clip_w * (1.0 - idle))
			rate = lerpf(rate, 90.0, _clip_w)  # the clips are already smooth: track them, don't lag the pump

	# One-shots on top.
	if _jump_t > 0.0 and st == Player.Move.AIR and not _clip_on:
		var k := sin(_jump_t * PI * 0.5)
		r = mix(r, R_LEAP, k)
		l = mix(l, L_LEAP, k * 0.8)
	if _walljump_t > 0.0:
		var push := R_WALLPUSH if _wall_side > 0 else mirror(R_WALLPUSH)
		if _wall_side > 0:
			r = mix(r, push, _walljump_t)
		else:
			l = mix(l, push, _walljump_t)
	if _land_t > 0.0:
		# Absorb: hands drop fast, recover slower (sin over a skewed 0..1).
		var u := 1.0 - _land_t
		var dip := Vector3(0, -0.1 * _land_amt * sin(pow(u, 0.6) * PI), 0.02 * _land_amt * sin(u * PI))
		if _clip_on:
			dip *= 0.3  # the landing clip already drops the arms with the body
		l = l.duplicate()
		r = r.duplicate()
		l["pos"] += dip
		r["pos"] += dip * 1.2
	return [l, r, rate]


## The bezel twist (owner's sketch: hand in from the right, index over the top of the bezel,
## thumb under the bottom). The left wrist comes up to the glance pose; the right hand comes
## in from the right with thumb and index open, closes them on the rim top and bottom, turns
## the bezel (both contact points ride round with it), and lets go.
## Phases over the twist (0..1): reach 0-0.3, grip 0.25-0.4, turn 0.4-0.75, release 0.75-1.
func _twist_phase() -> float:
	return 1.0 - _twist


## How far through the turn the bezel is (0..1).
func _turn_k() -> float:
	return smoothstep(0.4, 0.75, _twist_phase())


func _rim_point(wx: Transform3D, a: float) -> Vector3:
	return wx * (Vector3(cos(a), sin(a), 0.0) * 0.0235)


func _apply_twist(l: Dictionary, r: Dictionary) -> Array:
	if _twist <= 0.0:
		return [l, r]
	var p := _twist_phase()
	var reach := smoothstep(0.0, 0.3, p) * (1.0 - smoothstep(0.8, 1.0, p))
	var close := smoothstep(0.25, 0.4, p) * (1.0 - smoothstep(0.75, 0.88, p))
	l = mix(l, L_GLANCE, reach)
	var inv := _rig.global_transform.affine_inverse()
	var wx: Transform3D = inv * _watch_root.global_transform if _watch_root.is_inside_tree() else Transform3D()
	var nrm := wx.basis.z.normalized()
	# Contact points, picked by where they are on screen (rig space is camera space): index
	# at about 1 o'clock, thumb at about 5. Chosen until the grip closes, then carried round.
	if p < 0.3:
		var ib := wx.basis.inverse()
		var t := ib * Vector3(0.35, 1.0, 0.0)
		var b := ib * Vector3(0.3, -1.0, 0.0)
		var rr := ib * Vector3(1.0, 0.0, 0.0)
		_grip_a_top = atan2(t.y, t.x)
		_grip_a_bot = atan2(b.y, b.x)
		_grip_a_right = atan2(rr.y, rr.x)
	var d := _bezel_angle - _twist_from
	_grip_top = _rim_point(wx, _grip_a_top + d)
	_grip_bot = _rim_point(wx, _grip_a_bot + d)
	var right := (_rim_point(wx, _grip_a_right + d) - wx.origin).normalized()
	# Owner: "thumb on the bottom index on the top the wrist is flat movement in the shoulder",
	# "stop inverting the wrist". The hand stays in line with the forearm (a flat wrist: its
	# direction is the forearm's, as solved last frame) with the back of the hand toward you,
	# so a right hand reaching left has its thumb on the near (bottom) edge and the index on
	# the far (top) edge. Nothing ever rolls the hand: the grip points ride round the rim as the
	# bezel turns and the whole arm follows them from the shoulder.
	var fwd: Vector3 = -(inv * arm_r.lower.global_transform).basis.z.normalized()
	_grip_fwd = fwd
	var up := nrm - fwd * nrm.dot(fwd)
	up = up.normalized() if up.length() > 0.01 else Vector3.UP
	var open := [0.05, 0.05, 0.85, 0.92, 0.95]
	var held := [0.32, 0.3, 0.92, 0.97, 1.0]
	var fingers := []
	for i in 5:
		fingers.append(lerpf(open[i], held[i], close))
	var mid := (_grip_top + _grip_bot) * 0.5
	var wrist := mid - fwd * 0.1 + nrm * 0.006 + _grip_fix
	var pinch := P(wrist, fwd, up, Vector3(0.9, -0.45, 0.1), 0.5, fingers)
	if _jam_t > 0.0:
		pinch["pos"] += Vector3(sin(_t * 80.0), 0, cos(_t * 70.0)) * 0.005 * _jam_t
	r = mix(r, pinch, reach)
	return [l, r]


## The courier model (BEZEL_COURIER=1 or 2), not the default mannequin, which CourierRig also drives.
static func _courier_model() -> bool:
	return CourierRig.is_courier()


func _glue_watch() -> void:
	if _wrist_pivot == null:
		return
	var rel := Quaternion((arm_l.lower.basis.orthonormalized().inverse() * arm_l.end.basis.orthonormalized()))
	# The courier's skin under the watch is all forearm (LowerArm weight 1 from 1.5 cm above the
	# wrist joint), so its watch takes none of the hand's bend: any share swung it off the arm.
	var share := 0.0 if _courier_model() else WATCH_WRIST_SHARE
	_wrist_pivot.basis = Basis(Quaternion.IDENTITY.slerp(rel, share))


## After the hand is posed: measure the thumb and index tips and nudge the wrist so their
## midpoint lands between the two rim points. Position only: the hand is never rolled.
func _correct_grip(dt: float) -> void:
	if courier == null or _twist <= 0.0:
		return
	var p := _twist_phase()
	if p < 0.2 or p > 0.82:
		return
	var inv := _rig.global_transform.affine_inverse()
	var thumb := inv * courier.tip("Right", "Thumb")
	var index := inv * courier.tip("Right", "Index")
	var k := minf(1.0, dt * 14.0)
	_grip_fix += ((_grip_top + _grip_bot) * 0.5 - (thumb + index) * 0.5) * k
	_grip_fix = _grip_fix.limit_length(0.1)


## Springs on the hands, plus a little life per move: arms drift and fingers move in the air;
## in a slide the trailing hand skims the floor and the lead hand balances.
func _secondary(l: Dictionary, r: Dictionary, dt: float) -> Array:
	dt = maxf(dt, 0.0001)
	var cam_b := player.camera.global_transform.basis
	var v_cam := cam_b.inverse() * player.velocity
	var acc := ((v_cam - _prev_vel_cam) / dt).limit_length(80.0)
	_prev_vel_cam = v_cam
	var push := (-acc * 0.0022).limit_length(0.09)
	# Under-damped springs (about 2 Hz, a visible overshoot); the hands differ a little.
	var k := 170.0
	var c := 11.0
	_spr_lv += ((push * 0.8 - _spr_l) * k - _spr_lv * c) * dt
	_spr_l += _spr_lv * dt
	_spr_rv += ((push * 1.1 - _spr_r) * k - _spr_rv * c) * dt
	_spr_r += _spr_rv * dt
	l = l.duplicate()
	r = r.duplicate()
	var st := player.move_state
	var lo := _spr_l
	var ro := _spr_r
	for i in 5:
		_life_l[i] = 0.0
		_life_r[i] = 0.0
	if st == Player.Move.AIR and _twist <= 0.0:
		lo += Vector3(sin(_t * 2.7) * 0.014, cos(_t * 3.1) * 0.016, sin(_t * 1.9) * 0.01)
		ro += Vector3(cos(_t * 2.9) * 0.016, sin(_t * 3.4) * 0.02, cos(_t * 2.2) * 0.012)
		for i in 5:
			_life_l[i] = sin(_t * 4.0 + i * 0.9) * 0.08
			_life_r[i] = sin(_t * 4.6 + i * 1.1) * 0.1
	elif st == Player.Move.SLIDE and _twist <= 0.0:
		# The trailing hand judders along the floor; the lead hand balances.
		var judder := Vector3(sin(_t * 23.0) * 0.003, sin(_t * 31.0) * 0.005 + sin(_t * 17.0) * 0.004, 0.0)
		var sway := Vector3(sin(_t * 1.8) * 0.018, sin(_t * 2.3) * 0.012, cos(_t * 1.4) * 0.01)
		var trail_right := (player.slide_style % 2 == 0) if _clip_on else player.slide_style != 1
		ro += judder if trail_right else sway
		lo += sway if trail_right else judder
	l["pos"] = (l["pos"] as Vector3) + lo
	r["pos"] = (r["pos"] as Vector3) + ro
	return [l, r]


static func _add5(a: Array, b: Array) -> Array:
	var o := []
	for i in 5:
		o.append(clampf(float(a[i]) + float(b[i]), 0.0, 1.0))
	return o


# ======================================================================================
# Frame update
# ======================================================================================

func _process(dt: float) -> void:
	if player == null or not player.velocity.is_finite():
		return
	_t += dt
	var st := player.move_state
	var speed := player.hspeed
	# Arms pump in time with the footfalls: one arm cycle per two steps of the head bob.
	if st == Player.Move.GROUND and player._bob_w > 0.05:
		_run_phase = player._bob_t
	else:
		_run_phase += dt * PI * (1.6 + speed * 0.16 + (1.0 if st == Player.Move.WALLRUN else 0.0))

	_jump_t = maxf(_jump_t - dt * 3.0, 0.0)
	_walljump_t = maxf(_walljump_t - dt * 3.5, 0.0)
	_land_t = maxf(_land_t - dt * 4.0, 0.0)
	_jam_t = maxf(_jam_t - dt * 3.0, 0.0)
	var was_twisting := _twist > 0.0
	_twist = maxf(_twist - dt / TWIST_TIME, 0.0)
	# During the twist the bezel moves with the hand; it clicks into its detent near the end.
	if _twist > 0.0:
		var k := _turn_k()
		if _twist_to == _twist_from:
			_bezel_angle = _twist_from + 0.12 * float(_twist_dir) * sin(k * PI)  # jam: it gives, then pushes back
		else:
			_bezel_angle = lerp_angle(_twist_from, _twist_to, k)
		_bezel_target = _bezel_angle
		if not _twist_clicked and k >= 0.92:
			_twist_clicked = true
			_click.pitch_scale = 1.0 + Dims.dim() * 0.06
			_click.play()
	elif was_twisting:
		_bezel_target = _twist_to
		_twist_pending = -1

	_clip_w = move_toward(_clip_w, 1.0 if _clip_on else 0.0, dt * 6.0)
	var tg := _targets()
	var lr := _apply_twist(tg[0], tg[1])
	lr = _apply_inspect(lr[0], lr[1], dt)
	lr = _secondary(lr[0], lr[1], dt)
	var rate: float = tg[2] if _twist <= 0.0 and _inspect_t < 0.0 else 26.0
	arm_l.blend_to(lr[0], rate, dt)
	arm_r.blend_to(lr[1], rate, dt)
	arm_l.apply()
	arm_r.apply()
	_glue_watch()
	if courier:
		courier.pose_limb("Left", arm_l)
		courier.pose_limb("Right", arm_r)
		courier.pose_fingers("Left", _add5(arm_l.digits, _life_l))
		courier.pose_fingers("Right", _add5(arm_r.digits, _life_r))
		_correct_grip(dt)

	# Legs fade in for a slide.
	# Slide legs: with the rigged model the world body shows your legs (look down), so the
	# viewmodel only keeps them for the primitive placeholder.
	_slide_w = move_toward(_slide_w, 1.0 if st == Player.Move.SLIDE and courier == null else 0.0, dt * 6.0)
	_legs.visible = _slide_w > 0.01
	if _legs.visible:
		var fl := mix(FOOT_HIDE, FOOT_SLIDE, _slide_w)
		var fr := mix(mirror(FOOT_HIDE), FOOT_TUCK, _slide_w)
		leg_l.blend_to(fl, 30.0, dt)
		leg_r.blend_to(fr, 30.0, dt)
		leg_l.apply()
		leg_r.apply()
		if courier:
			courier.pose_limb("Left", leg_l, true)
			courier.pose_limb("Right", leg_r, true)
	if courier:
		courier.set_visible("leg_l", _legs.visible)
		courier.set_visible("leg_r", _legs.visible)
	_last_state = st

	# Whole-body sway against look, plus the camera's roll so arms lean with you.
	var b := player.camera.global_transform.basis
	var dyaw := _prev_basis.z.signed_angle_to(b.z, Vector3.UP)
	var dpitch := b.z.y - _prev_basis.z.y
	_prev_basis = b
	_sway = _sway.lerp(Vector2(clampf(dyaw * 1.6, -0.04, 0.04), clampf(dpitch * 1.0, -0.04, 0.04)), 1.0 - exp(-10.0 * dt))
	_rig.position = Vector3(-_sway.x, _sway.y, 0)
	var look_pitch := asin(clampf(-b.z.y, -1.0, 1.0))  # negative looking down
	var cam_locked := _twist > 0.0 or player.move_state == Player.Move.WALLRUN
	_body_w = move_toward(_body_w, 0.0 if cam_locked else 1.0, dt * 5.0)
	_body_pitch = -look_pitch * _body_w
	_rig.rotation = Vector3(_body_pitch, -_sway.x * 1.5, player._roll)

	# Watch.
	_bezel_angle = lerp_angle(_bezel_angle, _bezel_target, 1.0 - exp(-20.0 * dt))
	_bezel.rotation.z = _bezel_angle
	# Lap hand: one turn per band, smoothed so it sweeps rather than jitters.
	var dnow := Dims.dim()
	var lo := Tuning.band_min(dnow)
	var hi := Tuning.band_max(dnow) if dnow < Tuning.dim_count() - 1 else Tuning.num("dial_max_speed")
	var lap_target := clampf((speed - lo) / maxf(hi - lo, 0.1), 0.0, 1.25)
	if dnow != _lap_dim:
		_lap_dim = dnow
		_lap = lap_target  # a shift resets the hand: new band, new lap
	_lap = lerpf(_lap, lap_target, 1.0 - exp(-12.0 * dt))
	_dial_mat.set_shader_parameter("lap", _lap)
	_dial_mat.set_shader_parameter("cur_dim", dnow)
	_crack = maxf(_crack - dt * 0.6, Dims.bleed())
	_dial_mat.set_shader_parameter("crack", _crack)

	# Light the arms with the current dimension's colour.
	var c := Tuning.band_color(Dims.dim())
	# (a rare glove glows in it, flaring on a shift: shaders/courier.gdshader)
	_glow_flare = maxf(_glow_flare - dt * 1.6, 0.0)
	_glow_col = _glow_col.lerp(c, 1.0 - exp(-8.0 * dt))
	RenderingServer.global_shader_parameter_set("bz_gear_glow", Vector4(_glow_col.r, _glow_col.g, _glow_col.b, _glow_flare))
	_env.ambient_light_color = _env.ambient_light_color.lerp(Color(0.55, 0.6, 0.66).lerp(c, 0.35), 1.0 - exp(-6.0 * dt))
	_match_world_light(dt)
	if studio:
		_studio_light()  # (the city's grade stays: that's how the colours read in a run)


## World lights a point source registers here (CityDeco lamps): {pos, color, energy, radius}.
static var world_lamps: Array = []


var _cover_cached := 0.0
var _cover_frame := 0
var _ray_exclude: Array[RID] = []
var _grade_cache := {}
var _grade_exp := -999.0


## Light the arms the way the world is lit where the player stands.
var _fill: DirectionalLight3D
var _glow_flare := 0.0
var _glow_col := Color(0.494, 0.91, 0.863)


func _studio_light() -> void:
	if _fill == null:
		_fill = DirectionalLight3D.new()
		_vp.add_child(_fill)
	_key.rotation_degrees = Vector3(-35, 200, 0)  # from behind the camera, upper left (a light shines along its -Z)
	_key.light_color = Color(1.0, 0.97, 0.92)
	_key.light_energy = 1.5
	_fill.rotation_degrees = Vector3(-5, 140, 0)  # from the right of the camera, softer and cooler
	_fill.light_color = Color(0.85, 0.9, 1.0)
	_fill.light_energy = 0.55
	_rim.rotation_degrees = Vector3(-25, -15, 0)  # from beyond the hand toward the camera: an edge on the fingers
	_rim.light_color = Color.WHITE
	_rim.light_energy = 0.8
	_lamp.light_energy = 0.0
	_env.ambient_light_color = Color(0.62, 0.64, 0.68)
	_env.ambient_light_energy = 0.6


func _match_world_light(dt: float) -> void:
	var level := player.get_parent() as Level
	if level == null or level.sun() == null:
		return
	var sun := level.sun()
	# The world's grade and exposure (the arms are drawn after the world's screen pass).
	var ink := level.ink_material()
	if _grade and ink:
		for k in _GRADE_KEYS:
			var v = ink.get_shader_parameter(k)
			if not _grade_cache.has(k) or _grade_cache[k] != v:
				_grade_cache[k] = v
				_grade.set_shader_parameter(k, v)
		var exp_v := level.env().tonemap_exposure if level.env() else 1.0
		if exp_v != _grade_exp:
			_grade_exp = exp_v
			_grade.set_shader_parameter("exposure", exp_v)
	var cam_b := player.camera.global_transform.basis.orthonormalized()
	var head := player.camera.global_position
	# Cover: anything solid within 40 m straight up (or up toward the sun) blocks the sky.
	# Sampled every 4 frames since _sky_vis lerps smoothly at rate 5/s.
	_cover_frame += 1
	if _cover_frame >= 4 or _ray_exclude.is_empty():
		_cover_frame = 0
		if _ray_exclude.is_empty():
			_ray_exclude = [player.get_rid()]
		var space := player.get_world_3d().direct_space_state
		var to_sun := sun.global_transform.basis.z.normalized()
		var covered := 0.0
		var q_up := PhysicsRayQueryParameters3D.create(head, head + Vector3.UP * 40.0, player.collision_mask, _ray_exclude)
		if not space.intersect_ray(q_up).is_empty():
			covered += 0.5
		var q_sun := PhysicsRayQueryParameters3D.create(head, head + to_sun * 40.0, player.collision_mask, _ray_exclude)
		if not space.intersect_ray(q_sun).is_empty():
			covered += 0.5
		_cover_cached = covered
	_sky_vis = lerpf(_sky_vis, 1.0 - _cover_cached * 0.85, 1.0 - exp(-5.0 * dt))
	# The sun: same colour, strength scaled to the world's, direction as seen from the camera.
	_key.basis = cam_b.inverse() * sun.global_transform.basis.orthonormalized()
	_key.light_color = sun.light_color
	_key.light_energy = sun.light_energy * 0.95 * _sky_vis
	# The rim picks up the haze colour, faint, also cut by cover.
	_rim.light_color = level.fog_color()
	_rim.light_energy = 0.35 * _sky_vis
	# Nearest lamp: strongest contribution wins; light comes from the lamp toward the player.
	var best := 0.0
	var best_dir := Vector3.DOWN
	var best_col := Color.WHITE
	for l in world_lamps:
		var to: Vector3 = head - (l["pos"] as Vector3)
		var dist := to.length()
		var r: float = l["radius"]
		if dist >= r:
			continue
		var k := pow(1.0 - dist / r, 2.0) * float(l["energy"])
		if k > best:
			best = k
			best_dir = to / maxf(dist, 0.001)
			best_col = l["color"]
	_lamp_e = lerpf(_lamp_e, best, 1.0 - exp(-8.0 * dt))
	_lamp_col = _lamp_col.lerp(best_col, 1.0 - exp(-8.0 * dt))
	_lamp.light_color = _lamp_col
	_lamp.light_energy = _lamp_e
	# A DirectionalLight shines along its -Z: point -Z along the lamp-to-player direction.
	var dir_cam := cam_b.inverse() * best_dir
	_lamp.basis = Basis.looking_at(dir_cam, Vector3.UP if absf(dir_cam.y) < 0.99 else Vector3.FORWARD)


func _on_dims_reset(d: int) -> void:
	_bezel_target = d * BEZEL_STEP
	_twist = 0.0
