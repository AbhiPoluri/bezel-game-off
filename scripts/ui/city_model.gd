class_name CityModel
extends RefCounted
## The Levels glass's city (owner 2026-11-26: "not the stock world image": an axonometric model of the
## city from its map, in ink greys; the reference is scratchpad glass/iso.py at ROT=-45). Each block,
## extrude and cylinder is a turned box; the view turns so the start is lower left and the goal upper
## right, 35 degrees up, drawn back to front; tops lighter by height, sides by the way they face; a few
## warm windows on the tall ones; the start and goal as dots in the level's colour with a glow and a
## dashed line between (left off for Random city). The map is read and projected on a worker thread
## (no 3D level is built), then drawn once into a SubViewport kept on the root; a few are kept (LRU).

const SIZE := 900            ## px of the model's square texture
const KEEP := 16             ## models kept (Random city's four, Endless's, a screen of places)
const INK := Color("#0a0c10")
const ROT := -45.0           ## the reference's ROT
const BZM_DIR := "res://data/bzm/"
const MapPackDec := preload("res://scripts/maps/map_pack.gd")

static var _cache := {}      ## key -> {vp: SubViewport, tex: Texture2D, at: ms ready}
static var _order: Array = []
static var _jobs := {}       ## key -> {task: int, out: Dictionary}


## The map file for a level path (its .json, or the shipped .json.gz), or "".
static func file_for(path: String) -> String:
	if path.ends_with(".tscn"):
		return path if ResourceLoader.exists(path) else ""
	if not path.ends_with(".json"):
		return ""
	# (the compact pack first: the web build carries every city this way, and it reads fastest;
	# scripts/maps/map_io.gd reads them the same way)
	var bzm := BZM_DIR + path.get_file().get_basename() + ".bzm"
	if FileAccess.file_exists(bzm):
		return bzm
	if FileAccess.file_exists(path):
		return path
	if FileAccess.file_exists(path + ".gz"):
		return path + ".gz"
	return ""


static func can_draw(path: String) -> bool:
	if DisplayServer.get_name() == "headless":
		return false  # (nothing's drawn there: no work for it)
	return file_for(path) != "" or _remote(path)


## A city that isn't in this build's pack but downloads when it's played (the web build and the
## desktop client carry 16 cities; the rest come from beside the page or the site, MapIO): its model
## is drawn from the download (owner 2026-11-30: "map preview for daily and coop sometimes doesnt
## show": a Daily or a co-op pick outside the 16 had no file, so no model).
static func _remote(path: String) -> bool:
	if not (path.begins_with("res://data/maps/city_") and path.ends_with(".json")):
		return false
	if OS.has_feature("web"):
		return true
	var ml := Engine.get_main_loop() as SceneTree
	var client := ml.root.get_node_or_null(^"/root/Client") if ml else null
	return client != null and bool(client.call("on"))


static var _maps := {}      ## path -> its downloaded map (for a city outside the pack)
static var _fetching := {}  ## path -> true while it downloads, or the ms it failed (retried after 10 s)


## The downloaded map for path, or {} while it comes (it asks for it once).
static func _fetched(tree: SceneTree, path: String) -> Dictionary:
	if _maps.has(path):
		return _maps[path]
	var f = _fetching.get(path)
	if f is bool or (f is int and Time.get_ticks_msec() - int(f) < 10000):
		return {}
	_fetching[path] = true
	var io := MapIO.new()
	tree.root.add_child.call_deferred(io)  # (the root may be busy setting up children right now)
	(func():
		await tree.process_frame
		var m: Dictionary = await io._fetch_city(path.get_file().get_basename())
		if m.is_empty():
			_fetching[path] = Time.get_ticks_msec()
		else:
			_maps[path] = m
			_fetching.erase(path)
			while _maps.size() > KEEP:
				_maps.erase(_maps.keys()[0])
		io.queue_free()
	).call()
	return {}


