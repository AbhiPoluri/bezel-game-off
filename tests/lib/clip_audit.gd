class_name ClipAudit
extends RefCounted
## Collision and clipping audits over a built level (tools/clip_audit.py runs them over the maps;
## tests/clip_audit_test.gd runs the cheap ones on planted faults and on small maps). Each audit
## appends findings {audit, kind, map, pos, size, score, note, tag} and counts what it looked at.
##
##   visual     drawn surfaces with no collider within TOL ("walk-through art")
##   invisible  collider surfaces with no drawn surface within TOL ("invisible walls")
##   pen        solid props sunk into walls or each other past a tolerance; a spawn inside geometry
##   stuck      small walkable pockets the runner can't leave (run in 8 directions, with jumps)
##   snag       a run across flat floor at race speed that loses speed or pops up at a seam
##   run        the route bot's real run: speed lost on flat ground or off a wall-run, the first
##              person camera's near plane inside geometry, the replay chase camera inside walls
##   arc        (Endless) each jump's flight, the body swept through the real colliders
##
## The headless renderer keeps no MultiMesh transforms, so what MultiMeshes draw (plain blocks, cylinders,
## dressing) is taken from the map's pieces, laid out as MapBuilder lays them; MeshInstances and CSG
## are read from the scene. What's drawn is mirrored as a stand-in collider on PROXY_LAYER (never in
## the runner's mask), so both directions are physics queries.
## Everything only counts near the course (the routes' lines, reach m beside them, below m under
## them) or, with no routes, anywhere in the region.

const PROXY_LAYER := 1 << 18  ## layer 19: the audit's stand-ins for what's drawn
const CAM_PROXY := 1 << 17    ## layer 18: what's drawn as solid (the camera's check)
const WORLD := 0x1F           ## common + the four bands
const TOL := 0.05             ## m: a drawn surface this close to a collider counts as solid
const DENSITY := 4.0          ## samples per m² of surface
const MIN_AREA := 1.0         ## m²: a smaller patch with nothing behind it isn't reported
const LOOSE := 0.2            ## m: off by TOL..LOOSE is a loose fit, not a walk-through or a wall
const LOOSE_AREA := 6.0       ## m²: a loose fit is reported only this big
const FLIGHT_DY := [0.18, 0.35, 0.51, 0.65, 0.77, 0.88, 0.98, 1.06, 1.13, 1.18, 1.22, 1.24, 1.25, 1.24, 1.21, 1.16, 1.09,
	1.0, 0.89, 0.76, 0.61, 0.44, 0.25, 0.04, -0.2, -0.46, -0.75, -1.06, -1.4, -1.76, -2.14, -2.55, -2.98, -3.43, -3.9, -4.39,
	-4.9, -5.43, -5.98, -6.55, -7.14, -7.75]  ## overwritten from endless_gen at setup (the envelope's flight)

## Tags whose drawn surfaces are meant to be walked through (by design, in MapBuilder or DimLayer).
const VIS_OK := ["citydeco", "train_p", "water_p", "Gauntlet/", "ShiftWorld", "deco_thin", "no_collide", "ghost", "Lines", "Windows", "glow", "lamp", "Lamp", "sign", "Sign",
	"stencil", "symbol", "Stencil", "Symbol", "decal", "Decal", "Backdrop", "backdrop", "track", "Track", "Traffic",
	"beacon", "Beacon", "drone", "Drone", "Trigger", "Escape", "fx", "FX", "pipe", "Pipe", "rail_light", "wire", "Wire"]
const INV_OK := ["Trigger", "kill", "Kill", "Escape", "bounds", "Bounds"]

var level: Level
var map: Dictionary = {}
var label := ""
var reach := 12.0
var below := 25.0
var above := 8.0
var region := AABB()
var findings: Array = []
var counts := {}
var secs := {}
var rng := RandomNumberGenerator.new()
var lines: Array = []  ## Array of PackedVector3Array: the routes
var flight_dy: Array = FLIGHT_DY

var _grid := {}
var _space: PhysicsDirectSpaceState3D
var _proxy: StaticBody3D
var _tags: Array = []
var _tag_ix := {}
var _ta := PackedVector3Array()  ## drawn triangles, 3 vertices each
var _tt := PackedInt32Array()    ## their tag
var _sphere := SphereShape3D.new()
var _q := PhysicsShapeQueryParameters3D.new()
var _pq := PhysicsPointQueryParameters3D.new()
var _ray := PhysicsRayQueryParameters3D.new()
var _body := CylinderShape3D.new()
var _excl: Array[RID] = []
var _far := {}


func _init(lv: Level, m: Dictionary, name: String, seed_v := 1) -> void:
	level = lv
	map = m
	label = name
	rng.seed = seed_v
	if lv.is_inside_tree():
		_space = lv.get_world_3d().direct_space_state
	_sphere.radius = TOL
	_q.shape = _sphere
	_q.collide_with_areas = false
	_pq.collide_with_areas = false
	_ray.collide_with_areas = false
	_body.radius = 0.38
	_body.height = 1.7
	if lv.player:
		_excl.append(lv.player.get_rid())
	_q.exclude = _excl
	_pq.exclude = _excl
	_ray.exclude = _excl


# ---- where to look ---------------------------------------------------------------------------

## The course: route lines (waypoints [x, y, z, flags]); with none, the whole region counts.
func set_routes(routes: Array) -> void:
	lines.clear()
	_grid.clear()
	var first := true
	for r in routes:
		var pl := PackedVector3Array()
		for w in r:
			if w is Array and w.size() >= 3:
				pl.append(Vector3(float(w[0]), float(w[1]), float(w[2])))
			elif w is Vector3:
				pl.append(w)
		if pl.size() < 2:
			continue
		lines.append(pl)
		for i in range(1, pl.size()):
			var a := pl[i - 1]
			var b := pl[i]
			var bb := AABB(a, Vector3.ZERO).expand(b)
			region = bb if first else region.merge(bb)
			first = false
			var x0 := floori((minf(a.x, b.x) - reach) / 16.0)
			var x1 := floori((maxf(a.x, b.x) + reach) / 16.0)
			var z0 := floori((minf(a.z, b.z) - reach) / 16.0)
			var z1 := floori((maxf(a.z, b.z) + reach) / 16.0)
			for cx in range(x0, x1 + 1):
				for cz in range(z0, z1 + 1):
					var k := Vector2i(cx, cz)
					if not _grid.has(k):
						_grid[k] = []
					_grid[k].append([a, b])
	if not first:
		region = region.grow(reach)
		region.position.y -= below - reach
		region.size.y += below - reach + above - reach


func near(p: Vector3) -> bool:
	if lines.is_empty():
		return region.has_point(p)
	var segs = _grid.get(Vector2i(floori(p.x / 16.0), floori(p.z / 16.0)))
	if segs == null:
		return false
	for s in segs:
		var a: Vector3 = s[0]
		var b: Vector3 = s[1]
		if p.y < minf(a.y, b.y) - below or p.y > maxf(a.y, b.y) + above:
			continue
		var ab := Vector2(b.x - a.x, b.z - a.z)
		var ap := Vector2(p.x - a.x, p.z - a.z)
		var t := clampf(ap.dot(ab) / maxf(ab.length_squared(), 1e-6), 0.0, 1.0)
		if (ap - ab * t).length() <= reach:
			return true
	return false


## Horizontal distance to the nearest route line (INF with none).
func route_dist(p: Vector3) -> float:
	var best := INF
	var segs = _grid.get(Vector2i(floori(p.x / 16.0), floori(p.z / 16.0)))
	if segs == null:
		return best
	for s in segs:
		var a: Vector3 = s[0]
		var b: Vector3 = s[1]
		var ab := Vector2(b.x - a.x, b.z - a.z)
		var ap := Vector2(p.x - a.x, p.z - a.z)
		var t := clampf(ap.dot(ab) / maxf(ab.length_squared(), 1e-6), 0.0, 1.0)
		var d := (ap - ab * t).length()
		if absf(p.y - lerpf(a.y, b.y, t)) < 3.0:
			best = minf(best, d)
	return best


