class_name Beacon
extends Node3D
## A Cadence alarm beacon: a red lamp with two back-to-back spots turning, off until the alarm
## (group "alarm": the level calls alarm_on() when Wren opens the door, alarm_off() on reset).
## One beacon per site can carry the siren (positional, so it recedes as you run).

@export var siren := false
@export var spin := 3.2  ## rad/s
@export var on_at_start := false
## Spotlights cost a render pass per lit object in the Compatibility renderer: only the beacon
## that carries the siren throws light by default; the rest just glow.
@export var throw_light := false

var _head: Node3D
var _lamp_mat: StandardMaterial3D
var _spots: Array[SpotLight3D] = []
var _siren: AudioStreamPlayer3D
var _on := false


func _ready() -> void:
	add_to_group("alarm")
	var cap := MeshInstance3D.new()
	var c := CylinderMesh.new()
	c.top_radius = 0.16
	c.bottom_radius = 0.2
	c.height = 0.32
	cap.mesh = c
	_lamp_mat = StandardMaterial3D.new()
	_lamp_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_lamp_mat.albedo_color = Color(0.25, 0.04, 0.04)
	cap.material_override = _lamp_mat
	cap.position.y = 0.16
	add_child(cap)
	_head = Node3D.new()
	_head.position.y = 0.16
	add_child(_head)
	for k in (2 if throw_light or siren else 0):
		var s := SpotLight3D.new()
		s.light_color = Color(1.0, 0.12, 0.1)
		s.light_energy = 0.0
		s.spot_range = 22.0
		s.spot_angle = 22.0
		s.shadow_enabled = false
		s.rotation.y = PI * k
		s.rotation.x = -0.12
		_head.add_child(s)
		_spots.append(s)
	if siren:
		_siren = AudioStreamPlayer3D.new()
		var path := "res://assets/audio/siren.wav"
		if ResourceLoader.exists(path):
			var w: AudioStreamWAV = (load(path) as AudioStreamWAV).duplicate()
			w.loop_mode = AudioStreamWAV.LOOP_FORWARD
			w.loop_begin = 0
			w.loop_end = w.data.size() / 2
			_siren.stream = w
		_siren.volume_db = -18.0  # owner: turn the siren down; a distant alarm, not a foreground sound
		_siren.unit_size = 8.0
		_siren.max_distance = 140.0
		add_child(_siren)
	if on_at_start:
		alarm_on()


func alarm_on() -> void:
	_on = true
	_lamp_mat.albedo_color = Color(2.2, 0.25, 0.2)
	for s in _spots:
		s.light_energy = 3.0
	if _siren and _siren.stream and not _siren.playing and DisplayServer.get_name() != "headless":
		_siren.play()


func alarm_off() -> void:
	_on = false
	_lamp_mat.albedo_color = Color(0.25, 0.04, 0.04)
	for s in _spots:
		s.light_energy = 0.0
	if _siren:
		_siren.stop()


func _process(dt: float) -> void:
	if _on:
		_head.rotate_y(spin * dt)
