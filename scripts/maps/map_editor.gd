class_name MapEditor
extends Node3D
## Bezel's map editor (owner, 2026-11-14: "make me a map editor... we brainstorm stuff for the
## level, you make the stuff and I'll place everything", "also want the ability for you to come
## in and edit as well"). In-game, works in the browser build. F1 from any level opens it.
##
## A map is plain JSON (MapData); this edits it, MapPreview shows it, MapBuilder plays it, and
## MapIO saves it into data/maps (directly, or through tools/dev_server.py from the browser).
## When the file changes on disk (Claude edited it), the editor reloads it.
##
## Controls (also on the in-editor help, H):
##   Right mouse held: look. WASD fly, Q/E down/up, Shift faster, wheel: fly speed.
##   Left click: place the palette item, or select; drag the arrows to move, the cubes to resize.
##   Del delete, Ctrl+D duplicate, R / Shift+R turn 90 / 15 degrees, F focus, Esc cancel.
##   Arrows / PgUp PgDn: nudge the selection by the grid. G: grid size. [ ]: work height.
##   1-4: look at one gear (Still..Redline), 0: all gears.
##   Ctrl+Z / Ctrl+Y undo / redo, Ctrl+S save.  F5: play from here, Shift+F5: play from spawn,
##   F5 or F1 again: back to editing.

const GRIDS := [0.25, 0.5, 1.0, 2.0, 4.0]
const UNDO_MAX := 120
const LAST_MAP := "user://map_editor_last.txt"

var map := {}
var map_name := "untitled"
var selected := ""  ## piece id
var placing := {}  ## the palette preset being placed ({} = none)
var place_band := -1
var grid_i := 2
var work_y := 0.0
var dirty := false

var io: MapIO
var preview: MapPreview
var ui: MapEditorUI
var cam: Camera3D
var _yaw := 0.0
var _pitch := -0.3
var _fly_speed := 14.0
var _looking := false
var _undo: Array[String] = []
var _redo: Array[String] = []
var _gizmo: Node3D
var _ghost: MeshInstance3D
var _grid_mesh: MeshInstance3D
var _drag := {}  ## the handle being dragged
var _playing: Level
var _known_mtime := -1
var _poll := 0.0
var _env: WorldEnvironment
var _sun: DirectionalLight3D


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	Menu.booted = true
	io = MapIO.new()
	add_child(io)
	io.note.connect(func(t): ui.status(t))
	_env = WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.07, 0.075, 0.085)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.75, 0.78, 0.85)
	env.ambient_light_energy = 0.9
	_env.environment = env
	add_child(_env)
	_sun = DirectionalLight3D.new()
	_sun.rotation_degrees = Vector3(-55, 35, 0)
	_sun.light_energy = 0.9
	add_child(_sun)
	preview = MapPreview.new()
	add_child(preview)
	cam = Camera3D.new()
	cam.fov = 75.0
	cam.far = 1500.0
	add_child(cam)
	cam.make_current()
	_gizmo = Node3D.new()
	add_child(_gizmo)
	_ghost = MeshInstance3D.new()
	var gm := StandardMaterial3D.new()
	gm.albedo_color = Color(1, 1, 1, 0.25)
	gm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	gm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ghost.material_override = gm
	_ghost.visible = false
	add_child(_ghost)
	_grid_mesh = MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(400, 400)
	_grid_mesh.mesh = pm
	var gs := ShaderMaterial.new()
	gs.shader = preload("res://shaders/editor_grid.gdshader")
	_grid_mesh.material_override = gs
	add_child(_grid_mesh)
	ui = MapEditorUI.new()
	ui.editor = self
	add_child(ui)
	var start := "untitled"
	if FileAccess.file_exists(LAST_MAP):
		start = FileAccess.get_file_as_string(LAST_MAP).strip_edges()
	await open_map(start if start != "" else "untitled")


# ================================================================================================
# Maps
# ================================================================================================

