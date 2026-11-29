extends Node
## Endless (owner 2026-11-24): the course builds ahead of you as you run (scripts/modes/endless_gen.gd)
## and what's far behind is freed. Your distance along the course is your score; the run ends when
## you fall below the course, stop making progress for STALL_S, or (Redline or bust) let the meter
## run dry. Then the results: distance, your best, the board.
##
## Set the statics, then change to res://scenes/endless.tscn:
##   Endless.seed      0: a fresh seed each run (a random one); else that course
##   Endless.daily     the day's shared seed and the Daily Endless board (Endless.seed ignored)
##   Endless.redline   Redline or bust (scripts/modes/endless_redline.gd)
## The level's path is endless://<seed>[/redline] (daily: endless://daily/<date>), so weather and
## the pause menu's Restart work as they do in a city; a restart rebuilds the course from its start.

const Gen := preload("res://scripts/modes/endless_gen.gd")
const Chunks := preload("res://scripts/modes/endless_chunks.gd")
const Dress := preload("res://scripts/modes/endless_dress.gd")
const Redline := preload("res://scripts/modes/endless_redline.gd")
const EHud := preload("res://scripts/modes/endless_hud.gd")
const Menus := preload("res://scripts/modes/endless_menu.gd")
const Store := preload("res://scripts/modes/endless_store.gd")
const Challenges := preload("res://scripts/modes/challenges.gd")

static var seed := 0
static var daily := false
static var redline := false
static var daily_date := ""
static var headless := false  ## (tests: no presentation, no results screen)  ## the Pacific date of today's Daily Endless (endless_store.gd sets it)

const AHEAD := 260.0  ## m of course built ahead of your best distance
const BEHIND := 140.0  ## m behind it the course is freed
const DATA_AHEAD := 700.0  ## m of course generated (as data) ahead: the backdrop is laid along it
const ZONE := 5  ## segments per backdrop
const STALL_S := 6.0  ## s with no new ground: the run ends
const STALL_GAIN := 4.0  ## m: what counts as new ground
const OFF_SIDE := 10.0  ## m past a chunk's sides (or a seam's 16 m): your position doesn't count toward the distance
const ABYSS := [0.0, 38.0]  ## the concrete's abyss: the fog floor (a chunk's heights are over its city's) up
const KILL_UNDER := 9.0  ## m under the lowest path near you: you've fallen

var level: Level
var gen
var run_seed := 0
var segs: Array = []  ## generated segments (data), in order; each gets "root" once built
var zones := {}  ## zone index -> CityBackdrop
var wps: Array = []  ## the bot's line, every segment's appended (tests)
var best_d := 0.0  ## m: your score
var ended := false
var end_reason := ""
var meter  ## Redline or bust's meter (endless_redline.gd), when on
var hud
var _jobs: Array = []  ## [segment, step] the streamed builds still to do, one step a frame
var _stall_t := 0.0
var _stall_d := 0.0
var _rebuilding := false
var _frame_ms: Array = []  ## (tests) the time each build step took (a seam is one step; a chunk is several)
var _frame_what: Array = []  ## (tests) what each of those steps built
var prof: Array = []  ## (tests) [what, ms] of the other work streaming does in a frame


static func path_for(s: int, red: bool, day: bool, date: String) -> String:
	if day:
		return "endless://daily/%s" % date
	return "endless://%d%s" % [s, "/redline" if red else ""]


func _ready() -> void:
	Menu.booted = true
	if daily:
		run_seed = Store.daily_seed(daily_date if daily_date != "" else Store.pacific_date())
	else:
		run_seed = seed if seed != 0 else randi_range(1, 99999999)
	gen = Gen.new(run_seed)
	level = MapBuilder.build(_map())
	level.map_path = path_for(run_seed, redline, daily, daily_date if daily_date != "" else Store.pacific_date())
	level.set_meta("endless", true)
	level.headless = headless
	level.set_meta("no_flings", true)
	best_d = Gen.dist0  # (0 but in tests/endless_entry.gd, which starts a course at a later stage)
	_stall_d = best_d
	_fill(true)
	_warm_bands()
	add_child(level)
	level.player.ticked.connect(_on_tick)
	level.player.died.connect(_on_died)
	level.restarted.connect(_on_restarted)
	if redline:
		meter = Redline.new()
		meter.level = level
		meter.endless = self
		level.add_child(meter)
	hud = EHud.new()
	hud.endless = self
	if level.hud:
		level.hud.add_child(hud)
	else:
		level.add_child(hud)


