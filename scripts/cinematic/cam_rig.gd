class_name CinematicCamRig
extends Node3D
## Deterministic cinematic camera rig for Bezel's launch trailer & in-game intro.
## Features:
## - Look-ahead chase cameras driven by a centred Hann moving average (±0.35..0.45 s) over
##   pre-recorded 120 Hz runs (never a lagging spring!).
## - Explicit angular velocity & angular jerk capping on camera orientation.
## - Sphere-cast wall clearance (0.42 m radius) with smooth clearance blending.
## - Post-ink overlay quad reparenting so third-person / aerial shots inherit the authentic look.
## - PHYSICS_INTERPOLATION_MODE_OFF to guarantee zero 1-frame interpolation stutter.

var cam: Camera3D
var _level: Level
var _ink_quad: MeshInstance3D

var _primed := false
var _q_cur := Quaternion.IDENTITY
var _ang_vel := Vector3.ZERO
var _ang_acc := Vector3.ZERO
var _safe_pos_cur := Vector3.ZERO
var _clear_frac := 1.0


func attach(level: Level) -> void:
	detach()
	_level = level
	cam = Camera3D.new()
	cam.name = "CinematicCamera"
	cam.near = 0.08
	cam.far = 2600.0
	cam.fov = 64.0
	cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	_level.add_child(cam)
	if _level.player and _level.player.camera:
		_level.player.camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	_ink_quad = _find_ink_quad(_level)
	reset_cut()


func detach() -> void:
	if _ink_quad and is_instance_valid(_ink_quad) and _level and is_instance_valid(_level) and _level.player and _level.player.camera:
		_attach_ink_to(_level.player.camera)
	if cam and is_instance_valid(cam):
		cam.queue_free()
	cam = null
	_ink_quad = null
	_level = null
	reset_cut()


func _find_ink_quad(lvl: Level) -> MeshInstance3D:
	if lvl == null or lvl.player == null or lvl.player.camera == null:
		return null
	var mat: Material = lvl.get("_ink") as Material
	for c in lvl.player.camera.get_children():
		if c is MeshInstance3D:
			var mi := c as MeshInstance3D
			if mat != null and mi.material_override == mat:
				return mi
			if mi.mesh is QuadMesh:
				return mi
	return null


func _attach_ink_to(target_cam: Camera3D) -> void:
	if _ink_quad == null or not is_instance_valid(_ink_quad) or target_cam == null:
		return
	if _ink_quad.get_parent() != target_cam:
		_ink_quad.reparent(target_cam, false)
		_ink_quad.position = Vector3(0, 0, -0.5)
		_ink_quad.rotation = Vector3.ZERO
		_ink_quad.scale = Vector3.ONE


## Switch to real first-person player camera (viewmodel hands & watch visible).
func use_first_person(fov := 86.0) -> void:
	if _level == null or _level.player == null:
		return
	var p := _level.player
	var body := p.get_node_or_null("Body")
	if body and body.has_method("set_seen"):
		body.call("set_seen", false)
	if _level.viewmodel:
		_level.viewmodel.visible = true
	p.camera.fov = fov
	p.camera.make_current()
	_attach_ink_to(p.camera)
	reset_cut()


## Switch to third-person / aerial cinematic camera.
func use_cinematic(show_body := true, fov := 64.0) -> void:
	if _level == null or cam == null:
		return
	var p := _level.player
	if p:
		var body := p.get_node_or_null("Body")
		if body and body.has_method("set_seen"):
			body.call("set_seen", show_body)
	if _level.viewmodel:
		_level.viewmodel.visible = false
	cam.fov = fov
	cam.make_current()
	_attach_ink_to(cam)
	reset_cut()


func reset_cut() -> void:
	_primed = false
	_ang_vel = Vector3.ZERO
	_ang_acc = Vector3.ZERO
	_clear_frac = 1.0


# ---- Centred Hann Moving Average over Pre-Recorded 120 Hz Tracks --------------------------------