func open_map(name: String) -> void:
	var m := await io.load_map(name)
	if m.is_empty():
		m = MapData.new_map(name)
		ui.status("New map: " + name)
	else:
		ui.status("Opened " + name)
	map = m
	map_name = name
	map["name"] = name
	selected = ""
	placing = {}
	_undo.clear()
	_redo.clear()
	dirty = false
	_known_mtime = await io.mtime(name)
	preview.rebuild(map)
	var sp := MapData.v3(map.get("spawn", {}).get("pos", [0, 0, 0]))
	cam.position = sp + Vector3(0, 6, 12)
	_yaw = 0.0
	_pitch = -0.35
	work_y = snappedf(sp.y, grid())
	_save_last()
	ui.refresh()


func save() -> void:
	var ok := await io.save_map(map_name, map)
	if ok:
		dirty = false
		_known_mtime = await io.mtime(map_name)
		ui.status("Saved " + map_name)
	else:
		ui.status("Couldn't save " + map_name)
	ui.refresh_title()


func _save_last() -> void:
	var f := FileAccess.open(LAST_MAP, FileAccess.WRITE)
	if f:
		f.store_string(map_name)


## Someone else changed the file (Claude, editing the JSON): take it, keeping the camera.
func _check_disk(dt: float) -> void:
	_poll -= dt
	if _poll > 0.0 or _playing:
		return
	_poll = 1.0
	var mt := await io.mtime(map_name)
	if mt <= 0 or _known_mtime <= 0 or mt <= _known_mtime:
		if mt > 0 and _known_mtime <= 0:
			_known_mtime = mt
		return
	_known_mtime = mt
	if dirty:
		ui.status("The map changed on disk. Ctrl+Shift+R to take it (your unsaved changes go).", 8.0)
		return
	await reload_from_disk()


func reload_from_disk() -> void:
	var m := await io.load_map(map_name)
	if m.is_empty():
		return
	_push_undo()
	map = m
	map["name"] = map_name
	dirty = false
	if not _piece(selected):
		selected = ""
	preview.rebuild(map)
	_update_gizmo()
	ui.refresh()
	ui.status("Reloaded " + map_name + " (changed on disk)")


# ================================================================================================
# Pieces
# ================================================================================================

func grid() -> float:
	return GRIDS[grid_i]


func _piece(id: String) -> Dictionary:
	for p in map.get("pieces", []):
		if String(p.get("id", "")) == id:
			return p
	return {}


func selected_piece() -> Dictionary:
	return _piece(selected)


func _new_id() -> String:
	var n := int(map.get("next_id", 1))
	var ids := {}
	for p in map.get("pieces", []):
		ids[String(p.get("id", ""))] = true
	while ids.has("p%d" % n):
		n += 1
	map["next_id"] = n + 1
	return "p%d" % n


func add_piece(p: Dictionary) -> void:
	_push_undo()
	p["id"] = _new_id()
	map["pieces"].append(p)
	preview.update_piece(p)
	select(p["id"])
	_changed()


## After a field of the selected piece changed (the inspector, a drag, a nudge).
func piece_changed(p: Dictionary, push := true) -> void:
	if push:
		_push_undo()
	preview.update_piece(p)
	_update_gizmo()
	_changed()


func delete_selected() -> void:
	if selected == "":
		return
	_push_undo()
	var ps: Array = map["pieces"]
	for i in ps.size():
		if String(ps[i].get("id", "")) == selected:
			ps.remove_at(i)
			break
	preview.remove_piece(selected)
	select("")
	_changed()


func duplicate_selected() -> void:
	var p := selected_piece()
	if p.is_empty():
		return
	var c: Dictionary = p.duplicate(true)
	var pos := MapData.v3(c.get("pos")) + Vector3(grid() * 2.0, 0, grid() * 2.0)
	c["pos"] = MapData.arr(pos)
	add_piece(c)


func select(id: String) -> void:
	selected = id
	_update_gizmo()
	ui.refresh()


func _changed() -> void:
	dirty = true
	ui.refresh_title()


