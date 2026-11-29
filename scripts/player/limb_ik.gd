class_name LimbIK
extends RefCounted
## Runtime IK over a posed body (the clips stay the motion; this only fits it to the world):
## - feet: each planted foot onto the real ground under it (steps, kerbs, ramps, roof slopes,
##   a ledge's edge), the hips lowered when a foot has to reach down, the sole tilted to the
##   ground's slope. Swinging feet are left alone.
## - hands: on a mantle or climb, both palms onto the real lip of the ledge.
## Used by BodyRig (your own legs and shadow) and GhostRunner (ghosts, co-op and 1v1 runners).
## Presentation only: it reads the world with rays and never writes to the sim. Applied after the
## clip pose each frame (the pose is set again from the clips next frame, so nothing builds up).
##
## Two-bone solve per limb, analytic: the knee (elbow) stays in the plane the clip bent it in.

const ANKLE_H := 0.085      ## the ankle's height over the sole on flat ground (BodyRig._detect_plants)
const PLANT_LO := 0.05      ## a sole this high or lower over the ground it was posed on: planted
const PLANT_HI := 0.22      ## this high or higher: swinging, no IK
const UP_MAX := 0.32        ## a foot reaches up at most this far (a step up)
const DOWN_MAX := 0.3       ## and down this far (the hips come down with it); lower is a drop: left alone
const DROP_MAX := 0.24      ## the hips come down at most this far
const RAY_UP := 0.6
const RAY_DOWN := 0.65
const FLAT_SLOPE := 0.55    ## steeper than this (normal.y under it) isn't ground: a wall face
const WRIST_OVER := 0.07    ## the wrist sits this far over the lip, the palm flat on top
const HAND_SPREAD := 0.21   ## each hand this far either side of the body's line over the lip

var skel: Skeleton3D
var _b := {}
var _w_feet := 0.0
var _drop := 0.0
var _w_hands := 0.0
var _off := [0.0, 0.0]
var _norm := [Vector3.UP, Vector3.UP]
var ok := false


func _init(s: Skeleton3D) -> void:
	skel = s
	for n in ["Hips", "LeftUpperLeg", "LeftLowerLeg", "LeftFoot", "RightUpperLeg", "RightLowerLeg", "RightFoot",
			"LeftUpperArm", "LeftLowerArm", "LeftHand", "RightUpperArm", "RightLowerArm", "RightHand"]:
		var i := s.find_bone(n)
		if i < 0:
			return
		_b[n] = i
	ok = true


## Feet onto the ground. on_ground: the body is standing or running (feet IK fades in/out over
## ~0.1 s on changes). speed: horizontal m/s (on the move, feet only reach up: a foot reaching
## down and the hips with it read as a stumble on every stair). space/mask/exclude: the rays.
func feet(dt: float, on_ground: bool, speed: float, space: PhysicsDirectSpaceState3D, mask: int, exclude: Array[RID] = []) -> void:
	if not ok or space == null:
		return
	_w_feet = move_toward(_w_feet, 1.0 if on_ground else 0.0, dt / 0.1)
	if _w_feet <= 0.0:
		_drop = 0.0
		_off = [0.0, 0.0]
		return
	var xf := skel.global_transform
	var inv := xf.affine_inverse()
	var base := xf.origin.y   # the skeleton's origin is the sole's ground (the capsule's bottom)
	var want := [0.0, 0.0]
	var plant := [0.0, 0.0]
	var still := 1.0 - smoothstep(1.0, 3.5, speed)
	for k in 2:
		var side := "Left" if k == 0 else "Right"
		var ank: Vector3 = skel.get_bone_global_pose(_b[side + "Foot"]).origin
		var aw: Vector3 = xf * ank
		var sole := (aw.y - base) - ANKLE_H
		plant[k] = 1.0 - smoothstep(PLANT_LO, PLANT_HI, sole)
		var q := PhysicsRayQueryParameters3D.create(Vector3(aw.x, base + RAY_UP, aw.z), Vector3(aw.x, base - RAY_DOWN, aw.z), mask, exclude)
		q.hit_back_faces = false
		var hit := space.intersect_ray(q)
		var g := 0.0
		var n := Vector3.UP
		if hit.is_empty():
			plant[k] = 0.0   # over a drop: leave the foot where the clip put it
		else:
			n = (hit["normal"] as Vector3).normalized()
			if n.y < FLAT_SLOPE:
				plant[k] = 0.0
			g = float(hit["position"].y) - base
			if g < -DOWN_MAX:
				plant[k] = 0.0   # a drop (an edge), not a step down
			g = clampf(g, -DOWN_MAX, UP_MAX)
		if g < 0.0:
			g *= still
		want[k] = g * plant[k]
		# eased, so a foot stepping off a kerb doesn't pop
		_off[k] = lerpf(float(_off[k]), float(want[k]), 1.0 - exp(-dt * 22.0))
		_norm[k] = (_norm[k] as Vector3).lerp(n if plant[k] > 0.0 else Vector3.UP, 1.0 - exp(-dt * 14.0)).normalized()
	var drop_want := maxf(-DROP_MAX, minf(0.0, minf(float(_off[0]), float(_off[1]))))
	_drop = lerpf(_drop, drop_want, 1.0 - exp(-dt * 16.0))
	var w := smoothstep(0.0, 1.0, _w_feet)
	# Hips down (skeleton space: the drop is a world height, scaled into the skeleton's units).
	var hips: int = _b["Hips"]
	var hp := skel.get_bone_pose_position(hips)
	var dl := (inv.basis * Vector3(0, _drop * w, 0))
	var par := skel.get_bone_parent(hips)
	var pb := skel.get_bone_global_pose(par).basis if par >= 0 else Basis()
	skel.set_bone_pose_position(hips, hp + pb.inverse() * dl)
	for k in 2:
		var side := "Left" if k == 0 else "Right"
		var ank: Vector3 = skel.get_bone_global_pose(_b[side + "Foot"]).origin
		# the target: where the clip put the ankle before the hips came down, raised to the ground
		var tgt := ank - dl + inv.basis * Vector3(0, float(_off[k]) * w, 0)
		var tilt := _arc(inv.basis * Vector3.UP, inv.basis * (_norm[k] as Vector3))
		_two_bone(_b[side + "UpperLeg"], _b[side + "LowerLeg"], _b[side + "Foot"], tgt, 1.0, true,
				Quaternion.IDENTITY.slerp(tilt, w * float(plant[k])))


