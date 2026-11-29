class_name EdgeScan
extends RefCounted
## Finds ugly edges on a built level's walkable surfaces, from above:
## - lips: a small step (3-50 cm) on what should be one smooth surface (slopes allowed for)
## - overlaps: two tops stacked a few cm apart (a floor poking through a floor)
## - stubs: a bit of a surface's outline sticking out, narrower than about 1.5 m
## - notches: a bite or V cut into a surface's outline, narrower than about 1.5 m
## The level's colliders are cast against on a grid (cell m) in every gear; each hit with a
## walkable normal is a "top". Tops in neighbouring cells within 0.5 m of each other form one
## surface; each surface's outline is opened and closed with a disk to find stubs and notches.

const LIP_MIN := 0.035  ## under 3.5 cm the feet and the eye don't find it
const LIP_MAX := 0.5
const OVERLAP_MAX := 0.5
const WALKABLE_NY := 0.6

var cell := 0.125
var radius_cells := 4  ## the disk (0.5 m): features narrower than about 1 m are flagged
var origin := Vector3.ZERO
var nx := 0
var nz := 0
var tops := []          ## per cell (i + j * nx): Array of [y, normal]
var issues := []        ## {kind, pos: Vector3, size: float, note}
var _space: PhysicsDirectSpaceState3D
var _mask := 0
const MIN_DEPTH := 0.3  ## a stub must stick out (a notch bite in) at least this far (as the 0.25 m grid sees it)


## Scans `space` inside `bounds` (world AABB) with each mask in `masks`.
func scan(space: PhysicsDirectSpaceState3D, bounds: AABB, masks: Array) -> Array:
	origin = bounds.position
	nx = int(ceil(bounds.size.x / cell))
	nz = int(ceil(bounds.size.z / cell))
	var top_y := bounds.end.y + 2.0
	var bottom_y := bounds.position.y - 2.0
	issues.clear()
	_space = space
	for mask in masks:
		_mask = int(mask)
		tops = []
		tops.resize(nx * nz)
		for j in nz:
			for i in nx:
				tops[i + j * nx] = _column(space, i, j, top_y, bottom_y, int(mask))
		_fill_pinholes()
		_find_overlaps()
		_find_lips()
		_find_outline_faults()
	_dedupe()
	return issues


## A ray landing exactly on a triangle's edge can slip through: a cell with no top where all four
## neighbours have one at the same height gets theirs.
func _fill_pinholes() -> void:
	for j in range(1, nz - 1):
		for i in range(1, nx - 1):
			var nb := [tops[i - 1 + j * nx], tops[i + 1 + j * nx], tops[i + (j - 1) * nx], tops[i + (j + 1) * nx]]
			for top in nb[0]:
				var y := float(top[0])
				var all_have := true
				for col in nb:
					var found := false
					for t2 in col:
						if absf(float(t2[0]) - y) < 0.05:
							found = true
					all_have = all_have and found
				var mine := false
				for t3 in tops[i + j * nx]:
					if absf(float(t3[0]) - y) < 0.05:
						mine = true
				if all_have and not mine:
					(tops[i + j * nx] as Array).append(top)
					(tops[i + j * nx] as Array).sort_custom(func(a, b): return a[0] > b[0])


func _cell_center(i: int, j: int) -> Vector3:
	return origin + Vector3((i + 0.5) * cell, 0.0, (j + 0.5) * cell)


func _column(space: PhysicsDirectSpaceState3D, i: int, j: int, top_y: float, bottom_y: float, mask: int) -> Array:
	var out := []
	var c := _cell_center(i, j)
	var y := top_y
	for _k in 12:
		var q := PhysicsRayQueryParameters3D.create(Vector3(c.x, y, c.z), Vector3(c.x, bottom_y, c.z), mask)
		q.hit_back_faces = false
		q.hit_from_inside = false
		var hit := space.intersect_ray(q)
		if hit.is_empty():
			break
		var p: Vector3 = hit["position"]
		var n: Vector3 = hit["normal"]
		if n.y >= WALKABLE_NY:
			out.append([p.y, n])
		y = p.y - 0.02
	return out


