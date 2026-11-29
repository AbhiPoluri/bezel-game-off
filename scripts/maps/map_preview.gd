class_name MapPreview
extends Node3D
## The map editor's view of a map: every piece drawn plainly and every gear at once (band
## blocks in their colours, see-through), carved rooms as glass volumes with solid floors,
## triggers as labelled boxes, train lines as coloured paths with their points. Each piece also
## gets a pick body on PICK_LAYER so the editor can click it. Rebuilt per piece on change.

const PICK_LAYER := 1 << 19
const BAND_COL := [Color("#cfd2d6"), Color("#7ee8dc"), Color("#ffd21f"), Color("#8f55ff"), Color("#e01a2b")]  ## band + 1
const TRIG_COL := {"checkpoint": Color(0.3, 0.9, 1.0), "goal": Color(0.3, 1.0, 0.45), "hint": Color(1, 1, 1),
	"secret": Color(1.0, 0.25, 0.3), "start": Color(1.0, 0.6, 0.2), "key": Color(1.0, 0.85, 0.2)}

var nodes := {}  ## piece id -> Node3D
var view_band := -2  ## -2: every gear at full strength; 0..3: that gear solid, the others faint
var _mats := {}
var _prop_scenes := {}


func clear() -> void:
	for k in nodes:
		(nodes[k] as Node).queue_free()
	nodes.clear()


func rebuild(map: Dictionary) -> void:
	clear()
	for p in map.get("pieces", []):
		update_piece(p)


func remove_piece(id: String) -> void:
	if nodes.has(id):
		(nodes[id] as Node).queue_free()
		nodes.erase(id)