## Wait for the models still being made (before the game or a level goes: a worker thread mustn't
## outlive what it reads).
static func drain() -> void:
	for k in _jobs.keys():
		WorkerThreadPool.wait_for_task_completion(int(_jobs[k]["task"]))
	_jobs.clear()


## The model's texture when it's ready (null while it's being made: it asks for it). `ready_ms`
## gets the time it was drawn, for a fade in.
static func texture(tree: SceneTree, path: String, band: Color, marks: bool) -> Dictionary:
	var key := "%s|%s|%s" % [path, band.to_html(false), marks]
	if _cache.has(key):
		_order.erase(key)
		_order.append(key)
		return _cache[key]
	if not _jobs.has(key):
		var job := {"out": {}}
		var f := file_for(path)
		var pre := {}
		if f == "":
			pre = _fetched(tree, path)
			if pre.is_empty():
				return {}
		var sd := absi(path.hash())
		job["task"] = WorkerThreadPool.add_task(func(): job["out"] = _build(f, band, marks, sd, pre), false, "city model")
		_jobs[key] = job
		return {}
	var jb: Dictionary = _jobs[key]
	if not WorkerThreadPool.is_task_completed(int(jb["task"])):
		return {}
	WorkerThreadPool.wait_for_task_completion(int(jb["task"]))
	_jobs.erase(key)
	var vp := SubViewport.new()
	vp.size = Vector2i(SIZE, SIZE)
	vp.disable_3d = true
	vp.transparent_bg = false
	vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	var dr := Drawer.new()
	dr.data = jb["out"]
	vp.add_child(dr)
	tree.root.add_child(vp)
	var e := {"vp": vp, "tex": vp.get_texture(), "at": Time.get_ticks_msec()}
	_cache[key] = e
	_order.append(key)
	while _order.size() > KEEP:
		var old: String = _order.pop_front()
		var o: Dictionary = _cache[old]
		_cache.erase(old)
		if is_instance_valid(o["vp"]):
			(o["vp"] as Node).queue_free()
	return e