func _push_undo() -> void:
	_undo.append(JSON.stringify(map))
	if _undo.size() > UNDO_MAX:
		_undo.pop_front()
	_redo.clear()


func undo() -> void:
	if _undo.is_empty():
		return
	_redo.append(JSON.stringify(map))
	_restore(_undo.pop_back())


func redo() -> void:
	if _redo.is_empty():
		return
	_undo.append(JSON.stringify(map))
	_restore(_redo.pop_back())


func _restore(text: String) -> void:
	var m = JSON.parse_string(text)
	if not (m is Dictionary):
		return
	map = m
	if _piece(selected).is_empty():
		selected = ""
	preview.rebuild(map)
	_update_gizmo()
	_changed()
	ui.refresh()


func turn_selected(deg: float) -> void:
	var p := selected_piece()
	if p.is_empty():
		return
	var kind := String(p.get("kind", ""))
	if kind in ["train", "pipe"]:
		_push_undo()
		var key := "path" if kind == "train" else "pts"
		var basis := Basis(Vector3.UP, deg_to_rad(deg))
		p[key] = _turn_pts(p.get(key, []), basis)
		if kind == "train":
			var brs := []
			for br in p.get("branches", []):
				brs.append(_turn_pts(br, basis))
			p["branches"] = brs
			p["signals"] = _turn_pts(p.get("signals", []), basis)
		piece_changed(p, false)
		return
	if not MapData.defaults(kind).has("rot"):
		# Axis-aligned kinds (triggers, lamps, stripes): a quarter turn swaps their width and depth.
		if absf(deg) >= 89.0 and p.has("size"):
			var sz := MapData.v3(MapData.get_v(p, "size"))
			p["size"] = MapData.arr(Vector3(sz.z, sz.y, sz.x))
			piece_changed(p)
		return
	var r := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	r.y = fposmod(r.y + deg + 180.0, 360.0) - 180.0
	p["rot"] = MapData.arr(r)
	piece_changed(p)


static func _turn_pts(pts: Array, basis: Basis) -> Array:
	var out := []
	for q in pts:
		out.append(MapData.arr(basis * MapData.v3(q)))
	return out


func nudge(d: Vector3) -> void:
	var p := selected_piece()
	if p.is_empty():
		return
	p["pos"] = MapData.arr(MapData.v3(p.get("pos")) + d * grid())
	piece_changed(p)


func set_spawn_here() -> void:
	_push_undo()
	var hit := _ground_below(cam.global_position)
	map["spawn"] = {"pos": MapData.arr(hit + Vector3(0, 0.05, 0)), "yaw": snappedf(rad_to_deg(_yaw), 1.0)}
	_changed()
	ui.status("Spawn set here")
	ui.refresh()


# ================================================================================================
# Placing
# ================================================================================================

func start_placing(preset: Dictionary) -> void:
	placing = preset
	select("")
	ui.status("Placing %s: click to put it down, Esc to stop" % String(preset.get("label", "")))