# ---- what's drawn ----------------------------------------------------------------------------

func _tag(s: String) -> int:
	if not _tag_ix.has(s):
		_tag_ix[s] = _tags.size()
		_tags.append(s)
	return int(_tag_ix[s])


static func _stem(s: String) -> String:
	var out := ""
	for ch in s:
		if ch >= "0" and ch <= "9":
			continue
		out += ch
	return out.trim_suffix("_").replace("__", "_").substr(0, 24)


func _node_tag(n: Node, what: String) -> String:
	var parts := [_stem(String(n.name))]
	var p := n.get_parent()
	var k := 0
	var under := ""
	while p != null and p != level:
		if k < 3:
			parts.push_front(_stem(String(p.name)))
		if p is CityDeco:
			under = "citydeco "  # (CityDeco: non-colliding dressing, by design)
		elif p is Train:
			under = "train_p "  # (trains: solid and deadly in their own gear, ghosts in the others)
		p = p.get_parent()
		k += 1
	return what + " " + under + "/".join(parts)


func _skip_node(n: Node) -> bool:
	if level.player and (level.player == n or level.player.is_ancestor_of(n)):
		return true
	if n is CPUParticles3D or n is GPUParticles3D or n is Label3D or n is SpriteBase3D or n is MultiMeshInstance3D:
		return true
	if not (n as Node3D).is_visible_in_tree():
		return true
	var gi := n as GeometryInstance3D
	if gi and (gi.layers & ~DimLayer.HIDDEN_RENDER_LAYER) == 0:
		return true
	var p := n.get_parent()
	while p != null and p != level:
		if p is CityBackdrop or String(p.name) == "Triggers":
			return true
		p = p.get_parent()
	return false


func _add_faces(faces: PackedVector3Array, xf: Transform3D, tag: int) -> void:
	for i in range(0, faces.size() - 2, 3):
		var a := xf * faces[i]
		var b := xf * faces[i + 1]
		var c := xf * faces[i + 2]
		var big := maxf(a.distance_to(b), maxf(b.distance_to(c), a.distance_to(c))) > reach
		if not (big or near(a) or near(b) or near(c) or near((a + b + c) / 3.0)):
			continue
		if big and not region.intersects(AABB(a, Vector3.ZERO).expand(b).expand(c)):
			continue
		_ta.append(a)
		_ta.append(b)
		_ta.append(c)
		_tt.append(tag)


static func box_faces(xf: Transform3D) -> PackedVector3Array:
	## A unit box (-0.5..0.5) through xf, wound outward.
	var c := []
	for i in 8:
		c.append(xf * Vector3(0.5 if i & 1 else -0.5, 0.5 if i & 2 else -0.5, 0.5 if i & 4 else -0.5))
	var quads := [[0, 2, 3, 1], [4, 5, 7, 6], [0, 1, 5, 4], [2, 6, 7, 3], [0, 4, 6, 2], [1, 3, 7, 5]]
	var out := PackedVector3Array()
	for q in quads:
		out.append_array([c[q[0]], c[q[2]], c[q[1]], c[q[0]], c[q[3]], c[q[2]]])
	return out


static func cyl_faces(xf: Transform3D, sides := 12) -> PackedVector3Array:
	## A unit cylinder (radius 0.5, y -0.5..0.5) through xf.
	var out := PackedVector3Array()
	for i in sides:
		var a0 := TAU * i / sides
		var a1 := TAU * (i + 1) / sides
		var p0 := Vector3(cos(a0) * 0.5, 0, sin(a0) * 0.5)
		var p1 := Vector3(cos(a1) * 0.5, 0, sin(a1) * 0.5)
		var lo0 := xf * (p0 + Vector3.DOWN * 0.5)
		var lo1 := xf * (p1 + Vector3.DOWN * 0.5)
		var hi0 := xf * (p0 + Vector3.UP * 0.5)
		var hi1 := xf * (p1 + Vector3.UP * 0.5)
		out.append_array([lo0, hi1, lo1, lo0, hi0, hi1])
		out.append_array([xf * (Vector3.UP * 0.5), hi1, hi0, xf * (Vector3.DOWN * 0.5), lo0, lo1])
	return out


## What's drawn near the course: the scene's MeshInstances and CSG, and the MultiMesh pieces from
## the map. Then the stand-in collider for all of it.
func collect_visuals() -> void:
	var t0 := Time.get_ticks_msec()
	for n in level.find_children("*", "GeometryInstance3D", true, false):
		if _skip_node(n):
			continue
		if n is MeshInstance3D and (n as MeshInstance3D).mesh:
			_add_faces((n as MeshInstance3D).mesh.get_faces(), (n as Node3D).global_transform, _tag(_node_tag(n, "mesh")))
		elif n is CSGShape3D and (n as CSGShape3D).is_root_shape():
			var ms: Array = (n as CSGShape3D).get_meshes()
			if ms.size() == 2 and ms[1] is Mesh:
				var what := "csg_nocol" if n.has_meta("no_collide") or not (n as CSGShape3D).use_collision else "csg"
				_add_faces((ms[1] as Mesh).get_faces(), (n as Node3D).global_transform, _tag(_node_tag(n, what)))
	if not map.is_empty():
		var art := ArtHook.manifest_for(map)
		# (MapBuilder.build's band_at: dressing on a gear-only building goes to that gear, drawn only)
		var band_boxes := []
		for q in map.get("pieces", []):
			if String(q.get("kind", "")) == "block" and int(MapData.get_v(q, "band", -1)) >= 0:
				band_boxes.append(MapBuilder._box_aabb(q))
		# (only what MapBuilder.build draws as MultiMeshes: the rest is CSG or meshes, read above)
		var pieces: Array = map.get("pieces", [])
		var batch := bool(map.get("batch", pieces.size() > MapBuilder.BATCH_MIN)) and not OS.has_environment("BEZEL_NOBATCH")
		var batch_bands := batch and map.has("stencils") and not bool(map["stencils"])
		for p in pieces:
			var kind := String(p.get("kind", ""))
			if not kind in ["block", "deco", "cyl"]:
				continue
			if not art.is_empty() and ArtHook.replaces(art, p):
				continue
			var b0 := int(MapData.get_v(p, "band", -1))
			if kind == "block":
				var plain: bool = b0 == -1 and MapBuilder.PREFIX.get(String(MapData.get_v(p, "surface", "concrete")), "") == "blk_" and not p.has("paint")
				if not ((batch and plain) or (batch_bands and b0 >= 0 and not p.has("paint") and not p.has("gate"))):
					continue
			elif kind == "cyl" and not (batch and b0 == -1 and not p.has("paint")):
				continue
			elif kind == "deco" and not batch_bands and _on_band(band_boxes, MapData.v3(p.get("pos"))):
				continue
			var pos := MapData.v3(p.get("pos"))
			if not near(pos) and not region.grow(30.0).has_point(pos):
				continue
			var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])) * (PI / 180.0)
			var band := int(MapData.get_v(p, "band", -1))
			var id := String(p.get("id", ""))
			if kind == "cyl":
				var r := float(MapData.get_v(p, "radius", 1.5))
				var h := float(MapData.get_v(p, "height", 1.0))
				_add_faces(cyl_faces(Transform3D(Basis.from_euler(rot) * Basis.from_scale(Vector3(r * 2.0, h, r * 2.0)), pos), 16),
					Transform3D.IDENTITY, _tag("piece cyl%s %s" % [" band" if band >= 0 else "", id]))
				continue
			var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
			var xf := Transform3D(Basis.from_euler(rot) * Basis.from_scale(sz), pos)
			var what := "piece " + kind
			if kind == "deco":
				var thin := minf(sz.x, minf(sz.y, sz.z)) < MapBuilder.DECO_SOLID_MIN or absf(rot.x) > 0.009 or absf(rot.z) > 0.009
				if _on_band(band_boxes, pos):
					what = "piece deco_band" + ("" if MapBuilder.roof_solid(p) else " no_collide")
				elif thin and not MapBuilder.roof_solid(p):
					what = "piece deco_thin"
			if band >= 0:
				what += " band"
			var faces := cyl_faces(xf, 14) if String(MapData.get_v(p, "shape", "box")) == "cyl" else box_faces(xf)
			_add_faces(faces, Transform3D.IDENTITY, _tag(what + " " + id))
	if _proxy:
		_proxy.queue_free()
	_proxy = StaticBody3D.new()
	_proxy.name = "ClipAuditProxy"
	_proxy.collision_layer = PROXY_LAYER
	_proxy.collision_mask = 0
	var cp := ConcavePolygonShape3D.new()
	cp.backface_collision = true
	cp.set_faces(_ta)
	var cs := CollisionShape3D.new()
	cs.shape = cp
	_proxy.add_child(cs)
	level.add_child(_proxy)
	# the camera's: what's drawn as solid in every gear (not the other gears' ghosts, nor what's
	# meant to be passed through: wires, windows, scenery)
	var cam_faces := PackedVector3Array()
	var plain := {}
	for i in _tags.size():
		var tg: String = _tags[i]
		plain[i] = not (_ok(tg, VIS_OK) or tg.contains(" band") or tg.contains("Still/") or tg.contains("Drift/") or tg.contains("Rush/") or tg.contains("Redline/"))
	for t in _tt.size():
		if plain[_tt[t]]:
			cam_faces.append(_ta[t * 3])
			cam_faces.append(_ta[t * 3 + 1])
			cam_faces.append(_ta[t * 3 + 2])
	var cb := StaticBody3D.new()
	cb.name = "ClipAuditCamProxy"
	cb.collision_layer = CAM_PROXY
	cb.collision_mask = 0
	var ccp := ConcavePolygonShape3D.new()
	ccp.backface_collision = true
	ccp.set_faces(cam_faces)
	var ccs := CollisionShape3D.new()
	ccs.shape = ccp
	cb.add_child(ccs)
	_proxy.add_child(cb)
	counts["drawn_tris"] = _tt.size()
	secs["collect"] = (Time.get_ticks_msec() - t0) / 1000.0