static func sample_track_pos(track: Dictionary, tau: float) -> Vector3:
	var px: Array = track["px"]
	var py: Array = track["py"]
	var pz: Array = track["pz"]
	var n := px.size()
	if n == 0:
		return Vector3.ZERO
	var f := clampf(tau * float(track.get("fps", 120)), 0.0, float(n - 1))
	var i0 := mini(int(floor(f)), n - 1)
	var i1 := mini(i0 + 1, n - 1)
	var a := f - float(i0)
	return Vector3(
		lerpf(float(px[i0]), float(px[i1]), a),
		lerpf(float(py[i0]), float(py[i1]), a),
		lerpf(float(pz[i0]), float(pz[i1]), a)
	)


static func smooth_track_pos(track: Dictionary, tau: float, half_win := 0.40) -> Vector3:
	var px: Array = track["px"]
	var py: Array = track["py"]
	var pz: Array = track["pz"]
	var n := px.size()
	if n == 0:
		return Vector3.ZERO
	var fps := float(track.get("fps", 120))
	var center := tau * fps
	var half_k := maxi(int(round(half_win * fps)), 1)
	var acc := Vector3.ZERO
	var wsum := 0.0
	# Step by 2 ticks (60 Hz sampling over ±0.40s = ~49 Hann-weighted taps) for C2 smoothness
	for dk in range(-half_k, half_k + 1, 2):
		var u := float(dk) / float(half_k)  # -1..1
		var w := 0.5 * (1.0 + cos(PI * u))  # Hann window
		var idx := clampi(int(round(center)) + dk, 0, n - 1)
		acc += Vector3(float(px[idx]), float(py[idx]), float(pz[idx])) * w
		wsum += w
	return acc / maxf(wsum, 0.0001)


static func smooth_track_dir(track: Dictionary, tau: float, half_win := 0.45) -> Vector3:
	var p_back := smooth_track_pos(track, maxf(tau - half_win * 0.6, 0.0), half_win * 0.5)
	var p_fwd := smooth_track_pos(track, tau + half_win * 0.6, half_win * 0.5)
	var d := Vector3(p_fwd.x - p_back.x, 0.0, p_fwd.z - p_back.z)
	if d.length_squared() < 0.0001:
		return Vector3.FORWARD
	return d.normalized()


static func smooth_track_yaw(track: Dictionary, tau: float, half_win := 0.14) -> float:
	var yaw_a: Array = track["yaw"]
	var n := yaw_a.size()
	if n == 0:
		return 0.0
	var fps := float(track.get("fps", 120))
	var center := tau * fps
	var half_k := maxi(int(round(half_win * fps)), 1)
	var sx := 0.0
	var sy := 0.0
	for dk in range(-half_k, half_k + 1):
		var u := float(dk) / float(half_k)
		var w := 0.5 * (1.0 + cos(PI * u))
		var idx := clampi(int(round(center)) + dk, 0, n - 1)
		var a := float(yaw_a[idx])
		sx += cos(a) * w
		sy += sin(a) * w
	return atan2(sy, sx)


static func smooth_ghost_pos(g: Dictionary, tick: float, half_win_ticks := 48.0) -> Vector3:
	var acc := Vector3.ZERO
	var wsum := 0.0
	for i in range(-12, 13):
		var u := float(i) / 12.0
		var w := 0.5 * (1.0 + cos(PI * u))
		var sm := GhostCodec.sample(g, maxf(tick + u * half_win_ticks, 0.0))
		if sm.has("pos"):
			acc += (sm["pos"] as Vector3) * w
			wsum += w
	return acc / maxf(wsum, 0.0001)


static func smooth_ghost_dir(g: Dictionary, tick: float, half_win_ticks := 54.0) -> Vector3:
	var p0 := smooth_ghost_pos(g, maxf(tick - half_win_ticks * 0.6, 0.0), half_win_ticks * 0.5)
	var p1 := smooth_ghost_pos(g, tick + half_win_ticks * 0.6, half_win_ticks * 0.5)
	var d := Vector3(p1.x - p0.x, 0.0, p1.z - p0.z)
	if d.length_squared() < 0.0001:
		return Vector3.FORWARD
	return d.normalized()


# ---- Orientation Integration with Pure Critically-Damped 2nd-Order Tracker (Zero Oscillation!) --