func _place_at(hit: Vector3, normal: Vector3) -> void:
	var src: Dictionary = placing.get("piece", {})
	var p: Dictionary = src.duplicate(true)
	var kind := String(p.get("kind", ""))
	# Fill in the kind's defaults (a block's gear comes from the "New blocks in" picker).
	var defs: Dictionary = MapData.defaults(kind).duplicate(true)
	for key in defs:
		if not p.has(key) and not (kind == "block" and key == "band"):
			p[key] = defs[key]
	var g := grid()
	var size := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
	var at := Vector3(snappedf(hit.x, g), snappedf(hit.y, minf(g, 0.25)), snappedf(hit.z, g))
	# Face away from the camera, in 90 degree steps.
	var yaw := snappedf(rad_to_deg(_yaw), 90.0)
	if kind in ["block", "carve", "prop", "depot"]:
		var r := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		r.y = fposmod(r.y + yaw + 180.0, 360.0) - 180.0
		p["rot"] = MapData.arr(r)
	match kind:
		"block":
			if not p.has("band"):
				p["band"] = place_band
			var tilt := absf(MapData.v3(p.get("rot", [0, 0, 0])).x) > 0.5
			at.y += 0.0 if tilt else size.y * 0.5
			if normal.y < -0.5:
				at.y = hit.y - size.y * 0.5
		"carve":
			at.y += size.y * 0.5 + float(placing.get("drop", 0.0))
		"lamp":
			at.y = hit.y - size.y * 0.5 - 0.02 if normal.y < -0.5 else hit.y + 3.0
		"pipe":
			at += normal * 0.4
		"train":
			var basis := Basis(Vector3.UP, deg_to_rad(yaw))
			p["path"] = _turn_pts(p.get("path", []), basis)
			var brs := []
			for br in p.get("branches", []):
				brs.append(_turn_pts(br, basis))
			p["branches"] = brs
		"trigger":
			if String(p.get("trigger", "")) == "secret":
				p["band"] = 3
	p["pos"] = MapData.arr(at)
	add_piece(p)
	if not Input.is_key_pressed(KEY_SHIFT):
		placing = {}
		ui.status("Placed. Hold Shift to keep placing.")


# ================================================================================================
# Picking, gizmos
# ================================================================================================

func _ray(screen: Vector2, mask: int, exclude := []) -> Dictionary:
	var from := cam.project_ray_origin(screen)
	var to := from + cam.project_ray_normal(screen) * 1500.0
	var q := PhysicsRayQueryParameters3D.create(from, to, mask, exclude)
	q.collide_with_areas = true
	return get_world_3d().direct_space_state.intersect_ray(q)


## Where the mouse points: a piece's surface, else the work plane.
func _surface(screen: Vector2) -> Dictionary:
	var hit := _ray(screen, MapPreview.PICK_LAYER)
	if not hit.is_empty():
		return {"pos": hit["position"], "normal": hit["normal"]}
	var from := cam.project_ray_origin(screen)
	var dir := cam.project_ray_normal(screen)
	if absf(dir.y) > 0.0001:
		var t := (work_y - from.y) / dir.y
		if t > 0.0:
			return {"pos": from + dir * t, "normal": Vector3.UP}
	return {}


func _ground_below(at: Vector3) -> Vector3:
	var q := PhysicsRayQueryParameters3D.create(at, at + Vector3.DOWN * 400.0, MapPreview.PICK_LAYER)
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	return hit["position"] if not hit.is_empty() else Vector3(at.x, work_y, at.z)


func _update_gizmo() -> void:
	for c in _gizmo.get_children():
		c.queue_free()
	var p := selected_piece()
	if p.is_empty():
		return
	var kind := String(p.get("kind", ""))
	var pos := MapData.v3(p.get("pos"))
	var ext := 2.0
	if kind in ["block", "carve", "hazard", "lamp", "trigger", "depot"]:
		var size := MapData.v3(MapData.get_v(p, "inside" if kind == "depot" else "size", [1, 1, 1]))
		var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		var basis := Basis.from_euler(rot * (PI / 180.0))
		var center := pos + (Vector3(0, size.y * 0.5, 0) if kind in ["trigger", "depot"] else Vector3.ZERO)
		ext = maxf(size.length() * 0.5, 2.0)
		_outline(center, basis, size)
		if kind != "lamp":
			for ax in 3:
				for s in [-1.0, 1.0]:
					var n := Vector3.ZERO
					n[ax] = s
					_handle(center + basis * (n * size[ax] * 0.5), {"type": "size", "axis": ax, "sign": s, "basis": basis}, Color(1, 0.85, 0.2), 0.32)
	# Move arrows.
	for ax in 3:
		var d := Vector3.ZERO
		d[ax] = 1.0
		var c: Color = [Color(1, 0.3, 0.3), Color(0.3, 1, 0.4), Color(0.35, 0.55, 1)][ax]
		_arrow(pos, d, ext + 1.5, c)
		_handle(pos + d * (ext + 1.5), {"type": "move", "axis": ax}, c, 0.45)
	# Points of tracks and pipes.
	if kind in ["train", "pipe"]:
		var key := "path" if kind == "train" else "pts"
		var pts: Array = p.get(key, [])
		for i in pts.size():
			_handle(pos + MapData.v3(pts[i]), {"type": "point", "list": key, "i": i}, Color(1, 1, 1), 0.55)
		if kind == "train":
			var brs: Array = p.get("branches", [])
			for b in brs.size():
				for i in (brs[b] as Array).size():
					_handle(pos + MapData.v3(brs[b][i]), {"type": "point", "list": "branch", "b": b, "i": i}, Color(0.8, 0.8, 1.0), 0.5)
			var sig: Array = p.get("signals", [])
			for i in sig.size():
				_handle(pos + MapData.v3(sig[i]), {"type": "point", "list": "signals", "i": i}, Color(0.3, 1, 0.5), 0.35)
	var aim = MapData.get_v(p, "aim", null)
	if kind == "trigger" and aim is Array:
		_handle(MapData.v3(aim), {"type": "aim"}, Color(1, 1, 1), 0.45)