## The level's map: no pieces (the segments are built by hand below), the gear cities' bands, a
## generated city's own air and concrete (city 10000's: the chunks are cities, so it's their light,
## with the fog floor where every chunk's city had it, y = 0), the abyss under the course.
func _map() -> Dictionary:
	return {"name": "endless_%d" % run_seed, "look": "city", "story": "", "stencils": false,
		"kill_y": -20.0, "pieces": [], "spawn": gen.spawn(), "bands_override": Gen.BANDS,
		"atmos": {"fog_floor": 0.0, "fog_floor_density": 0.03, "fog": 1.45, "scatter": 0.12, "ambient": 0.85,
			"moon": 0.72, "moon_dir": [-30.0, -62.0], "shadow_dist": 90.0, "ramp_hi": 0.66, "ramp_gamma": 1.25,
			"city_glow": 0.9, "city_col": [0.6, 0.33, 0.15], "sky_fog": 0.6},
		"concrete": {"panels": 1.0, "panel_size": [3.2, 3.4], "abyss": ABYSS}}


# ---- Streaming --------------------------------------------------------------------------------

## Generate ahead (data), build ahead (nodes), free behind. now: build everything due at once
## (the start); otherwise one build step a frame (a seam's nodes, or one of a chunk's five steps).
func _fill(now := false) -> void:
	var made := 0
	while segs.is_empty() or float(segs[-1]["d1"]) < best_d + DATA_AHEAD:
		if not now and made >= 1:
			break  # (one segment's data a frame: a seam's draw and sweep can take 7 ms)
		made += 1
		var tg := Time.get_ticks_usec()
		var s: Dictionary = gen.next_segment()
		if level and level.is_inside_tree():
			prof.append(["gen", (Time.get_ticks_usec() - tg) / 1000.0])
		if not (s["bad"] as Array).is_empty():
			push_warning("endless seg %d: %s" % [s["i"], s["bad"]])
		segs.append(s)
		wps.append_array(s["wps"])
		var z := int(s["i"]) / ZONE
		if int(s["i"]) % ZONE == ZONE - 1:
			_zone_ready(z)
	for s in segs:
		if s.has("root") or s.has("freed") or s.has("queued"):
			continue
		if float(s["d0"]) > best_d + AHEAD:
			break
		s["queued"] = true
		var steps := _steps_of(s)
		for k in steps.size():
			_jobs.append([s, steps[k]])
	# a step a frame (all of them at the start, behind the loading screen); not on a frame that made
	# a segment's data, unless the step's needed soon
	while not _jobs.is_empty():
		if not now and made > 0 and float(_jobs[0][0]["d0"]) > best_d + 120.0:
			break
		var j: Array = _jobs.pop_front()
		var t0 := Time.get_ticks_usec()
		(j[1] as Callable).call(j[0])
		if level.is_inside_tree():
			_frame_ms.append((Time.get_ticks_usec() - t0) / 1000.0)  # (streamed ones: the start's are behind the loading screen)
			_frame_what.append("%s %d %s" % [j[0]["kind"], int(j[0]["i"]), (j[1] as Callable).get_method()])
		if not now:
			break
	for s in segs:
		if s.has("root") and float(s["d1"]) < best_d - BEHIND:
			(s["root"] as Node).queue_free()
			s.erase("root")
			s["freed"] = true
			_jobs = _jobs.filter(func(j): return not is_same(j[0], s))
	for z in zones.keys():
		if (z + 1) * ZONE < segs.size() and float(segs[mini((z + 1) * ZONE, segs.size() - 1)]["d0"]) < best_d - BEHIND - 600.0:
			(zones[z] as Node).queue_free()
			zones.erase(z)