func _add(kind: String, pos: Vector3, size: float, note: String) -> void:
	issues.append({"kind": kind, "pos": pos, "size": size, "note": note})


func _find_overlaps() -> void:
	for j in nz:
		for i in nx:
			var col: Array = tops[i + j * nx]
			for k in range(1, col.size()):
				var gap := float(col[k - 1][0]) - float(col[k][0])
				if gap > 0.035 and gap < OVERLAP_MAX:  # (under 3.5 cm: a piece run on under another's top, hidden)
					var c := _cell_center(i, j)
					if _buried(Vector3(c.x, float(col[k][0]), c.z), float(col[k - 1][0])):
						continue
					_add("overlap", Vector3(c.x, float(col[k - 1][0]), c.z), gap, "%.2f m between two tops" % gap)


## Is the top at p inside the solid whose top is at y_above (hidden, not a visible overlap)? Cast
## up: inside a solid the first face met points up (its top, from inside); under an overhang it
## points down (its underside).
func _buried(p: Vector3, y_above: float) -> bool:
	# Front faces only: under an overhang the ray meets its underside; inside a solid it meets
	# nothing (the top above is a back face from here).
	var rq := PhysicsRayQueryParameters3D.create(p + Vector3(0, 0.005, 0), Vector3(p.x, y_above + 0.02, p.z), _mask)
	rq.hit_back_faces = false
	rq.hit_from_inside = false
	return _space.intersect_ray(rq).is_empty()


## The height a surface with normal n is expected to change by over (dx, dz).
func _slope_dy(n: Vector3, dx: float, dz: float) -> float:
	return -(n.x * dx + n.z * dz) / maxf(n.y, 0.2)


func _find_lips() -> void:
	for j in nz:
		for i in nx:
			for d in [[1, 0], [0, 1]]:
				var i2: int = i + d[0]
				var j2: int = j + d[1]
				if i2 >= nx or j2 >= nz:
					continue
				for a in tops[i + j * nx]:
					for b in tops[i2 + j2 * nx]:
						var dy := float(b[0]) - float(a[0])
						if absf(dy) > LIP_MAX + 0.2:
							continue
						var pred := 0.5 * (_slope_dy(a[1], d[0] * cell, d[1] * cell) + _slope_dy(b[1], d[0] * cell, d[1] * cell))
						var err := absf(dy - pred)
						# A lip: a jump the slopes don't explain, between two flattish surfaces.
						if err > LIP_MIN and absf(dy) > LIP_MIN and absf(dy) < LIP_MAX and (a[1] as Vector3).y > 0.9 and (b[1] as Vector3).y > 0.9:
							var c := _cell_center(i, j)
							# Only a real riser counts (a rounded edge sloping away isn't a lip): cast
							# across from the low side at half the step's height and hit a steep face.
							var lo_y := minf(a[0], b[0])
							var dir := Vector3(d[0], 0, d[1]) * (1.0 if float(b[0]) > float(a[0]) else -1.0)
							var low_c := c if float(b[0]) > float(a[0]) else c + Vector3(d[0], 0, d[1]) * cell
							var from := Vector3(low_c.x, lo_y + absf(dy) * 0.5, low_c.z)
							var rq := PhysicsRayQueryParameters3D.create(from - dir * cell * 0.5, from + dir * cell * 1.5, _mask)
							rq.hit_back_faces = false
							var rh := _space.intersect_ray(rq)
							if rh.is_empty() or absf((rh["normal"] as Vector3).y) > 0.5:
								continue
							_add("lip", Vector3(c.x + d[0] * cell * 0.5, maxf(a[0], b[0]), c.z + d[1] * cell * 0.5), absf(dy), "%.2f m step" % absf(dy))


