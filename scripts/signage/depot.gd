class_name Depot
extends Node3D
## A Cadence depot's dressing (docs/STORY.md: "depots full of Pacers standing still, winding
## down, their running lights dimming"). The walls are level geometry; this adds the sign over
## the door, a dim work light, and rows of still Pacers (the player's own model) facing the door,
## each with its running lights (port green, starboard red) slowly fading out. Faces +z: the door
## is on the node's +z side.

@export var number := 9
@export var inside := Vector3(8.0, 5.0, 10.0)  ## interior size (x across the door, z deep)
@export var rows := 3
@export var cols := 4
@export var barred := true      ## Depot 9: bars across the door. Depot 4 (you escape it): open.
@export var aisle := 0.0        ## keep this wide a lane clear down the middle (the way out)
@export var light := 1.2

const PATH := "res://assets/characters/mannequin.glb"

var _lights: Array = []  ## [material, phase, base]


func _ready() -> void:
	# Owner: the depot is blocked off and unsigned. Bars across the door: you see the still
	# Pacers through them as you run past, but you can't go in.
	if barred:
		_bars()
	# A cold work light inside: enough to read the rows as silhouettes from the route.
	var lamp := OmniLight3D.new()
	lamp.light_color = Color(0.75, 0.85, 1.0)
	lamp.light_energy = light
	lamp.omni_range = maxf(inside.x, inside.z) * 1.1
	lamp.position = Vector3(0, inside.y - 0.6, 0)
	add_child(lamp)
	if not ResourceLoader.exists(PATH):
		return
	var scene: PackedScene = load(PATH)
	var rng := RandomNumberGenerator.new()
	rng.seed = number * 31
	for r in rows:
		for c in cols:
			var x := lerpf(-inside.x * 0.36, inside.x * 0.36, (c + 0.5) / cols)
			if absf(x) < aisle * 0.5 + 0.35:
				continue
			var z := lerpf(-inside.z * 0.38, inside.z * 0.15, (r + 0.5) / rows)
			_pacer(scene, Vector3(x + rng.randf_range(-0.1, 0.1), 0, z), rng)


func _bars() -> void:
	var door_w := 4.0
	var z := inside.z * 0.5 + 0.25
	var body := StaticBody3D.new()
	body.collision_layer = Dims.COMMON_LAYER_BIT
	body.collision_mask = 0
	var shape := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(door_w, inside.y, 0.3)
	shape.shape = bs
	shape.position = Vector3(0, inside.y * 0.5, z)
	body.add_child(shape)
	add_child(body)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.16, 0.17, 0.19)
	mat.metallic = 0.6
	mat.roughness = 0.4
	var n := 9
	for i in n:
		var bar := MeshInstance3D.new()
		var c := CylinderMesh.new()
		c.top_radius = 0.035
		c.bottom_radius = 0.035
		c.height = inside.y - 1.0
		bar.mesh = c
		bar.material_override = mat
		bar.position = Vector3(lerpf(-door_w * 0.5 + 0.2, door_w * 0.5 - 0.2, float(i) / (n - 1)), (inside.y - 1.0) * 0.5, z)
		add_child(bar)
	for y in [0.15, inside.y - 1.1]:
		var rail := MeshInstance3D.new()
		var b := BoxMesh.new()
		b.size = Vector3(door_w, 0.08, 0.08)
		rail.mesh = b
		rail.material_override = mat
		rail.position = Vector3(0, y, z)
		add_child(rail)


## One still Pacer, standing facing the door, head a little bowed, running lights fading.
func _pacer(scene: PackedScene, at: Vector3, rng: RandomNumberGenerator) -> void:
	var m: Node3D = scene.instantiate()
	m.position = at
	# Performance: they stand in a dim depot; no shadows, and not drawn from far away.
	for g in m.find_children("*", "GeometryInstance3D", true, false):
		(g as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		(g as GeometryInstance3D).visibility_range_end = 70.0
	m.rotation.y = rng.randf_range(-0.12, 0.12)
	add_child(m)
	var skel: Skeleton3D = null
	for n in m.find_children("*", "Skeleton3D", true, false):
		skel = n
		break
	if skel:
		for bn in ["Neck", "Head"]:
			var i := skel.find_bone(bn)
			if i >= 0:
				skel.set_bone_pose_rotation(i, skel.get_bone_rest(i).basis.get_rotation_quaternion() * Quaternion(Vector3.RIGHT, 0.25))
	for side in [-1, 1]:
		var dot := MeshInstance3D.new()
		var s := SphereMesh.new()
		s.radius = 0.035
		s.height = 0.07
		dot.mesh = s
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		var col := Color("#3dff7a") if side < 0 else Color("#ff3b3b")
		mat.albedo_color = col
		dot.material_override = mat
		dot.position = at + Vector3(0.21 * side, 1.38, 0.06)
		add_child(dot)
		_lights.append([mat, rng.randf_range(0.0, TAU), col, rng.randf_range(0.15, 0.6)])


func _process(_dt: float) -> void:
	var t := Time.get_ticks_msec() * 0.001
	for l in _lights:
		# Winding down: slow, uneven, mostly dim.
		var k: float = l[3] * (0.55 + 0.45 * sin(t * 0.7 + float(l[1])))
		(l[0] as StandardMaterial3D).albedo_color = (l[2] as Color) * k