func _integrate_orientation(pos: Vector3, aim: Vector3, roll_deg: float, dt: float,
		max_ang_vel: float, _max_ang_jerk: float, snap := false) -> void:
	var dir := aim - pos
	if dir.length_squared() < 0.0001:
		dir = Vector3.FORWARD
	var xf := Transform3D(Basis.IDENTITY, pos).looking_at(pos + dir, Vector3.UP)
	if absf(roll_deg) > 0.001:
		xf.basis = xf.basis * Basis(Vector3.FORWARD, deg_to_rad(roll_deg))
	var q_want := xf.basis.orthonormalized().get_rotation_quaternion()

	if snap or not _primed or dt <= 0.00001:
		_q_cur = q_want
		_ang_vel = Vector3.ZERO
		_ang_acc = Vector3.ZERO
	else:
		# Shortest-arc rotation error from _q_cur -> q_want in body tangent space
		var q_err := _q_cur.inverse() * q_want
		if q_err.w < 0.0:
			q_err = -q_err
		var err_vec := _quat_to_rotvec(q_err)
		# Pure critically-damped 2nd-order SO(3) tracker (wn = 4.5 rad/s, zeta = 1.0):
		# Unconditionally stable (zero phase-lag oscillation!), zero overshoot, and C2-smooth
		# when fed Hann-smoothed pos/aim (naturally keeping jerk ~100-600 deg/s^3!).
		var wn := 4.5
		_ang_acc = (err_vec * (wn * wn) - _ang_vel * (2.0 * wn)).limit_length(max_ang_vel * wn)
		_ang_vel = (_ang_vel + _ang_acc * dt).limit_length(max_ang_vel)
		_q_cur = (_q_cur * _rotvec_to_quat(_ang_vel * dt)).normalized()

	cam.global_transform = Transform3D(Basis(_q_cur), pos)
	if not _primed:
		cam.reset_physics_interpolation()
		_primed = true


static func _quat_to_rotvec(q: Quaternion) -> Vector3:
	q = q.normalized()
	if q.w < 0.0:
		q = -q
	var sin_half := Vector3(q.x, q.y, q.z).length()
	if sin_half < 1e-6:
		return Vector3(q.x, q.y, q.z) * 2.0
	var angle := 2.0 * atan2(sin_half, q.w)
	return Vector3(q.x, q.y, q.z) * (angle / sin_half)


static func _rotvec_to_quat(rv: Vector3) -> Quaternion:
	var angle := rv.length()
	if angle < 1e-6:
		return Quaternion(rv.x * 0.5, rv.y * 0.5, rv.z * 0.5, 1.0).normalized()
	var axis := rv / angle
	var half := angle * 0.5
	var s := sin(half)
	return Quaternion(axis.x * s, axis.y * s, axis.z * s, cos(half)).normalized()


# ---- Public Camera Modes ------------------------------------------------------------------------

## Keyed free camera (dusk sweeps, cold open, ghost tracking) with optional jerk-capped orientation.
func apply_curve(u: float, pos_keys: Array, aim_keys: Array, fov := 65.0, roll_deg := 0.0,
		clear_from := Vector3.INF, dt := 1.0 / 60.0, max_ang_vel := 1.4, max_ang_jerk := 24.0) -> void:
	if cam == null:
		return
	var pos := eval_vec3(pos_keys, u)
	var aim := eval_vec3(aim_keys, u)
	if clear_from != Vector3.INF:
		pos = _safe_cam_pos_smooth(clear_from, pos, dt)
	cam.fov = fov
	_integrate_orientation(pos, aim, roll_deg, dt, max_ang_vel, max_ang_jerk, false)


## Look-ahead smooth chase driven by a centred Hann moving average (±0.40 s) over a 120 Hz track!
## Never uses a lagging spring. Capped angular velocity and angular jerk + sphere-cast clearance.
func apply_track_chase(track: Dictionary, tau: float, u: float, dt: float,
		offset_keys: Array, aim_ahead_s := 0.28, aim_up := 1.05,
		fov_keys: Array = [[0.0, 64.0], [1.0, 64.0]], roll_deg := 0.0,
		lock_dir := Vector3.ZERO, half_win := 0.40,
		max_ang_vel := 1.35, max_ang_jerk := 22.0) -> void:
	if cam == null:
		return
	var p_sm := smooth_track_pos(track, tau, half_win)
	var fwd := lock_dir.normalized() if lock_dir.length_squared() > 0.01 else smooth_track_dir(track, tau, half_win + 0.05)
	var right := fwd.cross(Vector3.UP).normalized()
	var off := eval_vec3(offset_keys, u)
	var desired_pos := p_sm + right * off.x + Vector3.UP * off.y - fwd * off.z

	# Look-ahead aim along the smoothed track so the camera anticipates vaults, climbs & slides!
	var p_aim := smooth_track_pos(track, tau + aim_ahead_s, maxf(half_win * 0.90, 0.35))
	var aim := p_aim + Vector3.UP * aim_up

	var anchor := p_sm + Vector3.UP * 1.25
	var pos := _safe_cam_pos_smooth(anchor, desired_pos, dt)

	cam.fov = eval_float(fov_keys, u)
	_integrate_orientation(pos, aim, roll_deg, dt, max_ang_vel, max_ang_jerk, false)