static func _on_band(boxes: Array, pos: Vector3) -> bool:
	for a in boxes:
		if pos.x > a.position.x - 0.6 and pos.x < a.end.x + 0.6 and pos.z > a.position.z - 0.6 and pos.z < a.end.z + 0.6 \
				and pos.y > a.position.y - 0.6 and pos.y < a.end.y + 6.0:
			return true
	return false


func _hit(p: Vector3, mask: int, r := TOL) -> bool:
	_sphere.radius = r
	_q.transform = Transform3D(Basis.IDENTITY, p)
	_q.collision_mask = mask
	return not _space.intersect_shape(_q, 1).is_empty()


## A surface within r of p along n either way (a short ray each way; Jolt's static sphere overlap
## misses big mesh triangles that rays and the runner's own body meet), or p inside a solid.
func _covered(p: Vector3, n: Vector3, mask: int, r: float) -> bool:
	_ray.collision_mask = mask
	_ray.hit_back_faces = true
	_ray.hit_from_inside = true
	_ray.from = p + n * r
	_ray.to = p - n * r
	var hit := not _space.intersect_ray(_ray).is_empty()
	if not hit:
		# (both ways: Jolt's rays don't meet a mesh collider's back faces, and CSG winds the other way)
		_ray.from = p - n * r
		_ray.to = p + n * r
		hit = not _space.intersect_ray(_ray).is_empty()
	_ray.hit_back_faces = false
	_ray.hit_from_inside = false
	return hit or _hit(p, mask, r) or _inside(p, mask)


func _inside(p: Vector3, mask: int) -> bool:
	_pq.position = p
	_pq.collision_mask = mask
	return not _space.intersect_point(_pq, 1).is_empty()


func _samples(a: Vector3, b: Vector3, c: Vector3) -> int:
	var area := (b - a).cross(c - a).length() * 0.5
	var n := area * DENSITY
	return mini(int(n) + (1 if rng.randf() < n - floorf(n) else 0), 6000)


func _point(a: Vector3, b: Vector3, c: Vector3) -> Vector3:
	var u := rng.randf()
	var v := rng.randf()
	if u + v > 1.0:
		u = 1.0 - u
		v = 1.0 - v
	return a + (b - a) * u + (c - a) * v


## Patches: uncovered samples per tag in 1 m cells, joined where cells touch.
static func _patches(cells: Dictionary) -> Array:
	var out := []
	var seen := {}
	for key in cells:
		if seen.has(key):
			continue
		var tag: int = key[0]
		var stack := [key]
		seen[key] = true
		var n := 0
		var sum := Vector3.ZERO
		var box := AABB()
		var first := true
		while not stack.is_empty():
			var k: Array = stack.pop_back()
			var c: Array = cells[k]
			n += int(c[0])
			sum += c[1]
			box = c[2] if first else box.merge(c[2])
			first = false
			var v: Vector3i = k[1]
			for dx in [-1, 0, 1]:
				for dy in [-1, 0, 1]:
					for dz in [-1, 0, 1]:
						var nk := [tag, v + Vector3i(dx, dy, dz)]
						if cells.has(nk) and not seen.has(nk):
							seen[nk] = true
							stack.append(nk)
		out.append({"tag": tag, "n": n, "pos": sum / n, "box": box})
	return out


func _cell_add(cells: Dictionary, tag: int, p: Vector3) -> void:
	var k := [tag, Vector3i(floori(p.x), floori(p.y), floori(p.z))]
	if not cells.has(k):
		cells[k] = [0, Vector3.ZERO, AABB(p, Vector3.ZERO)]
	var c: Array = cells[k]
	c[0] = int(c[0]) + 1
	c[1] = (c[1] as Vector3) + p
	c[2] = (c[2] as AABB).expand(p)


static func _ok(tag: String, list: Array) -> bool:
	for w in list:
		if tag.contains(w):
			return true
	return false


func add(audit: String, kind: String, pos: Vector3, score: float, note: String, extra := {}) -> void:
	var f := {"audit": audit, "kind": kind, "map": label, "pos": [snappedf(pos.x, 0.01), snappedf(pos.y, 0.01), snappedf(pos.z, 0.01)],
		"score": snappedf(score, 0.01), "note": note}
	f.merge(extra)
	findings.append(f)


func _count(audit: String, kind: String, k := 1) -> void:
	if not counts.has(audit):
		counts[audit] = {}
	counts[audit][kind] = int(counts[audit].get(kind, 0)) + k


# ---- 1. drawn vs solid -----------------------------------------------------------------------

func audit_visual() -> void:
	var t0 := Time.get_ticks_msec()
	var cells := {}
	var far := {}
	var total := 0
	for t in _tt.size():
		var a := _ta[t * 3]
		var b := _ta[t * 3 + 1]
		var c := _ta[t * 3 + 2]
		var nrm := (b - a).cross(c - a)
		if nrm.length_squared() < 1e-10:
			continue
		nrm = nrm.normalized()
		for k in _samples(a, b, c):
			var p := _point(a, b, c)
			if not near(p):
				continue
			total += 1
			# solid: a collider within TOL, or the surface inside one (mesh colliders are hollow)
			if not _covered(p, nrm, WORLD, TOL):
				_cell_add(far if not _covered(p, nrm, WORLD, LOOSE) else cells, _tt[t], p)
	counts["visual_samples"] = total
	_report_patches("visual", cells, far, VIS_OK, "drawn with nothing solid")
	secs["visual"] = (Time.get_ticks_msec() - t0) / 1000.0