## Read the map and project it (worker thread): polygons in draw order, window dots, the marks.
static func _build(file: String, band: Color, marks: bool, sd: int, pre := {}) -> Dictionary:
	if file == "" and pre.is_empty():
		return {}
	var map := {}
	if not pre.is_empty():
		map = pre
	elif file.ends_with(".tscn"):
		map = _scene_map(file)
	elif file.ends_with(".bzm"):
		map = MapPackDec.decode(FileAccess.get_file_as_bytes(file))
	else:
		var text := ""
		if file.ends_with(".gz"):
			text = FileAccess.get_file_as_bytes(file).decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		else:
			text = FileAccess.get_file_as_string(file)
		var js := JSON.new()
		if js.parse(text) != OK or not (js.data is Dictionary):
			return {}
		map = js.data
	var pieces: Array = map.get("pieces", [])
	var st := Vector3.ZERO
	var gl := Vector3(0, 0, -100)
	var found := 0
	var boxes := []  # [corners (4 x Vector2 xz), top, bottom]
	for p in pieces:
		if not (p is Dictionary):
			continue
		var kind := String(p.get("kind", ""))
		if kind == "trigger":
			var tp: Array = p.get("pos", [0, 0, 0])
			if String(p.get("trigger", "")) == "start":
				st = Vector3(tp[0], tp[1], tp[2])
				found |= 1
			elif String(p.get("trigger", "")) == "goal":
				gl = Vector3(tp[0], tp[1], tp[2])
				found |= 2
			continue
		if not kind in ["block", "extrude", "cyl"] or not p.has("size"):
			continue
		var sz: Array = p["size"]
		var sx := float(sz[0])
		var sy := float(sz[1])
		var szz := float(sz[2])
		if sx * szz < 4.0:
			continue
		var ps: Array = p.get("pos", [0, 0, 0])
		var ry := deg_to_rad(float((p.get("rot", [0, 0, 0]) as Array)[1]))
		var c := cos(ry)
		var s := sin(ry)
		var cs := []
		for d in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
			var hx: float = d.x * sx * 0.5
			var hz: float = d.y * szz * 0.5
			cs.append(Vector2(float(ps[0]) + hx * c + hz * s, float(ps[2]) - hx * s + hz * c))
		boxes.append([cs, float(ps[1]) + sy * 0.5, float(ps[1]) - sy * 0.5])
	if boxes.is_empty():
		return {}
	if found != 3:
		marks = false  # (no start and goal to show, e.g. the Gauntlet's hub: framed whole, unmarked)
	# the view: start lower left, goal upper right, 35 degrees up
	var ax := atan2(gl.z - st.z, gl.x - st.x)
	var rot := -ax + deg_to_rad(ROT)
	var el := deg_to_rad(35.0)
	var mid := (st + gl) * 0.5
	var cr := cos(rot)
	var sr := sin(rot)
	var se := sin(el)
	var ce := cos(el)
	var proj := func(x: float, y: float, z: float) -> Vector3:
		var dx := x - mid.x
		var dz := z - mid.z
		var xr := dx * cr - dz * sr
		var zr := dx * sr + dz * cr
		return Vector3(xr, zr * se - (y - mid.y) * ce, zr)
	var a: Vector3 = proj.call(st.x, st.y, st.z)
	var b: Vector3 = proj.call(gl.x, gl.y, gl.z)
	var k := SIZE * 0.62 / maxf(Vector2(b.x - a.x, b.y - a.y).length(), 1.0)
	var ox := SIZE * 0.5 - k * (a.x + b.x) * 0.5
	var oy := SIZE * 0.5 - k * (a.y + b.y) * 0.5
	if not marks:
		# (no start or goal to frame on: the whole city in the glass's middle, inside its round edge;
		# owner 2026-11-26 "the images in the ring arent right" when it filled the glass edge to edge)
		var xs := PackedFloat32Array()
		var ys := PackedFloat32Array()
		for bx in boxes:
			for q in bx[0]:
				var u: Vector3 = proj.call(q.x, bx[1], q.y)
				xs.append(u.x)
				ys.append(u.y)
				var w: Vector3 = proj.call(q.x, bx[2], q.y)
				ys.append(w.y)
		xs.sort()
		ys.sort()
		var x0: float = xs[int(xs.size() * 0.03)]
		var x1: float = xs[int(xs.size() * 0.97)]
		var y0: float = ys[int(ys.size() * 0.03)]
		var y1: float = ys[int(ys.size() * 0.97)]
		k = SIZE * 0.66 / maxf(maxf(x1 - x0, y1 - y0), 1.0)
		ox = SIZE * 0.5 - k * (x0 + x1) * 0.5
		oy = SIZE * 0.44 - k * (y0 + y1) * 0.5  # (a little high: the number sits in the lower third)
	var tops := PackedFloat32Array()
	for bx in boxes:
		tops.append(bx[1])
	tops.sort()
	var lo: float = tops[int(tops.size() * 0.05)]
	var hi: float = tops[mini(int(tops.size() * 0.98), tops.size() - 1)]
	var sun := rot + 0.9
	# back to front (the reference's order)
	var keyed := []
	for i in boxes.size():
		var bx: Array = boxes[i]
		var zs := 0.0
		for q in bx[0]:
			zs += (proj.call(q.x, bx[1], q.y) as Vector3).z
		keyed.append([-zs * 0.25, i])
	keyed.sort_custom(func(p, q): return p[0] < q[0])
	var tv := PackedVector2Array()  # (every face as two triangles, drawn as one mesh: owner 2026-11-26,
	var tc := PackedColorArray()    # hovering the Levels rows hitched ~0.1-2 s drawing 18k polygons one by one)
	var tint := Vector3(1.0, 1.03, 1.1)
	var col := func(v: float, f: float) -> Color:
		return Color(clampf(tint.x * v * f, 0, 1), clampf(tint.y * v * f, 0, 1), clampf(tint.z * v * f, 0, 1))
	for kk in keyed:
		var bx: Array = boxes[kk[1]]
		var cs: Array = bx[0]
		var top: float = bx[1]
		var bot: float = bx[2]
		var h := clampf((top - lo) / (hi - lo + 0.000001), 0.0, 1.0)
		var base := 0.16 + 0.40 * h
		var pt := PackedVector2Array()
		var pb := PackedVector2Array()
		for q in cs:
			var u: Vector3 = proj.call(q.x, top, q.y)
			var w: Vector3 = proj.call(q.x, bot, q.y)
			pt.append(Vector2(ox + k * u.x, oy + k * u.y))
			pb.append(Vector2(ox + k * w.x, oy + k * w.y))
		for i in 4:
			var j := (i + 1) % 4
			var ex: float = cs[j].x - cs[i].x
			var ez: float = cs[j].y - cs[i].y
			var ln := sqrt(ex * ex + ez * ez) + 0.000001
			var f := 0.5 + 0.28 * ((ez / ln) * cos(sun) + (-ex / ln) * sin(sun))
			_quad(tv, tc, pt[i], pt[j], pb[j], pb[i], (col.call(base * 0.8, f) as Color).linear_to_srgb())
		_quad(tv, tc, pt[0], pt[1], pt[2], pt[3], (col.call(base, 1.2) as Color).linear_to_srgb())
	# warm windows on some tall ones
	var rng := RandomNumberGenerator.new()
	rng.seed = sd
	var dots := PackedVector2Array()
	for bx in boxes:
		var cs: Array = bx[0]
		if bx[1] - lo > (hi - lo) * 0.45 and rng.randf() < 0.18:
			for _n in rng.randi_range(2, 7):
				var u := rng.randf()
				var v := rng.randf_range(0.25, 0.92)
				var x: float = cs[0].x * (1.0 - u) + cs[1].x * u
				var z: float = cs[0].y * (1.0 - u) + cs[1].y * u
				var q: Vector3 = proj.call(x, bx[2] + (bx[1] - bx[2]) * v, z)
				dots.append(Vector2(ox + k * q.x, oy + k * q.y))
	return {"tv": tv, "tc": tc, "dots": dots, "marks": marks, "band": band,
		"start": Vector2(ox + k * a.x, oy + k * a.y), "goal": Vector2(ox + k * b.x, oy + k * b.y)}


