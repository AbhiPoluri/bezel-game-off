class_name HiddenFaces
## Which faces of a city's common blocks can never be seen (owner 2026-11-22: "a lot of the
## environmental buildings' non-player faces can be removed or hidden from the renderer").
##
## A face is hidden when, for certain, no camera can see its front:
##   * buried: the slab just in front of it lies inside another common block (a block resting
##     on one, a ledge against a facade, a tower made of stacked boxes), or
##   * behind every eye: its plane faces away from everywhere a player can be. The eyes are every
##     block's top (+ a jump) and the ground under the lowest; a face is only dropped if all of
##     them sit behind its plane by more than REACH (so an edge building's outer wall stays while
##     you can fall past it, and a bottom stays while anyone can stand under it).
## Blocks turned about Y only (every district's grid has its own yaw) are boxes in their own frame:
## the tests run in that frame. A block pitched or rolled is never hidden and never hides.
## Common blocks only: gear-band blocks come and go with the gear, so they never hide anything.
## The mask goes to the surface shader through the MultiMesh custom data (world_surface.gdshaderinc
## collapses a hidden face to a point: no pixels, no shadow); window quads on buried spots and
## behind every eye are skipped (windows_ok). Collision is untouched.

const EPS := 0.06  ## m in front of a face that must be solid for it to count as buried
const REACH := 30.0  ## m: an eye that far behind a face's plane can't see it, even falling past
const EYE := 4.5  ## m above a top a camera can reach (eye height plus a jump)
const CELL := 8.0  ## m, the occluder grid (small: few candidates per face)
## Face bits, in the unit box's own axes (the shader reads NORMAL in model space the same way).
const FACES := [Vector3.RIGHT, Vector3.LEFT, Vector3.UP, Vector3.DOWN, Vector3.BACK, Vector3.FORWARD]

var _c := PackedVector3Array()  ## occluder centres
var _inv: Array[Basis] = []  ## world -> the occluder's own frame (its yaw undone)
var _h := PackedVector3Array()  ## half sizes
var _box: Array[AABB] = []  ## each occluder's world box (a quick reject before the exact test)
var _grid := {}  ## Vector2i -> PackedInt32Array of occluder indices
var _lo := Vector3.INF  ## the eyes' extent: a face is behind every eye if its plane is past it
var _hi := -Vector3.INF
var hidden_faces := 0
var hidden_windows := 0


## occluders: the common blocks (MapData pieces with "pos", "size", "rot"); eyes_from: every piece
## a player can stand on (common and band blocks).
func _init(occluders: Array, eyes_from: Array) -> void:
	for p in occluders:
		var bs: Variant = _basis(p)
		if bs == null:
			continue
		var c := MapData.v3(p.get("pos"))
		var h := MapData.v3(MapData.get_v(p, "size", [1, 1, 1])) * 0.5
		var i := _c.size()
		_c.append(c)
		_inv.append((bs as Basis).inverse())
		_h.append(h)
		var r := Vector2(absf((bs as Basis).x.x) * h.x + absf((bs as Basis).z.x) * h.z, absf((bs as Basis).x.z) * h.x + absf((bs as Basis).z.z) * h.z)
		_box.append(AABB(Vector3(c.x - r.x, c.y - h.y, c.z - r.y), Vector3(r.x, h.y, r.y) * 2.0).grow(0.003))
		for gx in range(floori((c.x - r.x) / CELL), floori((c.x + r.x) / CELL) + 1):
			for gz in range(floori((c.z - r.y) / CELL), floori((c.z + r.y) / CELL) + 1):
				var k := Vector2i(gx, gz)
				var arr: PackedInt32Array = _grid.get(k, PackedInt32Array())
				arr.append(i)  # (a packed array is a value: put it back)
				_grid[k] = arr
	var min_top := INF
	for p in eyes_from:
		var pos := MapData.v3(p.get("pos"))
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		var top := pos.y + sz.y * 0.5
		min_top = minf(min_top, top)
		var r := maxf(sz.x, sz.z) * 0.5  # (rotated or not, the top's reach)
		_lo = _lo.min(Vector3(pos.x - r, top, pos.z - r))
		_hi = _hi.max(Vector3(pos.x + r, top + EYE, pos.z + r))
	if min_top < INF:
		_lo.y = minf(_lo.y, min_top - 2.0)  # (a fall below the lowest top, before the reset)