# ---- 1b. solid vs drawn ----------------------------------------------------------------------

func audit_invisible() -> void:
	var t0 := Time.get_ticks_msec()
	var cells := {}
	_far = {}
	var total := 0
	var buried := 0
	for co in level.find_children("*", "CollisionObject3D", true, false):
		if co is Area3D or co == _proxy or co is CharacterBody3D or ((co as CollisionObject3D).collision_layer & WORLD) == 0:
			continue
		if _skip_parent(co):
			continue
		var body := co as CollisionObject3D
		var tag := _tag(_node_tag(co, "collider"))
		for oid in body.get_shape_owners():
			if body.is_shape_owner_disabled(oid):
				continue
			var oxf := body.global_transform * body.shape_owner_get_transform(oid)
			for si in body.shape_owner_get_shape_count(oid):
				var sh := body.shape_owner_get_shape(oid, si)
				var faces := PackedVector3Array()
				var oriented := true
				if sh is BoxShape3D:
					faces = box_faces(oxf * Transform3D(Basis.from_scale((sh as BoxShape3D).size), Vector3.ZERO))
				elif sh is CylinderShape3D:
					var cy := sh as CylinderShape3D
					faces = cyl_faces(oxf * Transform3D(Basis.from_scale(Vector3(cy.radius * 2.0, cy.height, cy.radius * 2.0)), Vector3.ZERO), 16)
				elif sh is ConcavePolygonShape3D:
					faces = (sh as ConcavePolygonShape3D).get_faces()
					for i in faces.size():
						faces[i] = oxf * faces[i]
					oriented = false
				else:
					continue
				var r := _sample_collider(faces, oriented, tag, cells, oxf.origin)
				total += r[0]
				buried += r[1]
	for n in level.find_children("*", "CSGShape3D", true, false):
		var cg := n as CSGShape3D
		if not cg.is_root_shape() or not cg.use_collision or n.has_meta("no_collide") or (cg.collision_layer & WORLD) == 0:
			continue
		if cg.is_visible_in_tree():
			continue  # (a shown CSG's collider is its own mesh)
		var ms: Array = cg.get_meshes()
		if ms.size() == 2 and ms[1] is Mesh:
			var faces := (ms[1] as Mesh).get_faces()
			for i in faces.size():
				faces[i] = cg.global_transform * faces[i]
			var r := _sample_collider(faces, false, _tag(_node_tag(n, "hidden_csg")), cells)
			total += r[0]
			buried += r[1]
	counts["invisible_samples"] = total
	counts["invisible_buried"] = buried
	_report_patches("invisible", cells, _far, INV_OK, "of collider with nothing drawn")
	secs["invisible"] = (Time.get_ticks_msec() - t0) / 1000.0


func _skip_parent(n: Node) -> bool:
	var p := n
	while p != null and p != level:
		if String(p.name) == "Triggers" or p is CityBackdrop:
			return true
		p = p.get_parent()
	return false


func _sample_collider(faces: PackedVector3Array, oriented: bool, tag: int, cells: Dictionary, centre := Vector3.ZERO) -> Array:
	var total := 0
	var buried := 0
	for i in range(0, faces.size() - 2, 3):
		var a := faces[i]
		var b := faces[i + 1]
		var c := faces[i + 2]
		var big := maxf(a.distance_to(b), maxf(b.distance_to(c), a.distance_to(c))) > reach
		if not (big or near(a) or near(b) or near(c) or near((a + b + c) / 3.0)):
			continue
		var nrm := (b - a).cross(c - a)
		if nrm.length_squared() < 1e-10:
			continue
		nrm = nrm.normalized()
		if oriented and nrm.dot((a + b + c) / 3.0 - centre) < 0.0:
			nrm = -nrm  # (a convex shape's face: outward, away from its centre)
		for k in _samples(a, b, c):
			var p := _point(a, b, c)
			if not near(p):
				continue
			# a face inside other solids (where blocks meet) is never seen or touched
			var out_in := _inside(p + nrm * 0.08, WORLD)
			if out_in and (oriented or _inside(p - nrm * 0.08, WORLD)):
				buried += 1
				continue
			total += 1
			if not _covered(p, nrm, PROXY_LAYER, TOL):
				_cell_add(_far if not _covered(p, nrm, PROXY_LAYER, LOOSE) else cells, tag, p)
	return [total, buried]


## Patches of uncovered samples: "walk_through" / "invisible_wall" where nothing is within LOOSE
## either, "loose" (a fit off by TOL..LOOSE, e.g. a rounded edge on a square collider) only when big.
func _report_patches(audit: String, cells: Dictionary, far: Dictionary, ok_list: Array, what: String) -> void:
	var real := "walk_through" if audit == "visual" else "invisible_wall"
	for pass_far in [true, false]:
		for pt in _patches(far if pass_far else cells):
			var area := float(pt["n"]) / DENSITY
			var tag: String = _tags[int(pt["tag"])]
			if area < (MIN_AREA if pass_far else LOOSE_AREA):
				continue
			var ok := _ok(tag, ok_list)
			var kind := real if pass_far else "loose"
			var rd := route_dist(pt["pos"])
			_count(audit, ("by_design_" if ok else "") + kind)
			if ok and pass_far and rd < 1.0 and area >= 2.0 and not tag.contains("ghost"):
				kind = "by_design_on_line"  # (meant to be walked through, but drawn where the route runs)
			elif ok:
				continue
			var box: AABB = pt["box"]
			add(audit, kind, pt["pos"], area, "%.1f m² %s within %.0f cm (%s)" % [area, what, (LOOSE if pass_far else TOL) * 100, tag],
				{"tag": tag, "size": [snappedf(box.size.x, 0.1), snappedf(box.size.y, 0.1), snappedf(box.size.z, 0.1)], "route_d": snappedf(route_dist(pt["pos"]), 0.1)})


# ---- 2. interpenetration ---------------------------------------------------------------------

const SINK_FLOOR := 0.35  ## m a prop may sit into the floor or roof under it (MapBuilder.ROOF_GAP + a bit)
const SINK_WALL := 0.12   ## m it may sit into a wall beside it