func _outline(center: Vector3, basis: Basis, size: Vector3) -> void:
	var n := Node3D.new()
	n.position = center
	n.basis = basis
	_gizmo.add_child(n)
	preview._wire(n, size + Vector3.ONE * 0.06, Color(1, 0.85, 0.2))


func _arrow(at: Vector3, d: Vector3, length: float, c: Color) -> void:
	var n := Node3D.new()
	_gizmo.add_child(n)
	preview._segment(n, at, at + d * length, 0.06, c)


func _handle(at: Vector3, info: Dictionary, c: Color, r: float) -> void:
	var a := Area3D.new()
	a.collision_layer = MapPreview.PICK_LAYER << 1
	a.collision_mask = 0
	a.set_meta("handle", info)
	a.position = at
	var cs := CollisionShape3D.new()
	var sh := SphereShape3D.new()
	sh.radius = r * 1.4
	cs.shape = sh
	a.add_child(cs)
	var mi := MeshInstance3D.new()
	var bm: PrimitiveMesh = BoxMesh.new() if info["type"] == "size" else SphereMesh.new()
	if bm is BoxMesh:
		(bm as BoxMesh).size = Vector3.ONE * r
	else:
		(bm as SphereMesh).radius = r * 0.5
		(bm as SphereMesh).height = r
	mi.mesh = bm
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.no_depth_test = true
	m.render_priority = 10
	mi.material_override = m
	a.add_child(mi)
	_gizmo.add_child(a)


func _begin_drag(info: Dictionary, screen: Vector2) -> void:
	var p := selected_piece()
	_push_undo()
	_drag = info.duplicate()
	_drag["start_piece"] = p.duplicate(true)
	_drag["start_screen"] = screen
	var pos := MapData.v3(p.get("pos"))
	match String(info["type"]):
		"move", "size":
			var ax: int = info["axis"]
			var dir := Vector3.ZERO
			dir[ax] = 1.0
			if info["type"] == "size":
				dir = (info["basis"] as Basis) * dir
			_drag["dir"] = dir.normalized()
			_drag["origin"] = pos
			_drag["t0"] = _axis_t(screen, pos, _drag["dir"])
		"point", "aim":
			var pt := _point_world(p, info)
			_drag["plane_y"] = pt.y
			_drag["origin"] = pt


func _point_world(p: Dictionary, info: Dictionary) -> Vector3:
	var pos := MapData.v3(p.get("pos"))
	match String(info["type"]):
		"aim":
			return MapData.v3(p.get("aim"))
	match String(info.get("list", "")):
		"branch":
			return pos + MapData.v3(p["branches"][info["b"]][info["i"]])
		"path", "pts", "signals":
			return pos + MapData.v3(p[info["list"]][info["i"]])
	return pos