## A segment's build, as steps (one a frame when streaming): a seam is one; a chunk is its
## concrete first (its colliders), then its ramps and round pieces, windows, dressing, and its gear
## pieces with the pipes and lamps.
func _steps_of(s: Dictionary) -> Array:
	if String(s.get("kind", "seam")) != "chunk":
		return [_build, _seam_windows, _seam_dress0, _seam_dress1, _seam_dress2]
	return [_chunk_blocks, _chunk_shapes, _chunk_windows, _chunk_deco, _chunk_rest]


func _seg_root(s: Dictionary) -> Node3D:
	if s.has("root"):
		return s["root"]
	var root := Node3D.new()
	root.name = "Seg%d" % int(s["i"])
	level.add_child(root)
	s["root"] = root
	return root


## A chunk's pieces in the world (expanded once, dropped when its build's done).
func _expanded(s: Dictionary) -> Dictionary:
	if not s.has("_ex"):
		var o: Array = s["off"]
		s["_ex"] = Chunks.expand(s["chunk"], Vector3(float(o[0]), float(o[1]), float(o[2])))
	return s["_ex"]


func _chunk_blocks(s: Dictionary) -> void:
	var ex := _expanded(s)
	var root := _seg_root(s)
	if not (ex["blocks"] as Array).is_empty():
		root.add_child(MapBuilder.blocks_node(ex["blocks"], 1.0, ABYSS, [3.2, 3.4]))


func _chunk_shapes(s: Dictionary) -> void:
	var ex := _expanded(s)
	var root := _seg_root(s)
	if not (ex["extrudes"] as Array).is_empty():
		root.add_child(MapBuilder.extrudes_node(ex["extrudes"], 1.0, ABYSS, [3.2, 3.4]))
	if not (ex["cyls"] as Array).is_empty():
		root.add_child(MapBuilder.cyls_node(ex["cyls"], 1.0, ABYSS, [3.2, 3.4]))


func _chunk_windows(s: Dictionary) -> void:
	var ex := _expanded(s)
	if not (ex["windows"] as Array).is_empty():
		_seg_root(s).add_child(MapBuilder.windows_node(ex["windows"]))


## Rooftop dressing: solid as in its city (MapBuilder.roof_solid: on a roof, not a tank frame's
## crossbar, not a piece the city's routes run through), so its statics are set to this chunk's.
func _chunk_deco(s: Dictionary) -> void:
	var ex := _expanded(s)
	var all_deco: Array = (ex["deco"] as Array).duplicate()
	for b in ex["band"]:
		all_deco.append_array(ex["band"][b]["deco"])
	if all_deco.is_empty():
		return
	var all_blocks: Array = (ex["blocks"] as Array).duplicate()
	for b in ex["band"]:
		all_blocks.append_array(ex["band"][b]["blocks"])
	MapBuilder._roofs = MapBuilder.roof_index(all_blocks) if MapBuilder.ROOF_SOLID else {}
	MapBuilder._braces = MapBuilder.tank_braces(all_deco) if MapBuilder.ROOF_SOLID else {}
	MapBuilder._open = ex["open"]
	if not (ex["deco"] as Array).is_empty():
		_seg_root(s).add_child(MapBuilder.deco_node(ex["deco"], 1.0, ABYSS))
	s["_roof_statics"] = true


func _chunk_rest(s: Dictionary) -> void:
	var ex := _expanded(s)
	var root := _seg_root(s)
	for b in ex["band"]:
		var bd: Dictionary = ex["band"][b]
		var dl := DimLayer.new()
		dl.name = MapBuilder.LAYER_NAMES[b]
		dl.dim = b
		dl.stencils = false
		if not s.has("_roof_statics"):
			MapBuilder._roofs = {}
		MapBuilder._add_band_batched(dl, b, bd["blocks"], bd["deco"])
		_box_colliders(dl)
		if not (bd["windows"] as Array).is_empty():
			var wn := MapBuilder.windows_node(bd["windows"])
			wn.set_meta("dl_windows", true)
			dl.add_child(wn)
		root.add_child(dl)
	if not (ex["pipes"] as Array).is_empty():
		var lines := CityLines.new()
		lines.name = "Lines"
		lines.pipes = ex["pipes"]
		root.add_child(lines)
	if not (ex["lamps"] as Array).is_empty():
		root.add_child(_lamps_node(ex["lamps"], Color(1.0, 0.9, 0.76) * 2.2))
	s.erase("_ex")
	MapBuilder._roofs = {}
	MapBuilder._braces = {}
	MapBuilder._open = {}