func audit_pen() -> void:
	var t0 := Time.get_ticks_msec()
	var props: Array = []  ## bodies whose shapes are props: dressing, and the props' own bodies
	for co in level.find_children("*", "CollisionObject3D", true, false):
		if co is Area3D or co is CharacterBody3D or co == _proxy or ((co as CollisionObject3D).collision_layer & WORLD) == 0:
			continue
		var nm := String(co.name)
		var parent_nm := String(co.get_parent().name) if co.get_parent() else ""
		if nm.begins_with("dress_body") or nm.begins_with("band_deco") or (co is AnimatableBody3D) or not (parent_nm in ["Common", "Still", "Drift", "Rush", "Redline"] or nm.begins_with("blocks") or nm.begins_with("cyls") or nm.begins_with("extrude") or nm.begins_with("band_")):
			props.append(co)
	var prop_rids: Array[RID] = _excl.duplicate()
	for b in props:
		prop_rids.append((b as CollisionObject3D).get_rid())
	if _proxy:
		prop_rids.append(_proxy.get_rid())
	var q := PhysicsShapeQueryParameters3D.new()
	q.collide_with_areas = false
	q.exclude = prop_rids
	var looked := 0
	for co in props:
		var body := co as CollisionObject3D
		for oid in body.get_shape_owners():
			var xf := body.global_transform * body.shape_owner_get_transform(oid)
			if not near(xf.origin):
				continue
			for si in body.shape_owner_get_shape_count(oid):
				var sh := body.shape_owner_get_shape(oid, si)
				if not (sh is BoxShape3D or sh is CylinderShape3D or sh is ConvexPolygonShape3D):
					continue
				looked += 1
				q.shape = sh
				q.transform = xf
				q.collision_mask = body.collision_layer & WORLD
				q.margin = 0.0
				var pts := _space.collide_shape(q, 16)
				var deep := 0.0
				var dir := Vector3.ZERO
				for i in range(0, pts.size() - 1, 2):
					var d := (pts[i] as Vector3).distance_to(pts[i + 1])
					if d > deep:
						deep = d
						dir = ((pts[i + 1] as Vector3) - (pts[i] as Vector3)).normalized()
				if pts.is_empty() and sh is BoxShape3D:
					# (Jolt finds no overlap of a box with a mesh collider (CSG) whose face it straddles
					# from behind: rays in from each side, just outside the box, find the faces it crosses)
					var r := _ray_depth(sh as BoxShape3D, xf, q.collision_mask, prop_rids)
					deep = r[0]
					dir = r[1]
				if OS.has_environment("CLIP_DEBUG") and near(xf.origin):
					print("PEN %s %s pts %d deep %.2f any %d" % [body.name, xf.origin, pts.size(), deep, _space.intersect_shape(q, 4).size()])
				if deep <= 0.0:
					continue
				var vertical := absf(dir.y) > 0.7
				var allow := SINK_FLOOR if vertical else SINK_WALL
				if deep <= allow:
					continue
				var info := _space.get_rest_info(q)
				var what := "?"
				if info.has("collider_id"):
					var o := instance_from_id(int(info["collider_id"]))
					what = _node_tag(o, "") if o is Node else "?"
				# wholly inside the building (every corner, 2 cm in, inside other solids): never seen or met
				if _hidden(sh, xf, body.collision_layer & WORLD, prop_rids):
					_count("pen", "hidden_inside")
					continue
				_count("pen", "into_floor" if vertical else "into_wall")
				add("pen", "sunk_floor" if vertical else "sunk_wall", xf.origin, deep,
					"%s %s %.2f m into %s, part of it showing" % [_node_tag(body, ""), sh.get_class(), deep, what.strip_edges()],
					{"tag": _node_tag(body, "prop"), "route_d": snappedf(route_dist(xf.origin), 0.1)})
	counts["pen_props"] = looked
	# the start: nothing round the runner where a run begins
	if level.player and level.has_node("Spawn"):
		var sp := (level.get_node("Spawn") as Node3D).global_position
		level.player.reset_full(sp, 0.0, 0)
		if level.player.overlaps_dim(0):
			add("pen", "spawn_inside", sp, 10.0, "the spawn puts the runner inside geometry")
		_count("pen", "spawns")
	secs["pen"] = (Time.get_ticks_msec() - t0) / 1000.0


func _ray_depth(bx: BoxShape3D, xf: Transform3D, mask: int, excl: Array[RID]) -> Array:
	var deep := 0.0
	var dir := Vector3.ZERO
	_ray.collision_mask = mask
	_ray.exclude = excl
	var half := bx.size * 0.5
	for ax in [Vector3.RIGHT, Vector3.LEFT, Vector3.UP, Vector3.DOWN, Vector3.BACK, Vector3.FORWARD]:
		var a: Vector3 = (xf.basis * ax).normalized()
		var h: float = absf((ax as Vector3).dot(half))
		var c := xf.origin
		# a few lines across the face, not only its centre
		for off in [Vector2.ZERO, Vector2(0.6, 0.6), Vector2(-0.6, -0.6), Vector2(0.6, -0.6), Vector2(-0.6, 0.6)]:
			var u_ax: Vector3 = xf.basis * (Vector3(ax.y, ax.z, ax.x) * half) * off.x
			var v_ax: Vector3 = xf.basis * (Vector3(ax.z, ax.x, ax.y) * half) * off.y
			var o: Vector3 = c + u_ax + v_ax
			_ray.from = o + a * (h + 0.02)
			_ray.to = o - a * h
			var hit := _space.intersect_ray(_ray)
			if hit.is_empty():
				continue
			var u := ((hit["position"] as Vector3) - o).dot(a)
			var d := minf(u + h, 2.0 * h)
			if d > deep:
				deep = d
				dir = -a
	_ray.exclude = _excl
	return [deep, dir]


func _shrink_depth(bx: BoxShape3D, xf: Transform3D, q: PhysicsShapeQueryParameters3D) -> Array:
	var lo := 0.0
	var hi := minf(bx.size.x, minf(bx.size.y, bx.size.z)) * 0.5
	var probe := BoxShape3D.new()
	var keep := q.shape
	q.shape = probe
	for i in 8:
		var m := (lo + hi) * 0.5
		probe.size = (bx.size - Vector3.ONE * 2.0 * m).max(Vector3.ONE * 0.01)
		if _space.intersect_shape(q, 1).is_empty():
			hi = m
		else:
			lo = m
	# which side: the face whose centre, pushed out, is inside or nearest the other solid
	var dir := Vector3.ZERO
	var best := INF
	for ax in [Vector3.RIGHT, Vector3.LEFT, Vector3.UP, Vector3.DOWN, Vector3.BACK, Vector3.FORWARD]:
		var w: Vector3 = xf.basis * (ax * bx.size * 0.5)
		_ray.collision_mask = q.collision_mask
		_ray.from = xf.origin
		_ray.to = xf.origin + w * 1.05
		_ray.exclude = q.exclude
		var h := _space.intersect_ray(_ray)
		_ray.exclude = _excl
		if not h.is_empty():
			var d := xf.origin.distance_to(h["position"])
			if d < best:
				best = d
				dir = w.normalized()
	q.shape = keep
	return [lo + 0.01, dir]


func _hidden(sh: Shape3D, xf: Transform3D, mask: int, excl: Array[RID]) -> bool:
	var h := Vector3.ONE * 0.5
	if sh is BoxShape3D:
		h = (sh as BoxShape3D).size * 0.5
	elif sh is CylinderShape3D:
		var cy := sh as CylinderShape3D
		h = Vector3(cy.radius * 0.7, cy.height * 0.5, cy.radius * 0.7)
	h = (h - Vector3.ONE * 0.02).max(Vector3.ZERO)
	var pq := PhysicsPointQueryParameters3D.new()
	pq.collision_mask = mask
	pq.exclude = excl
	for i in 8:
		pq.position = xf * Vector3(h.x if i & 1 else -h.x, h.y if i & 2 else -h.y, h.z if i & 4 else -h.z)
		if _space.intersect_point(pq, 1).is_empty():
			return false
	return true


static func _half_extent(sh: Shape3D) -> float:
	if sh is BoxShape3D:
		var s := (sh as BoxShape3D).size
		return minf(s.x, minf(s.y, s.z)) * 0.5
	if sh is CylinderShape3D:
		return minf((sh as CylinderShape3D).radius, (sh as CylinderShape3D).height * 0.5)
	return 0.5


# ---- 3. pockets you can't leave, 4. snags on flat floor --------------------------------------

const CELL := 2.0
const SMALL_POCKET := 40  ## cells (2 m): a walkable patch this small, off the course, is tried
var floors: Array = []  ## [pos, normal y]
var _comp: PackedInt32Array
var _comp_n := {}