## Parameter t along the line (origin + dir * t) closest to the mouse ray.
func _axis_t(screen: Vector2, origin: Vector3, dir: Vector3) -> float:
	var ro := cam.project_ray_origin(screen)
	var rd := cam.project_ray_normal(screen)
	var w := origin - ro
	var a := dir.dot(dir)
	var b := dir.dot(rd)
	var c := rd.dot(rd)
	var d := dir.dot(w)
	var e := rd.dot(w)
	var den := a * c - b * b
	if absf(den) < 0.0001:
		return 0.0
	return (b * e - c * d) / den


func _drag_to(screen: Vector2) -> void:
	var p := selected_piece()
	if p.is_empty():
		return
	var start: Dictionary = _drag["start_piece"]
	var g := grid()
	match String(_drag["type"]):
		"move":
			var t := snappedf(_axis_t(screen, _drag["origin"], _drag["dir"]) - float(_drag["t0"]), g)
			p["pos"] = MapData.arr(MapData.v3(start.get("pos")) + (_drag["dir"] as Vector3) * t)
		"size":
			var ax: int = _drag["axis"]
			var s: float = _drag["sign"]
			var key := "inside" if String(p.get("kind", "")) == "depot" else "size"
			var size0 := MapData.v3(MapData.get_v(start, key, [1, 1, 1]))
			var t := snappedf(_axis_t(screen, _drag["origin"], _drag["dir"]) - float(_drag["t0"]), g)
			var grow := t * s
			var new_len := maxf(size0[ax] + grow, g)
			grow = new_len - size0[ax]
			var size := size0
			size[ax] = new_len
			p[key] = MapData.arr(size)
			var shift := (_drag["dir"] as Vector3) * (grow * 0.5 * s)
			if String(p.get("kind", "")) in ["trigger", "depot"] and ax == 1:
				shift = Vector3.ZERO if s > 0 else Vector3(0, -grow, 0)
			p["pos"] = MapData.arr(MapData.v3(start.get("pos")) + shift)
		"point", "aim":
			var ro := cam.project_ray_origin(screen)
			var rd := cam.project_ray_normal(screen)
			var w: Vector3
			if Input.is_key_pressed(KEY_SHIFT):
				# Up and down: along the vertical through the point.
				var t := _axis_t(screen, _drag["origin"], Vector3.UP)
				w = (_drag["origin"] as Vector3) + Vector3.UP * snappedf(t, minf(g, 0.5))
			else:
				var hit := _ray(screen, MapPreview.PICK_LAYER)
				if not hit.is_empty():
					w = hit["position"]
				elif absf(rd.y) > 0.0001:
					w = ro + rd * ((float(_drag["plane_y"]) - ro.y) / rd.y)
				else:
					return
				w = Vector3(snappedf(w.x, g), snappedf(w.y, minf(g, 0.25)), snappedf(w.z, g))
			if String(_drag["type"]) == "aim":
				p["aim"] = MapData.arr(w)
			else:
				var rel := MapData.arr(w - MapData.v3(p.get("pos")))
				match String(_drag["list"]):
					"branch":
						p["branches"][_drag["b"]][_drag["i"]] = rel
					_:
						p[_drag["list"]][_drag["i"]] = rel
	piece_changed(p, false)


# ================================================================================================
# Playing
# ================================================================================================

func play(from_here: bool) -> void:
	if _playing:
		stop_play()
		return
	var m: Dictionary = map.duplicate(true)
	if from_here:
		var at := _ground_below(cam.global_position)
		m["spawn"] = {"pos": MapData.arr(at + Vector3(0, 0.05, 0)), "yaw": rad_to_deg(_yaw)}
	Dims.reset(0)
	_playing = MapBuilder.build(m)
	add_child(_playing)
	_playing.restart()
	if _playing.player and _playing.player.camera:
		_playing.player.camera.make_current()
	preview.visible = false
	_gizmo.visible = false
	_grid_mesh.visible = false
	_ghost.visible = false
	_env.environment = null
	remove_child(_env)
	_sun.visible = false
	ui.set_playing(true)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func stop_play() -> void:
	if not _playing:
		return
	get_tree().paused = false
	_playing.queue_free()
	_playing = null
	Dims.reset(0)
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.07, 0.075, 0.085)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.75, 0.78, 0.85)
	env.ambient_light_energy = 0.9
	_env.environment = env
	add_child(_env)
	_sun.visible = true
	preview.visible = true
	_gizmo.visible = true
	_grid_mesh.visible = true
	cam.make_current()
	ui.set_playing(false)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func is_playing() -> bool:
	return _playing != null


