class_name TempoLane
extends Node3D
## A Cadence tempo lane (docs/SHIFT_DESIGN.md, "green wave"): a row of gates across the lane
## that open one after another, timed from when you cross the start line, for a courier running
## at `speed`. Run it at Drift's pace and you meet every gate open; slower and they've shut
## again by the time you get there. (Faster isn't possible: the generator also puts solid copies
## of the gates in Rush and Redline, the lane's licence is Drift.) Deterministic: driven by the
## player's tick, so a replay sees the same gates.

@export var start_z := 0.0  ## world z of the start line (the lane runs toward -z)
@export var gates_z: PackedFloat32Array = []  ## world z of each gate
@export var speed := 13.7  ## m/s the lights are timed for
@export var window := 1.2  ## s each gate stays open around the moment you'd reach it
@export var width := 10.0
@export var height := 6.0
@export var floor_y := 0.0

var t0 := -1  ## run tick you crossed the start line, -1 = not running the lane
var _bodies: Array[StaticBody3D] = []
var _lights: Array[StandardMaterial3D] = []
var _open: Array[bool] = []
var _level: Node
var _prev_z := INF

const OPEN := Color(0.35, 1.0, 0.55)
const SHUT := Color(1.0, 0.25, 0.2)


func _ready() -> void:
	for z in gates_z:
		var body := StaticBody3D.new()
		body.position = Vector3(0, floor_y + height * 0.5, z) - global_position
		var cs := CollisionShape3D.new()
		var shape := BoxShape3D.new()
		shape.size = Vector3(width, height, 0.4)
		cs.shape = shape
		body.add_child(cs)
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(width, height, 0.12)
		mi.mesh = bm
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mi.material_override = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		body.add_child(mi)
		# A light bar over the gate, readable from down the lane.
		var bar := MeshInstance3D.new()
		var bb := BoxMesh.new()
		bb.size = Vector3(width, 0.25, 0.3)
		bar.mesh = bb
		bar.position = Vector3(0, height * 0.5 + 0.2, 0)
		bar.material_override = m
		body.add_child(bar)
		add_child(body)
		_bodies.append(body)
		_lights.append(m)
		_open.append(true)
		_set_open(_bodies.size() - 1, false)
	_level = get_parent()
	_hook_player.call_deferred()  # the level finds its player in its own _ready, after ours


func _hook_player() -> void:
	var p: Node = _level.get("player") if _level else null
	if p and not p.ticked.is_connected(_on_tick):
		p.ticked.connect(_on_tick)


func _on_tick(p: Node) -> void:
	var z: float = p.global_position.z
	var now: int = int(_level.get("run_ticks"))
	if z > start_z + 1.0 or (t0 >= 0 and now < t0):
		t0 = -1  # behind the line (or the level restarted): the lane resets
	if _prev_z > start_z and z <= start_z and z > start_z - 3.0:
		t0 = now
	_prev_z = z
	for i in _bodies.size():
		var want := false
		if t0 >= 0:
			var t := float(now - t0) / float(Engine.physics_ticks_per_second)
			var due := (start_z - gates_z[i]) / speed
			want = absf(t - due) <= window * 0.5
		if not want and _open[i] and absf(z - gates_z[i]) < 0.8:
			want = true  # never shut a gate on someone standing in it
		if want != _open[i]:
			_set_open(i, want)


func _set_open(i: int, open: bool) -> void:
	_open[i] = open
	_bodies[i].collision_layer = 0 if open else Dims.COMMON_LAYER_BIT
	var c := OPEN if open else SHUT
	c.a = 0.18 if open else 0.55
	_lights[i].albedo_color = c


func is_open(i: int) -> bool:
	return _open[i]