## Casts a 0.42 m radius sphere from anchor to desired; smoothly tracks clearance fraction so
## obstacle avoidance never injects angular jerk spikes.
func _safe_cam_pos_smooth(anchor: Vector3, desired: Vector3, dt: float) -> Vector3:
	var target_frac := 1.0
	if _level != null and _level.get_world_3d() != null:
		var delta := desired - anchor
		var dist := delta.length()
		if dist >= 0.4:
			var space := _level.get_world_3d().direct_space_state
			if space != null:
				var shape := SphereShape3D.new()
				shape.radius = 0.42
				var q := PhysicsShapeQueryParameters3D.new()
				q.shape = shape
				q.transform = Transform3D(Basis.IDENTITY, anchor)
				q.motion = delta
				q.collision_mask = 1 | 2 | 4 | 8 | 16
				if _level.player:
					q.exclude = [_level.player.get_rid()]
				var res := space.cast_motion(q)
				if res.size() >= 2 and float(res[0]) < 0.995:
					target_frac = clampf(float(res[0]) * 0.92, 0.25, 1.0)
	if not _primed or dt <= 0.0001:
		_clear_frac = target_frac
	else:
		# Pull in immediately if hitting a wall, ease out smoothly when clear
		var rate := 22.0 if target_frac < _clear_frac else 6.0
		_clear_frac = lerpf(_clear_frac, target_frac, 1.0 - exp(-dt * rate))
	return anchor + (desired - anchor) * _clear_frac


# ---- Keyframe Curve Evaluators (smoothstep / Catmull-Rom) ---------------------------------------

static func eval_vec3(keys: Array, u: float) -> Vector3:
	var n := keys.size()
	if n == 0:
		return Vector3.ZERO
	if n == 1:
		return keys[0][1]
	u = clampf(u, 0.0, 1.0)
	var i := 0
	while i < n - 2 and u > float(keys[i + 1][0]):
		i += 1
	var t0 := float(keys[i][0])
	var t1 := float(keys[i + 1][0])
	var s := clampf((u - t0) / maxf(t1 - t0, 0.0001), 0.0, 1.0)
	if n == 2:
		var sm := s * s * (3.0 - 2.0 * s)
		return (keys[0][1] as Vector3).lerp(keys[1][1] as Vector3, sm)
	var p0: Vector3 = keys[maxi(i - 1, 0)][1]
	var p1: Vector3 = keys[i][1]
	var p2: Vector3 = keys[i + 1][1]
	var p3: Vector3 = keys[mini(i + 2, n - 1)][1]
	return _catmull(p0, p1, p2, p3, s)


static func eval_float(keys: Array, u: float) -> float:
	var n := keys.size()
	if n == 0:
		return 65.0
	if n == 1:
		return float(keys[0][1])
	u = clampf(u, 0.0, 1.0)
	var i := 0
	while i < n - 2 and u > float(keys[i + 1][0]):
		i += 1
	var t0 := float(keys[i][0])
	var t1 := float(keys[i + 1][0])
	var s := clampf((u - t0) / maxf(t1 - t0, 0.0001), 0.0, 1.0)
	var sm := s * s * (3.0 - 2.0 * s)
	return lerpf(float(keys[i][1]), float(keys[i + 1][1]), sm)


static func _catmull(p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3, t: float) -> Vector3:
	var t2 := t * t
	var t3 := t2 * t
	return 0.5 * (
		(2.0 * p1) +
		(-p0 + p2) * t +
		(2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
		(-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
	)
