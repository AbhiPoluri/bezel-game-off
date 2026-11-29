class_name BodyRig
extends Node3D
## The player's own body in the world: the mannequin under the camera, so you see your legs
## when you look down, and it casts your whole shadow. Head, torso and arms are shadow-only
## (the first-person arms are drawn on top by the Viewmodel). Presentation only: it reads the sim
## and never writes to it.
##
## Poses come from clips baked offline with NVIDIA MotionBricks (tools/mb_bake/bake.py, from the
## game's own key poses) in assets/characters/anims/body_clips.json: picked by move state and
## cross-faded. The run loops are phase-locked to distance travelled (no foot skate up to 8.5 m/s,
## past top run speed; flow speeds slip); mantle and climb are driven by their progress, air by vertical
## velocity, slides and landings by time. Wall-runs play the fast run loop leaned off the wall
## (the model has no wall-running). The older procedural poses below stay as the fallback:
## BEZEL_PROC_BODY=1, or a missing clips file.
##
## Bone rotations are applied about each bone's local X. Legs and spine have local Z forward,
## so a positive angle swings a thigh forward, leans the spine forward, and lifts the toes.

const PATH := "res://assets/characters/mannequin.glb"
const BACK := 0.14  ## the body sits this far behind the eye, so looking down shows the chest, not its inside
const CLIPS_PATH := "res://assets/characters/anims/body_clips.json"
const FPS := 30.0
## Never more than a sprinter's pace: 2.6 stride cycles (5.2 steps) a second (owner 2026-11-18: "leg
## animation when running is so fast"). The fast loop is one gait cycle of CMU 127_07 (20
## frames) with its swing scaled into a sprint's: feet locked at 5.9 m/s, 3.9 m a cycle, so top
## run speed (8.13 m/s) is 2.1 cycles a second, and the feet stay locked to ~9.4 m/s (the
## MAX_CADENCE cap); only flow speeds slip.
const RUN_MAX_HZ := 2.6
const MAX_CADENCE := 1.6  ## run loops play at most this much faster than their own pace: locked to 8.5 m/s (top run speed 8.13), slipping only at flow speeds
## Crouch-walk legs at most 2.2 cycles (4.4 steps) a second: the loop is a sneak (0.8 m a
## cycle) and the game crouch-walks at 3.56 m/s, which had them at 8-9 steps a second. Past
## ~1.7 m/s the feet slip instead.
const CROUCH_MAX_HZ := 2.2
const MAX_CADENCE_CROUCH := 2.0  ## the crouch-walk loop is a 1.4 m/s sneak (the model won't crouch faster)
const WALL_LEAN := 0.38   ## rad the body leans off the wall on a wall-run

## A foot came down on the ground (clip mode, on the ground): side -1 left, +1 right.
## FeelFx plays the footstep from this instead of the camera bob's timer.
signal foot_planted(side: int, speed: float)

static var _clips := {}   ## clip name -> {n, flat: PackedFloat32Array (hips xyz + bone quats per frame), meta}
static var _clip_bones := PackedStringArray()

var player: Player
var model: Node3D
var skel: Skeleton3D
var _rest := {}  ## bone -> rest rotation
var _rest_pos := {}
var _phase := 0.0
var _w := {}  ## smoothed pose values
var _bone := {}

# Clip playback state
var clip_mode := false   ## false: the procedural fallback
var _bidx := PackedInt32Array()
var _nb := 0
var _qa: Array[Quaternion] = []
var _qb: Array[Quaternion] = []
var _out: Array[Quaternion] = []
var _from: Array[Quaternion] = []
var _out_h := Vector3.ZERO
var _squash_t := 9.0     ## time since a landing on the run (the legs bend over the run)
var _squash_amt := 0.0
const SQUASH_IN := 0.06
const SQUASH_OUT := 0.28
## Extra bend about each bone's local X at a full squash: knees give, thighs come forward, the
## body folds over them and the hips drop.
const SQUASH := {"LeftUpperLeg": 0.55, "RightUpperLeg": 0.45, "LeftLowerLeg": -1.0, "RightLowerLeg": -0.85,
		"LeftFoot": 0.35, "RightFoot": 0.3, "Spine": 0.25, "Head": -0.15}