# ================================================================================================
# Input and the frame
# ================================================================================================

func _unhandled_input(e: InputEvent) -> void:
	if e is InputEventKey and e.pressed and not e.echo:
		var k := e as InputEventKey
		if k.keycode == KEY_F5 or (k.keycode == KEY_F1 and _playing):
			play(not k.shift_pressed)
			get_viewport().set_input_as_handled()
			return
	if _playing:
		return
	if e is InputEventMouseButton:
		var mb := e as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT:
			_looking = mb.pressed
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if mb.pressed else Input.MOUSE_MODE_VISIBLE
		elif mb.button_index == MOUSE_BUTTON_WHEEL_UP and mb.pressed:
			_fly_speed = minf(_fly_speed * 1.2, 120.0)
			ui.status("Fly speed %.0f" % _fly_speed, 1.0)
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and mb.pressed:
			_fly_speed = maxf(_fly_speed / 1.2, 2.0)
			ui.status("Fly speed %.0f" % _fly_speed, 1.0)
		elif mb.button_index == MOUSE_BUTTON_LEFT:
			if mb.pressed:
				_click(mb.position)
			elif not _drag.is_empty():
				_drag = {}
				ui.refresh()
		get_viewport().set_input_as_handled()
	elif e is InputEventMouseMotion:
		var mm := e as InputEventMouseMotion
		if _looking:
			_yaw -= mm.relative.x * 0.0035
			_pitch = clampf(_pitch - mm.relative.y * 0.0035, -1.5, 1.5)
		elif not _drag.is_empty():
			_drag_to(mm.position)
	elif e is InputEventKey and e.pressed:
		_key(e as InputEventKey)


func _click(screen: Vector2) -> void:
	if not placing.is_empty():
		var s := _surface(screen)
		if not s.is_empty():
			_place_at(s["pos"], s["normal"])
		return
	var h := _ray(screen, MapPreview.PICK_LAYER << 1)
	if not h.is_empty() and h["collider"].has_meta("handle"):
		_begin_drag(h["collider"].get_meta("handle"), screen)
		return
	var hit := _ray(screen, MapPreview.PICK_LAYER)
	if hit.is_empty() or not hit["collider"].has_meta("pid"):
		select("")
		return
	select(String(hit["collider"].get_meta("pid")))


