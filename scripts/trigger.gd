class_name Trigger
extends Node3D
## Axis-aligned box the level tests against the player's position every tick (pure maths,
## no physics callbacks, so it's deterministic). dim = -1 works in any dimension.

@export_enum("checkpoint", "key", "secret", "goal", "hint", "start") var kind := "checkpoint"  ## start: the run timer starts here (after an intro)
@export var message := ""  ## hint text shown once when you enter it
@export var size := Vector3(4, 3, 4)
@export_range(-1, 3) var dim := -1
@export var aim := Vector3.INF  ## tutorial tips: the world point the arrow points at (the obstacle)

var done := false
var _vis: Node3D


func _ready() -> void:
	_build_visual()


func contains(p: Vector3) -> bool:
	var local := p - global_position
	var h := size * 0.5
	return absf(local.x) <= h.x and local.y >= -0.2 and local.y <= size.y and absf(local.z) <= h.z


func active_for(d: int) -> bool:
	return dim < 0 or dim == d


func reset() -> void:
	done = false
	if _vis:
		_vis.visible = true


func mark_done() -> void:
	done = true
	if kind == "key" or kind == "secret":
		_vis.visible = false


func _build_visual() -> void:
	if kind == "hint" or kind == "start" or kind == "checkpoint":
		# Invisible. Checkpoints no longer save your place (owner: "no checkpoints anymore",
		# "makes it feel bad"): they only mark story beats; a death restarts the run.
		_vis = Node3D.new()
		add_child(_vis)
		return
	var c := Color(1, 1, 1) if dim < 0 else Tuning.band_color(dim)
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.emission_enabled = true
	m.emission = c
	m.emission_energy_multiplier = 1.5
	var mi := MeshInstance3D.new()
	match kind:
		"key":
			var mesh := PrismMesh.new()
			mesh.size = Vector3(0.5, 0.8, 0.5)
			mi.mesh = mesh
			mi.position.y = 1.2
		"secret":
			var mesh := BoxMesh.new()
			mesh.size = Vector3(0.4, 0.4, 0.4)
			mi.mesh = mesh
			mi.position.y = 1.0
		"goal":
			var mesh := TorusMesh.new()
			mesh.inner_radius = 2.2
			mesh.outer_radius = 2.6
			mi.mesh = mesh
			mi.rotation_degrees.x = 90
			mi.position.y = 2.6
			m.albedo_color = Color(1, 0.95, 0.8)
			m.emission = Color(1, 0.9, 0.7)
		_:
			var mesh := CylinderMesh.new()
			mesh.top_radius = 0.5
			mesh.bottom_radius = 0.5
			mesh.height = 0.06
			mi.mesh = mesh
			mi.position.y = 0.03
			m.albedo_color = Color(0.8, 0.9, 1.0, 0.6)
	mi.material_override = m
	add_child(mi)
	_vis = mi


func _process(delta: float) -> void:
	if kind == "key" or kind == "secret":
		if not _vis is MeshInstance3D:
			return
		_vis.rotation.y += delta * 2.0
		_vis.position.y = (1.2 if kind == "key" else 1.0) + sin(Time.get_ticks_msec() * 0.003) * 0.12
		# Dim it when you're in the wrong dimension to collect it.
		_vis.transparency = 0.0 if active_for(Dims.dim()) else 0.7