## Surfaces: tops joined to neighbours within 0.5 m. Each gets a mask; opening removes stubs,
## closing fills notches.
func _find_outline_faults() -> void:
	# Label tops into surfaces (flood fill).
	var label := {}  # Vector3i(i, j, k) -> id
	var surfaces := []  # id -> Array of Vector3i
	for j in nz:
		for i in nx:
			var col: Array = tops[i + j * nx]
			for k in col.size():
				var key := Vector3i(i, j, k)
				if label.has(key):
					continue
				var id := surfaces.size()
				var members := []
				var stack := [key]
				label[key] = id
				while not stack.is_empty():
					var cur: Vector3i = stack.pop_back()
					members.append(cur)
					var y := float(tops[cur.x + cur.y * nx][cur.z][0])
					for d in [[1, 0], [-1, 0], [0, 1], [0, -1]]:
						var a: int = cur.x + d[0]
						var b: int = cur.y + d[1]
						if a < 0 or b < 0 or a >= nx or b >= nz:
							continue
						var ncol: Array = tops[a + b * nx]
						for kk in ncol.size():
							var nk := Vector3i(a, b, kk)
							if not label.has(nk) and absf(float(ncol[kk][0]) - y) < 0.5:
								label[nk] = id
								stack.append(nk)
				surfaces.append(members)
	for id in surfaces.size():
		var members: Array = surfaces[id]
		if members.size() < 40:
			continue
		var occ := {}
		var ys := {}
		for m in members:
			var c2 := Vector2i(m.x, m.y)
			occ[c2] = true
			ys[c2] = float(tops[m.x + m.y * nx][m.z][0])
		var opened := _dilate(_erode(occ))
		# Stubs: small clusters of the surface the opening removes.
		var removed := {}
		for c2 in occ:
			if not opened.has(c2):
				removed[c2] = true
		for cl in _clusters(removed):
			if OS.has_environment("EDGE_DEBUG"):
				print("  removed cluster %d cells depth %.2f" % [cl.size(), _depth(cl, opened, true)])
			if _depth(cl, opened, true) >= MIN_DEPTH:
				_report_cluster("stub", cl, ys, opened)
		# Notches: small clusters the closing adds, bitten into this surface only.
		var closed := _erode(_dilate(occ))
		var added := {}
		for c2 in closed:
			if not occ.has(c2) and not _other_surface_at(c2, id, label, ys):
				added[c2] = true
		if OS.has_environment("EDGE_DEBUG"):
			print("  surface %d: %d cells, closing adds %d" % [id, occ.size(), added.size()])
		for cl in _clusters(added):
			if _depth(cl, closed, false) >= MIN_DEPTH:
				_report_cluster("notch", cl, ys, occ)


## How far a cluster reaches: for a stub, its farthest cell from the opened surface (to_inside);
## for a notch, its deepest cell inside the closed outline (distance to the nearest outside cell).
func _depth(cl: Array, region: Dictionary, to_inside: bool) -> float:
	var best := 0.0
	var reach := radius_cells * 3
	for c2 in cl:
		var near := 1e9
		for dj in range(-reach, reach + 1):
			for di in range(-reach, reach + 1):
				var q: Vector2i = c2 + Vector2i(di, dj)
				var hit: bool = region.has(q) if to_inside else not region.has(q)
				if hit:
					near = minf(near, sqrt(float(di * di + dj * dj)))
		best = maxf(best, near * cell)
	return best


func _other_surface_at(c2: Vector2i, id: int, label: Dictionary, ys: Dictionary) -> bool:
	# A gap filled by another surface at about the same height isn't a notch in this one.
	var col: Array = tops[c2.x + c2.y * nx]
	for k in col.size():
		if int(label.get(Vector3i(c2.x, c2.y, k), -1)) != id:
			return true
	return false


