class_name Arena
extends Node3D
## A plain test world built from StaticBody boxes (no CSG, so collision exists immediately).
## Set visible_meshes before building to also draw them (for captures).

var visible_meshes := false
var _mat: ShaderMaterial

func box(dim: int, center: Vector3, size: Vector3, rot_x := 0.0) -> StaticBody3D:
	var b := StaticBody3D.new()
	b.collision_layer = Dims.COMMON_LAYER_BIT if dim < 0 else Dims.layer_bit(dim)
	b.collision_mask = 0
	var cs := CollisionShape3D.new()
	var sh := BoxShape3D.new()
	sh.size = size
	cs.shape = sh
	b.add_child(cs)
	b.position = center
	b.rotation.x = rot_x
	add_child(b)
	if visible_meshes:
		if _mat == null:
			_mat = ShaderMaterial.new()
			_mat.shader = preload("res://shaders/world_grid.gdshader")
			_mat.set_shader_parameter("base_color", Color(0.42, 0.44, 0.47))
			_mat.set_shader_parameter("line_color", Color(0.24, 0.26, 0.3))
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = size
		mi.mesh = bm
		mi.material_override = _mat
		b.add_child(mi)
	return b


## Ramp whose top surface goes from (x, y0, z0) down to (x, y1, z1) heading -Z.
func ramp(dim: int, x: float, z0: float, y0: float, z1: float, y1: float, width := 8.0) -> float:
	var run := absf(z1 - z0)
	var drop := y0 - y1
	var theta := atan2(drop, run)
	var length := sqrt(run * run + drop * drop)
	var n := Vector3(0, cos(theta), -sin(theta))
	var mid := Vector3(x, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
	box(dim, mid - n * 0.5, Vector3(width, 1, length), -theta)
	return rad_to_deg(theta)


static func make(parent: Node) -> Array:
	var a := Arena.new()
	parent.add_child(a)
	var p: Player = load("res://scenes/player.tscn").instantiate()
	a.add_child(p)
	return [a, p]