func update_piece(p: Dictionary) -> void:
	var id := String(p.get("id", ""))
	remove_piece(id)
	var root := Node3D.new()
	root.name = "piece_" + id
	root.set_meta("pid", id)
	add_child(root)
	nodes[id] = root
	var kind := String(p.get("kind", ""))
	var pos := MapData.v3(p.get("pos"))
	var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	match kind:
		"block":
			var band := int(MapData.get_v(p, "band", -1))
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			root.rotation_degrees = rot
			_box(root, size, _band_mat(band))
			_pick_box(root, Vector3.ZERO, size)
		"sweep", "extrude", "cyl", "loft":
			root.position = pos
			root.rotation_degrees = rot
			var sh := MapBuilder.shape_node(p, true)
			sh.material_override = _band_mat(int(MapData.get_v(p, "band", -1)))
			root.add_child(sh)
			var bb := _shape_bounds(p)
			_pick_box(root, bb.get_center(), bb.size)
		"carve":
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			root.rotation_degrees = rot
			_box(root, size, _mat("carve", Color(0.35, 0.6, 1.0, 0.07), true, true))
			_wire(root, size, Color(0.45, 0.7, 1.0, 0.8))
			var floor_size := Vector3(size.x, 0.06, size.z)
			_box(root, floor_size, _mat("carve_floor", Color(0.16, 0.18, 0.22), false), Vector3(0, -size.y * 0.5 + 0.03, 0))
			_pick_box(root, Vector3(0, -size.y * 0.5 + 0.05, 0), Vector3(size.x, 0.1, size.z))
		"prop":
			root.position = pos
			root.rotation_degrees = rot
			var pname := String(MapData.get_v(p, "prop", "container"))
			if not _prop_scenes.has(pname):
				var path := "res://assets/props/city/%s.glb" % pname
				_prop_scenes[pname] = load(path) if ResourceLoader.exists(path) else null
			var sc: PackedScene = _prop_scenes[pname]
			var bb := AABB(Vector3(-0.5, 0, -0.5), Vector3.ONE)
			if sc:
				var inst: Node3D = sc.instantiate()
				inst.scale = Vector3.ONE * float(MapData.get_v(p, "scale", 1.0))
				root.add_child(inst)
				bb = _aabb_of(inst)
			_pick_box(root, bb.get_center(), bb.size.max(Vector3.ONE * 0.3))
		"lamp":
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			root.rotation_degrees = rot
			var c := MapData.color(MapData.get_v(p, "color"))
			_box(root, size, _mat("lamp_%s" % c.to_html(), c * 1.6, false, false, true))
			if float(MapData.get_v(p, "light", 0.0)) > 0.0:
				_label(root, "light", Vector3(0, -0.4, 0), c)
			_pick_box(root, Vector3.ZERO, size.max(Vector3.ONE * 0.4))
		"hazard":
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			root.rotation_degrees = rot
			_box(root, size, _mat("hazard", Color(1.0, 0.8, 0.1), false, false, true))
			_pick_box(root, Vector3.ZERO, size.max(Vector3.ONE * 0.3))
		"pipe":
			root.position = pos
			var pts: Array = MapData.get_v(p, "pts", [])
			var r := float(MapData.get_v(p, "r", 0.15))
			for i in range(1, pts.size()):
				_segment(root, MapData.v3(pts[i - 1]), MapData.v3(pts[i]), maxf(r, 0.05), MapData.color(MapData.get_v(p, "color")))
			for q in pts:
				_pick_box(root, MapData.v3(q), Vector3.ONE * 0.6)
		"trigger":
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			var tk := String(MapData.get_v(p, "trigger", "checkpoint"))
			var c: Color = TRIG_COL.get(tk, Color.WHITE)
			_box(root, size, _mat("trig_" + tk, Color(c, 0.12), true, true), Vector3(0, size.y * 0.5, 0))
			_wire(root, size, Color(c, 0.9), Vector3(0, size.y * 0.5, 0))
			var nm := String(MapData.get_v(p, "name", ""))
			_label(root, tk.to_upper() + ("  " + nm if nm != "" else ""), Vector3(0, size.y + 0.4, 0), c)
			_pick_box(root, Vector3(0, size.y * 0.5, 0), size)
			var aim = MapData.get_v(p, "aim", null)
			if aim is Array:
				_segment(root, Vector3(0, size.y * 0.5, 0), MapData.v3(aim) - pos, 0.04, c)
		"train":
			root.position = pos
			var band := int(MapData.get_v(p, "band", -1))
			var c: Color = BAND_COL[band + 1] if band >= 0 else Color(1, 1, 1)
			var path: Array = MapData.get_v(p, "path", [])
			_polyline(root, path, c, 0.12)
			for br in MapData.get_v(p, "branches", []):
				_polyline(root, br, c.lerp(Color.WHITE, 0.3), 0.09)
			if path.size() > 0:
				_label(root, ("%s LINE" % MapData.BANDS[band + 1].to_upper() if band >= 0 else "LINE (ANY GEAR)") + "  →", MapData.v3(path[0]) + Vector3(0, 3.6, 0), c)
				var car := MeshInstance3D.new()
				var bm := BoxMesh.new()
				var bore := float(MapData.get_v(p, "bore", 3.2))
				bm.size = Vector3(bore, 3.2, 16.0)
				car.mesh = bm
				car.material_override = _mat("car_%d" % band, Color(c, 0.25), true, true)
				root.add_child(car)
				if path.size() > 1:
					var a := MapData.v3(path[0])
					var b := MapData.v3(path[1])
					var dir := (b - a)
					dir.y = 0.0
					if dir.length() > 0.01:
						car.basis = Basis.looking_at(-dir.normalized())
						car.position = a + dir.normalized() * 8.0 + Vector3(0, 1.6, 0)
			for dpos in MapData.get_v(p, "doors", []):
				_box(root, Vector3(4.2, 4.6, 0.4), _mat("door", Color(0.8, 0.5, 0.2, 0.5), true), MapData.v3(dpos) + Vector3(0, 2.3, 0))
			for s in MapData.get_v(p, "signals", []):
				_box(root, Vector3(0.25, 0.45, 0.25), _mat("signal", Color(0.3, 1.0, 0.5), false, false, true), MapData.v3(s))
			for q in path:
				_pick_box(root, MapData.v3(q), Vector3(1.2, 1.2, 1.2))
		"track":
			root.position = pos
			_polyline(root, MapData.get_v(p, "pts", []), Color(0.55, 0.5, 0.42), 0.18)
			for q in MapData.get_v(p, "pts", []):
				_pick_box(root, MapData.v3(q), Vector3(1.6, 0.4, 1.6))
		"water":
			var size := MapData.v3(MapData.get_v(p, "size"))
			root.position = pos
			_box(root, size, _mat("water", Color(0.15, 0.4, 0.6, 0.35), true, true), Vector3(0, size.y * 0.5, 0))
			_label(root, "WATER", Vector3(0, size.y + 0.4, 0), Color(0.5, 0.8, 1.0))
			_pick_box(root, Vector3(0, size.y * 0.5, 0), size.max(Vector3.ONE * 0.3))
		"shutter":
			var w := float(MapData.get_v(p, "width", 6.0))
			var h := float(MapData.get_v(p, "height", 4.5))
			root.position = pos
			root.rotation_degrees = rot
			_box(root, Vector3(w, h, 0.25), _mat("shutter", Color(0.5, 0.52, 0.55, 0.6), true), Vector3(0, h * 0.5, 0))
			_label(root, "SHUTTER (%s)" % String(MapData.get_v(p, "role", "alarm")), Vector3(0, h + 0.4, 0), Color(1, 0.6, 0.3))
			_pick_box(root, Vector3(0, h * 0.5, 0), Vector3(w, h, 0.4))
		"depot":
			var inside := MapData.v3(MapData.get_v(p, "inside"))
			root.position = pos
			root.rotation_degrees = rot
			_wire(root, inside, Color(0.9, 0.9, 0.95), Vector3(0, inside.y * 0.5, 0))
			_label(root, "DEPOT %d" % int(MapData.get_v(p, "number", 12)), Vector3(0, inside.y + 0.5, 0), Color(0.9, 0.9, 0.95))
			_pick_box(root, Vector3(0, inside.y * 0.5, 0), inside)
	_apply_view(root, p)


