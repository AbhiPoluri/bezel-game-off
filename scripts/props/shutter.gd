class_name Shutter
extends Node3D
## Depot 4's roller shutter (the escape intro, docs/STORY.md): a ribbed steel door that rolls up
## when Wren opens it. It's a moving collider (AnimatableBody3D) so it really holds you in until
## then. Group "intro_door": the level calls open(); open_now() for retries and headless runs.

@export var width := 6.0
@export var height := 4.5
## "intro": Depot 4's door, shut until Wren opens it. "alarm" (route 2): open, and slams down
## behind you when you rob the relay (group "alarm_shutter"; the level calls close()).
@export var role := "intro"

var _body: AnimatableBody3D
var _open := false


func _ready() -> void:
	add_to_group("intro_door" if role == "intro" else "alarm_shutter")
	_body = AnimatableBody3D.new()
	_body.collision_layer = Dims.COMMON_LAYER_BIT
	_body.collision_mask = 0
	_body.sync_to_physics = false
	add_child(_body)
	var shape := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(width, height, 0.25)
	shape.shape = bs
	shape.position = Vector3(0, height * 0.5, 0)
	_body.add_child(shape)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.32, 0.33, 0.35)
	mat.metallic = 0.7
	mat.roughness = 0.45
	var slat := 0.3
	var n := int(height / slat)
	for i in n:
		var mi := MeshInstance3D.new()
		var b := BoxMesh.new()
		b.size = Vector3(width, slat - 0.03, 0.12 if i % 2 == 0 else 0.1)
		mi.mesh = b
		mi.material_override = mat
		mi.position = Vector3(0, (i + 0.5) * slat, 0)
		_body.add_child(mi)


func open() -> void:
	if _open:
		return
	_open = true
	var tw := create_tween()
	tw.tween_property(_body, "position:y", height - 0.4, 1.4).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)


func open_now() -> void:
	_open = true
	_body.position.y = height - 0.4


func close() -> void:
	if not _open:
		return
	_open = false
	var tw := create_tween()
	tw.tween_property(_body, "position:y", 0.0, 0.7).set_trans(Tween.TRANS_QUAD).set_ease(Tween.EASE_IN)


func close_now() -> void:
	_open = false
	_body.position.y = 0.0


func _enter_tree() -> void:
	if role == "alarm":
		_open = true
