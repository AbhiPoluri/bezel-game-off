class_name Limb
extends RefCounted
## A two-segment limb (arm or leg) posed by analytic two-bone IK. Segments are plain
## primitive meshes placed between solved joint positions each frame, so poses are authored
## as "where the hand/foot is and which way it points", not as joint angles.

var root: Node3D  ## parent space (the viewmodel rig); joint positions are in this space
var base: Vector3  ## shoulder / hip
var len_a: float
var len_b: float
var upper: Node3D  ## frame whose -Z runs along the upper segment
var lower: Node3D  ## frame whose -Z runs along the lower segment (forearm / shin)
var end: Node3D  ## hand / foot frame: -Z = fingers / toes, +Y = back of hand / top of foot

## Current (smoothed) pose.
var pos := Vector3.ZERO
var fwd := Vector3.FORWARD
var up := Vector3.UP
var pole := Vector3.DOWN
var curl := 0.5
## Per-digit curl [thumb, index, middle, ring, little] for rigged hands. Poses can give them
## explicitly ("fingers"); otherwise they fan out from "curl" with a natural cascade.
var digits: Array = [0.4, 0.45, 0.5, 0.52, 0.55]

var fingers: Array[Node3D] = []
var thumb: Node3D


func _init(parent: Node3D, base_pos: Vector3, a: float, b: float) -> void:
	root = parent
	base = base_pos
	len_a = a
	len_b = b
	upper = Node3D.new()
	lower = Node3D.new()
	end = Node3D.new()
	root.add_child(upper)
	root.add_child(lower)
	root.add_child(end)
	pos = base + Vector3(0, -0.3, -0.2)


static func segment(parent: Node3D, length: float, r0: float, r1: float, mat: Material) -> MeshInstance3D:
	var m := CylinderMesh.new()
	m.top_radius = r1
	m.bottom_radius = r0
	m.height = length
	m.radial_segments = 10
	var mi := MeshInstance3D.new()
	mi.mesh = m
	mi.material_override = mat
	mi.rotation_degrees.x = -90.0  # cylinder's +Y along the frame's -Z
	mi.position.z = -length * 0.5
	parent.add_child(mi)
	# Rounded joint cap.
	var cap := SphereMesh.new()
	cap.radius = r0
	cap.height = r0 * 2.0
	cap.radial_segments = 10
	cap.rings = 6
	var ci := MeshInstance3D.new()
	ci.mesh = cap
	ci.material_override = mat
	parent.add_child(ci)
	return mi


## A simple hand: palm, four fingers (two segments each so they curl), and a thumb.
func build_hand(skin: Material, glove: Material, left: bool) -> void:
	var palm := BoxMesh.new()
	palm.size = Vector3(0.082, 0.026, 0.09)
	var pm := MeshInstance3D.new()
	pm.mesh = palm
	pm.material_override = glove
	pm.position.z = -0.045
	end.add_child(pm)
	for i in 4:
		var x := (-0.03 + i * 0.02) * (-1.0 if left else 1.0)
		var k1 := Node3D.new()
		k1.position = Vector3(x, 0.0, -0.09)
		end.add_child(k1)
		var l1 := 0.042 - absf(i - 1.5) * 0.004
		_box(k1, Vector3(0.017, 0.018, l1), Vector3(0, 0, -l1 * 0.5), skin)
		var k2 := Node3D.new()
		k2.position.z = -l1
		k1.add_child(k2)
		_box(k2, Vector3(0.016, 0.016, l1 * 0.85), Vector3(0, 0, -l1 * 0.42), skin)
		fingers.append(k1)
		fingers.append(k2)
	thumb = Node3D.new()
	thumb.position = Vector3(0.045 * (1.0 if left else -1.0), -0.006, -0.02)
	thumb.rotation_degrees = Vector3(0, 40.0 * (-1.0 if left else 1.0), 0)
	end.add_child(thumb)
	_box(thumb, Vector3(0.02, 0.02, 0.055), Vector3(0, 0, -0.028), skin)


func _box(parent: Node3D, size: Vector3, at: Vector3, mat: Material) -> void:
	var b := BoxMesh.new()
	b.size = size
	var mi := MeshInstance3D.new()
	mi.mesh = b
	mi.material_override = mat
	mi.position = at
	parent.add_child(mi)


const MAX_WRIST := deg_to_rad(65.0)


## Ease the current pose toward a target. rate ~ 1/seconds.
func blend_to(t: Dictionary, rate: float, dt: float) -> void:
	var k := 1.0 - exp(-rate * dt)
	pos = pos.lerp(t["pos"], k)
	fwd = fwd.lerp(t["fwd"], k).normalized()
	up = up.lerp(t["up"], k).normalized()
	pole = pole.lerp(t.get("pole", pole), k)
	curl = lerpf(curl, t.get("curl", curl), k)
	var tf: Array = finger_targets(t)
	for i in 5:
		digits[i] = lerpf(digits[i], tf[i], k)


static func finger_targets(t: Dictionary) -> Array:
	if t.has("fingers"):
		return t["fingers"]
	var c: float = t.get("curl", 0.5)
	return [c * 0.75, c * 0.85, c, minf(c * 1.05, 1.0), minf(c * 1.12, 1.0)]


## Solve IK for the current pose and place the segments.
func apply() -> void:
	var target := pos
	var d := target - base
	var dist := clampf(d.length(), absf(len_a - len_b) + 0.001, len_a + len_b - 0.001)
	var dir := d.normalized() if d.length() > 0.0001 else Vector3.FORWARD
	target = base + dir * dist
	var cos_a := (len_a * len_a + dist * dist - len_b * len_b) / (2.0 * len_a * dist)
	var ang := acos(clampf(cos_a, -1.0, 1.0))
	var pd := pole - dir * pole.dot(dir)
	if pd.length() < 0.0001:
		pd = Vector3.DOWN - dir * Vector3.DOWN.dot(dir)
	pd = pd.normalized()
	var elbow := base + (dir * cos(ang) + pd * sin(ang)) * len_a

	# A wrist only bends so far: keep the hand within MAX_WRIST of the forearm's line, so a
	# pose that can't be reached never snaps the hand round (owner: "wrist is rotated crazy").
	var fdir := (target - elbow).normalized()
	var hf := fwd
	var bend := hf.angle_to(fdir)
	if bend > MAX_WRIST:
		hf = fdir.slerp(hf, MAX_WRIST / bend).normalized()
	var u := up - hf * up.dot(hf)
	if u.length() < 0.001:
		u = Vector3.UP
	upper.transform = Transform3D(_look(elbow - base, -pd), base)
	lower.transform = Transform3D(_look(target - elbow, u.normalized()), elbow)
	end.transform = Transform3D(_look(hf, u.normalized()), target)

	var c := clampf(curl, 0.0, 1.0)
	for i in fingers.size():
		fingers[i].rotation.x = -c * (1.35 if i % 2 == 0 else 1.6)
	if thumb:
		thumb.rotation.x = -c * 0.6


static func _look(dir: Vector3, up_hint: Vector3) -> Basis:
	var z := -dir.normalized()
	var x := up_hint.cross(z)
	if x.length() < 0.0001:
		x = Vector3.RIGHT.cross(z) if absf(z.x) < 0.9 else Vector3.UP.cross(z)
	x = x.normalized()
	var y := z.cross(x).normalized()
	return Basis(x, y, z)
