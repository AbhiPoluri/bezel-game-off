class_name WaterZone
extends Node3D
## Standing water (route 2's flooded bore): wading through it slows you to a walk, so the dry
## line (a Drift catwalk over it, held at Drift speed) is the fast one. Position is the box's
## floor centre; `depth` of water over it. The level applies the drag on its tick (deterministic).

@export var size := Vector3(6, 0.6, 20)  ## x/z extent; y = the water's depth
const WADE_SPEED := 5.5  ## m/s: the fastest you can push through it

var _surface: MeshInstance3D


func _ready() -> void:
	add_to_group("water")
	_surface = MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(size.x, size.z)
	_surface.mesh = pm
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/water.gdshader")
	_surface.material_override = m
	_surface.position.y = size.y
	add_child(_surface)


## Are these feet in the water?
func contains(feet: Vector3) -> bool:
	var l := feet - global_position
	return absf(l.x) <= size.x * 0.5 and absf(l.z) <= size.z * 0.5 and l.y >= -0.3 and l.y < size.y - 0.05


## Water drag, applied each tick to a player wading in it.
static func drag(p: Player, dt: float) -> void:
	var h := Vector3(p.velocity.x, 0, p.velocity.z)
	var sp := h.length()
	if sp > WADE_SPEED:
		var target := maxf(WADE_SPEED, sp - 22.0 * dt)  # brakes you hard but not instantly
		h = h * (target / sp)
		p.velocity.x = h.x
		p.velocity.z = h.z