func find_floors(mask := Dims.mask_for(0), cell := CELL) -> void:
	var t0 := Time.get_ticks_msec()
	floors.clear()
	var x0 := floorf(region.position.x / cell) * cell
	var z0 := floorf(region.position.z / cell) * cell
	var top := region.end.y + 3.0
	var kill := level.kill_y + 1.0
	_ray.collision_mask = mask
	_q.collision_mask = mask
	var x := x0
	while x < region.end.x:
		var z := z0
		while z < region.end.z:
			var c := Vector3(x + rng.randf_range(0.2, cell - 0.2), top, z + rng.randf_range(0.2, cell - 0.2))
			if lines.is_empty() or near(Vector3(c.x, region.get_center().y, c.z)) or _near_xz(c):
				var from := c
				for k in 6:
					_ray.from = from
					_ray.to = Vector3(from.x, maxf(kill, region.position.y), from.z)
					var h := _space.intersect_ray(_ray)
					if h.is_empty():
						break
					var hp: Vector3 = h["position"]
					var nm: Vector3 = h["normal"]
					from = hp + Vector3.DOWN * 0.25
					if nm.y < 0.72 or not near(hp):
						continue
					if _fits(hp):
						floors.append([hp, nm.y])
					else:
						# a slot narrower than the cell: look a little to each side for room to stand
						for o in [Vector3(0.45, 0, 0), Vector3(-0.45, 0, 0), Vector3(0, 0, 0.45), Vector3(0, 0, -0.45),
								Vector3(0.3, 0, 0.3), Vector3(-0.3, 0, 0.3), Vector3(0.3, 0, -0.3), Vector3(-0.3, 0, -0.3)]:
							_ray.from = hp + o + Vector3.UP * 0.6
							_ray.to = hp + o + Vector3.DOWN * 0.4
							var h2 := _space.intersect_ray(_ray)
							if not h2.is_empty() and (h2["normal"] as Vector3).y >= 0.72 and absf((h2["position"] as Vector3).y - hp.y) < 0.3 and _fits(h2["position"]):
								floors.append([h2["position"], (h2["normal"] as Vector3).y])
								break
			z += cell
		x += cell
	counts["floors"] = floors.size()
	secs["floors"] = (Time.get_ticks_msec() - t0) / 1000.0


func _near_xz(c: Vector3) -> bool:
	var segs = _grid.get(Vector2i(floori(c.x / 16.0), floori(c.z / 16.0)))
	return segs != null


## A standing runner fits here (the body 0.38 m round, 1.7 m up, a hair off the floor).
func _fits(p: Vector3, mask := Dims.mask_for(0)) -> bool:
	_q.shape = _body
	_q.transform = Transform3D(Basis.IDENTITY, p + Vector3.UP * (0.08 + 0.85))
	_q.collision_mask = mask
	var free := _space.intersect_shape(_q, 1).is_empty()
	_q.shape = _sphere
	return free


## How far the body gets moving flat from p along d (0..1 of dist), and whether floor holds under it.
func _walk(p: Vector3, d: Vector3, dist: float, mask := Dims.mask_for(0)) -> Array:
	_q.shape = _body
	_q.transform = Transform3D(Basis.IDENTITY, p + Vector3.UP * (0.3 + 0.85))
	_q.collision_mask = mask
	_q.motion = d * dist
	var fr := _space.cast_motion(_q)
	_q.motion = Vector3.ZERO
	_q.shape = _sphere
	var f: float = fr[0] if fr.size() == 2 else 1.0
	var steps := maxi(2, int(dist / 0.5))
	var flat := true
	var held := true
	_ray.collision_mask = mask
	var side := Vector3(-d.z, 0, d.x) * 0.36
	for i in range(1, steps + 1):
		var at := p + d * dist * f * float(i) / steps
		# under the body's centre, and (for flatness) under both its sides
		for o in ([Vector3.ZERO, side, -side] if flat else [Vector3.ZERO]):
			_ray.from = at + o + Vector3.UP * 0.5
			_ray.to = at + o + Vector3.DOWN * 1.2
			var h := _space.intersect_ray(_ray)
			if h.is_empty():
				flat = false
				if o == Vector3.ZERO:
					held = false
				continue
			var hy: float = (h["position"] as Vector3).y
			if absf(hy - p.y) > 0.02 or (h["normal"] as Vector3).y < 0.995:
				flat = false
			if o == Vector3.ZERO and (hy < p.y - 1.0 or hy > p.y + 0.45):
				held = false
		if not held:
			break
	return [f, held, flat]


## Walkable patches: floor cells joined where the body walks between them.
var _fidx := {}

func link_floors() -> void:
	var t0 := Time.get_ticks_msec()
	var idx := {}
	_fidx = idx
	for i in floors.size():
		var p: Vector3 = floors[i][0]
		var k := Vector2i(floori(p.x / CELL), floori(p.z / CELL))
		if not idx.has(k):
			idx[k] = []
		idx[k].append(i)
	var parent := PackedInt32Array()
	parent.resize(floors.size())
	for i in floors.size():
		parent[i] = i
	var find := func(a: int) -> int:
		while parent[a] != a:
			parent[a] = parent[parent[a]]
			a = parent[a]
		return a
	for i in floors.size():
		var p: Vector3 = floors[i][0]
		var k := Vector2i(floori(p.x / CELL), floori(p.z / CELL))
		for dk in [Vector2i(1, 0), Vector2i(0, 1), Vector2i(1, 1), Vector2i(1, -1)]:
			for j in idx.get(k + dk, []):
				var q: Vector3 = floors[j][0]
				if absf(q.y - p.y) > 0.5:
					continue
				var d := Vector3(q.x - p.x, 0, q.z - p.z)
				var w := _walk(p, d.normalized(), d.length())
				if float(w[0]) > 0.98 and bool(w[1]):
					var ra: int = find.call(i)
					var rb: int = find.call(j)
					if ra != rb:
						parent[rb] = ra
	_comp = PackedInt32Array()
	_comp.resize(floors.size())
	_comp_n.clear()
	for i in floors.size():
		_comp[i] = find.call(i)
		_comp_n[_comp[i]] = int(_comp_n.get(_comp[i], 0)) + 1
	counts["patches"] = _comp_n.size()
	secs["link"] = (Time.get_ticks_msec() - t0) / 1000.0


## 3. Each small patch off the course: drop the runner in it and try to leave (8 directions, a run,
## a run with jumps, a slide-jump; 3 s each). Leaving: 4 m past the patch, 1.2 m above it, a fall, or
## a respawn. Stuck when no try leaves.
func audit_stuck(sim: Sim, max_patches := 80) -> void:
	var t0 := Time.get_ticks_msec()
	var p := level.player
	var members := {}
	for i in floors.size():
		var c := _comp[i]
		if int(_comp_n[c]) > SMALL_POCKET:
			continue
		if not members.has(c):
			members[c] = []
		members[c].append(i)
	var keys := members.keys()
	# the ones nearest the course first (where a runner is likeliest to land)
	keys.sort_custom(func(a, b): return route_dist(floors[members[a][0]][0]) < route_dist(floors[members[b][0]][0]))
	var tried := 0
	var stuck := 0
	for c in keys:
		if tried >= max_patches:
			break
		var ids: Array = members[c]
		var box := AABB(floors[ids[0]][0], Vector3.ZERO)
		for i in ids:
			box = box.expand(floors[i][0])
		tried += 1
		var start: Vector3 = floors[ids[ids.size() / 2]][0]
		var left := false
		var how := ""
		for mode in ["run", "jump", "slide"]:
			for k in 8:
				var yaw := TAU * k / 8.0
				var r := _try_leave(sim, p, start, yaw, mode, box)
				if r != "":
					left = true
					how = r
					break
			if left:
				break
		_count("stuck", "left_" + (how if left else "never"))
		if OS.has_environment("CLIP_DEBUG"):
			print("POCKET %s %d cells box %s left %s" % [start, ids.size(), box, how])
		if not left:
			stuck += 1
			add("stuck", "pocket", start, float(ids.size()) * CELL * CELL, "a %d m² pocket (%.1f x %.1f m, %.1f m under the course) the runner can't leave in 24 tries"
				% [ids.size() * 4, box.size.x + CELL, box.size.z + CELL, _under_course(start)], {"route_d": snappedf(route_dist(start), 0.1)})
	_count("stuck", "pockets_tried", tried)
	_count("stuck", "stuck", stuck)
	secs["stuck"] = (Time.get_ticks_msec() - t0) / 1000.0


