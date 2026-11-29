extends Node
## Runtime IK (scripts/player/limb_ik.gd) over the body's clip pose: on flat ground it leaves the
## feet where the clips put them; with a step under one foot that foot stands on the step; with
## the ground lower under one foot the hips come down and that foot reaches it; over a drop the
## foot is left alone.
##   godot --headless --path . res://tests/test_main.tscn -- --test=limb_ik

var t := T.new("limb_ik")
var p: Player
var body: BodyRig
var arena: Arena


func _frames(n: int) -> void:
	for i in n:
		if freeze:
			body._t = 0.0   # the idle clip held on one frame (its feet shift their weight otherwise)
		await get_tree().physics_frame
		await get_tree().process_frame


var freeze := false


## Each sole's height in the world (the ankle less its height over the sole).
func _soles() -> Array:
	var out := []
	for side in ["Left", "Right"]:
		var i := body.skel.find_bone(side + "Foot")
		out.append((body.skel.global_transform * body.skel.get_bone_global_pose(i).origin).y - LimbIK.ANKLE_H)
	return out


func _foot_x(side: String) -> Vector3:
	var i := body.skel.find_bone(side + "Foot")
	return body.skel.global_transform * body.skel.get_bone_global_pose(i).origin


func _ready() -> void:
	arena = Arena.new()
	add_child(arena)
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(40, 1, 40))
	p = load("res://scenes/player.tscn").instantiate()
	add_child(p)
	p.global_position = Vector3(0, 0.05, 0)
	if not BodyRig.available():
		t.check("body clips available", false)
		t.finish(get_tree())
		return
	body = BodyRig.new()
	body.player = p
	p.add_child(body)
	await _frames(480)   # past the spawn's landing clip, into the idle
	t.check("standing on the floor", p.on_floor and p.move_state == Player.Move.GROUND)
	t.check("the body has IK", body._ik != null and body._ik.ok)
	# Freeze the sim where it stands and the idle on one frame (the body still poses each frame):
	# the blocks put under the feet below would otherwise be stepped onto by the capsule.
	p.set_physics_process(false)
	freeze = true
	body._ik = null
	await _frames(10)
	var clip := _soles()   # where the clip alone puts the soles
	body._ik = LimbIK.new(body.skel)
	await _frames(30)
	var base := p.global_position.y
	var s0: Array = _soles()
	t.in_range("flat: the left sole where the clip put it", s0[0] - clip[0], -0.01, 0.01, " m")
	t.in_range("flat: the right sole where the clip put it", s0[1] - clip[1], -0.01, 0.01, " m")
	var lft := _foot_x("Left")
	var rgt := _foot_x("Right")
	var lp: bool = clip[0] - base < LimbIK.PLANT_LO and clip[1] - base < LimbIK.PLANT_LO
	t.check("the held idle frame has both feet planted", lp, "soles %.3f %.3f" % [clip[0] - base, clip[1] - base])
	var mx := (lft.x + rgt.x) * 0.5
	var sgn := signf(lft.x - rgt.x)
	# Blocks covering everything on one side of the line between the feet.
	var half := func(left: bool, y0: float, h: float) -> StaticBody3D:
		var sx := sgn if left else -sgn
		var b := arena.box(-1, Vector3.ZERO, Vector3(0.8, h, 1.6))
		b.global_position = Vector3(mx + sx * 0.43, y0 + h * 0.5, (lft.z + rgt.z) * 0.5)
		return b
	# A 0.2 m step under the left foot only.
	var step: StaticBody3D = half.call(true, base, 0.2)
	await _frames(40)
	var s1 := _soles()
	t.in_range("step: the left sole stands on the 0.2 m step", s1[0] - clip[0], 0.16, 0.22, " m")
	t.in_range("step: the right sole stays where it was", s1[1] - clip[1], -0.02, 0.02, " m")
	step.free()
	await _frames(40)
	var s2 := _soles()
	t.in_range("step gone: the left sole back down", s2[0] - clip[0], -0.02, 0.02, " m")
	# Ground 0.2 m lower under the left foot: the body stands on a 0.2 m slab under the right foot.
	p.global_position.y = base + 0.2
	var slab: StaticBody3D = half.call(false, base, 0.2)
	await _frames(40)
	var s3 := _soles()
	t.in_range("lower ground: the left sole reaches down to the floor", s3[0] - clip[0], -0.04, 0.03, " m")
	t.in_range("lower ground: the right sole stays on the slab", s3[1] - clip[1], 0.17, 0.23, " m")
	t.check("lower ground: the hips came down", body._ik._drop < -0.12, "drop %.3f" % body._ik._drop)
	# A drop under the left foot (nothing within reach): left where the clip put it.
	slab.free()
	p.global_position.y = base + 3.0
	var tower: StaticBody3D = half.call(false, base, 3.0)
	await _frames(40)
	var s4 := _soles()
	t.in_range("over a drop: the left foot stays where the clip put it", s4[0] - clip[0], 2.98, 3.02, " m")
	t.in_range("over a drop: the right foot on the tower", s4[1] - clip[1], 2.98, 3.02, " m")
	tower.free()
	t.finish(get_tree())