const SQUASH_DROP := 0.2
var _from_h := Vector3.ZERO
var _fade := 1.0
var _fade_dur := 0.15
var _key := ""           ## what is playing; a change cross-fades from the last pose shown
var _t := 0.0            ## seconds in the current key
var _cycle := 0.0        ## run/crouch-walk phase, in loop cycles (all loops start on the same foot)
var _oneshot := ""       ## a landing or stop playing over the ground state
var _oneshot_t := 0.0
var _oneshot_from := 0.0  ## frame it starts at
var _oneshot_max := 0.0
var _oneshot_rate := 1.0
var _air_cycle := 0.0
var _from_landing := false
var _slide_style := 0
var _hand_back := {}
var _arm_len := 0.53
var _lifted := [false, false]
var _floor := [0.0, 0.0]        ## per foot: the lowest its sole has been lately
var _foot_z := [0.0, 0.0]   ## each foot has been off the ground since its last plant
var _quiet_t := 0.0             ## no footsteps this soon after a landing (its thud is the sound)
var _exit_stepped := false
var _recent_speed := 0.0
var _air_vy0 := 0.0
var _prev_state := -1
var _ik: LimbIK = null   ## feet onto the real ground, palms onto the real ledge (BEZEL_NO_IK=1: off)


static func available() -> bool:
	return ResourceLoader.exists(CourierRig.model_path())


func _ready() -> void:
	# Its own copy of the model's resources: sharing them with the Viewmodel's instance (same
	# meshes and skins, different skeletons, different worlds) made the first-person arms vanish.
	model = (ResourceLoader.load(CourierRig.model_path(), "", ResourceLoader.CACHE_MODE_IGNORE_DEEP) as PackedScene).instantiate()
	add_child(model)
	model.rotation.y = PI  # the model faces +Z; the player faces -Z
	model.position.z = BACK
	skel = model.find_children("*", "Skeleton3D", true, false)[0]
	CourierRig.apply_npr(model, true, 0.006)
	for m in model.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		# Only the legs are drawn: from the eye, the torso top just fills the lower screen and
		# hides them. Everything still casts the shadow.
		if mi.name in ["head", "body", "arm_l", "arm_r"]:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
		else:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	_merge_shadow()
	# your hat and gloves (scripts/cosmetics): never drawn from the eye, shown in photo mode
	_wear_hat()
	Cosmetics.changed.connect(_wear_hat)
	for n in ["Hips", "Spine", "Head", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "LeftToes",
			"RightUpperLeg", "RightLowerLeg", "RightFoot", "RightToes", "LeftUpperArm", "LeftLowerArm",
			"RightUpperArm", "RightLowerArm"]:
		var i := skel.find_bone(n)
		_bone[n] = i
		_rest[n] = skel.get_bone_rest(i).basis.get_rotation_quaternion()
		_rest_pos[n] = skel.get_bone_rest(i).origin
	clip_mode = not OS.has_environment("BEZEL_PROC_BODY") and _load_clips() and _bind_clips()
	if clip_mode and not OS.has_environment("BEZEL_NO_IK"):
		_ik = LimbIK.new(skel)
	if clip_mode and player:
		player.landed.connect(_on_landed)
	# Pose before the Viewmodel reads the arms off this skeleton, every frame.
	process_priority = -1
	for n in ["LeftHand", "RightHand", "LeftMiddleProximal", "RightMiddleProximal"]:
		_bone[n] = skel.find_bone(n)
	for side in ["Left", "Right"]:
		# Back of the hand at rest: outward from the body (the palm faces the thigh).
		var out := Vector3(1, 0, 0) if side == "Left" else Vector3(-1, 0, 0)
		_hand_back[side] = skel.get_bone_global_rest(_bone[side + "Hand"]).basis.orthonormalized().inverse() * out
	_arm_len = skel.get_bone_global_rest(_bone["LeftLowerArm"]).origin.distance_to(skel.get_bone_global_rest(_bone["LeftUpperArm"]).origin) \
			+ skel.get_bone_global_rest(_bone["LeftHand"]).origin.distance_to(skel.get_bone_global_rest(_bone["LeftLowerArm"]).origin)


static func _load_clips() -> bool:
	if not _clips.is_empty():
		return true
	if not FileAccess.file_exists(CLIPS_PATH):
		return false
	var d = JSON.parse_string(FileAccess.get_file_as_string(CLIPS_PATH))
	if typeof(d) != TYPE_DICTIONARY or not d.has("clips"):
		return false
	_clip_bones = PackedStringArray(d["bones"])
	var nb := _clip_bones.size()
	var st := 3 + 4 * nb
	for k in d["clips"]:
		var c: Dictionary = d["clips"][k]
		var flat := PackedFloat32Array()
		for f in c["frames"]:
			flat.append_array(PackedFloat32Array(f))
		# Pre-normalize bone quaternions once at load so _sample() skips ~40 normalizations/frame.
		var nf := int(c["n"])
		for fi in nf:
			var o := fi * st + 3
			for b in nb:
				var p := o + 4 * b
				var q := Quaternion(flat[p], flat[p + 1], flat[p + 2], flat[p + 3]).normalized()
				flat[p] = q.x
				flat[p + 1] = q.y
				flat[p + 2] = q.z
				flat[p + 3] = q.w
		c.erase("frames")
		c["flat"] = flat
		_clips[k] = c
	return true