## Dim every gear but the one being looked at (number keys in the editor).
func set_view_band(b: int, map: Dictionary) -> void:
	view_band = b
	for p in map.get("pieces", []):
		var id := String(p.get("id", ""))
		if nodes.has(id):
			_apply_view(nodes[id], p)


func _apply_view(root: Node3D, p: Dictionary) -> void:
	if String(p.get("kind", "")) != "block":
		return
	var band := int(MapData.get_v(p, "band", -1))
	var faint := view_band >= 0 and band >= 0 and band != view_band
	for c in root.get_children():
		if c is MeshInstance3D:
			(c as MeshInstance3D).transparency = 0.85 if faint else 0.0


## A rough local box round a sweep, extrusion or cylinder (for picking it in the editor).
static func _shape_bounds(p: Dictionary) -> AABB:
	var kind := String(p.get("kind", ""))
	if kind == "cyl":
		var r := float(MapData.get_v(p, "radius", 1.5))
		var h := float(MapData.get_v(p, "height", 1.0))
		return AABB(Vector3(-r, -h * 0.5, -r), Vector3(r * 2.0, h, r * 2.0))
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for q in MapData.get_v(p, "profile", [[-1.0, 0.0], [1.0, -1.0]]):
		lo = Vector2(minf(lo.x, float(q[0])), minf(lo.y, float(q[1])))
		hi = Vector2(maxf(hi.x, float(q[0])), maxf(hi.y, float(q[1])))
	if kind == "extrude":
		var d := float(MapData.get_v(p, "depth", 2.0))
		return AABB(Vector3(lo.x, lo.y, -d), Vector3(hi.x - lo.x, hi.y - lo.y, d))
	if kind == "loft":
		var wmax := 2.0
		var hmax := 1.0
		var ws = MapData.get_v(p, "w", 2.0)
		var hs = MapData.get_v(p, "h", 1.0)
		for v in (ws if ws is Array else [ws]):
			wmax = maxf(wmax, float(v))
		for v in (hs if hs is Array else [hs]):
			hmax = maxf(hmax, float(v))
		lo = Vector2(-wmax * 0.5, -hmax)
		hi = Vector2(wmax * 0.5, 0.0)
	var box := AABB()
	var first := true
	for q in MapData.get_v(p, "pts", [[0.0, 0.0, 0.0]]):
		var v := MapData.v3(q)
		box = AABB(v, Vector3.ZERO) if first else box.expand(v)
		first = false
	return box.grow(maxf(hi.x - lo.x, hi.y - lo.y) * 0.5 + 0.2)


# ---- Drawing helpers ---------------------------------------------------------------------------

