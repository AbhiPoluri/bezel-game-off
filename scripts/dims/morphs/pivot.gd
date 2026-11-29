class_name MorphPivot
## Hinged morphs (Gear Beats: the Jaws, the Flip, the Shutters). A morph spec with "pivot":
## [x, y, z], a point in the body's OWN frame (its hinge), eases between two poses by slerping the
## rotation while that point moves straight from where it is in one pose to where it is in the
## other. A hinge fixed in the world (a leaf on its pier, a shutter on its face) stays put, so
## the body turns about it; a hinge that travels (the Flip's fold rises up the wall) carries the
## turn with it. Without a pivot the ease is the plain Transform3D.interpolate_with.
## Generators write the pivot with tools/procgen/setpieces.py pivot_local().


## Reads the spec's pivot onto the morph record (gear_rules._make_morph).
static func read(m: Dictionary, spec: Dictionary) -> void:
	if spec.get("pivot") is Array:
		m["pivot"] = MapData.v3(spec["pivot"])


## The pose k (0..1) of the way from `from` to `to`.
static func lerp_pose(m: Dictionary, from: Transform3D, to: Transform3D, k: float) -> Transform3D:
	if not m.has("pivot"):
		return from.interpolate_with(to, k)
	var p: Vector3 = m["pivot"]
	var q := from.basis.get_rotation_quaternion().slerp(to.basis.get_rotation_quaternion(), k)
	var b := Basis(q)
	var w := (from * p).lerp(to * p, k)
	return Transform3D(b, w - b * p)