func _bind_clips() -> bool:
	for need in ["idle", "run_slow", "run_fast", "crouch_idle", "crouch_walk", "mantle", "vault", "climb",
			"slide_0", "slide_1", "slide_2", "slide_3", "slide_exit_0", "slide_exit_1", "slide_exit_2", "slide_exit_3", "air_up", "land_run", "land_stand", "stop"]:
		if not _clips.has(need):
			return false
	_nb = _clip_bones.size()
	for n in _clip_bones:
		var i := skel.find_bone(n)
		if i < 0:
			return false
		_bidx.append(i)
	for a in [_qa, _qb, _out, _from]:
		a.resize(_nb)
		a.fill(Quaternion.IDENTITY)
	if not _rest_pos.has("Hips"):
		return false
	return true


## The whole shadow from one skinned mesh of one surface. Six skinned meshes of 20 surfaces cast
## it before, each surface a skinned draw in every shadow split the body sits upstream of (with
## City 24's low moon behind the view, all four): about 1 ms of render time each in the
## Compatibility renderer, City 24 at 34 fps (tests/fps_probe.gd). One surface, one draw per split.
## The legs are still drawn, now without casting; the shadow-only parts give way to the merged one.
## (All the mannequin's meshes share one skin, so the bone indices carry over.)
var _hat: Hat
var _seen := false