## A hand-made route's boxes, as a map's pieces: every CSGBox3D (and MeshInstance3D with a BoxMesh) in the
## scene's packed state, placed by its parents' transforms; the Spawn marker is the start, a node named
## like goal the goal. Read from the PackedScene's state, so nothing is made (safe off the main thread).
static func _scene_map(file: String) -> Dictionary:
	var ps := ResourceLoader.load(file, "PackedScene") as PackedScene
	if ps == null:
		return {}
	var stt := ps.get_state()
	var xf := {}  # node path -> global Transform3D
	var pieces := []
	var start := Vector3.INF
	var goal := Vector3.INF
	for i in stt.get_node_count():
		var path := String(stt.get_node_path(i))
		var parent := String(stt.get_node_path(i, true))
		var local := Transform3D.IDENTITY
		var pos := Vector3.ZERO
		var rot := Vector3.ZERO
		var scl := Vector3.ONE
		var parts := false  # (Godot 4 scenes keep position / rotation / scale, not a transform)
		var size := Vector3(2, 2, 2)
		var is_box := false
		var typ := String(stt.get_node_type(i))
		for j in stt.get_node_property_count(i):
			var pn := String(stt.get_node_property_name(i, j))
			var pv = stt.get_node_property_value(i, j)
			if pn == "transform" and pv is Transform3D:
				local = pv
			elif pn == "position" and pv is Vector3:
				pos = pv
				parts = true
			elif pn == "rotation" and pv is Vector3:
				rot = pv
				parts = true
			elif pn == "rotation_degrees" and pv is Vector3:
				rot = pv * (PI / 180.0)
				parts = true
			elif pn == "scale" and pv is Vector3:
				scl = pv
				parts = true
			elif pn == "size" and pv is Vector3:
				size = pv
			elif pn == "mesh" and pv is BoxMesh:
				size = (pv as BoxMesh).size
				is_box = true
		if parts:
			local = Transform3D(Basis.from_euler(rot).scaled(scl), pos)
		if typ == "CSGBox3D":
			is_box = true
		var g := Transform3D.IDENTITY  # (the scene's root sits at the origin)
		if i > 0:
			g = (xf.get(parent, Transform3D.IDENTITY) as Transform3D) * local
		xf[path] = g
		var nm := String(stt.get_node_name(i)).to_lower()
		if nm == "spawn":
			start = g.origin
		elif nm.begins_with("goal") and not is_box:
			goal = g.origin
		if is_box:
			var sc := g.basis.get_scale()
			var yaw := rad_to_deg(g.basis.get_euler().y)
			pieces.append({"kind": "block", "pos": [g.origin.x, g.origin.y, g.origin.z],
				"size": [size.x * sc.x, size.y * sc.y, size.z * sc.z], "rot": [0.0, yaw, 0.0]})
			if goal == Vector3.INF and nm.begins_with("goal"):
				goal = g.origin + Vector3(0, size.y * sc.y * 0.5, 0)
	if start != Vector3.INF:
		pieces.append({"kind": "trigger", "trigger": "start", "pos": [start.x, start.y, start.z]})
	if goal != Vector3.INF:
		pieces.append({"kind": "trigger", "trigger": "goal", "pos": [goal.x, goal.y, goal.z]})
	return {"pieces": pieces}