func _under_course(p: Vector3) -> float:
	var best := INF
	for pl in lines:
		for w in pl:
			if Vector2(w.x - p.x, w.z - p.z).length() < reach * 1.5:
				best = minf(best, w.y - p.y)
	return best if best < INF else 0.0


func _try_leave(sim: Sim, p: Player, start: Vector3, yaw: float, mode: String, box: AABB) -> String:
	## Out: a fall (2.5 m under the pocket), a death or respawn, a climb (on a floor 1.2 m over it),
	## a floor of a big walkable patch, or 30 m away.
	sim.place(start + Vector3.UP * 0.05, yaw, Vector3.ZERO, 0)
	Dims.reset(0)
	var deaths := p.deaths
	var out := ""
	for n in 360:
		var inp := PlayerInput.new()
		inp.move_y = 127
		if mode == "jump":
			inp.jump = (n % 48) >= 6 and (n % 48) < 30
		elif mode == "slide":
			inp.crouch = n >= 30 and n < 70
			inp.jump = n >= 60 and n < 90
		p.tick(inp, Sim.DT)
		var q := p.global_position
		if p.deaths != deaths:
			return "died"
		if q.y > box.end.y + 1.2 and p.on_floor:
			return "climbed"
		if q.y < box.position.y - 2.5:
			return "fell"
		if OS.has_environment("CLIP_DEBUG") and n % 30 == 0 and mode == "run" and yaw < 0.1:
			print("   t %d %s st %s fl %s" % [n, q.snapped(Vector3.ONE * 0.01), p.move_state, p.on_floor])
		# on a floor of a big walkable patch (the course's roofs, a street): out
		if p.on_floor and n % 6 == 0:
			for j in _fidx.get(Vector2i(floori(q.x / CELL), floori(q.z / CELL)), []):
				var fq: Vector3 = floors[j][0]
				if absf(fq.y - q.y) < 0.6 and int(_comp_n[_comp[j]]) > SMALL_POCKET:
					return "reached"
		if Vector2(q.x - start.x, q.z - start.z).length() > 30.0:
			return "ran"
	return out


## 4. Flat runs at race speed from floor cells near the course: a tick that loses speed fast, or
## pops the runner up, where the floor is flat and the way clear, is a snag (a collider seam).
func audit_snag(sim: Sim, max_runs := 600, speed := 14.0) -> void:
	var t0 := Time.get_ticks_msec()
	var p := level.player
	var cand := []
	for i in floors.size():
		var fp: Vector3 = floors[i][0]
		if int(_comp_n.get(_comp[i], 0)) > SMALL_POCKET and (lines.is_empty() or route_dist(fp) < 4.0) and float(floors[i][1]) > 0.995:
			cand.append(i)
	cand.shuffle()
	var runs := 0
	var snags := 0
	var dirs := []
	for k in 8:
		dirs.append(Vector3(sin(TAU * k / 8.0), 0, cos(TAU * k / 8.0)))
	for i in cand:
		if runs >= max_runs:
			break
		var start: Vector3 = floors[i][0]
		var d: Vector3 = dirs[rng.randi_range(0, 7)]
		var w := _walk(start, d, 8.0)
		if float(w[0]) < 0.999 or not bool(w[2]):
			continue
		runs += 1
		var yaw := atan2(-d.x, -d.z)
		sim.place(start + Vector3.UP * 0.02, yaw, d * speed, 0)
		Dims.reset(0)
		var prev_h := speed
		var prev_y := start.y
		var worst := 0.0
		var pop := 0.0
		var at := start
		var drops := []
		var bumps := p.bump_outs
		for n in 46:
			var inp := PlayerInput.new()
			inp.move_y = 127
			p.tick(inp, Sim.DT)
			if n < 3:
				prev_h = p.hspeed
				prev_y = p.global_position.y
				continue
			var dh := prev_h - p.hspeed
			drops.append(dh)
			var dy := absf(p.global_position.y - prev_y)
			if p.on_floor and p.move_state == Player.Move.GROUND:
				if dh > worst:
					worst = dh
					at = p.global_position
				if dy > pop:
					pop = dy
					if dy > 0.04:
						at = p.global_position
			prev_h = p.hspeed
			prev_y = p.global_position.y
		drops.sort()
		var med: float = drops[drops.size() / 2] if not drops.is_empty() else 0.0
		if (worst > maxf(1.0, med * 6.0) or pop > 0.04) and p.bump_outs == bumps:
			snags += 1
			add("snag", "pop" if pop > 0.04 else "speed_loss", at, maxf(worst, pop * 20.0),
				"a flat run at %.0f m/s %s (floor flat to 2 cm, the way clear)" % [speed, ("pops %.2f m up in a tick" % pop) if pop > 0.04 else ("loses %.1f m/s in a tick (typical %.2f)" % [worst, med])],
				{"dir": [snappedf(d.x, 0.01), 0, snappedf(d.z, 0.01)], "route_d": snappedf(route_dist(at), 0.1)})
	_count("snag", "runs", runs)
	_count("snag", "snags", snags)
	secs["snag"] = (Time.get_ticks_msec() - t0) / 1000.0


# ---- 5. the route bot's real run -------------------------------------------------------------

## Watches one tick of a real run (call after the frame, so the camera has moved). Adds speed lost
## on flat ground or off a wall-run, the first-person camera inside geometry, and the replay chase
## camera inside walls.
var _w := {}
const CAM_TICKS := 4  ## ticks in one 2 m spot before a camera clip is reported

func watch_reset(p: Player) -> void:
	_w = {"h": p.hspeed, "y": p.global_position.y, "st": int(p.move_state), "fl": p.on_floor, "bumps": p.bump_outs,
		"chase": p.global_position + Vector3.UP * 3.7, "n": 0, "cam_hits": {}, "chase_hits": {}, "snags": {}}


func watch(p: Player, chase := true) -> void:
	var st := int(p.move_state)
	var h := p.hspeed
	var pos := p.global_position
	_w["n"] = int(_w["n"]) + 1
	var dim := Dims.dim()
	var mask := Dims.mask_for(dim)
	# speed lost in one tick on the ground (no move, no shift, no landing, no wall ahead)
	var dh: float = float(_w["h"]) - h
	var mantled: bool = p.mantle_to != (_w.get("mt", p.mantle_to) as Vector3) or st == Player.Move.MANTLE or int(_w["st"]) == Player.Move.MANTLE
	_w["mt"] = p.mantle_to
	if int(_w["n"]) > 30 and dh > 2.5 and not mantled and p.last_tech == "" and p.last_event == DimState.Event.NONE and p.bump_outs == int(_w["bumps"]):
		var kind := ""
		if bool(_w["fl"]) and p.on_floor and int(_w["st"]) == Player.Move.GROUND and st == Player.Move.GROUND and p.since_land > 0.2:
			kind = "bot_ground_loss"
		elif int(_w["st"]) == Player.Move.WALLRUN and st != Player.Move.WALLRUN:
			kind = "bot_wallrun_loss"
		if kind != "":
			var fwd := Vector3(p.velocity.x, 0, p.velocity.z).normalized() if h > 0.5 else -p.global_transform.basis.z
			_ray.collision_mask = mask
			_ray.from = pos + Vector3.UP * 1.0
			_ray.to = _ray.from + fwd * 0.9
			var wall := not _space.intersect_ray(_ray).is_empty()
			_snag_add(kind + ("_wall_ahead" if wall else ""), pos, dh, "%.1f -> %.1f m/s in a tick (%s)" % [float(_w["h"]), h, Player.Move.keys()[int(_w["st"])]])
	# the first-person camera: its near plane (3 cm, up to 110 deg) fits in a 6 cm ball
	var cam := p.camera.global_position if p.camera else pos + Vector3.UP * 1.62
	if _cam_in(pos, cam, mask):
		_hit_add("cam_hits", cam, "solid", Player.Move.keys()[st])
	elif _proxy and _cam_in(pos, cam, CAM_PROXY):
		_hit_add("cam_hits", cam, "drawn", Player.Move.keys()[st])
	if chase:
		# the replay chase camera (scripts/ghost/replay_view.gd _place_cam, mode 0), eased as it is
		var yaw := p.yaw
		var fwd := Vector3(-sin(yaw), 0, -cos(yaw))
		var aim := pos + Vector3.UP * 1.3
		var best := aim + Vector3.UP * 2.0
		var best_f := -1.0
		for off in [Vector3(0, 2.4, 0) - fwd * 5.5, Vector3(0, 4.5, 0) - fwd * 3.5, Vector3(0, 6.5, 0) - fwd * 1.0]:
			var f := _clear(aim, aim + off, maxi(dim, 0))
			if f > best_f:
				best_f = f
				best = aim + off * maxf(f - 0.03, 0.12)
			if f >= 0.85:
				break
		var k := 1.0 - exp(-Sim.DT * 6.0)
		var c: Vector3 = (_w["chase"] as Vector3).lerp(best, k)
		_w["chase"] = c
		if _hit(c, mask, 0.1) or _inside(c, mask):
			_hit_add("chase_hits", c, "solid", "")
	_w["h"] = h
	_w["y"] = pos.y
	_w["st"] = st
	_w["fl"] = p.on_floor
	_w["bumps"] = p.bump_outs