## Both palms onto a ledge's lip: lip (world) the point on the top edge in front of the body,
## over (world, flat) the way over it; amount 0..1 how firmly (the caller's grab window).
func hands(dt: float, lip: Vector3, over: Vector3, amount: float) -> void:
	if not ok:
		return
	_w_hands = move_toward(_w_hands, clampf(amount, 0.0, 1.0), dt / 0.06)
	if _w_hands <= 0.001 or over.length_squared() < 1e-4:
		return
	var inv := skel.global_transform.affine_inverse()
	var o := Vector3(over.x, 0, over.z).normalized()
	var side_dir := o.cross(Vector3.UP).normalized()   # to the body's right
	var w := smoothstep(0.0, 1.0, _w_hands)
	for k in 2:
		var side := "Left" if k == 0 else "Right"
		var s := -1.0 if k == 0 else 1.0
		var pw := lip + side_dir * (HAND_SPREAD * s) + Vector3(0, WRIST_OVER, 0) + o * 0.04
		var wrist: Vector3 = skel.get_bone_global_pose(_b[side + "Hand"]).origin
		var tgt := wrist.lerp(inv * pw, w)
		_two_bone(_b[side + "UpperArm"], _b[side + "LowerArm"], _b[side + "Hand"], tgt, 1.0, false, Quaternion.IDENTITY)


## Bend root-mid-end so end's origin reaches tgt (skeleton space), the middle joint kept in the
## plane the pose bent it in. keep_end: the end bone keeps its pose's orientation in skeleton space
## (a foot stays level instead of turning with the shin), then end_tilt is applied over it.
func _two_bone(r: int, m: int, e: int, tgt: Vector3, w: float, keep_end: bool, end_tilt: Quaternion) -> void:
	var gr := skel.get_bone_global_pose(r)
	var gm := skel.get_bone_global_pose(m)
	var ge := skel.get_bone_global_pose(e)
	var a := gr.origin
	var b := gm.origin
	var c := ge.origin
	var la := a.distance_to(b)
	var lb := b.distance_to(c)
	if la < 1e-4 or lb < 1e-4:
		return
	var to := tgt - a
	var dist := clampf(to.length(), absf(la - lb) + 1e-3, la + lb - 1e-3)
	if to.length() < 1e-5:
		return
	var d := to.normalized()
	# bend direction: the current knee's offset from the root-end line
	var ac := c - a
	var acn := ac.normalized() if ac.length() > 1e-5 else d
	var pole := (b - a) - acn * (b - a).dot(acn)
	if pole.length() < 1e-4:
		pole = gr.basis.orthonormalized().z   # straight leg: bend forward
	pole = (pole - d * pole.dot(d))
	if pole.length() < 1e-5:
		return
	pole = pole.normalized()
	var x := (la * la - lb * lb + dist * dist) / (2.0 * dist)
	var h := sqrt(maxf(la * la - x * x, 0.0))
	var b2 := a + d * x + pole * h
	var c2 := a + d * dist
	var r1 := _arc(b - a, b2 - a)
	var r2 := _arc(r1 * (c - b), c2 - b2)
	var nr := Basis(r1) * gr.basis
	var nm := Basis(r2 * r1) * gm.basis
	var ne := ge.basis if keep_end else Basis(r2 * r1) * ge.basis
	ne = Basis(end_tilt) * ne
	if w < 1.0:
		nr = gr.basis.slerp(nr, w)
		nm = gm.basis.slerp(nm, w)
		ne = ge.basis.slerp(ne, w)
	var pr := skel.get_bone_parent(r)
	var pbasis := skel.get_bone_global_pose(pr).basis if pr >= 0 else Basis()
	skel.set_bone_pose_rotation(r, (pbasis.orthonormalized().inverse() * nr.orthonormalized()).get_rotation_quaternion())
	skel.set_bone_pose_rotation(m, (nr.orthonormalized().inverse() * nm.orthonormalized()).get_rotation_quaternion())
	skel.set_bone_pose_rotation(e, (nm.orthonormalized().inverse() * ne.orthonormalized()).get_rotation_quaternion())


static func _arc(u: Vector3, v: Vector3) -> Quaternion:
	if u.length_squared() < 1e-10 or v.length_squared() < 1e-10:
		return Quaternion.IDENTITY
	var un := u.normalized()
	var vn := v.normalized()
	if un.dot(vn) > 0.99999:
		return Quaternion.IDENTITY
	if un.dot(vn) < -0.99999:
		var ax := un.cross(Vector3.RIGHT)
		if ax.length_squared() < 1e-6:
			ax = un.cross(Vector3.UP)
		return Quaternion(ax.normalized(), PI)
	return Quaternion(un, vn)