func _report_cluster(kind: String, cl: Array, ys: Dictionary, keep: Dictionary) -> void:
	var area := cl.size() * cell * cell
	var lo := Vector2i(1 << 30, 1 << 30)
	var hi := Vector2i(-(1 << 30), -(1 << 30))
	var sum := Vector2.ZERO
	var ysum := 0.0
	var yn := 0
	for c2 in cl:
		lo = Vector2i(mini(lo.x, c2.x), mini(lo.y, c2.y))
		hi = Vector2i(maxi(hi.x, c2.x), maxi(hi.y, c2.y))
		sum += Vector2(c2)
		if ys.has(c2):
			ysum += float(ys[c2])
			yn += 1
	var extent := maxf(hi.x - lo.x + 1, hi.y - lo.y + 1) * cell
	if OS.has_environment("EDGE_DEBUG"):
		var mc := _cell_center(int(round(sum.x / cl.size())), int(round(sum.y / cl.size())))
		print("  cand %s at (%.1f, %.1f) area %.2f extent %.1f" % [kind, mc.x, mc.z, area, extent])
	# Real faults are small and touch the surface they belong to. Long thin strips (beams, rails)
	# and big shapes are design, not faults.
	# Under 0.2 m² (a 45 cm square) a stub or bite can't be seen at play distance (checked by eye
	# on The Slot, 2026-11-15; the owner's complaints were 0.5 m² and up).
	if area < 0.2 or area > 3.0 or extent > 2.6:
		return
	var touches := false
	for c2 in cl:
		for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
			if keep.has(c2 + d) and not cl.has(c2 + d):
				touches = true
	if not touches:
		return
	if yn == 0:  # a notch has no tops of its own: take the height of the surface round it
		for c2 in cl:
			for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
				if ys.has(c2 + d):
					ysum += float(ys[c2 + d])
					yn += 1
	var mid := sum / float(cl.size())
	var c := _cell_center(int(round(mid.x)), int(round(mid.y)))
	if kind == "stub" and yn > 0 and _ring_share(c, ysum / yn, 0.9) < 0.33:
		return  # a plain convex corner (a quarter of the ring around it is surface), not a stub
	_add(kind, Vector3(c.x, ysum / maxf(yn, 1), c.z), area, "%.2f m² over %.1f m" % [area, extent])


## The share of a ring (radius r m) round p that has a top within 0.3 m of y.
func _ring_share(p: Vector3, y: float, r: float) -> float:
	var hits := 0
	for k in 32:
		var a := TAU * float(k) / 32.0
		var q := p + Vector3(cos(a), 0, sin(a)) * r
		var i := int((q.x - origin.x) / cell)
		var j := int((q.z - origin.z) / cell)
		if i < 0 or j < 0 or i >= nx or j >= nz:
			continue
		for top in tops[i + j * nx]:
			if absf(float(top[0]) - y) < 0.3:
				hits += 1
				break
	return hits / 32.0


func _disk() -> Array:
	var out := []
	var r := radius_cells
	for dj in range(-r, r + 1):
		for di in range(-r, r + 1):
			if di * di + dj * dj <= r * r:
				out.append(Vector2i(di, dj))
	return out


func _erode(occ: Dictionary) -> Dictionary:
	var out := {}
	var disk := _disk()
	for c2 in occ:
		var ok := true
		for d in disk:
			if not occ.has(c2 + d):
				ok = false
				break
		if ok:
			out[c2] = true
	return out


func _dilate(occ: Dictionary) -> Dictionary:
	var out := {}
	var disk := _disk()
	for c2 in occ:
		for d in disk:
			out[c2 + d] = true
	return out


func _clusters(cells: Dictionary) -> Array:
	var seen := {}
	var out := []
	for c2 in cells:
		if seen.has(c2):
			continue
		var cl := []
		var stack := [c2]
		seen[c2] = true
		while not stack.is_empty():
			var cur: Vector2i = stack.pop_back()
			cl.append(cur)
			for d in [Vector2i(1, 0), Vector2i(-1, 0), Vector2i(0, 1), Vector2i(0, -1)]:
				var nb: Vector2i = cur + d
				if cells.has(nb) and not seen.has(nb):
					seen[nb] = true
					stack.append(nb)
		out.append(cl)
	return out