## The near plane in or through geometry: a 6 cm ball at the eye, or the line from the body's axis
## (at eye height, inside the body's clear space) out to 6 cm past the eye meets something.
func _cam_in(pos: Vector3, cam: Vector3, mask: int) -> bool:
	# (inside: only for real colliders; the stand-in is one open mesh for the whole city, so its
	# inside-test by ray parity means nothing)
	if _hit(cam, mask, 0.06) or (mask != CAM_PROXY and _inside(cam, mask)):
		return true
	var axis := Vector3(pos.x, cam.y, pos.z)
	var out := cam - axis
	if out.length() < 0.01:
		return false
	_ray.collision_mask = mask
	_ray.from = axis
	_ray.to = cam + out.normalized() * 0.06
	return not _space.intersect_ray(_ray).is_empty()


func _clear(from: Vector3, to: Vector3, gear: int) -> float:
	var q := PhysicsShapeQueryParameters3D.new()
	var ball := SphereShape3D.new()
	ball.radius = 0.35
	q.shape = ball
	q.transform = Transform3D(Basis.IDENTITY, from)
	q.motion = to - from
	q.collision_mask = Dims.mask_for(gear)
	q.exclude = _excl
	var frac := _space.cast_motion(q)
	return frac[0] if frac.size() == 2 else 1.0


func _hit_add(key: String, at: Vector3, what: String, state: String) -> void:
	var cells: Dictionary = _w[key]
	var k := Vector3i(floori(at.x / 2.0), floori(at.y / 2.0), floori(at.z / 2.0))
	if not cells.has(k):
		cells[k] = {"n": 0, "pos": at, "what": what, "state": state}
	cells[k]["n"] = int(cells[k]["n"]) + 1


func _snag_add(kind: String, at: Vector3, dh: float, note: String) -> void:
	var cells: Dictionary = _w["snags"]
	var k := [kind, Vector3i(floori(at.x / 2.0), floori(at.y / 2.0), floori(at.z / 2.0))]
	if not cells.has(k) or float(cells[k]["dh"]) < dh:
		cells[k] = {"kind": kind, "pos": at, "dh": dh, "note": note}


## The tag of the drawn triangle nearest p (within 0.5 m).
func _tag_near(p: Vector3) -> String:
	var best := 0.5
	var tag := ""
	for t in _tt.size():
		var a := _ta[t * 3]
		var b := _ta[t * 3 + 1]
		var c := _ta[t * 3 + 2]
		if not AABB(a, Vector3.ZERO).expand(b).expand(c).grow(best).has_point(p):
			continue
		var n := (b - a).cross(c - a)
		if n.length_squared() < 1e-10:
			continue
		var d := absf((p - a).dot(n.normalized()))
		if d < best:
			best = d
			tag = _tags[_tt[t]]
	return tag


## The run's findings (call once at its end).
func watch_end(run: String) -> void:
	for k in _w["cam_hits"]:
		var c: Dictionary = _w["cam_hits"][k]
		_count("camera", "fp_" + String(c["what"]))
		if int(c["n"]) < CAM_TICKS:
			continue  # (a tick or two: the near plane grazing a corner, gone before it's drawn twice)
		var tg := _tag_near(c["pos"]) if String(c["what"]) == "drawn" else ""
		add("camera", "fp_cam_" + String(c["what"]), c["pos"], float(c["n"]), "first-person camera in %s geometry %d ticks (%s, %s)%s" % [c["what"], c["n"], c["state"], run, (" " + tg) if tg != "" else ""], {"tag": tg})
	for k in _w["chase_hits"]:
		var c: Dictionary = _w["chase_hits"][k]
		_count("camera", "chase")
		if int(c["n"]) < CAM_TICKS:
			continue
		add("camera", "chase_cam_in_wall", c["pos"], float(c["n"]), "replay chase camera inside a wall %d ticks (%s)" % [c["n"], run])
	for k in _w["snags"]:
		var s: Dictionary = _w["snags"][k]
		_count("run", s["kind"])
		add("run", s["kind"], s["pos"], float(s["dh"]), "%s (%s)" % [s["note"], run])
	counts["run_ticks"] = int(counts.get("run_ticks", 0)) + int(_w["n"])


# ---- 6. a jump's flight through the real colliders (Endless) ---------------------------------

## The flight from a takeoff waypoint a to its landing c (the Endless generator's model: TAKEOFF short
## of the lip, flight_dy every 25 ms, at each speed), the body (0.3 m round, 0.3 to 2.0 m up) swept
## through what's really there. "" when clear, else what it meets and where.
func arc_check(a: Vector3, c: Vector3, mask: int, speeds: Array, takeoff := 0.6) -> Dictionary:
	var dir := Vector3(c.x - a.x, 0, c.z - a.z)
	var span := dir.length()
	if span < 0.5:
		return {}
	dir = dir / span
	var start := a - dir * takeoff
	var land_dy := c.y - a.y
	var body := CylinderShape3D.new()
	body.radius = 0.3
	body.height = 1.7
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = body
	q.collision_mask = mask
	q.exclude = _excl
	for v in speeds:
		var prev := start
		for k in flight_dy.size():
			var dyk: float = flight_dy[k]
			var at: Vector3 = start + dir * (float(v) * 0.025 * float(k + 1)) + Vector3.UP * dyk
			if dyk < land_dy - 0.1:
				break
			q.transform = Transform3D(Basis.IDENTITY, prev + Vector3.UP * 1.15)
			q.motion = at - prev
			var fr := _space.cast_motion(q)
			if fr.size() == 2 and float(fr[0]) < 1.0:
				var hit_at := prev + (at - prev) * float(fr[1]) + Vector3.UP * 1.15
				q.transform = Transform3D(Basis.IDENTITY, hit_at)
				q.motion = Vector3.ZERO
				var info := _space.get_rest_info(q)
				var what := "?"
				if info.has("collider_id"):
					var o := instance_from_id(int(info["collider_id"]))
					what = _node_tag(o, "") if o is Node else "?"
				var along := (hit_at - start).dot(dir)
				return {"at": hit_at, "v": v, "along": along, "span": span + takeoff, "what": what.strip_edges(),
					"normal": info.get("normal", Vector3.ZERO)}
			prev = at
	return {}


func report() -> Dictionary:
	return {"map": label, "counts": counts, "secs": secs, "findings": findings}
