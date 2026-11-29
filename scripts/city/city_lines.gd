class_name CityLines
extends Node3D
## Cables, power lines and pipe runs, generated to fit any span (owner: "pipes and power lines
## and stuff like that"). All cables share one mesh and all pipes of a colour share one, so a
## city strung with hundreds of lines is still a handful of draw calls. Visual only.
##
## cables: [{a: Vector3, b: Vector3, sag: float (m at mid-span), r: float, n: int (parallel
##           strands), spread: Vector3 (offset between strands)}]
## pipes:  [{pts: [Vector3...], r: float, color: Color, brackets: float (spacing m, 0 = none)}]

@export var cables: Array = []
@export var pipes: Array = []

const SIDES := 6


const CELL := 96.0     ## m: a big city's pipes are drawn per cell this size (so they cull)
const CELL_MIN := 40   ## pipes: more than this and they're split by cell


static func _tube(st: SurfaceTool, path: PackedVector3Array, r: float) -> void:
	var rings: Array[PackedVector3Array] = []
	for i in path.size():
		var t := (path[mini(i + 1, path.size() - 1)] - path[maxi(i - 1, 0)]).normalized()
		var side := t.cross(Vector3.UP)
		if side.length() < 0.01:
			side = t.cross(Vector3.RIGHT)
		side = side.normalized()
		var up := side.cross(t).normalized()
		var ring := PackedVector3Array()
		for k in SIDES:
			var a := TAU * k / SIDES
			ring.append(path[i] + (side * cos(a) + up * sin(a)) * r)
		rings.append(ring)
	for i in path.size() - 1:
		for k in SIDES:
			var k2 := (k + 1) % SIDES
			var p00 := rings[i][k]
			var p01 := rings[i][k2]
			var p10 := rings[i + 1][k]
			var p11 := rings[i + 1][k2]
			var n0 := (p00 - path[i]).normalized()
			var n1 := (p01 - path[i]).normalized()
			for v in [[p00, n0], [p10, n0], [p11, n1], [p00, n0], [p11, n1], [p01, n1]]:
				st.set_normal(v[1])
				st.add_vertex(v[0])


## A hanging cable from a to b: a parabola dropping `sag` metres at mid-span.
static func catenary(a: Vector3, b: Vector3, sag: float, segs := 16) -> PackedVector3Array:
	var pts := PackedVector3Array()
	for i in segs + 1:
		var t := float(i) / segs
		pts.append(a.lerp(b, t) + Vector3.DOWN * sag * 4.0 * t * (1.0 - t))
	return pts


func _ready() -> void:
	if not cables.is_empty():
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		for c in cables:
			var n: int = int(c.get("n", 1))
			var spread: Vector3 = c.get("spread", Vector3(0, 0, 0.4))
			for k in n:
				var off: Vector3 = spread * (k - (n - 1) * 0.5)
				var span: float = (c["a"] as Vector3).distance_to(c["b"])
				_tube(st, catenary(c["a"] + off, c["b"] + off, float(c.get("sag", span * 0.06)), clampi(int(span / 3.0), 8, 32)), float(c.get("r", 0.03)))
		var m := StandardMaterial3D.new()
		m.albedo_color = Color(0.02, 0.022, 0.028)
		m.roughness = 0.6
		_add(st.commit(), m)
	# One mesh per colour; with many pipes (a big city's), per colour and CELL cell (perf, web
	# 2026-11-21: a whole city's pipes as one mesh were all drawn wherever you looked).
	var groups := {}
	var mats := {}
	for p in pipes:
		var col: Color = p.get("color", Color(0.3, 0.32, 0.36))
		var key = col
		var pts0 = p["pts"]
		if pipes.size() > CELL_MIN and pts0.size() > 0:
			var p0: Vector3 = pts0[0]
			key = [col, floori(p0.x / CELL), floori(p0.z / CELL)]
		if not groups.has(key):
			var st2 := SurfaceTool.new()
			st2.begin(Mesh.PRIMITIVE_TRIANGLES)
			groups[key] = st2
		var stg: SurfaceTool = groups[key]
		var pts := PackedVector3Array(p["pts"])
		var r: float = float(p.get("r", 0.15))
		_tube(stg, _rounded(pts, r * 2.5), r)
		var every: float = float(p.get("brackets", 0.0))
		if every > 0.0:
			for i in pts.size() - 1:
				var seg := pts[i + 1] - pts[i]
				var count := int(seg.length() / every)
				for j in count:
					var c2 := pts[i] + seg * (float(j) + 0.5) / maxf(count, 1)
					var d := seg.normalized()
					_tube(stg, PackedVector3Array([c2 - d * 0.05, c2 + d * 0.05]), r * 1.25)  # a clamp collar
	for key in groups:
		var col: Color = key[0] if key is Array else key
		if not mats.has(col):
			var pm := StandardMaterial3D.new()
			pm.albedo_color = col
			pm.metallic = 0.4
			pm.roughness = 0.5
			mats[col] = pm
		_add((groups[key] as SurfaceTool).commit(), mats[col])


## Round each corner of a polyline with a short arc, so pipe runs bend instead of kinking.
static func _rounded(pts: PackedVector3Array, rad: float) -> PackedVector3Array:
	if pts.size() < 3:
		return pts
	var out := PackedVector3Array([pts[0]])
	for i in range(1, pts.size() - 1):
		var a := pts[i] + (pts[i - 1] - pts[i]).normalized() * minf(rad, (pts[i - 1] - pts[i]).length() * 0.45)
		var b := pts[i] + (pts[i + 1] - pts[i]).normalized() * minf(rad, (pts[i + 1] - pts[i]).length() * 0.45)
		for k in 7:
			var t := k / 6.0
			out.append(a.lerp(pts[i], t).lerp(pts[i].lerp(b, t), t))
	out.append(pts[pts.size() - 1])
	return out


func _add(mesh: Mesh, mat: Material) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