## Jogs: where a loft's end only half meets another surface (a catwalk's end poking out past the
## courtyard it starts in, two slabs meeting at an angle with a V bitten out between them). For
## each end of a loft and each side of a block's top, probe just past its two corners and middle:
## all three on a surface at that height = joined, none = a free edge, a mix = a jog.
func check_ends(pieces: Array, masks: Array) -> Array:
	var found := []
	for p in pieces:
		var kind := String(p.get("kind", ""))
		var band := int(p.get("band", -1))
		var mask := Dims.COMMON_LAYER_BIT if band < 0 else Dims.mask_for(band)
		for e in _piece_ends(p, kind):
			# e: [centre of the edge (top), outward direction, half width]
			var c: Vector3 = e[0]
			var out: Vector3 = e[1]
			var hw: float = e[2]
			if hw < 0.6:
				continue
			var side := out.cross(Vector3.UP).normalized()
			var cov := []
			for k in [-0.85, 0.0, 0.85]:
				cov.append(_top_at(c + side * hw * float(k) + out * 0.2, c.y, mask))
			var past_l := _top_at(c - side * (hw + 0.3) + out * 0.2, c.y, mask)
			var past_r := _top_at(c + side * (hw + 0.3) + out * 0.2, c.y, mask)
			# Fine: a free end, a fully joined end, a path leaving its middle, a path leaving flush
			# with one side (an L). Faults: the surface beyond covers one corner and runs on past it
			# (this end pokes out past what it joins, or something straddles its corner), or both
			# corners are covered but not the middle (a V bitten out between two pieces).
			var poke: bool = (cov[0] and not cov[2] and past_l) or (cov[2] and not cov[0] and past_r)
			var vee: bool = cov[0] and cov[2] and not cov[1] and hw < 3.0
			if poke or vee:
				found.append({"kind": "jog", "pos": c + out * 0.2, "size": hw * 2.0,
					"note": "%s %s: %s %s" % [kind, String(p.get("id", "")), "a V between pieces" if vee else "pokes out past what it joins", str(cov)]})
		pass
	issues.append_array(found)
	_dedupe()
	return found


func _top_at(q: Vector3, y: float, mask: int) -> bool:
	var rq := PhysicsRayQueryParameters3D.create(Vector3(q.x, y + 0.35, q.z), Vector3(q.x, y - 0.35, q.z), mask)
	rq.hit_back_faces = false
	var h := _space.intersect_ray(rq)
	return not h.is_empty() and (h["normal"] as Vector3).y > WALKABLE_NY


func _piece_ends(p: Dictionary, kind: String) -> Array:
	var out := []
	var pos := MapData.v3(p.get("pos"))
	if kind == "loft":
		var pts := []
		for q in MapData.get_v(p, "pts", []):
			pts.append(pos + MapData.v3(q))
		if pts.size() < 2:
			return out
		var ws = MapData.get_v(p, "w", 2.0)
		var w0 := float(ws[0]) if ws is Array else float(ws)
		var w1 := float(ws[ws.size() - 1]) if ws is Array else float(ws)
		var d0: Vector3 = (pts[0] - pts[1])
		var d1: Vector3 = (pts[pts.size() - 1] - pts[pts.size() - 2])
		d0.y = 0
		d1.y = 0
		out.append([pts[0], d0.normalized(), w0 * 0.5])
		out.append([pts[pts.size() - 1], d1.normalized(), w1 * 0.5])
	elif kind == "block_sides_off":  # (box sides are judged by the outline: a road leaving a pad at an angle is a corner, not a jog)
		var size := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		if absf(rot.x) > 1.0 or absf(rot.z) > 1.0 or size.y < 0.2:
			return out
		var b := Basis.from_euler(Vector3(0, deg_to_rad(rot.y), 0))
		var top := pos + Vector3(0, size.y * 0.5, 0)
		for ax in [[b.x, size.x, size.z], [-b.x, size.x, size.z], [b.z, size.z, size.x], [-b.z, size.z, size.x]]:
			var dir: Vector3 = ax[0]
			out.append([top + dir * float(ax[1]) * 0.5, dir, float(ax[2]) * 0.5])
	return out