## A block's frame if it is only turned about Y (else null: never hidden, never hides).
static func _basis(p: Dictionary) -> Variant:
	var rd := MapData.v3(p.get("rot"))
	if absf(rd.x) > 0.01 or absf(rd.z) > 0.01:
		return null
	return Basis.IDENTITY if rd.y == 0.0 else Basis(Vector3.UP, deg_to_rad(rd.y))


func _inside(i: int, v: Vector3, slack: float) -> bool:
	var l: Vector3 = _inv[i] * (v - _c[i])
	var h: Vector3 = _h[i]
	return absf(l.x) <= h.x + slack and absf(l.y) <= h.y + slack and absf(l.z) <= h.z + slack


## Are all these points (a thin slab's corners) inside one common block (a hair of slack)?
func _buried(pts: PackedVector3Array, at: Vector3) -> bool:
	var cell: PackedInt32Array = _grid.get(Vector2i(floori(at.x / CELL), floori(at.z / CELL)), PackedInt32Array())
	if cell.is_empty():
		return false
	var q := AABB(pts[0], Vector3.ZERO)
	for v in pts:
		q = q.expand(v)
	for i in cell:
		if not _box[i].encloses(q):
			continue
		var all := true
		for v in pts:
			if not _inside(i, v, 0.002):
				all = false
				break
		if all:
			return true
	return false


func _point_buried(v: Vector3) -> bool:
	var cell: PackedInt32Array = _grid.get(Vector2i(floori(v.x / CELL), floori(v.z / CELL)), PackedInt32Array())
	for i in cell:
		if _box[i].has_point(v) and _inside(i, v, 0.0):
			return true
	return false


## The plane through `at` facing `n` has every eye behind it by more than REACH.
func _behind_eyes(at: Vector3, n: Vector3) -> bool:
	# (the eyes fill a box; the one most in front of the plane is a corner of it)
	var best := Vector3(_hi.x if n.x > 0.0 else _lo.x, _hi.y if n.y > 0.0 else _lo.y, _hi.z if n.z > 0.0 else _lo.z)
	return (best - at).dot(n) < -REACH


## The six-bit mask of a block's hidden faces, in its own axes (0 if it is pitched or rolled).
func mask(p: Dictionary) -> int:
	var bs: Variant = _basis(p)
	if bs == null or _c.is_empty():
		return 0
	var c := MapData.v3(p.get("pos"))
	var h := MapData.v3(MapData.get_v(p, "size", [1, 1, 1])) * 0.5
	var m := 0
	for f in 6:
		var n: Vector3 = FACES[f]
		var ax := 0 if n.x != 0.0 else (1 if n.y != 0.0 else 2)
		# the slab just in front of the face, in the block's frame, then its corners in the world
		var lo := -h
		var hi := h
		if n[ax] > 0.0:
			lo[ax] = h[ax] + 0.001
			hi[ax] = h[ax] + EPS
		else:
			hi[ax] = -h[ax] - 0.001
			lo[ax] = -h[ax] - EPS
		var pts := PackedVector3Array()
		for k in 8:
			var l := Vector3(hi.x if k & 1 else lo.x, hi.y if k & 2 else lo.y, hi.z if k & 4 else lo.z)
			pts.append(c + (bs as Basis) * l)
		var at := c + (bs as Basis) * (n * h)
		if _buried(pts, at) or _behind_eyes(at, (bs as Basis) * n):
			m |= 1 << f
	if m:
		hidden_faces += _bits(m)
	return m


## Should a window quad (centre `o`, facing `n`, half extents `hx`, `hy`) be drawn? Not if one
## common block holds the whole quad just in front of it, or every eye is behind its plane.
func window_ok(o: Vector3, n: Vector3, hx: Vector3, hy: Vector3) -> bool:
	if _c.is_empty():
		return true
	var f := n * 0.12
	var pts := PackedVector3Array([o + f - hx - hy, o + f + hx - hy, o + f + hx + hy, o + f - hx + hy])
	if _buried(pts, o + f) or _behind_eyes(o, n):
		hidden_windows += 1
		return false
	return true