## A segment's nodes: its concrete (batched, as a big city's), the corner caps, black windows,
## each gear's pieces in their own DimLayer (filled before it enters the tree), the lip lamps.
func _build(s: Dictionary) -> void:
	var root := Node3D.new()
	root.name = "Seg%d" % int(s["i"])
	var blocks := []
	var cyls := []
	var windows := []
	var lamps := []
	var lines := []
	var band := {}
	for p in s["pieces"]:
		match String(p["kind"]):
			"block":
				var b := int(p.get("band", -1))
				if b < 0:
					blocks.append(p)
				else:
					if not band.has(b):
						band[b] = []
					band[b].append(p)
			"cyl":
				cyls.append(p)
			"windows":
				windows.append(p)
			"lamp":
				lamps.append(p)
			"line":
				lines.append(p)
	var abyss := ABYSS
	if not blocks.is_empty():
		root.add_child(MapBuilder.blocks_node(blocks, 1.0, abyss, [3.2, 3.4]))
	if not cyls.is_empty():
		root.add_child(MapBuilder.cyls_node(cyls, 1.0, abyss, [3.2, 3.4]))
	for b in band:
		var dl := DimLayer.new()
		dl.name = MapBuilder.LAYER_NAMES[b]
		dl.dim = b
		dl.stencils = false
		MapBuilder._add_band_batched(dl, b, band[b], [])
		_box_colliders(dl)
		root.add_child(dl)
	if not lamps.is_empty():
		root.add_child(_lamps_node(lamps))
		# (fittings only, no lights: an OmniLight per lamp cost a 136 ms hitch on this Mac when a
		# segment came in, the Compatibility renderer compiling light variants)
	if not lines.is_empty():
		root.add_child(_lamps_node(lines, Color(0.83, 0.82, 0.79) * 0.55, "Lines"))
	level.add_child(root)
	s["root"] = root


func _seam_windows(s: Dictionary) -> void:
	var windows: Array = (s["pieces"] as Array).filter(func(p): return String(p["kind"]) == "windows")
	if not windows.is_empty():
		_seg_root(s).add_child(MapBuilder.windows_node(windows))


## A seam's buildings dressed as a city's (endless_dress.gd): faces, roof furniture (solid by the
## city's roof rules, as a chunk's), the coping on what the line lands on. In DRESS_PARTS parts, a
## frame each (a seam with its flanks is ~1,000 pieces of dressing: one step made and drew it in up
## to 18 ms, one frame drew it in 26 ms).
const DRESS_PARTS := 3


func _seam_dress0(s: Dictionary) -> void:
	_seam_dress_part(s, 0)


func _seam_dress1(s: Dictionary) -> void:
	_seam_dress_part(s, 1)


func _seam_dress2(s: Dictionary) -> void:
	_seam_dress_part(s, 2)


func _seam_dress_part(s: Dictionary, part: int) -> void:
	var deco := Dress.of_segment(s, run_seed, part, DRESS_PARTS)
	if deco.is_empty():
		return
	if not s.has("_roof_idx"):
		var blocks: Array = (s["pieces"] as Array).filter(func(p): return String(p["kind"]) == "block" and int(p.get("band", -1)) < 0)
		s["_roof_idx"] = MapBuilder.roof_index(blocks) if MapBuilder.ROOF_SOLID else {}
	MapBuilder._roofs = s["_roof_idx"]
	MapBuilder._braces = MapBuilder.tank_braces(deco) if MapBuilder.ROOF_SOLID else {}
	MapBuilder._open = {}
	_seg_root(s).add_child(MapBuilder.deco_node(deco, 1.0, ABYSS))
	MapBuilder._roofs = {}
	MapBuilder._braces = {}
	if part == DRESS_PARTS - 1:
		s.erase("_roof_idx")