func _key(k: InputEventKey) -> void:
	var ctrl := k.ctrl_pressed or k.meta_pressed
	match k.keycode:
		KEY_ESCAPE:
			if not placing.is_empty():
				placing = {}
				ui.status("Stopped placing")
			else:
				select("")
		KEY_DELETE, KEY_BACKSPACE:
			delete_selected()
		KEY_D:
			if ctrl:
				duplicate_selected()
		KEY_Z:
			if ctrl:
				if k.shift_pressed:
					redo()
				else:
					undo()
		KEY_Y:
			if ctrl:
				redo()
		KEY_S:
			if ctrl:
				save()
		KEY_R:
			if ctrl and k.shift_pressed:
				reload_from_disk()
			elif not ctrl:
				turn_selected(15.0 if k.shift_pressed else 90.0)
		KEY_G:
			grid_i = (grid_i + 1) % GRIDS.size()
			ui.status("Grid %s m" % str(grid()), 1.5)
			ui.refresh_title()
		KEY_BRACKETLEFT:
			work_y -= grid()
			ui.status("Work height %.2f" % work_y, 1.5)
		KEY_BRACKETRIGHT:
			work_y += grid()
			ui.status("Work height %.2f" % work_y, 1.5)
		KEY_F:
			var p := selected_piece()
			if not p.is_empty():
				var at := MapData.v3(p.get("pos"))
				cam.position = at + Vector3(0, 6, 12).rotated(Vector3.UP, _yaw)
				_pitch = -0.4
		KEY_H:
			ui.toggle_help()
		KEY_LEFT:
			nudge(_cam_axis(Vector3.LEFT))
		KEY_RIGHT:
			nudge(_cam_axis(Vector3.RIGHT))
		KEY_UP:
			nudge(_cam_axis(Vector3.FORWARD))
		KEY_DOWN:
			nudge(_cam_axis(Vector3.BACK))
		KEY_PAGEUP:
			nudge(Vector3.UP)
		KEY_PAGEDOWN:
			nudge(Vector3.DOWN)
		KEY_0:
			preview.set_view_band(-2, map)
			ui.status("Showing every gear", 1.5)
		KEY_1, KEY_2, KEY_3, KEY_4:
			var b := int(k.keycode - KEY_1)
			preview.set_view_band(b, map)
			ui.status("Looking at %s (others faint)" % MapData.BANDS[b + 1], 1.5)


## A world axis-aligned step in the camera's direction (for arrow-key nudges).
func _cam_axis(local: Vector3) -> Vector3:
	var v := local.rotated(Vector3.UP, _yaw)
	if absf(v.x) > absf(v.z):
		return Vector3(signf(v.x), 0, 0)
	return Vector3(0, 0, signf(v.z))


func _process(dt: float) -> void:
	_check_disk(dt)
	if _playing:
		return
	cam.rotation = Vector3(_pitch, _yaw, 0)
	var typing := ui.typing()
	if not typing:
		var mv := Vector3.ZERO
		if Input.is_key_pressed(KEY_W):
			mv += Vector3.FORWARD
		if Input.is_key_pressed(KEY_S) and not Input.is_key_pressed(KEY_CTRL) and not Input.is_key_pressed(KEY_META):
			mv += Vector3.BACK
		if Input.is_key_pressed(KEY_A):
			mv += Vector3.LEFT
		if Input.is_key_pressed(KEY_D) and not Input.is_key_pressed(KEY_CTRL) and not Input.is_key_pressed(KEY_META):
			mv += Vector3.RIGHT
		var up := 0.0
		if Input.is_key_pressed(KEY_E):
			up += 1.0
		if Input.is_key_pressed(KEY_Q):
			up -= 1.0
		var sp := _fly_speed * (4.0 if Input.is_key_pressed(KEY_SHIFT) else 1.0)
		cam.position += (cam.basis * mv) * sp * dt + Vector3.UP * up * sp * dt
	_grid_mesh.position = Vector3(snappedf(cam.position.x, 10.0), work_y, snappedf(cam.position.z, 10.0))
	(_grid_mesh.material_override as ShaderMaterial).set_shader_parameter("cell", grid())
	# The ghost of what's being placed, under the mouse.
	_ghost.visible = false
	if not placing.is_empty() and not _looking:
		var s := _surface(get_viewport().get_mouse_position())
		if not s.is_empty():
			var src: Dictionary = placing.get("piece", {})
			var size := MapData.v3(MapData.get_v(src, "size", [1, 1, 1]))
			if String(src.get("kind", "")) in ["prop", "train", "pipe", "depot"]:
				size = Vector3(2, 2, 2)
			var bm := BoxMesh.new()
			bm.size = size
			_ghost.mesh = bm
			var g := grid()
			var at: Vector3 = s["pos"]
			_ghost.position = Vector3(snappedf(at.x, g), at.y + size.y * 0.5, snappedf(at.z, g))
			_ghost.rotation_degrees = Vector3(MapData.v3(MapData.get_v(src, "rot", [0, 0, 0])).x, snappedf(rad_to_deg(_yaw), 90.0), 0)
			_ghost.visible = true