static func _quad(tv: PackedVector2Array, tc: PackedColorArray, a: Vector2, b: Vector2, c: Vector2, d: Vector2, col: Color) -> void:
	tv.append_array([a, b, c, a, c, d])
	for _i in 6:
		tc.append(col)


## Draws one model, once (its SubViewport renders it a single time).
class Drawer extends Node2D:
	const K := SIZE / 1100.0  ## the reference was drawn at 1100 px
	var data := {}
	var _mesh: ArrayMesh

	## (the SubViewport's texture comes back through an sRGB-to-linear step in the Compatibility
	## renderer: the colours go in lifted so they come out as the reference's; drawn as is, the model
	## shows near black)
	static func _c(c: Color) -> Color:
		return c.linear_to_srgb()

	func _draw() -> void:
		draw_rect(Rect2(0, 0, SIZE, SIZE), _c(INK))
		if data.is_empty():
			return
		var tv: PackedVector2Array = data["tv"]
		if not tv.is_empty():
			var arr := []
			arr.resize(Mesh.ARRAY_MAX)
			arr[Mesh.ARRAY_VERTEX] = tv
			arr[Mesh.ARRAY_COLOR] = data["tc"]
			_mesh = ArrayMesh.new()  # (kept: the canvas holds only its RID, freed with the last reference)
			_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			draw_mesh(_mesh, null)
		var warm := _c(Color8(255, 196, 118))
		for d in data["dots"]:
			draw_rect(Rect2(d - Vector2(1.6, 1.1) * K, Vector2(3.2, 2.2) * K), warm)
		if not bool(data["marks"]):
			return
		var bc: Color = _c(data["band"])
		var s: Vector2 = data["start"]
		var g: Vector2 = data["goal"]
		# a soft glow round each (rings of falling light, added)
		for pr in [[s, 95.0 * K], [g, 125.0 * K]]:
			for i in 16:
				var r: float = pr[1] * (1.0 - i / 16.0)
				draw_circle(pr[0], r, Color(bc, 0.07))
		draw_dashed_line(s, g, bc, 5.0 * K, 20.0 * K)
		draw_circle(s, 17.0 * K, _c(INK))
		draw_circle(s, 13.0 * K, bc)
		draw_circle(g, 23.0 * K, _c(INK))
		draw_circle(g, 19.0 * K, bc)