func _band_mat(band: int) -> Material:
	var c: Color = BAND_COL[clampi(band, -1, 3) + 1]
	if band < 0:
		return _mat("common", c, false)
	return _mat("band_%d" % band, Color(c, 0.62), true, false, false, c * 0.25)


func _mat(key: String, c: Color, transparent := false, no_cull := false, unshaded := false, emit := Color.BLACK) -> Material:
	if _mats.has(key):
		return _mats[key]
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.roughness = 0.9
	if transparent:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		m.depth_draw_mode = BaseMaterial3D.DEPTH_DRAW_DISABLED
	if no_cull:
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
	if unshaded:
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	if emit != Color.BLACK:
		m.emission_enabled = true
		m.emission = emit
	_mats[key] = m
	return m


func _box(root: Node3D, size: Vector3, mat: Material, at := Vector3.ZERO) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = mat
	mi.position = at
	root.add_child(mi)
	return mi


func _wire(root: Node3D, size: Vector3, c: Color, at := Vector3.ZERO) -> void:
	var im := ImmediateMesh.new()
	var h := size * 0.5
	var cs := []
	for sx in [-1, 1]:
		for sy in [-1, 1]:
			for sz in [-1, 1]:
				cs.append(Vector3(sx * h.x, sy * h.y, sz * h.z))
	im.surface_begin(Mesh.PRIMITIVE_LINES)
	for i in 8:
		for j in range(i + 1, 8):
			var d: Vector3 = cs[i] - cs[j]
			var nz := int(absf(d.x) > 0.001) + int(absf(d.y) > 0.001) + int(absf(d.z) > 0.001)
			if nz == 1:
				im.surface_add_vertex(cs[i])
				im.surface_add_vertex(cs[j])
	im.surface_end()
	var mi := MeshInstance3D.new()
	mi.mesh = im
	mi.material_override = _mat("wire_%s" % c.to_html(), c, true, false, true)
	mi.position = at
	root.add_child(mi)


func _segment(root: Node3D, a: Vector3, b: Vector3, r: float, c: Color) -> void:
	var d := b - a
	if d.length() < 0.01:
		return
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = r
	cm.bottom_radius = r
	cm.height = d.length()
	cm.radial_segments = 8
	mi.mesh = cm
	mi.material_override = _mat("seg_%s" % c.to_html(), c, false, false, true)
	root.add_child(mi)
	mi.position = (a + b) * 0.5
	var up := d.normalized()
	var side := up.cross(Vector3.FORWARD if absf(up.dot(Vector3.FORWARD)) < 0.9 else Vector3.RIGHT).normalized()
	mi.basis = Basis(side, up, side.cross(up)).orthonormalized()


func _polyline(root: Node3D, pts: Array, c: Color, r: float) -> void:
	for i in range(1, pts.size()):
		_segment(root, MapData.v3(pts[i - 1]) + Vector3(0, 0.15, 0), MapData.v3(pts[i]) + Vector3(0, 0.15, 0), r, c)


func _label(root: Node3D, text: String, at: Vector3, c: Color) -> void:
	var l := Label3D.new()
	l.text = text
	l.font = Fonts.ui(700)
	l.font_size = 48
	l.pixel_size = 0.012
	l.modulate = c
	l.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	l.no_depth_test = true
	l.outline_size = 8
	l.position = at
	root.add_child(l)


func _pick_box(root: Node3D, at: Vector3, size: Vector3) -> void:
	var body := StaticBody3D.new()
	body.collision_layer = PICK_LAYER
	body.collision_mask = 0
	body.set_meta("pid", root.get_meta("pid"))
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size.max(Vector3.ONE * 0.05)
	cs.shape = bs
	cs.position = at
	body.add_child(cs)
	root.add_child(body)


static func _aabb_of(n: Node3D) -> AABB:
	var out := AABB()
	var first := true
	for m in n.find_children("*", "MeshInstance3D", true, false):
		var mi := m as MeshInstance3D
		var bb := n.global_transform.affine_inverse() * mi.global_transform * mi.get_aabb() if n.is_inside_tree() else mi.transform * mi.get_aabb()
		out = bb if first else out.merge(bb)
		first = false
	return out if not first else AABB(Vector3(-0.5, 0, -0.5), Vector3.ONE)