## The whole runner drawn (photo mode), or only the legs as from the eye. The shadow's the same
## either way (the merged shadow mesh casts it).
func set_seen(on: bool) -> void:
	_seen = on
	if on:
		CourierRig.set_glove(model, Cosmetics.glove())
	var merged := model.find_child("shadow", true, false) != null
	for m in model.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		if mi.name in ["head", "body", "arm_l", "arm_r"]:
			if merged:
				mi.visible = on
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			else:
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if on \
						else GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	if _hat:
		for mi in _hat.find_children("*", "MeshInstance3D", true, false):
			(mi as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if on \
					else GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY


func _wear_hat() -> void:
	CourierRig.set_glove(model, Cosmetics.glove())
	var hid := String(Cosmetics.equipped.get("hat", ""))
	if _hat and _hat.id == hid:
		return
	if _hat:
		_hat.free_hat()
		_hat = null
	if hid != "":
		_hat = Hat.make(hid, skel)
		if _hat:
			var cast := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if _seen \
					else GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
			for mi in _hat.find_children("*", "MeshInstance3D", true, false):
				(mi as GeometryInstance3D).cast_shadow = cast


func _merge_shadow() -> void:
	var parts := model.find_children("*", "MeshInstance3D", true, false)
	if parts.is_empty():
		return
	var first := parts[0] as MeshInstance3D
	var st := SurfaceTool.new()
	for m in parts:
		var mi := m as MeshInstance3D
		if mi.skin != first.skin or mi.skeleton != first.skeleton:
			return  # not one skin: keep the shadow as it was
		for s in mi.mesh.get_surface_count():
			st.append_from(mi.mesh, s, Transform3D.IDENTITY)
	var mesh := st.commit()
	if mesh == null or mesh.get_surface_count() != 1 \
			or not (mesh.surface_get_format(0) & Mesh.ARRAY_FORMAT_BONES):
		return
	var shadow := MeshInstance3D.new()
	shadow.name = "shadow"
	shadow.mesh = mesh
	shadow.material_override = StandardMaterial3D.new()
	shadow.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	first.get_parent().add_child(shadow)
	shadow.transform = first.transform
	shadow.skin = first.skin
	shadow.skeleton = shadow.get_path_to(skel)
	for m in parts:
		var mi := m as MeshInstance3D
		if mi.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY:
			mi.visible = false
		else:
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


func _ease(key: String, target: float, rate: float, dt: float) -> float:
	var v: float = _w.get(key, target)
	v = lerpf(v, target, 1.0 - exp(-rate * dt))
	_w[key] = v
	return v


func _rot(n: String, angle: float, axis := Vector3.RIGHT) -> void:
	skel.set_bone_pose_rotation(_bone[n], _rest[n] * Quaternion(axis, angle))


func _process(dt: float) -> void:
	if player == null or not player.velocity.is_finite():
		return
	if clip_mode:
		_play(dt)
	else:
		_pose_procedural(dt)


# --- Clip playback ------------------------------------------------------------------------------

## Clip `name` at frame f (fractional; wraps if loop, else clamps) into qs; returns the hips offset.
func _sample(name: String, f: float, loop: bool, qs: Array[Quaternion]) -> Vector3:
	var c: Dictionary = _clips[name]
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
		var q0 := Quaternion(a[p0], a[p0 + 1], a[p0 + 2], a[p0 + 3])
		var q1 := Quaternion(a[p1], a[p1 + 1], a[p1 + 2], a[p1 + 3])
		qs[b] = q0.slerp(q1, w)
	return Vector3(lerpf(a[o0], a[o1], w), lerpf(a[o0 + 1], a[o1 + 1], w), lerpf(a[o0 + 2], a[o1 + 2], w))


func _frames(name: String) -> int:
	return int(_clips[name]["n"])


## qa = qa blended toward qb by w; returns the blended hips.
func _mix(ha: Vector3, hb: Vector3, w: float) -> Vector3:
	for b in _nb:
		_qa[b] = _qa[b].slerp(_qb[b], w)
	return ha.lerp(hb, w)


func _on_landed(impact: float) -> void:
	_quiet_t = 0.12
	_lifted = [false, false]
	if player.crouched:
		return  # landing crouched: straight into the crouch (or the slide it becomes)
	# The landing clip the air approach was already playing (same key: no cross-fade at
	# touchdown) carries on from its touchdown frame: the legs take the ground and run on (CMU
	# 127_25), or sink and stand (127_21). Game landings come in 2-4x harder than the mocap's,
	# so the knees give extra with the impact.
	var c := _land_clip(player.hspeed)
	var td := float(_clips[c]["td"])
	if c == "land_run":
		_oneshot_rate = clampf(player.hspeed / 3.0, 1.0, 1.8)
		_start_oneshot(c, td, (float(_frames(c) - 1) - td) / FPS / _oneshot_rate)
	else:
		_oneshot_rate = 1.0
		_start_oneshot(c, td, 2.0)
	_squash_amt = clampf((impact - 6.0) / 12.0, 0.0, 0.7)
	_squash_t = 0.0


func _land_clip(sp: float) -> String:
	return "land_run" if sp > 2.5 else "land_stand"


## Seconds until the feet meet the ground below, falling under the sim's fall gravity.
func _time_to_impact(vy: float) -> float:
	var from := player.global_position + Vector3(0, 0.05, 0)
	var q := PhysicsRayQueryParameters3D.create(from, from + Vector3(0, -60, 0), player.collision_mask, [player.get_rid()])
	var hit := player.get_world_3d().direct_space_state.intersect_ray(q)
	if hit.is_empty():
		return 99.0
	var d := maxf(player.global_position.y - (hit["position"] as Vector3).y, 0.0)
	var g := player.gravity_u * Player.UNIT * player.air_gravity_scale * player.fall_gravity_mult
	var s := -vy  # downward speed
	return (-s + sqrt(maxf(s * s + 2.0 * g * d, 0.0))) / g


func _start_oneshot(name: String, from_frame: float, max_t: float) -> void:
	_oneshot = name
	_oneshot_t = 0.0
	_oneshot_from = from_frame
	_oneshot_max = minf(max_t, (float(_frames(name) - 1) - from_frame) / FPS / _oneshot_rate)


## The run loops blended for this speed, at the shared phase; returns hips. Advances the phase.
func _run(dt: float, speed: float, crouch: bool) -> Vector3:
	var h: Vector3
	var stride: float
	var pace: float  # the loop's own speed (m/s)
	if crouch:
		var c: Dictionary = _clips["crouch_walk"]
		stride = c["stride_m"]
		pace = c["speed"]
		h = _sample("crouch_walk", _cycle * _frames("crouch_walk"), true, _qa)
	else:
		var cs: Dictionary = _clips["run_slow"]
		var cf: Dictionary = _clips["run_fast"]
		var w := clampf((speed - float(cs["speed"])) / (float(cf["speed"]) - float(cs["speed"])), 0.0, 1.0)
		stride = lerpf(cs["stride_m"], cf["stride_m"], w)
		pace = lerpf(cs["speed"], cf["speed"], w)
		h = _sample("run_slow", _cycle * _frames("run_slow"), true, _qa)
		var hb := _sample("run_fast", _cycle * _frames("run_fast"), true, _qb)
		h = _mix(h, hb, w)
	# Slow: toward standing, with a stride that shrinks with it (so the cadence holds up).
	var amp := clampf(speed / (pace * 0.6), 0.0, 1.0)
	if amp < 1.0:
		var still := "crouch_idle" if crouch else "idle"
		var hs := _sample(still, _t * FPS, true, _qb)
		h = _mix(h, hs, 1.0 - amp)
	var rate := speed / (stride * maxf(amp, 0.3))
	var cap := MAX_CADENCE_CROUCH if crouch else MAX_CADENCE
	var top := minf(cap * pace / stride, CROUCH_MAX_HZ if crouch else RUN_MAX_HZ)
	_cycle = fposmod(_cycle + dt * minf(rate, top), 1.0)
	return h


func _play(dt: float) -> void:
	var st := player.move_state
	var speed := player.hspeed
	_recent_speed = maxf(_recent_speed - dt * 5.0, speed)
	if st != _prev_state:
		if st == Player.Move.AIR:
			_air_vy0 = player.velocity.y if player.velocity.y > 1.0 else 0.0
		if st != Player.Move.GROUND:
			_oneshot = ""
		elif _prev_state == Player.Move.SLIDE and not player.crouched and speed > 1.5:
			# Out of a slide on the move: the lead foot plants and the trail leg drives into a stride.
			_oneshot_rate = clampf(speed / 6.0, 1.0, 1.5)
			_start_oneshot("slide_exit_%d" % _slide_style, 0.0, 1.0)
		_prev_state = st
	var key := ""
	var fade := 0.15
	var h := Vector3.ZERO
	match st:
		Player.Move.MANTLE:
			key = "vault" if player.mantle_vault else "mantle"
			h = _sample(key, player.mantle_t * (_frames(key) - 1), false, _qa)
			fade = 0.06
		Player.Move.CLIMB:
			key = "climb"
			h = _sample(key, clampf(player.wall_time / player.climb_time, 0.0, 1.0) * (_frames(key) - 1), false, _qa)
			fade = 0.1
		Player.Move.SLIDE:
			# Keyed slides: a quick step down into it, then a held skid with a little life in it.
			key = "slide_%d" % player.slide_style
			var f := _t * FPS if _key == key else 0.0
			var hold := float(_clips[key]["hold_from"])
			var n := float(_frames(key))
			if f > hold:
				f = hold + fposmod(f - hold, n - 1.0 - hold)
			h = _sample(key, f, false, _qa)
			_slide_style = player.slide_style
			fade = 0.06
		Player.Move.WALLRUN:
			key = "wallrun"
			h = _run(dt, speed, false)
			_lean_off_wall()
			fade = 0.12
		Player.Move.AIR when player.crouched:
			# Crouched in the air the capsule is short and the eye low: feet tucked up, as crouched.
			key = "crouch_idle"
			h = _sample(key, _t * FPS, true, _qa)
			fade = 0.1
		Player.Move.AIR:
			var vy := player.velocity.y
			if vy > 0.0 and _air_vy0 > 0.0:
				# Rising out of a jump: takeoff to the top of CMU 127_25's, by vertical speed.
				key = "air_up"
				_sample(key, (1.0 - clampf(vy / _air_vy0, 0.0, 1.0)) * (_frames(key) - 1), false, _qa)
			else:
				# Coming down: the landing clip from its top, the legs reaching for the ground as it
				# nears (frame td - time to impact). A long fall holds the top with a slow pedal.
				key = _land_clip(speed)
				var td := float(_clips[key]["td"])
				var tti := _time_to_impact(vy)
				h = _sample(key, maxf(td - tti * FPS, 0.0), false, _qa)
				var pedal := 0.3 * clampf((tti - td / FPS) / 0.3, 0.0, 1.0)
				if pedal > 0.0:
					_air_cycle = fposmod(_air_cycle + dt * 0.9, 1.0)
					var hb := _sample("run_slow", _air_cycle * _frames("run_slow"), true, _qb)
					h = _mix(h, hb, pedal)
					h.y = 0.0
			fade = 0.12
		_:
			if _oneshot != "" and (_oneshot_t >= _oneshot_max or player.crouched or (_oneshot == "stop" and speed > 1.5)
					or (_oneshot == "land_stand" and speed > 2.5)):
				if _oneshot == "land_run" or _oneshot.begins_with("slide_exit"):
					_cycle = float(_clips[_oneshot]["exit_phase"])  # the run picks up in step
					_from_landing = true
				_oneshot = ""
			if _oneshot != "":
				key = _oneshot
				_oneshot_t += dt
				# Keep the run's phase going under it, so the run picks up in step afterwards.
				var c: Dictionary = _clips["run_fast"]
				_cycle = fposmod(_cycle + dt * minf(speed / float(c["stride_m"]), minf(MAX_CADENCE * float(c["speed"]) / float(c["stride_m"]), RUN_MAX_HZ)), 1.0)
				h = _sample(key, _oneshot_from + _oneshot_t * FPS * _oneshot_rate, false, _qa)
				fade = 0.08
			elif player.crouched:
				if speed > 0.5:
					key = "crouch_walk"
					h = _run(dt, speed, true)
				else:
					key = "crouch_idle"
					h = _sample(key, _t * FPS, true, _qa)
				fade = 0.15
			elif speed > 0.4:
				key = "run"
				h = _run(dt, speed, false)
				fade = 0.1 if _from_landing else 0.18
			else:
				if _key == "run" and _recent_speed > 3.5:
					# Coming to a stop from a run: the stop clip, from where it has slowed to a walk.
					var vz: Array = _clips["stop"]["vz"]
					var f0 := 0
					while f0 < vz.size() - 1 and float(vz[f0]) > 2.5:
						f0 += 1
					_oneshot_rate = 1.0
					_start_oneshot("stop", float(f0), 2.0)
					key = "stop"
					h = _sample(key, float(f0), false, _qa)
				else:
					key = "idle"
					h = _sample(key, _t * FPS, true, _qa)
				fade = 0.2
	if key != _key:
		if _key == "run" or key == "run":
			_from_landing = key == "run" and _from_landing
		for b in _nb:
			_from[b] = _out[b]
		_from_h = _out_h
		_fade = 0.0
		_fade_dur = fade
		_key = key
		_t = 0.0
	else:
		_t += dt
	_fade = minf(_fade + dt / _fade_dur, 1.0)
	var e := smoothstep(0.0, 1.0, _fade)
	_squash_t += dt
	var sq := 0.0
	if _squash_t < SQUASH_IN:
		sq = smoothstep(0.0, 1.0, _squash_t / SQUASH_IN)
	elif _squash_t < SQUASH_IN + SQUASH_OUT:
		sq = 1.0 - smoothstep(0.0, 1.0, (_squash_t - SQUASH_IN) / SQUASH_OUT)
	sq *= _squash_amt
	if player.move_state != Player.Move.GROUND:
		sq = 0.0
	for b in _nb:
		_out[b] = _from[b].slerp(_qa[b], e) if e < 1.0 else _qa[b]
		var q := _out[b]
		if sq > 0.0 and SQUASH.has(_clip_bones[b]):
			q = q * Quaternion(Vector3.RIGHT, float(SQUASH[_clip_bones[b]]) * sq)
		skel.set_bone_pose_rotation(_bidx[b], q)
	_out_h = _from_h.lerp(h, e)
	skel.set_bone_pose_position(_bone["Hips"], _rest_pos["Hips"] + _out_h - Vector3(0, SQUASH_DROP * sq, 0))
	_detect_plants(dt)
	if _ik and _ik.ok:
		_fit_to_world(dt)


## Runtime IK (LimbIK) over the clip pose: planted feet onto the ground under them, both palms
## on the ledge through a mantle (the same lip the Viewmodel's hands take).
func _fit_to_world(dt: float) -> void:
	var st := player.move_state
	var space := player.get_world_3d().direct_space_state
	var ex: Array[RID] = [player.get_rid()]
	_ik.feet(dt, st == Player.Move.GROUND and player.on_floor, player.hspeed, space, player.collision_mask, ex)
	var grab := 0.0
	var lip := Vector3.ZERO
	var over := Vector3.ZERO
	if st == Player.Move.MANTLE:
		over = Vector3(player.mantle_to.x - player.mantle_from.x, 0, player.mantle_to.z - player.mantle_from.z)
		if over.length_squared() > 1e-4:
			over = over.normalized()
			lip = Vector3(player.mantle_from.x, player.mantle_to.y - 0.02, player.mantle_from.z) + over * 0.36
			grab = 1.0 - smoothstep(0.5, 0.85, player.mantle_t)
	_ik.hands(dt, lip, over, grab)


## Footfalls off the posed legs: the heel strike, where a foot that has been swinging forward
## (past 0.4 m/s relative to the hips) stops and starts sweeping back, near the ground (its sole
## within 12 cm of the lowest it has been lately; the loops' feet bottom out at 0.5-4.5 cm).
## Height alone fires unevenly: one foot lands toe first and comes down slowly. Skeleton space:
## its origin is the capsule's bottom, +Z forward.
func _detect_plants(dt: float) -> void:
	_quiet_t = maxf(_quiet_t - dt, 0.0)
	if dt <= 0.0:
		return
	# On the ground and going somewhere: shuffles standing still (a standing landing settling,
	# idle weight shifts) aren't footsteps.
	var grounded := player.move_state == Player.Move.GROUND and player.on_floor and player.hspeed > 0.5
	var hz := skel.get_bone_global_pose(_bone["Hips"]).origin.z
	for k in 2:
		var side := "Left" if k == 0 else "Right"
		var foot := skel.get_bone_global_pose(_bone[side + "Foot"]).origin
		var c := minf(foot.y - 0.085, skel.get_bone_global_pose(_bone[side + "Toes"]).origin.y - 0.03)
		_floor[k] = minf(_floor[k] + dt * 0.08, maxf(c, 0.0))
		var z := foot.z - hz
		var vz: float = (z - _foot_z[k]) / dt
		_foot_z[k] = z
		if vz > 0.4:
			_lifted[k] = true
		elif vz <= 0.0 and _lifted[k] and c < _floor[k] + 0.12:
			_lifted[k] = false
			if grounded and _quiet_t <= 0.0:
				foot_planted.emit(-1 if k == 0 else 1, player.hspeed)
	# Out of a slide both feet are already down; the step is the lead foot planting to push up.
	if _oneshot.begins_with("slide_exit"):
		if not _exit_stepped and _oneshot_t * _oneshot_rate * FPS >= 0.45 * float(_frames(_oneshot) - 1):
			_exit_stepped = true
			foot_planted.emit(0, player.hspeed)
	else:
		_exit_stepped = false


## One arm as the Viewmodel wants it, read off this frame's pose: the wrist relative to the
## shoulder, the way the fingers point, the back of the hand and the elbow's side, in the
## body's level frame (x right, y up, -z forward: the torso's lean and turn taken out, as the
## upright camera sees the arms swing). Lengths in units of this arm's reach (shoulder to
## wrist when straight). Empty when the clips aren't playing.
func arm_target(side: String) -> Dictionary:
	if not clip_mode:
		return {}
	var spine := skel.get_bone_global_pose(_bone["Spine"]).basis.orthonormalized()
	var inv := spine.inverse()
	var sh := skel.get_bone_global_pose(_bone[side + "UpperArm"]).origin
	var el := skel.get_bone_global_pose(_bone[side + "LowerArm"]).origin
	var hand := skel.get_bone_global_pose(_bone[side + "Hand"])
	var fing := skel.get_bone_global_pose(_bone[side + "MiddleProximal"]).origin
	var to_rig := func(v: Vector3) -> Vector3:
		var c: Vector3 = inv * v
		return Vector3(-c.x, c.y, -c.z)  # skeleton +Z is the player's forward (the model's half turn)
	var wrist: Vector3 = to_rig.call(hand.origin - sh) / _arm_len
	var mid := (hand.origin + sh) * 0.5
	return {
		"wrist": wrist,
		"fwd": (to_rig.call(fing - hand.origin) as Vector3).normalized(),
		"up": (to_rig.call(hand.basis.orthonormalized() * (_hand_back[side] as Vector3)) as Vector3).normalized(),
		"pole": (to_rig.call(el - mid) as Vector3).normalized(),
	}


## Wall-run: the hips (and so the whole body) roll away from the wall, feet toward it.
func _lean_off_wall() -> void:
	var n := player.wall_normal
	if n.length_squared() < 0.01:
		return
	# Into the skeleton's space: the player's basis, then the model's half turn about Y.
	var nl := player.global_transform.basis.inverse() * n
	var ns := Vector3(-nl.x, 0.0, -nl.z)
	if ns.length_squared() < 0.01:
		return
	var axis := Vector3.UP.cross(ns.normalized()).normalized()
	_qa[0] = Quaternion(axis, WALL_LEAN) * _qa[0]


# --- Procedural fallback ------------------------------------------------------------------------

func _pose_procedural(dt: float) -> void:
	var st := player.move_state
	var speed := player.hspeed
	var running := st == Player.Move.GROUND and speed > 0.5
	# Stride: one full cycle per ~2.4 m at run speed, faster on a wall.
	_phase += dt * (speed / 2.4 * TAU * 0.5) * (1.6 if st == Player.Move.WALLRUN else 1.0)
	var amt := clampf(speed / 8.0, 0.0, 1.0) if running or st == Player.Move.WALLRUN else 0.0
	var s := sin(_phase)
	var c := cos(_phase)

	# Targets, then eased so state changes blend.
	var thigh_l := 0.55 * s * amt
	var thigh_r := -0.55 * s * amt
	var knee_l := -(0.15 + 0.95 * maxf(0.0, -c)) * amt   # bend on the forward swing
	var knee_r := -(0.15 + 0.95 * maxf(0.0, c)) * amt
	var lean := 0.12 * amt
	var drop := 0.03 * absf(s) * amt
	var arm_swing := 0.45 * s * amt
	match st:
		Player.Move.AIR:
			var rise := clampf(player.velocity.y / 6.0, -1.0, 1.0)
			thigh_l = 0.55 + 0.2 * rise
			thigh_r = 0.25 - 0.2 * rise
			knee_l = -1.0
			knee_r = -0.7
			lean = 0.15
		Player.Move.SLIDE:
			match player.slide_style:
				0, 1:  # one leg out straight, the other tucked under
					var out_l := player.slide_style == 0
					thigh_l = 1.45 if out_l else 1.05
					knee_l = -0.1 if out_l else -1.6
					thigh_r = 1.05 if out_l else 1.45
					knee_r = -1.6 if out_l else -0.1
					lean = -0.55
					drop = 0.5
				2:  # both legs out, sitting back
					thigh_l = 1.4
					thigh_r = 1.35
					knee_l = -0.15
					knee_r = -0.2
					lean = -0.65
					drop = 0.55
				_:  # on both knees, upright
					thigh_l = 0.25
					thigh_r = 0.2
					knee_l = -1.95
					knee_r = -1.95
					lean = -0.12
					drop = 0.5
		Player.Move.CLIMB:
			var k := sin(player.wall_time * 15.0)
			thigh_l = 0.6 + 0.4 * k
			thigh_r = 0.6 - 0.4 * k
			knee_l = -1.2
			knee_r = -1.2
			lean = 0.0
		Player.Move.MANTLE:
			var t := player.mantle_t
			thigh_l = lerpf(0.4, 1.4, smoothstep(0.2, 0.7, t)) * (1.0 - smoothstep(0.8, 1.0, t))
			thigh_r = lerpf(0.2, 0.9, smoothstep(0.3, 0.8, t)) * (1.0 - smoothstep(0.85, 1.0, t))
			knee_l = -1.8 * smoothstep(0.2, 0.6, t) * (1.0 - smoothstep(0.8, 1.0, t))
			knee_r = -1.4 * smoothstep(0.3, 0.7, t) * (1.0 - smoothstep(0.85, 1.0, t))
			lean = 0.4
	if player.crouched and st != Player.Move.SLIDE:
		thigh_l += 1.1
		thigh_r += 1.1
		knee_l -= 1.9
		knee_r -= 1.9
		lean += 0.35
		drop = 0.42
	var rate := 18.0 if running else 12.0
	thigh_l = _ease("tl", thigh_l, rate, dt)
	thigh_r = _ease("tr", thigh_r, rate, dt)
	knee_l = _ease("kl", knee_l, rate, dt)
	knee_r = _ease("kr", knee_r, rate, dt)
	lean = _ease("lean", lean, 10.0, dt)
	drop = _ease("drop", drop, 14.0, dt)
	arm_swing = _ease("arm", arm_swing, rate, dt)

	_rot("LeftUpperLeg", thigh_l)
	_rot("RightUpperLeg", thigh_r)
	_rot("LeftLowerLeg", knee_l)
	_rot("RightLowerLeg", knee_r)
	# Feet stay roughly level: undo most of the leg's swing.
	_rot("LeftFoot", -(thigh_l + knee_l) * 0.7)
	_rot("RightFoot", -(thigh_r + knee_r) * 0.7)
	_rot("Spine", lean)
	_rot("Head", -lean * 0.6)
	# Arms (shadow only) swing against the legs.
	_rot("LeftUpperArm", -arm_swing)
	_rot("RightUpperArm", arm_swing)
	_rot("LeftLowerArm", -0.5 * amt)
	_rot("RightLowerArm", -0.5 * amt)
	skel.set_bone_pose_position(_bone["Hips"], _rest_pos["Hips"] - Vector3(0, drop, 0))