## window_ok for every quad of a window cell's pieces, resumable: st holds where it got to
## ({"pi", "keep"}); stops once deadline_us passes. True when the whole list is done; st["keep"]
## then has a byte per quad in MapBuilder.windows_node's order (that function's geometry).
func window_keep(list: Array, st: Dictionary, deadline_us: int) -> bool:
	var keep: PackedByteArray = st.get("keep", PackedByteArray())
	var pi := int(st.get("pi", 0))
	while pi < list.size():
		if Time.get_ticks_usec() > deadline_us:
			st["pi"] = pi
			st["keep"] = keep
			return false
		var p: Dictionary = list[pi]
		pi += 1
		var c := MapData.v3(MapData.get_v(p, "pos"))
		var sz = MapData.get_v(p, "size", [4.0, 4.0])
		var cell = MapData.get_v(p, "cell", [1.8, 3.0])
		var win = MapData.get_v(p, "win", [0.7, 1.3])
		var b := Basis.from_euler(MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])) * (PI / 180.0))
		var ax := b * Vector3.RIGHT
		var nz := b * Vector3.BACK
		var cw := float(cell[0])
		var ch := float(cell[1])
		var cols := maxi(1, int(float(sz[0]) / cw))
		var rows := maxi(1, int(float(sz[1]) / ch))
		var x0 := -float(cols - 1) * cw * 0.5
		var y0 := -float(rows - 1) * ch * 0.5
		var base_o := c + nz * 0.03
		var hx := ax * (float(win[0]) * 0.5)
		var hy := Vector3.UP * (float(win[1]) * 0.5)
		for r in rows:
			var row_o := base_o + Vector3.UP * (y0 + r * ch)
			for k in cols:
				keep.append(1 if window_ok(row_o + ax * (x0 + k * cw), nz, hx, hy) else 0)
	st["pi"] = pi
	st["keep"] = keep
	return true


static func _bits(m: int) -> int:
	var k := 0
	while m:
		k += m & 1
		m >>= 1
	return k


## Does the masking over the first frames after a load instead of during it (in a browser the
## whole city's faces took ~1 s of the load): blocks start fully drawn (mask 0, nothing lost), then
## each frame, within BUDGET_MS, more of them get their hidden faces; then each window cell is
## rebuilt without its hidden quads. What it hides can't be seen, so nothing on screen changes.
class Job extends Node:
	const BUDGET_MS := 2.5
	var hf: HiddenFaces
	var blocks: Array = []  ## [MultiMesh, instance, piece, tone]
	var cells: Array = []  ## [MeshInstance3D, Array of window pieces, ShaderMaterial]
	var _bi := 0
	var _ci := 0
	var _wst := {}  ## the cell being judged (HiddenFaces.window_keep's state)

	func _process(_dt: float) -> void:
		var t0 := Time.get_ticks_usec()
		while _bi < blocks.size() and Time.get_ticks_usec() - t0 < BUDGET_MS * 1000.0:
			var e: Array = blocks[_bi]
			_bi += 1
			var m := hf.mask(e[2])
			if m:
				(e[0] as MultiMesh).set_instance_custom_data(e[1], Color(-1.0 - float(m), -1.0, -1.0, float(e[3])))
		if _bi < blocks.size():
			return
		if _ci < cells.size():
			# (each cell's quads are judged within the budget too, over as many frames as it
			# takes: a whole cell in one frame was 15-60 ms in a slow browser, for a second)
			var c: Array = cells[_ci]
			var mi := c[0] as MeshInstance3D
			if not is_instance_valid(mi):
				_ci += 1
				_wst = {}
				return
			if not hf.window_keep(c[1], _wst, t0 + int(BUDGET_MS * 1000.0)):
				return
			var keep: PackedByteArray = _wst["keep"]
			_ci += 1
			_wst = {}
			if keep.has(0):  # (nothing hidden: the mesh as built stays)
				var cc: Dictionary = c[3] if c.size() > 3 else {}
				mi.mesh = MapBuilder.windows_node(c[1], c[2], null, keep, cc).mesh
			return
		var lv := get_parent()
		if lv:
			lv.set_meta("hidden_faces", [hf.hidden_faces, hf.hidden_windows])
		print_verbose("HiddenFaces: %d block faces, %d window quads hidden" % [hf.hidden_faces, hf.hidden_windows])
		queue_free()