## A gear layer's colliders as box shapes on one body (MapBuilder batches a gear's blocks with a
## hidden CSG box each for collision; a streamed segment's CSG boxes cost a ~110 ms frame on this
## Mac as they built). The body sits under the layer's first MultiMesh, where DimLayer gives it the
## gear's collision layer.
static func _box_colliders(dl: DimLayer) -> void:
	var mmi: Node = null
	var csgs := []
	for c in dl.get_children():
		if c is MultiMeshInstance3D and mmi == null:
			mmi = c
		elif c is CSGBox3D and c.has_meta("dl_collision_only"):
			csgs.append(c)
	if mmi == null or csgs.is_empty():
		return
	var body := StaticBody3D.new()
	body.name = "band_body"
	body.collision_mask = 0
	for c in csgs:
		var cb := c as CSGBox3D
		var sh := BoxShape3D.new()
		sh.size = cb.size
		var oid := body.create_shape_owner(body)
		body.shape_owner_set_transform(oid, cb.transform)
		body.shape_owner_add_shape(oid, sh)
		dl.remove_child(cb)
		cb.free()
	mmi.add_child(body)


## Lip lamps: one mesh of small unshaded strips (fittings, no lights: a light each would be too
## many for the Compatibility renderer's per-object limit).
static func _lamps_node(lamps: Array, col := Color(1.0, 0.9, 0.76) * 2.2, nm := "Lamps") -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var unit := BoxMesh.new()
	for p in lamps:
		var b := Basis.from_euler(MapData.v3(p.get("rot")) * (PI / 180.0)) * Basis.from_scale(MapData.v3(p.get("size")))
		st.append_from(unit, 0, Transform3D(b, MapData.v3(p.get("pos"))))
	var mi := MeshInstance3D.new()
	mi.name = nm
	mi.mesh = st.commit()
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = col
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