## Merges issues of one kind closer than 1 m (one fault seen in several gears or cells).
func _dedupe() -> void:
	var out := []
	for it in issues:
		var dup := false
		for o in out:
			if o["kind"] == it["kind"] and (o["pos"] as Vector3).distance_to(it["pos"]) < 1.0:
				o["size"] = maxf(o["size"], it["size"])
				dup = true
				break
		if not dup:
			out.append(it)
	issues = out


## A plan image of the last scanned gear's tops (grey by height) with the issues marked.
## Only what a runner meets (owner 2026-11-15: "a decent amount of false positives"): an issue
## counts if it's within `plan_r` m (in plan) of a route's line, from `below` m under it to `above`
## m over it. Roofs and ledges no route comes near (a building's set-back tier, two roofs side by
## side) aren't anyone's floor. routes: {name: [[x, y, z, flags], ...]} ("_" keys skipped).
static func near_routes(issues: Array, routes: Dictionary, plan_r := 4.0, below := 3.0, above := 2.5) -> Array:
	var segs := []
	for k in routes:
		if String(k).begins_with("_"):
			continue
		var w: Array = routes[k]
		for i in range(1, w.size()):
			segs.append([Vector3(w[i - 1][0], w[i - 1][1], w[i - 1][2]), Vector3(w[i][0], w[i][1], w[i][2])])
	var out := []
	for it in issues:
		var p: Vector3 = it["pos"]
		for sg in segs:
			var a: Vector3 = sg[0]
			var b: Vector3 = sg[1]
			var ab := Vector2(b.x - a.x, b.z - a.z)
			var t := 0.0
			if ab.length_squared() > 1e-6:
				t = clampf(Vector2(p.x - a.x, p.z - a.z).dot(ab) / ab.length_squared(), 0.0, 1.0)
			var q := a.lerp(b, t)
			if Vector2(p.x - q.x, p.z - q.z).length() <= plan_r and p.y >= q.y - below and p.y <= q.y + above:
				out.append(it)
				break
	return out


func plan_image(px := 1) -> Image:
	var img := Image.create(nx * px, nz * px, false, Image.FORMAT_RGB8)
	img.fill(Color(0.05, 0.05, 0.06))
	for j in nz:
		for i in nx:
			var col: Array = tops[i + j * nx]
			if col.is_empty():
				continue
			var v := clampf(0.25 + (float(col[0][0]) - origin.y) * 0.012, 0.15, 0.85)
			img.fill_rect(Rect2i(i * px, j * px, px, px), Color(v, v, v))
	var colors := {"lip": Color(1, 0.8, 0), "overlap": Color(1, 0, 1), "stub": Color(1, 0.2, 0.1), "notch": Color(0.1, 0.8, 1), "jog": Color(0.2, 1, 0.3)}
	for it in issues:
		var p: Vector3 = it["pos"]
		var ci := int((p.x - origin.x) / cell) * px
		var cj := int((p.z - origin.z) / cell) * px
		var r := 5 * px
		for a in range(-r, r + 1):
			for b in [-r, r]:
				for q in [Vector2i(ci + a, cj + b), Vector2i(ci + b, cj + a)]:
					if q.x >= 0 and q.y >= 0 and q.x < img.get_width() and q.y < img.get_height():
						img.set_pixelv(q, colors[it["kind"]])
	return img