## Every gear's pieces drawn once while the level loads (a box per gear inside the start roof's
## mass, just under its top ahead of the spawn: in view, so they're drawn, and hidden by the roof), so the first gear piece the course streams in doesn't stop the game while
## its shaders compile (130 ms on this Mac before).
func _warm_bands() -> void:
	var root := Node3D.new()
	root.name = "WarmBands"
	for b in 4:
		var dl := DimLayer.new()
		dl.name = MapBuilder.LAYER_NAMES[b]
		dl.dim = b
		dl.stencils = false
		MapBuilder._add_band_batched(dl, b, [{"id": "warm%d" % b, "kind": "block", "pos": [float(b) * 1.5 - 2.0, Gen.start_y - 2.2, -32.0],
			"size": [1.0, 3.0, 3.0], "rot": [0.0, 0.0, 0.0], "band": b}], [])
		root.add_child(dl)
	# (and the corner caps' round concrete: its own instanced mesh and shader variant)
	root.add_child(MapBuilder.cyls_node([{"id": "warmc", "kind": "cyl", "pos": [4.0, Gen.start_y - 2.2, -32.0], "radius": 1.0, "height": 2.0,
		"rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}], 1.0, ABYSS, [3.2, 3.4]))
	# (and a chunk's other kinds, each its own mesh and shader variant: a ramp, dressing (a box and a
	# round one), windows (a common building's and a gear building's), a pipe; the first chunk built
	# on the run stalled a frame 40 ms on its ramps before)
	var y := Gen.start_y - 2.2
	root.add_child(MapBuilder.extrudes_node([{"id": "warme", "kind": "extrude", "pos": [-4.0, y, -30.0], "rot": [0.0, 0.0, 0.0], "depth": 1.0,
		"band": -1, "surface": "concrete", "profile": [[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]]}], 1.0, ABYSS, [3.2, 3.4]))
	root.add_child(MapBuilder.deco_node([{"id": "warmd0", "kind": "deco", "pos": [-5.0, y, -33.0], "size": [1.0, 1.0, 1.0], "rot": [0.0, 0.0, 0.0], "shape": "box", "tone": 1.0},
		{"id": "warmd1", "kind": "deco", "pos": [-5.0, y, -35.0], "size": [1.0, 1.0, 1.0], "rot": [0.0, 0.0, 0.0], "shape": "cyl", "tone": 1.0}], 1.0, ABYSS))
	var win := {"kind": "windows", "pos": [0.0, y, -36.0], "size": [4.0, 4.0], "rot": [0.0, 0.0, 0.0], "cell": [1.9, 3.4], "win": [1.23, 2.18], "lit": 0.0, "seed": 1}
	root.add_child(MapBuilder.windows_node([win]))
	var dl2 := DimLayer.new()
	dl2.name = MapBuilder.LAYER_NAMES[2]
	dl2.dim = 2
	dl2.stencils = false
	var wn := MapBuilder.windows_node([win.duplicate()])
	wn.set_meta("dl_windows", true)
	dl2.add_child(wn)
	root.add_child(dl2)
	var pipes := CityLines.new()
	pipes.pipes = [{"pts": [Vector3(5.0, y - 1.0, -38.0), Vector3(5.0, y + 1.0, -38.0)], "r": 0.15, "color": Color(0.32, 0.33, 0.34), "brackets": 2.0}]
	root.add_child(pipes)
	level.add_child(root)


## The skyline round ZONE segments, clear of their line (built when the zone's last segment is
## generated, well ahead of you).
func _zone_ready(z: int) -> void:
	if zones.has(z) or level == null:
		return
	var path := PackedVector2Array()
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for k in range(z * ZONE, mini((z + 1) * ZONE, segs.size())):
		for q in segs[k]["line"]:
			var v := Vector2(float(q[0]), float(q[2]))
			path.append(v)
			lo = Vector2(minf(lo.x, v.x), minf(lo.y, v.y))
			hi = Vector2(maxf(hi.x, v.x), maxf(hi.y, v.y))
	if path.is_empty():
		return
	# (and the course's axis on past this zone's ends: the zones before and after run down it, and a
	# loomer of this one mustn't stand on their line)
	var zz := lo.y - 440.0
	while zz < hi.y + 440.0:
		if zz < lo.y or zz > hi.y:
			path.append(Vector2(0.0, zz))
		zz += 25.0
	var bd := CityBackdrop.new()
	bd.name = "Skyline%d" % z
	bd.seed = run_seed + z
	bd.clear_path = path
	bd.clear_radius = 62.0  # (a city's backdrop keeps 60 m clear of its district; a chunk reaches 22 m off its line)
	bd.center = Vector3((lo.x + hi.x) * 0.5, 0, (lo.y + hi.y) * 0.5)
	bd.extent = (hi - lo) * 0.5 + Vector2(420, 420)
	bd.structures = 90
	# (a city's looming towers stand past its 486 m district; here the course is one strip, so the
	# rooftop-height ones fill the first 260 m round it and the loomers stand beyond, not 120 m off
	# the line as a canyon wall)
	bd.near_dist = 260.0
	bd.root_y = -120.0
	bd.near_top = Vector3(-6.0, 22.0, 0.0)
	bd.pylons = false
	bd.haze = true
	bd.haze_floor = float(ABYSS[0])
	bd.abyss = Vector2(float(ABYSS[0]), float(ABYSS[1]))
	zones[z] = bd
	var t0 := Time.get_ticks_usec()
	level.add_child(bd)
	if level.is_inside_tree():
		prof.append(["skyline", (Time.get_ticks_usec() - t0) / 1000.0])


## Where you are along the course: every chunk's chord and every seam run along -z, so the
## distance is how far down -z you are (a side option counts as the bot's line does). -1 when you're
## off the course: past a chunk's sides (OFF_SIDE) or a seam's, or not over anything generated.
func progress_at(pos: Vector3) -> float:
	var d := -pos.z
	for k in range(segs.size() - 1, -1, -1):
		var s: Dictionary = segs[k]
		if float(s["d0"]) > d + 0.01:
			continue
		if float(s["d1"]) < d - 0.01:
			return -1.0
		if String(s.get("kind", "seam")) == "chunk":
			var c: Dictionary = s["chunk"]
			var ox := float(s["off"][0])
			if pos.x < float(c["x"][0]) + ox - OFF_SIDE or pos.x > float(c["x"][1]) + ox + OFF_SIDE:
				return -1.0
		elif absf(pos.x - float(s["line"][0][0])) > 16.0 + OFF_SIDE:
			return -1.0
		return d
	return -1.0


## The kill height near d: under the lowest path from 20 m back to 60 m on.
func kill_at(d: float) -> float:
	var lo := INF
	for s in segs:
		if float(s["d1"]) < d - 30.0 or float(s["d0"]) > d + 80.0:
			continue
		for h in s["hosts"]:
			if float(h["d1"]) >= d - 20.0 and float(h["d0"]) <= d + 60.0:
				lo = minf(lo, float(h["y"]))
	return (lo if lo < INF else 0.0) - KILL_UNDER


func run_secs() -> float:
	return float(level.run_ticks) / float(Engine.physics_ticks_per_second)


func stage() -> int:
	return Gen.stage_at(best_d)


func _on_tick(p: Player) -> void:
	if ended or _rebuilding:
		return
	var d := progress_at(p.global_position)
	if d > best_d:
		best_d = d
	p.kill_y = kill_at(best_d)
	if level.run_ticks > 0:
		_stall_t += 1.0 / float(Engine.physics_ticks_per_second)
		if best_d >= _stall_d + STALL_GAIN:
			_stall_d = best_d
			_stall_t = 0.0
		if _stall_t >= STALL_S:
			end_run("stalled")
			return
	if meter and meter.empty():
		end_run("redline")
		return
	_fill()


func _on_died(_reason: String) -> void:
	if not ended and not _rebuilding:
		# (the player is put back at the spawn just after this: they stay where they fell, so the
		# results' blurred frame is where the run ended, not the start roof)
		var at := level.player.global_position
		end_run("fell")
		(func(): level.player.global_position = at).call_deferred()


## The run's over: the results (distance, best, board) once the score is in.
func end_run(reason: String) -> void:
	if ended:
		return
	ended = true
	end_reason = reason
	level.running = false
	print("ENDLESS end %s  %.1f m  %.1f s  seed %d%s" % [reason, best_d, run_secs(), run_seed, "  redline" if redline else ""])
	var p := level.player
	p.set_physics_process(false)
	p.velocity = Vector3.ZERO
	if level.headless or DisplayServer.get_name() == "headless" or level.menu == null:
		return
	var date := daily_date if daily_date != "" else Store.pacific_date()
	var prev := Store.best(Store.key(redline, daily, date))
	if level.practice:
		# (back to a practice spot this run (F / G): shown, not kept or posted, as a city's practice run)
		var pinfo := {"dist": best_d, "secs": run_secs(), "reason": reason, "prev_best": prev, "seed": run_seed,
			"redline": redline, "daily": daily, "date": date, "stage": stage(), "practice": true}
		get_tree().create_timer(0.8).timeout.connect(func():
			if ended and is_instance_valid(level.menu):
				Menus.results(level.menu, pinfo))
		return
	var info := {"dist": best_d, "secs": run_secs(), "reason": reason, "prev_best": prev, "seed": run_seed,
		"redline": redline, "daily": daily, "date": date, "stage": stage()}
	Store.submit(Store.key(redline, daily, date), best_d, run_secs(), run_seed)
	if daily:
		Store.mark_daily_played(date, best_d)
		Boards.push_save()  # (Daily Endless's days in a row ride the account's save)
	Challenges.note("endless", {"dist": best_d, "redline": redline, "daily": daily, "date": date})
	# a beat to see where you ended, then the results (the menu's results mode: R retries)
	get_tree().create_timer(0.8).timeout.connect(func():
		if ended and is_instance_valid(level.menu):
			Menus.results(level.menu, info))


## A new run on the same course (the results' Retry, the pause menu's Restart).
func retry() -> void:
	level.restart()


## A new run on a fresh course (the results' New city).
func new_course() -> void:
	seed = 0
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	get_tree().reload_current_scene.call_deferred()


## Level.restart() was called: the course from its start again, a clean meter and clock.
func _on_restarted() -> void:
	if _rebuilding:
		return
	_rebuilding = true
	for s in segs:
		if s.has("root"):
			(s["root"] as Node).queue_free()
	for z in zones:
		(zones[z] as Node).queue_free()
	zones.clear()
	segs.clear()
	wps.clear()
	_jobs.clear()
	best_d = 0.0
	_stall_t = 0.0
	_stall_d = 0.0
	gen = Gen.new(run_seed)
	_fill(true)
	ended = false
	end_reason = ""
	var p := level.player
	p.set_physics_process(true)
	p.kill_y = kill_at(0.0)
	if meter:
		meter.reset()
	_rebuilding = false
