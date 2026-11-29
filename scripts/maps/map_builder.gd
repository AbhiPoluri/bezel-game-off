class_name MapBuilder
extends RefCounted
## Turns a map (MapData, plain JSON) into a real, playable level: the same nodes the old level
## generators wrote into .tscn files (DimLayers of CSG boxes, carved rock, deco, trains,
## triggers, the player). Build it, add it to the tree, play it.

const LAYER_NAMES := {-1: "Common", 0: "Still", 1: "Drift", 2: "Rush", 3: "Redline"}
const ROCK_CELL := 40.0
const FADE := 75.0  ## draw distance for dressing, small blocks and tracks (the rock hides the rest)
const PREFIX := {"concrete": "blk_", "tiles": "sub_", "steel": "tunnel_", "plates": "blk_", "ballast": "bal_", "facade": "fac_"}


static func build(map: Dictionary) -> Level:
	var lv := Level.new()
	lv.name = "Map_" + String(map.get("name", "untitled")).validate_node_name()
	lv.look = String(map.get("look", "sublevel"))
	lv.story = String(map.get("story", ""))
	lv.kill_y = float(map["kill_y"]) if map.has("kill_y") and map["kill_y"] != null else MapData.lowest(map) - 18.0
	if map.get("atmos") is Dictionary:
		lv.atmos = map["atmos"]
	var layers := {}
	for d in LAYER_NAMES:
		var dl := DimLayer.new()
		dl.name = LAYER_NAMES[d]
		dl.dim = d
		lv.add_child(dl)
		layers[d] = dl
	var pieces: Array = map.get("pieces", [])
	# An art style's dressing (map "art", scripts/maps/art_hook.gd, docs/ART_HOOK.md): the pieces it
	# replaces keep their collision but aren't drawn; its chunks are drawn instead.
	var art := ArtHook.manifest_for(map)
	if not art.is_empty():
		lv.map_look = String(art.get("look", ""))
	# Carves: solid rock round them all, every carve subtracted. The rock is cut into 40 m cells
	# that tile space without overlapping (each cell subtracts the carves that reach into it):
	# the Compatibility renderer lights an object with at most a handful of lights, so one rock
	# mesh for a whole map couldn't be lit; cells each get their own nearby lamps.
	var carves := pieces.filter(func(p): return String(p.get("kind", "")) == "carve")
	if not carves.is_empty():
		var bounds := AABB()
		var first := true
		var boxes := []
		for p in carves:
			var bb := _box_aabb(p)
			boxes.append(bb)
			bounds = bb if first else bounds.merge(bb)
			first = false
		bounds = bounds.grow(10.0)
		var nx := int(ceil(bounds.size.x / ROCK_CELL))
		var nz := int(ceil(bounds.size.z / ROCK_CELL))
		for ix in nx:
			for iz in nz:
				var cell := AABB(bounds.position + Vector3(ix * ROCK_CELL, 0, iz * ROCK_CELL),
					Vector3(minf(ROCK_CELL, bounds.end.x - (bounds.position.x + ix * ROCK_CELL)), bounds.size.y,
						minf(ROCK_CELL, bounds.end.z - (bounds.position.z + iz * ROCK_CELL))))
				var rock := CSGCombiner3D.new()
				rock.name = "sub_rock_%d_%d" % [ix, iz]
				(layers[-1] as Node3D).add_child(rock)
				var outer := CSGBox3D.new()
				outer.name = "rock"
				outer.position = cell.get_center()
				outer.size = cell.size
				rock.add_child(outer)
				for k in carves.size():
					if not (boxes[k] as AABB).grow(0.05).intersects(cell):
						continue
					var p: Dictionary = carves[k]
					var c := CSGBox3D.new()
					c.name = "cut_" + String(p.get("id", ""))
					c.operation = CSGShape3D.OPERATION_SUBTRACTION
					_place(c, p)
					c.size = MapData.v3(MapData.get_v(p, "size"))
					rock.add_child(c)
	# Solids that overlap melt into one (owner: "fix edges like this", "floor overlaps"): with
	# "merge_solids" set, the common concrete pieces whose bounds touch are grouped, and each group
	# is one CSG union, so where a beam lands on a wall-top or a ramp runs onto a roof there's one
	# surface, not two meshes showing their seams, lips and doubled edges.
	var merge_of := {}  # piece index -> CSGCombiner3D
	# Batched blocks (perf, owner 2026-11-20: "we need to optimize fps gen speed and load times"):
	# a big map's plain concrete blocks are drawn as instanced boxes per BATCH_CELL cell with one
	# material and collide as box shapes, not one CSG node each (8148: 25 s of CSG meshing at load,
	# 8 ms a physics tick). Overlapping blocks then aren't melted into one (merge_solids is off).
	var batch := bool(map.get("batch", pieces.size() > BATCH_MIN)) and not OS.has_environment("BEZEL_NOBATCH")
	var batch_bands := batch and map.has("stencils") and not bool(map["stencils"])
	lv.cover = CoverMap.build(pieces)  # (what's open to the sky: the weather's, scripts/world/cover_map.gd)
	_roofs = roof_index(pieces) if ROOF_SOLID else {}
	_braces = tank_braces(pieces) if ROOF_SOLID else {}
	_open = roof_open(city_of(map)) if ROOF_SOLID else {}
	var batched := []
	var art_blocks := []  # blocks the art draws: collision only
	var band_blocks := {}  # band -> Array of block dicts
	var band_deco := {}    # band -> Array of deco dicts
	var batched_extrudes := []
	var art_extrudes := []
	var batched_cyls := []
	var art_cyls := []
	if bool(map.get("merge_solids", false)):
		# (batched: blocks, extrudes and cylinders are batched per cell, so only sweep/loft merge)
		var idx := []
		var bbs := []
		for i in pieces.size():
			var q: Dictionary = pieces[i]
			var k := String(q.get("kind", ""))
			if k in (["sweep", "loft"] if batch else ["block", "sweep", "extrude", "cyl", "loft"]) and int(MapData.get_v(q, "band", -1)) == -1 \
					and not q.has("paint") \
					and String(MapData.get_v(q, "surface", "concrete")) == "concrete":
				idx.append(i)
				bbs.append(_solid_aabb(q).grow(0.05))
		var parent := range(idx.size())
		var find := func(a: int) -> int:
			while parent[a] != a:
				parent[a] = parent[parent[a]]
				a = parent[a]
			return a
		for a in idx.size():
			for b in range(a + 1, idx.size()):
				if (bbs[a] as AABB).intersects(bbs[b]):
					var ra: int = find.call(a)
					var rb: int = find.call(b)
					if ra != rb:
						parent[rb] = ra
		var groups := {}
		for a in idx.size():
			var r: int = find.call(a)
			if not groups.has(r):
				groups[r] = []
			groups[r].append(idx[a])
		for r in groups:
			if (groups[r] as Array).size() < 2:
				continue
			var comb := CSGCombiner3D.new()
			comb.name = "blk_merged_%d" % int(r)
			(layers[-1] as Node3D).add_child(comb)
			for i in groups[r]:
				merge_of[i] = comb
	var items := []
	var pipes := []
	var windows := []
	var dressing := []
	# Gear-only buildings (band blocks) read as one gear object (owner 2026-11-20, a gear tower in
	# Still showed its window grid as a concrete cage round its ghost): windows and rooftop props
	# on a band block aren't drawn.
	var band_boxes := []
	for q in pieces:
		if String(q.get("kind", "")) == "block" and int(MapData.get_v(q, "band", -1)) >= 0:
			band_boxes.append([_box_aabb(q), int(q["band"])])
	var band_at := func(pos: Vector3, up: float) -> int:
		for bb in band_boxes:
			var a: AABB = bb[0]
			if pos.x > a.position.x - 0.6 and pos.x < a.end.x + 0.6 and pos.z > a.position.z - 0.6 and pos.z < a.end.z + 0.6 \
					and pos.y > a.position.y - 0.6 and pos.y < a.end.y + up:
				return int(bb[1])
		return -1
	var band_windows := {}   # band -> windows on that gear's buildings (drawn by its DimLayer)
	# Their 3D details too (owner: "u added windows but not the 3d details", "the detail blocks
	# should be in the outline skeletons"): any block (ledge, pier, frame, cornice) wholly within DETAIL_REACH of a gear building's footprint and inside its height
	# takes that building's gear, so it ghosts with it (and, like it, is solid only in that gear).
	var detail_band := {}    # piece index -> band
	if not band_boxes.is_empty():
		var band_union: AABB = band_boxes[0][0]
		for bi in range(1, band_boxes.size()):
			band_union = band_union.merge(band_boxes[bi][0])
		var ux0 := band_union.position.x - DETAIL_REACH
		var ux1 := band_union.end.x + DETAIL_REACH
		var uz0 := band_union.position.z - DETAIL_REACH
		var uz1 := band_union.end.z + DETAIL_REACH
		var uy0 := band_union.position.y - 0.5
		var uy1 := band_union.end.y + 1.5
		for i in pieces.size():
			var q: Dictionary = pieces[i]
			if String(q.get("kind", "")) != "block" or int(MapData.get_v(q, "band", -1)) >= 0 or q.has("paint"):
				continue
			var qp = q.get("pos")
			if qp is Array and qp.size() >= 3:
				var px := float(qp[0])
				var py := float(qp[1])
				var pz := float(qp[2])
				if px < ux0 or px > ux1 or pz < uz0 or pz > uz1 or py < uy0 or py > uy1:
					continue
			var qb := _box_aabb(q)
			for bb in band_boxes:
				var a: AABB = bb[0]
				if qb.position.x >= a.position.x - DETAIL_REACH and qb.end.x <= a.end.x + DETAIL_REACH \
						and qb.position.z >= a.position.z - DETAIL_REACH and qb.end.z <= a.end.z + DETAIL_REACH \
						and qb.position.y >= a.position.y - 0.5 and qb.end.y <= a.end.y + 1.5:
					detail_band[i] = int(bb[1])
					break
	var art_dressing := []  # dressing the art draws: collision only
	var triggers := Node3D.new()
	triggers.name = "Triggers"
	for pi in pieces.size():
		var p: Dictionary = pieces[pi]
		var kind := String(p.get("kind", ""))
		var pos := MapData.v3(p.get("pos"))
		match kind:
			"block":
				var band := clampi(int(MapData.get_v(p, "band", -1)), -1, 3)
				if detail_band.has(pi):
					band = int(detail_band[pi])
				var art_drawn := ArtHook.replaces(art, p)
				if (batch or art_drawn) and band == -1 and PREFIX.get(String(MapData.get_v(p, "surface", "concrete")), "") == "blk_" \
						and not (p.has("paint") and not art_drawn):
					(art_blocks if art_drawn else batched).append(p)
					continue
				if batch_bands and band >= 0 and not art_drawn and not p.has("paint") and not p.has("gate") and not merge_of.has(pi):
					if not band_blocks.has(band):
						band_blocks[band] = []
					band_blocks[band].append(p)
					continue
				var b := CSGBox3D.new()
				b.name = PREFIX.get(String(MapData.get_v(p, "surface", "concrete")), "blk_") + String(p.get("id", ""))
				_place(b, p)
				b.size = MapData.v3(MapData.get_v(p, "size"))
				if b.size.x < 30.0 and b.size.z < 30.0 and not merge_of.has(pi):
					b.visibility_range_end = FADE * 1.3
				if p.has("paint"):
					b.set_meta("paint", String(p["paint"]))   # set-piece machinery (DimLayer.paint_gear)
				if p.has("gate"):
					b.set_meta("gate", String(p["gate"]))     # a lesson's doorway (scripts/gauntlet/gauntlet.gd opens it)
					b.add_to_group("gate")
				if p.has("tone"):
					# Its building's concrete value (DimLayer.city_palette); a merged group takes its first.
					b.set_meta("tone", float(p["tone"]))
					if merge_of.has(pi) and not (merge_of[pi] as Node).has_meta("tone"):
						(merge_of[pi] as Node).set_meta("tone", float(p["tone"]))
				if merge_of.has(pi):
					var comb: Node = merge_of[pi]
					comb.set_meta("art_all", bool(comb.get_meta("art_all", true)) and ArtHook.replaces(art, p))
				(merge_of[pi] if merge_of.has(pi) else layers[band] as Node3D).add_child(b)
			"sweep", "extrude", "cyl", "loft":
				# Curves and shapes that aren't boxes (owner: "add curves, you don't need to use boxes
				# for everything"): solid, in their band's layer like a block.
				var band := clampi(int(MapData.get_v(p, "band", -1)), -1, 3)
				var art_drawn := ArtHook.replaces(art, p)
				if (batch or art_drawn) and band == -1 and (kind == "extrude" or kind == "cyl") \
						and PREFIX.get(String(MapData.get_v(p, "surface", "concrete")), "") == "blk_" \
						and not (p.has("paint") and not art_drawn):
					if kind == "extrude":
						(art_extrudes if art_drawn else batched_extrudes).append(p)
					else:
						(art_cyls if art_drawn else batched_cyls).append(p)
					continue
				var sn := shape_node(p)
				if p.has("paint"):
					sn.set_meta("paint", String(p["paint"]))
				if art_drawn:
					ArtHook.hide(sn)  # the art draws it; it keeps its collision
				if merge_of.has(pi):
					var comb: Node = merge_of[pi]
					comb.set_meta("art_all", bool(comb.get_meta("art_all", true)) and art_drawn)
				(merge_of[pi] if merge_of.has(pi) else layers[band] as Node3D).add_child(sn)
			"decal":
				lv.add_child(decal_node(p))
			"shaft":
				# A light shaft (a soft cone of light under a lamp): the bright shapes the grade keeps.
				items.append({"kind": "shaft", "pos": pos, "size": MapData.v3(MapData.get_v(p, "size", [0.3, 3.0, 2.0])),
					"color": MapData.color(MapData.get_v(p, "color", [0.9, 0.89, 0.87])), "rot": MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])),
					"strength": float(MapData.get_v(p, "strength", 0.35)), "name": "", "collide": false})
			"prop":
				var rot := MapData.v3(MapData.get_v(p, "rot"))
				items.append({"kind": "prop", "pos": pos, "size": Vector3(float(MapData.get_v(p, "scale", 1.0)), 0, 0),
					"color": Color.WHITE, "rot": rot, "strength": 0.0, "name": String(MapData.get_v(p, "prop", "container")),
					"collide": bool(MapData.get_v(p, "collide", false))})
			"lamp":
				items.append({"kind": "lamp", "pos": pos, "size": MapData.v3(MapData.get_v(p, "size")),
					"color": MapData.color(MapData.get_v(p, "color")), "rot": MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])), "strength": float(MapData.get_v(p, "light", 0.0)),
					"name": "", "collide": false})
			"windows":
				if not ArtHook.replaces(art, p):
					# (a gear-only building's windows go with it: its layer draws them solid in its
					# gear and as a ghost in the others, owner: "make it a yellow ghost building")
					var wb: int = band_at.call(pos, 0.6)
					if wb >= 0:
						if not band_windows.has(wb):
							band_windows[wb] = []
						band_windows[wb].append(p)
					else:
						windows.append(p)
			"deco":
				var db: int = band_at.call(pos, 6.0)
				if db >= 0:
					if batch_bands:
						if not band_deco.has(db):
							band_deco[db] = []
						band_deco[db].append(p)
						continue
					# A gear-only building's facade and rooftop dressing is part of it (owner: "the
					# detail blocks should be in the outline skeletons"): a box in its gear's layer,
					# solid in that gear and drawn as edge skeletons in the others.
					(layers[db] as Node3D).add_child(deco_csg(p, roof_solid(p)))
					continue
				(art_dressing if ArtHook.replaces(art, p) else dressing).append(p)
			"hazard":
				items.append({"kind": "hazard", "pos": pos, "size": MapData.v3(MapData.get_v(p, "size")),
					"color": Color(1, 1, 0), "rot": MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])), "strength": 0.0, "name": "", "collide": false})
			"pipe":
				var pts := []
				for q in MapData.get_v(p, "pts", []):
					pts.append(pos + MapData.v3(q))
				pipes.append({"pts": pts, "r": float(MapData.get_v(p, "r", 0.15)), "color": MapData.color(MapData.get_v(p, "color")), "brackets": 2.0})
			"trigger":
				var t := Trigger.new()
				var nm := String(MapData.get_v(p, "name", ""))
				t.name = nm.validate_node_name() if nm != "" else "trigger_" + String(p.get("id", ""))
				t.kind = String(MapData.get_v(p, "trigger", "checkpoint"))
				t.size = MapData.v3(MapData.get_v(p, "size"))
				t.dim = clampi(int(MapData.get_v(p, "band", -1)), -1, 3)
				var aim = MapData.get_v(p, "aim", null)
				if aim is Array:
					t.aim = MapData.v3(aim)
				t.position = pos
				triggers.add_child(t)
			"train":
				lv.add_child(train_node(p))
			"depot":
				var dp := Depot.new()
				dp.name = "Depot_" + String(p.get("id", ""))
				_place(dp, p)
				dp.number = int(MapData.get_v(p, "number", 12))
				dp.inside = MapData.v3(MapData.get_v(p, "inside"))
				dp.barred = bool(MapData.get_v(p, "barred", true))
				dp.rows = int(MapData.get_v(p, "rows", 3))
				dp.cols = int(MapData.get_v(p, "cols", 4))
				lv.add_child(dp)
	for p in pieces:
		match String(p.get("kind", "")):
			"water":
				var w := WaterZone.new()
				w.name = "water_" + String(p.get("id", ""))
				w.position = MapData.v3(p.get("pos"))
				w.size = MapData.v3(MapData.get_v(p, "size"))
				lv.add_child(w)
			"track":
				lv.add_child(track_node(p))
			"shutter":
				var sh := Shutter.new()
				sh.name = "shutter_" + String(p.get("id", ""))
				_place(sh, p)
				sh.width = float(MapData.get_v(p, "width", 6.0))
				sh.height = float(MapData.get_v(p, "height", 4.5))
				sh.role = String(MapData.get_v(p, "role", "alarm"))
				lv.add_child(sh)
	var deco := CityDeco.new()
	deco.name = "Deco"
	deco.fade_range = FADE
	deco.items = items
	lv.add_child(deco)
	var lines := CityLines.new()
	lines.name = "Lines"
	lines.pipes = pipes
	lv.add_child(lines)
	# (the common blocks' faces and windows no camera can see: scripts/maps/hidden_faces.gd)
	var hf: HiddenFaces = null
	if batch and not batched.is_empty() and hide_faces:
		var eyes: Array = batched.duplicate()
		for bd_k in band_blocks:
			eyes.append_array(band_blocks[bd_k])
		eyes.append_array(art_blocks)
		hf = HiddenFaces.new(batched, eyes)
	var hf_job: HiddenFaces.Job = null
	if hf:
		hf_job = HiddenFaces.Job.new()
		hf_job.name = "HiddenFacesJob"
		hf_job.hf = hf
	var conc: Dictionary = map["concrete"] if map.get("concrete") is Dictionary else {}
	var win_cc := conc.duplicate()
	if map.get("atmos") is Dictionary and (map["atmos"] as Dictionary).has("moon_dir"):
		win_cc["moon_dir"] = map["atmos"]["moon_dir"]
	if not windows.is_empty():
		lv.add_child(windows_cells(windows, hf_job, win_cc) if batch else windows_node(windows, null, null, PackedByteArray(), win_cc))
	for wb in band_windows:
		var wn := windows_node(band_windows[wb], null, null, PackedByteArray(), win_cc)
		wn.set_meta("dl_windows", true)
		(layers[wb] as Node3D).add_child(wn)
	for bd_i in 4:
		var bbl: Array = band_blocks.get(bd_i, [])
		var bdc: Array = band_deco.get(bd_i, [])
		if not bbl.is_empty() or not bdc.is_empty():
			_add_band_batched(layers[bd_i] as Node3D, bd_i, bbl, bdc)
	if not batched.is_empty():
		lv.add_child(blocks_node(batched, float(conc.get("panels", 0.0)),
			conc.get("abyss", []), conc.get("panel_size", []), true, hf_job, conc))
	if hf_job:
		lv.add_child(hf_job)
	if not dressing.is_empty():
		lv.add_child(deco_node(dressing, float(conc.get("panels", 0.0)),
			conc.get("abyss", []), true, conc))
	if not art_blocks.is_empty():
		lv.add_child(blocks_node(art_blocks, 0.0, [], [], false))
	if not batched_extrudes.is_empty():
		lv.add_child(extrudes_node(batched_extrudes, float(conc.get("panels", 0.0)),
			conc.get("abyss", []), conc.get("panel_size", []), true, conc))
	if not art_extrudes.is_empty():
		lv.add_child(extrudes_node(art_extrudes, 0.0, [], [], false))
	if not batched_cyls.is_empty():
		lv.add_child(cyls_node(batched_cyls, float(conc.get("panels", 0.0)),
			conc.get("abyss", []), conc.get("panel_size", []), true, conc))
	if not art_cyls.is_empty():
		lv.add_child(cyls_node(art_cyls, 0.0, [], [], false))
	if not art_dressing.is_empty():
		lv.add_child(deco_node(art_dressing, 0.0, [], false))
	if not art.is_empty():
		lv.add_child(ArtHook.node(art, map))
		# a merged group (one CSG union) is drawn by its root: hide it when the art draws every member
		for comb in merge_of.values():
			if bool((comb as Node).get_meta("art_all", false)):
				ArtHook.hide(comb)
	if map.get("backdrop") is Dictionary:
		var bd := backdrop_node(map["backdrop"])
		if art.has("backdrop_shader") and ResourceLoader.exists(String(art["backdrop_shader"])):
			bd.shader_override = load(String(art["backdrop_shader"]))
			if art.has("backdrop_haze_gain"):
				bd.haze_gain = float(art["backdrop_haze_gain"])
		lv.add_child(bd)
	if map.get("concrete") is Dictionary:
		lv.set_meta("concrete", map["concrete"])  # DimLayer.city_palette: panel joints and the like
	_ambience_sites(lv, pieces)
	if map.has("stencils") and not bool(map["stencils"]):
		for d in layers:
			(layers[d] as DimLayer).stencils = false  # owner: no text, signs or lettering in this city
	lv.add_child(triggers)
	if map.get("lessons") is Dictionary:
		# The Gauntlet's kiosk lessons (owner: walk to a kiosk, look at it, a hologram; click to start;
		# Cadence walks you through)
		var g = preload("res://scripts/gauntlet/gauntlet.gd").new()
		g.name = "Gauntlet"
		g.lessons = map["lessons"]
		g.intro = map.get("intro_lines", [])
		lv.add_child(g)
	var sp: Dictionary = map.get("spawn", {})
	var spawn := Marker3D.new()
	spawn.name = "Spawn"
	spawn.position = MapData.v3(sp.get("pos", [0, 0.05, 0]))
	spawn.rotation.y = deg_to_rad(float(sp.get("yaw", 0.0)))
	lv.add_child(spawn)
	var player: Node3D = (load("res://scenes/player.tscn") as PackedScene).instantiate()
	player.name = "Player"
	player.position = spawn.position
	lv.add_child(player)
	var rules = map.get("gear_rules", "")
	if rules is Array:
		rules = "+".join(PackedStringArray(rules))   # ["city", "midmove"] == "city+midmove"
	if String(rules) != "":
		# The gear direction demos (scripts/dims/gear_rules.gd): only maps that ask get new rules.
		var gr: Node = (load("res://scripts/dims/gear_rules.gd") as GDScript).new()
		gr.name = "GearRules"
		gr.set("mode", String(rules))
		gr.set("config", map.get("gear_config", {}) if map.get("gear_config") is Dictionary else {})
		lv.add_child(gr)
	if map.get("bands_override") is Array:
		lv.set_meta("bands_override", map["bands_override"])
	if map.has("world_look"):
		lv.map_look = String(map["world_look"])  # a map's own look over the player's pick (the Gauntlet: "white")
	if bool(map.get("stations", false)):
		lv.set_meta("stations", true)  # a station course: falls respawn at the last checkpoint (level.gd)
	if map.has("par"):
		lv.set_meta("par", float(map["par"]))  # s: the route bot's fastest line (the time grade)
	if bool(map.get("shift_world", false)):
		# Shift world (scripts/dims/shift_world.gd): scenery that reacts to every shift as a wave
		# runs out from the runner, and landmarks that move on each one. Opt-in per map.
		var sw := ShiftWorld.new()
		sw.props = map.get("shift_props", []) if map.get("shift_props") is Array else []
		sw.landmarks = map.get("shift_landmarks", []) if map.get("shift_landmarks") is Array else []
		sw.player = player
		lv.add_child(sw)
	return lv


static func train_node(p: Dictionary) -> Train:
	var pos := MapData.v3(p.get("pos"))
	var tr := Train.new()
	tr.name = "train_" + String(p.get("id", ""))
	tr.path = _pts(pos, MapData.get_v(p, "path", []))
	var brs: Array[PackedVector3Array] = []
	for br in MapData.get_v(p, "branches", []):
		brs.append(_pts(pos, br))
	tr.branches = brs
	tr.switch_map = PackedInt32Array(MapData.get_v(p, "switch_map", [0, 0, 1, 1]))
	tr.band = clampi(int(MapData.get_v(p, "band", -1)), -1, 3)
	tr.speed = float(MapData.get_v(p, "speed", 15.0))
	tr.period = float(MapData.get_v(p, "period", 10.0))
	tr.offset = float(MapData.get_v(p, "offset", 0.0))
	tr.cars = int(MapData.get_v(p, "cars", 2))
	tr.bore = float(MapData.get_v(p, "bore", 3.2))
	tr.signals = _pts(pos, MapData.get_v(p, "signals", []))
	tr.doors = _pts(pos, MapData.get_v(p, "doors", []))
	return tr


static func _pts(origin: Vector3, a) -> PackedVector3Array:
	var out := PackedVector3Array()
	if a is Array:
		for q in a:
			out.append(origin + MapData.v3(q))
	return out


## A non-box solid (CSG, so it collides and works in band layers):
##   sweep    a cross-section ("profile": [[x, y], ...], x across, y up, the path at y 0) swept
##            along a smooth curve through "pts" ([[x, y, z], ...], relative to pos): curving
##            wall-tops, catwalks, banked runs, beams
##   extrude  an outline ("profile") given "depth", extruded back along the piece's -z from pos:
##            arches, wedges, quarter-pipes, chamfered slabs
##   cyl      a cylinder ("radius", "height", centred on pos): column caps, round towers
## at_origin: build it at the origin (the editor preview places its own root).
static func shape_node(p: Dictionary, at_origin := false) -> CSGShape3D:
	var kind := String(p.get("kind", ""))
	var n: CSGShape3D
	var prof := PackedVector2Array()
	for q in MapData.get_v(p, "profile", [[-1.0, 0.0], [1.0, 0.0], [1.0, -1.0], [-1.0, -1.0]]):
		prof.append(Vector2(float(q[0]), float(q[1])))
	match kind:
		"loft":
			var lm := CSGMesh3D.new()
			lm.mesh = loft_mesh(p)
			lm.set_meta("loft", true)
			n = lm
		"cyl":
			var c := CSGCylinder3D.new()
			c.radius = float(MapData.get_v(p, "radius", 1.5))
			c.height = float(MapData.get_v(p, "height", 1.0))
			c.sides = 28
			n = c
		"extrude":
			var e := CSGPolygon3D.new()
			e.mode = CSGPolygon3D.MODE_DEPTH
			e.polygon = prof
			e.depth = float(MapData.get_v(p, "depth", 2.0))
			n = e
		_:
			var w := CSGPolygon3D.new()
			w.mode = CSGPolygon3D.MODE_PATH
			w.polygon = prof
			var path := Path3D.new()
			path.name = "path"
			var curve := Curve3D.new()
			var pts := []
			for q in MapData.get_v(p, "pts", [[0.0, 0.0, 0.0], [0.0, 0.0, -10.0]]):
				pts.append(MapData.v3(q))
			var smooth := bool(MapData.get_v(p, "smooth", true))
			for i in pts.size():
				var tin := Vector3.ZERO
				var tout := Vector3.ZERO
				if smooth and i > 0 and i < pts.size() - 1:
					var t: Vector3 = ((pts[i + 1] as Vector3) - (pts[i - 1] as Vector3)) / 6.0  # Catmull-Rom handles
					tin = -t
					tout = t
				curve.add_point(pts[i], tin, tout)
			curve.bake_interval = 0.25
			path.curve = curve
			w.add_child(path)
			w.path_node = NodePath("path")
			w.path_local = true
			w.path_interval_type = CSGPolygon3D.PATH_INTERVAL_DISTANCE
			w.path_interval = 0.5
			w.path_rotation = CSGPolygon3D.PATH_ROTATION_PATH_FOLLOW
			w.path_joined = false
			n = w
	n.name = PREFIX.get(String(MapData.get_v(p, "surface", "concrete")), "blk_") + String(p.get("id", ""))
	if not at_origin:
		_place(n, p)
	return n


## A loft (owner: "they should melt into each other where it's wanted"): one continuous surface
## along a smooth curve through "pts" ([[x, y, z], ...], relative to pos; the curve is the top
## surface's centre line), whose width "w" and thickness "h" (lists, one per point, or a single
## number) change along it, with its top edges rounded by "round" metres. So a route can start wide
## on a roof, narrow to a beam, swing round and become a wall-top, with no seam anywhere.
## A closed mesh (end caps), so CSG can collide with it.
static func loft_mesh(p: Dictionary) -> ArrayMesh:
	var pts := []
	for q in MapData.get_v(p, "pts", [[0.0, 0.0, 0.0], [0.0, 0.0, -10.0]]):
		pts.append(MapData.v3(q))
	var ws = MapData.get_v(p, "w", 2.0)
	var hs = MapData.get_v(p, "h", 1.0)
	var rs = MapData.get_v(p, "round", 0.25)
	var n := pts.size()
	var wl := []
	var hl := []
	var rl := []
	for i in n:
		wl.append(float(ws[i]) if ws is Array else float(ws))
		hl.append(float(hs[i]) if hs is Array else float(hs))
		rl.append(float(rs[i]) if rs is Array else float(rs))  # 0 where it joins something: square, no pocket
	# Heights follow a monotone curve (no overshoot): a level stretch stays level, a ramp never dips
	# below where it starts or ends (Catmull-Rom in height made 4 cm dips and lips at joins).
	var ym := []
	for i in n:
		var dl: float = (pts[i].y - pts[i - 1].y) if i > 0 else (pts[1].y - pts[0].y)
		var dr: float = (pts[i + 1].y - pts[i].y) if i < n - 1 else (pts[n - 1].y - pts[n - 2].y)
		var mv := 0.0
		if dl * dr > 0.0:
			mv = 0.5 * (dl + dr)
			mv = signf(mv) * minf(absf(mv), 3.0 * minf(absf(dl), absf(dr)))
		ym.append(mv)
	# Sample the Catmull-Rom spline through the points, every ~0.4 m, with width and thickness
	# eased between points.
	var samples := []  # [pos, w, h]
	for i in n - 1:
		var p0: Vector3 = pts[maxi(i - 1, 0)]
		var p1: Vector3 = pts[i]
		var p2: Vector3 = pts[i + 1]
		var p3: Vector3 = pts[mini(i + 2, n - 1)]
		var steps := maxi(2, int(ceil(p1.distance_to(p2) / 0.4)))
		for k in steps:
			var t := float(k) / float(steps)
			var t2 := t * t
			var t3 := t2 * t
			var q := 0.5 * ((2.0 * p1) + (-p0 + p2) * t + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3)
			q.y = (2.0 * t3 - 3.0 * t2 + 1.0) * p1.y + (t3 - 2.0 * t2 + t) * float(ym[i]) + (-2.0 * t3 + 3.0 * t2) * p2.y + (t3 - t2) * float(ym[i + 1])
			var e := t * t * (3.0 - 2.0 * t)
			samples.append([q, lerpf(wl[i], wl[i + 1], e), lerpf(hl[i], hl[i + 1], e), lerpf(rl[i], rl[i + 1], e)])
	samples.append([pts[n - 1], wl[n - 1], hl[n - 1], rl[n - 1]])
	# The cross-section: a rounded-top rectangle, in (across, up) units, its top at 0.
	var ring := func(w: float, h: float, rr: float) -> PackedVector2Array:
		var r := maxf(minf(rr, minf(w * 0.45, h * 0.45)), 0.02)
		var out := PackedVector2Array()
		out.append(Vector2(-w * 0.5, -h))
		out.append(Vector2(w * 0.5, -h))
		for k in 5:  # right top corner, from the side round to the top
			var a := deg_to_rad(90.0 * float(k) / 4.0)
			out.append(Vector2(w * 0.5 - r + r * cos(a), -r + r * sin(a)))
		for k in 5:  # left top corner, from the top round to the side
			var a := deg_to_rad(90.0 + 90.0 * float(k) / 4.0)
			out.append(Vector2(-w * 0.5 + r + r * cos(a), -r + r * sin(a)))
		return out
	var rings := []  # rings of world-space (local to the piece) vertices
	# Per vertex, for the band paint (licence_paint.gdshader, shape_mode 2): across the piece from
	# its centre line (m), depth under its top (m), its half width (m). A band piece carries
	# (distance in from its side, depth under its top) as its UV: CSG keeps UVs, and band paint
	# has no texture to need them for.
	var info := {}
	var paint_uv := int(MapData.get_v(p, "band", -1)) >= 0
	for i in samples.size():
		var q: Vector3 = samples[i][0]
		var tan: Vector3 = (samples[mini(i + 1, samples.size() - 1)][0] as Vector3) - (samples[maxi(i - 1, 0)][0] as Vector3)
		var flat := Vector3(tan.x, 0, tan.z)
		if flat.length() < 0.001:
			flat = Vector3(0, 0, -1)
		var side := flat.normalized().cross(Vector3.UP).normalized()  # right of the direction of travel
		var sec: PackedVector2Array = ring.call(float(samples[i][1]), float(samples[i][2]), float(samples[i][3]))
		# No folds on tight bends: the bend's inner edge is pulled in to 80% of its radius (the
		# surface narrows there instead of folding over itself: a fold made 2-10 cm steps inside
		# one surface that stopped a runner dead).
		var inner_lim := INF
		var inner_sign := 0.0
		if i >= 3 and i < samples.size() - 3:
			var a3: Vector3 = samples[i - 3][0]
			var c3: Vector3 = samples[i + 3][0]
			var u1 := Vector2(q.x - a3.x, q.z - a3.z)
			var u2 := Vector2(c3.x - q.x, c3.z - q.z)
			var chord := Vector2(c3.x - a3.x, c3.z - a3.z).length()
			var cr := u1.cross(u2)
			if absf(cr) > 1e-6 and chord > 0.01:
				var rad := u1.length() * u2.length() * chord / (2.0 * absf(cr))
				inner_lim = rad * 0.8
				# Turning toward +side (right) puts the bend's centre on that side.
				inner_sign = 1.0 if Vector3(u2.x, 0, u2.y).dot(side) > 0.0 else -1.0
		var vs := PackedVector3Array()
		for c in sec:
			var x := c.x
			if inner_sign != 0.0 and x * inner_sign > inner_lim:
				x = inner_sign * inner_lim
			vs.append(q + side * x + Vector3.UP * c.y)
			info[vs[vs.size() - 1]] = Color(c.x, -c.y, float(samples[i][1]) * 0.5, 0.0)
		rings.append(vs)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var m := (rings[0] as PackedVector3Array).size()
	var tri := func(a: Vector3, b: Vector3, c: Vector3) -> void:
		for v in [a, b, c]:  # (wound so the faces point out)
			if paint_uv:
				var vi: Color = info.get(v, Color(0.0, 0.5, 1.0, 0.0))
				st.set_uv(Vector2(vi.b - absf(vi.r), vi.g))
			else:
				st.set_uv(Vector2(v.x + v.y, v.z) * 0.5)
			st.add_vertex(v)
	for i in rings.size() - 1:
		var A: PackedVector3Array = rings[i]
		var B: PackedVector3Array = rings[i + 1]
		for k in m:
			var k2 := (k + 1) % m
			tri.call(A[k], A[k2], B[k2])
			tri.call(A[k], B[k2], B[k])
	# End caps (the section is convex: a fan).
	for cap in [[rings[0], true], [rings[rings.size() - 1], false]]:
		var R: PackedVector3Array = cap[0]
		var c := Vector3.ZERO
		var ci := Color(0.0, 0.0, 0.0, 0.0)
		for v in R:
			c += v
			var vi: Color = info.get(v, Color())
			ci = Color(0.0, ci.g + vi.g / float(R.size()), vi.b, 0.0)
		c /= float(R.size())
		info[c] = Color(ci.b, ci.g, ci.b, 0.0)  # the cap's middle: well in from the sides
		for k in m:
			var k2 := (k + 1) % m
			if cap[1]:
				tri.call(c, R[k2], R[k])
			else:
				tri.call(c, R[k], R[k2])
	st.generate_normals()
	return st.commit()


## Windows: a grid of small dark openings on a building face, all of a map's in one mesh (cheap:
## no collision, no lights). Each piece: "pos" the face's centre, "size" [w, h] of the panel, "rot"
## [0, yaw, 0] (the face looks along its +z), "cell" [cw, ch] spacing, "win" [ww, wh] each opening,
## "lit" the share warmly lit (a few, the city's life at night), "seed".
## keep: one byte per window quad, in this function's order (HiddenFaces.window_keep): 0 skips it.
static func _apply_concrete_overrides(mat: ShaderMaterial, cc: Dictionary) -> void:
	if cc.is_empty():
		return
	if cc.get("tint") is Array and (cc["tint"] as Array).size() >= 3:
		var t: Array = cc["tint"]
		mat.set_shader_parameter("tint", Color(float(t[0]), float(t[1]), float(t[2]), 1.0))
	if cc.has("saturation"):
		mat.set_shader_parameter("saturation", float(cc["saturation"]))
	if cc.has("wear"):
		mat.set_shader_parameter("wear", float(cc["wear"]))
	if cc.has("grime"):
		mat.set_shader_parameter("grime", float(cc["grime"]))
	if cc.has("normal_strength"):
		mat.set_shader_parameter("normal_strength", float(cc["normal_strength"]))
	if cc.has("top_shadow_lift"):
		mat.set_shader_parameter("top_shadow_lift", float(cc["top_shadow_lift"]))
	if cc.has("sheen"):
		mat.set_shader_parameter("sheen", float(cc["sheen"]))
	if cc.has("rust_streaks"):
		mat.set_shader_parameter("rust_streaks", float(cc["rust_streaks"]))


static func _configure_window_mat(mat: ShaderMaterial, cc: Dictionary) -> void:
	if cc.is_empty():
		return
	if cc.get("tint") is Array and (cc["tint"] as Array).size() >= 3:
		var t_: Array = cc["tint"]
		mat.set_shader_parameter("reveal_tint", Vector3(float(t_[0]), float(t_[1]), float(t_[2])))
	if cc.get("moon_dir") is Array and (cc["moon_dir"] as Array).size() >= 2:
		var md: Array = cc["moon_dir"]
		var b := Basis.from_euler(Vector3(deg_to_rad(float(md[0])), deg_to_rad(float(md[1])), 0.0))
		mat.set_shader_parameter("sun_dir", (b * Vector3.BACK).normalized())
	if cc.get("abyss") is Array and (cc["abyss"] as Array).size() >= 2:
		var ab: Array = cc["abyss"]
		mat.set_shader_parameter("floor_y", float(ab[0]))
		mat.set_shader_parameter("abyss_depth", float(ab[1]))


static func windows_node(list: Array, mat: ShaderMaterial = null, hf: HiddenFaces = null, keep := PackedByteArray(), cc: Dictionary = {}) -> MeshInstance3D:
	# Round 5: all windows are unlit recessed openings (zero orange/amber/cyan lit panes!).
	# Each quad carries local UV in [0,1]^2, physical opening size (win_w, win_h) in UV2, and
	# deterministic neutral concrete reveal tone in COLOR so windows_lit.gdshader renders true depth.
	var reveal_tone := Color(0.72, 0.75, 0.80)
	var total_wins := 0
	for p in list:
		var sz = MapData.get_v(p, "size", [4.0, 4.0])
		var cell = MapData.get_v(p, "cell", [1.8, 3.0])
		total_wins += maxi(1, int(float(sz[0]) / float(cell[0]))) * maxi(1, int(float(sz[1]) / float(cell[1])))
	var mesh := ArrayMesh.new()
	if total_wins > 0:
		var verts := PackedVector3Array()
		var norms := PackedVector3Array()
		var uvs := PackedVector2Array()
		var uv2s := PackedVector2Array()
		var cols_arr := PackedColorArray()
		var idxs := PackedInt32Array()
		verts.resize(total_wins * 4)
		norms.resize(total_wins * 4)
		uvs.resize(total_wins * 4)
		uv2s.resize(total_wins * 4)
		cols_arr.resize(total_wins * 4)
		idxs.resize(total_wins * 6)
		var vi := 0
		var ii := 0
		var q := -1
		for p in list:
			var c := MapData.v3(MapData.get_v(p, "pos"))
			var sz = MapData.get_v(p, "size", [4.0, 4.0])
			var cell = MapData.get_v(p, "cell", [1.8, 3.0])
			var win = MapData.get_v(p, "win", [0.7, 1.3])
			var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
			var b := Basis.from_euler(rot * (PI / 180.0))
			var ax := b * Vector3.RIGHT
			var ay := Vector3.UP
			var nz := b * Vector3.BACK
			var cw := float(cell[0])
			var ch := float(cell[1])
			var ww := float(win[0])
			var wh := float(win[1])
			var cols := maxi(1, int(float(sz[0]) / cw))
			var rows := maxi(1, int(float(sz[1]) / ch))
			var x0 := -float(cols - 1) * cw * 0.5
			var y0 := -float(rows - 1) * ch * 0.5
			var base_o := c + nz * 0.03
			var hx := ax * (ww * 0.5)
			var hy := ay * (wh * 0.5)
			var d0 := -hx - hy
			var d1 := hx - hy
			var d2 := hx + hy
			var d3 := -hx + hy
			var wsize_v := Vector2(ww, wh)
			for r in rows:
				var row_o := base_o + ay * (y0 + r * ch)
				for k in cols:
					var o := row_o + ax * (x0 + k * cw)
					q += 1
					if not keep.is_empty():
						if q < keep.size() and keep[q] == 0:
							continue
					elif hf and not hf.window_ok(o, nz, hx, hy):
						continue
					verts[vi] = o + d0
					verts[vi + 1] = o + d1
					verts[vi + 2] = o + d2
					verts[vi + 3] = o + d3
					norms[vi] = nz
					norms[vi + 1] = nz
					norms[vi + 2] = nz
					norms[vi + 3] = nz
					uvs[vi] = Vector2(0.0, 0.0)
					uvs[vi + 1] = Vector2(1.0, 0.0)
					uvs[vi + 2] = Vector2(1.0, 1.0)
					uvs[vi + 3] = Vector2(0.0, 1.0)
					uv2s[vi] = wsize_v
					uv2s[vi + 1] = wsize_v
					uv2s[vi + 2] = wsize_v
					uv2s[vi + 3] = wsize_v
					cols_arr[vi] = reveal_tone
					cols_arr[vi + 1] = reveal_tone
					cols_arr[vi + 2] = reveal_tone
					cols_arr[vi + 3] = reveal_tone
					idxs[ii] = vi
					idxs[ii + 1] = vi + 1
					idxs[ii + 2] = vi + 2
					idxs[ii + 3] = vi
					idxs[ii + 4] = vi + 2
					idxs[ii + 5] = vi + 3
					vi += 4
					ii += 6
		verts.resize(vi)
		norms.resize(vi)
		uvs.resize(vi)
		uv2s.resize(vi)
		cols_arr.resize(vi)
		idxs.resize(ii)
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = verts
		arrays[Mesh.ARRAY_NORMAL] = norms
		arrays[Mesh.ARRAY_TEX_UV] = uvs
		arrays[Mesh.ARRAY_TEX_UV2] = uv2s
		arrays[Mesh.ARRAY_COLOR] = cols_arr
		arrays[Mesh.ARRAY_INDEX] = idxs
		if vi > 0:
			mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var mi := MeshInstance3D.new()
	mi.name = "Windows"
	mi.mesh = mesh
	if mat == null:
		mat = ShaderMaterial.new()
		mat.shader = preload("res://shaders/windows_lit.gdshader")
		_configure_window_mat(mat, cc)
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi


## A big map's windows, one mesh per BATCH_CELL cell (perf, web 2026-11-21: as one mesh for the
## whole city every window was drawn every frame, ~90k triangles on 8393, wherever you looked;
## per cell, the ones out of view are culled). Same mesh, same material: they look the same.
static func windows_cells(list: Array, job: HiddenFaces.Job = null, cc: Dictionary = {}) -> Node3D:
	var root := Node3D.new()
	root.name = "Windows"
	var cells := {}
	for p in list:
		var pos := MapData.v3(MapData.get_v(p, "pos"))
		var key := Vector2i(floori(pos.x / BATCH_CELL), floori(pos.z / BATCH_CELL))
		if not cells.has(key):
			cells[key] = []
		cells[key].append(p)
	var mat := ShaderMaterial.new()
	mat.shader = preload("res://shaders/windows_lit.gdshader")
	_configure_window_mat(mat, cc)
	for key in cells:
		var mi := windows_node(cells[key], mat, null, PackedByteArray(), cc)
		mi.name = "Windows_%d_%d" % [key.x, key.y]
		if job:  # (rebuilt without the hidden quads a few frames in: HiddenFaces.Job)
			job.cells.append([mi, cells[key], mat, cc])
		root.add_child(mi)
	return root


## Dressing that is only looked at (owner: "make everything actually look good"): concrete boxes
## and cylinders with no collision, all of a map's in two MultiMeshes (one draw each). Each piece:
## "pos" its centre, "size" [x, y, z] (a cylinder's x is its diameter), "rot" [pitch, yaw, 0],
## "shape" "box" or "cyl", "tone" its concrete's value (1 the common grey; under 0.5 reads as
## dark steel or a shadowed recess). Generators keep it off every route by construction.
## draw false: collision only (an art style draws this dressing; ArtHook).
static func deco_node(list: Array, panels := 0.0, abyss: Array = [], draw := true, cc: Dictionary = {}) -> Node3D:
	var root := Node3D.new()
	root.name = "Dressing" if draw else "DressingArt"
	# Per shape, and on a big map per BATCH_CELL cell (perf, web 2026-11-21: one MultiMesh for the
	# whole city was drawn whole, in the view and in every shadow split; per cell, the cells out of
	# view or out of a split are culled). Same mesh and material either way.
	var groups := []  # [shape, pieces, cell key]
	for shape in (["box", "cyl"] if draw else []):
		var of_shape := list.filter(func(p): return String(MapData.get_v(p, "shape", "box")) == shape)
		if list.size() < DRESS_CELL_MIN:
			groups.append([shape, of_shape, null])
			continue
		var cells := {}
		for p in of_shape:
			var pos := MapData.v3(p.get("pos"))
			var key := Vector2i(floori(pos.x / BATCH_CELL), floori(pos.z / BATCH_CELL))
			if not cells.has(key):
				cells[key] = []
			cells[key].append(p)
		for key in cells:
			groups.append([shape, cells[key], key])
	var mats := {}
	var box_mesh := BoxMesh.new()
	var cyl_mesh := CylinderMesh.new()
	cyl_mesh.top_radius = 0.5
	cyl_mesh.bottom_radius = 0.5
	cyl_mesh.height = 1.0
	cyl_mesh.radial_segments = 14
	cyl_mesh.rings = 1
	for grp in groups:
		var shape: String = grp[0]
		var mine: Array = grp[1]
		if mine.is_empty():
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = box_mesh if shape == "box" else cyl_mesh
		mm.instance_count = mine.size()
		for i in mine.size():
			var p: Dictionary = mine[i]
			var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
			var r := MapData.v3(p.get("rot"))
			var basis := Basis.from_scale(sz) if r == Vector3.ZERO else Basis.from_euler(r * (PI / 180.0)) * Basis.from_scale(sz)
			mm.set_instance_transform(i, Transform3D(basis, MapData.v3(p.get("pos"))))
			var half := sz * 0.5 if shape == "box" else Vector3.ZERO
			mm.set_instance_custom_data(i, Color(half.x, half.y, half.z, float(MapData.get_v(p, "tone", 1.0))))
		var mi := MultiMeshInstance3D.new()
		mi.name = "dress_" + shape + ("" if grp[2] == null else "_%d_%d" % [grp[2].x, grp[2].y])
		mi.multimesh = mm
		if not mats.has(shape):
			var mat := DimLayer.surface_material("concrete", Vector3.ZERO)
			mat.set_shader_parameter("instanced", true)
			mat.set_shader_parameter("panels", panels * 0.6)
			_apply_concrete_overrides(mat, cc)
			if abyss.size() == 2:
				DimLayer.abyss(mat, abyss)
			mats[shape] = mat
		mi.material_override = mats[shape]
		root.add_child(mi)
	# Collision (owner 2026-11-20, of the rooftop tanks, stacks and boxes: "these objects need to
	# have collision"): every upright piece at least DECO_SOLID_MIN thick is solid; thin rods and
	# tilted stays stay ghost, so nothing snags a runner on a wire.
	var body := StaticBody3D.new()
	body.name = "dress_body"
	body.collision_layer = Dims.COMMON_LAYER_BIT
	body.collision_mask = 0
	var box_shapes := {}
	var cyl_shapes := {}
	var shape_count := 0
	for p in list:
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		var rd := MapData.v3(p.get("rot"))
		var thin := minf(sz.x, minf(sz.y, sz.z)) < DECO_SOLID_MIN or absf(rd.x) > 0.5 or absf(rd.z) > 0.5
		if thin and not roof_solid(p):
			continue  # (a thin piece on a wall stays ghost: it'd snag a wall-run)
		var sh: Shape3D
		if String(MapData.get_v(p, "shape", "box")) == "cyl":
			var ck := Vector2(maxf(sz.x, sz.z) * 0.5, sz.y)
			sh = cyl_shapes.get(ck)
			if sh == null:
				var cy := CylinderShape3D.new()
				cy.radius = ck.x
				cy.height = ck.y
				cyl_shapes[ck] = cy
				sh = cy
		else:
			sh = box_shapes.get(sz)
			if sh == null:
				var bx := BoxShape3D.new()
				bx.size = sz
				box_shapes[sz] = bx
				sh = bx
		var bs := Basis.IDENTITY if rd == Vector3.ZERO else Basis.from_euler(rd * (PI / 180.0))
		var oid := body.create_shape_owner(body)
		body.shape_owner_set_transform(oid, Transform3D(bs, MapData.v3(p.get("pos"))))
		body.shape_owner_add_shape(oid, sh)
		shape_count += 1
	if shape_count > 0:
		root.add_child(body)
	else:
		body.free()
	return root


## One dressing piece as a band body (a gear-only building's details; DimLayer gives it the band's
## licence paint and ghost edges). Drawn only, never solid (meta "no_collide"): the routes are
## planned without it (city 8146's route ran into a tower's rooftop dressing when it was solid).
static func deco_csg(p: Dictionary, solid := false) -> CSGShape3D:
	var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
	var s: CSGShape3D
	if String(MapData.get_v(p, "shape", "box")) == "cyl":
		var c := CSGCylinder3D.new()
		c.radius = maxf(sz.x, sz.z) * 0.5
		c.height = sz.y
		c.sides = 14
		s = c
	else:
		var bx := CSGBox3D.new()
		bx.size = sz
		s = bx
	s.name = "dress_band"
	if not solid:
		s.set_meta("no_collide", true)
	s.position = MapData.v3(p.get("pos"))
	s.rotation_degrees = MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	s.visibility_range_end = FADE * 1.3
	return s


## Batched gear-band geometry (perf): replaces hundreds of per-piece CSGBox3D/CSGCylinder3D nodes
## and individual ShaderMaterials in a DimLayer with per-cell MultiMeshInstance3Ds (unit box/cyl +
## custom data = half size, top_local), one StaticBody3D per cell for colliding blocks, and one
## merged ArrayMesh for tall wall symbols.
static func _add_band_batched(layer: Node3D, band: int, blocks: Array, deco: Array) -> void:
	var box_mesh := BoxMesh.new()
	var cyl_mesh := CylinderMesh.new()
	cyl_mesh.top_radius = 0.5
	cyl_mesh.bottom_radius = 0.5
	cyl_mesh.height = 1.0
	cyl_mesh.radial_segments = 14
	cyl_mesh.rings = 1
	var sym_st := SurfaceTool.new()
	sym_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var unit_quad := QuadMesh.new()
	var has_sym := false
	var add_sym := func(xf: Transform3D, sz: Vector3) -> void:
		var thin_x := sz.x <= 1.5 and sz.z >= 2.5
		var thin_z := sz.z <= 1.5 and sz.x >= 2.5
		if sz.y < 2.5 or not (thin_x or thin_z):
			return
		var long := sz.z if thin_x else sz.x
		var g := minf(minf(sz.y, long) * 0.62, 3.2)
		var sc := Basis.from_scale(Vector3(g, g, 1.0))
		for sd in [-1.0, 1.0]:
			var lxf: Transform3D
			if thin_x:
				lxf = Transform3D(Basis(Vector3.UP, deg_to_rad(90.0 * sd)) * sc, Vector3(sd * (sz.x * 0.5 + 0.03), 0.0, 0.0))
			else:
				lxf = Transform3D(Basis(Vector3.UP, 0.0 if sd > 0.0 else PI) * sc, Vector3(0.0, 0.0, sd * (sz.z * 0.5 + 0.03)))
			sym_st.append_from(unit_quad, 0, xf * lxf)
			has_sym = true
	# Colliding band blocks: per BATCH_CELL MultiMesh for rendering + hidden CSGBox3D colliders so
	# Jolt physics stays bit-for-bit identical while eliminating draw calls and shift CSG rebuilds.
	if not blocks.is_empty():
		var cells := {}
		for p in blocks:
			var pos := MapData.v3(p.get("pos"))
			var key := Vector2i(floori(pos.x / BATCH_CELL), floori(pos.z / BATCH_CELL))
			if not cells.has(key):
				cells[key] = []
			cells[key].append(p)
		for key in cells:
			var mine: Array = cells[key]
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = box_mesh
			mm.instance_count = mine.size()
			for i in mine.size():
				var p: Dictionary = mine[i]
				var pos := MapData.v3(p.get("pos"))
				var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
				var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
				var bs := Basis.from_euler(rot * (PI / 180.0))
				var xf := Transform3D(bs, pos)
				mm.set_instance_transform(i, Transform3D(bs * Basis.from_scale(sz), pos))
				mm.set_instance_custom_data(i, Color(sz.x * 0.5, sz.y * 0.5, sz.z * 0.5, 0.0))
				var col_b := CSGBox3D.new()
				col_b.name = "band_col_" + String(p.get("id", ""))
				col_b.position = pos
				col_b.rotation_degrees = rot
				col_b.size = sz
				col_b.set_meta("dl_collision_only", true)
				layer.add_child(col_b)
				add_sym.call(xf, sz)
			var mi := MultiMeshInstance3D.new()
			mi.name = "band_blk_%d_%d_%d" % [band, key.x, key.y]
			mi.multimesh = mm
			mi.set_meta("dl_inst", "box")
			layer.add_child(mi)
	# Band building dressing (no collision): per BATCH_CELL and shape ("box" / "cyl")
	if not deco.is_empty():
		for shape in ["box", "cyl"]:
			var cells := {}
			for p in deco:
				if String(MapData.get_v(p, "shape", "box")) != shape:
					continue
				var pos := MapData.v3(p.get("pos"))
				var key := Vector2i(floori(pos.x / BATCH_CELL), floori(pos.z / BATCH_CELL))
				if not cells.has(key):
					cells[key] = []
				cells[key].append(p)
			for key in cells:
				var mine: Array = cells[key]
				var mm := MultiMesh.new()
				mm.transform_format = MultiMesh.TRANSFORM_3D
				mm.use_custom_data = true
				mm.mesh = box_mesh if shape == "box" else cyl_mesh
				mm.instance_count = mine.size()
				for i in mine.size():
					var p: Dictionary = mine[i]
					var pos := MapData.v3(p.get("pos"))
					var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
					var bs := Basis.from_euler(MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])) * (PI / 180.0))
					if shape == "cyl":
						var diam := maxf(sz.x, sz.z)
						mm.set_instance_transform(i, Transform3D(bs * Basis.from_scale(Vector3(diam, sz.y, diam)), pos))
						mm.set_instance_custom_data(i, Color(diam * 0.5, sz.y * 0.5, diam * 0.5, sz.y * 0.5))
					else:
						mm.set_instance_transform(i, Transform3D(bs * Basis.from_scale(sz), pos))
						mm.set_instance_custom_data(i, Color(sz.x * 0.5, sz.y * 0.5, sz.z * 0.5, 0.0))
						add_sym.call(Transform3D(bs, pos), sz)
				var mi := MultiMeshInstance3D.new()
				for p in mine:
					if roof_solid(p):
						layer.add_child(_roof_col(p))
				mi.name = "band_deco_%s_%d_%d_%d" % [shape, band, key.x, key.y]
				mi.multimesh = mm
				mi.set_meta("dl_inst", shape)
				mi.visibility_range_end = FADE * 1.3 + BATCH_CELL * 0.71
				layer.add_child(mi)
	if has_sym:
		var smi := MeshInstance3D.new()
		smi.name = "band_syms_%d" % band
		smi.mesh = sym_st.commit()
		smi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		smi.set_meta("dl_symbols", true)
		layer.add_child(smi)


const DETAIL_REACH := 2.0  ## m: how far off a gear building's footprint its details reach
const BATCH_MIN := 1500  ## pieces: maps bigger than this batch their plain blocks (map "batch" overrides)
## Hide the faces and windows no camera can see (HiddenFaces); off only to compare (perf_web nohide).
static var hide_faces := true
const BATCH_CELL := 96.0
const BATCH_SPLIT_SMALL := false  ## small blocks in their own fading draw (more draws; off: one draw per cell)  ## m: one instanced draw (and one static body) per cell, so cells cull


## A big map's plain concrete blocks: per BATCH_CELL cell, a MultiMesh of unit boxes (the
## concrete surface's instanced path: custom data = half size, tone), split into big blocks and
## small ones (small ones fade at FADE x 1.3, as their CSG nodes did), and one StaticBody3D of
## box shapes on the common layer.
## draw false: collision only (an art style draws these blocks; ArtHook).
static func blocks_node(list: Array, panels := 0.0, abyss: Array = [], panel_size: Array = [], draw := true, job: HiddenFaces.Job = null, cc: Dictionary = {}) -> Node3D:
	var root := Node3D.new()
	root.name = "Blocks" if draw else "BlocksArt"
	var cells := {}
	for p in list:
		var pos := MapData.v3(p.get("pos"))
		var key := Vector2i(floori(pos.x / BATCH_CELL), floori(pos.z / BATCH_CELL))
		if not cells.has(key):
			cells[key] = [[], []]
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		(cells[key][0 if (BATCH_SPLIT_SMALL == false or sz.x >= 30.0 or sz.z >= 30.0) else 1] as Array).append(p)
	var mat := DimLayer.surface_material("concrete", Vector3.ZERO)
	mat.set_shader_parameter("instanced", true)
	mat.set_shader_parameter("panels", panels)
	if panel_size.size() == 2:
		mat.set_shader_parameter("panel_size", Vector2(float(panel_size[0]), float(panel_size[1])))
	_apply_concrete_overrides(mat, cc)
	if abyss.size() == 2:
		DimLayer.abyss(mat, abyss)
	var box := BoxMesh.new()
	var box_shapes := {}
	for key in cells:
		var body := StaticBody3D.new()
		body.name = "blocks_body_%d_%d" % [key.x, key.y]
		body.collision_layer = Dims.COMMON_LAYER_BIT
		body.collision_mask = 0
		for small in [0, 1]:
			var mine: Array = cells[key][small]
			if mine.is_empty():
				continue
			if not draw:
				for p in mine:
					var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
					var bx: BoxShape3D = box_shapes.get(sz)
					if bx == null:
						bx = BoxShape3D.new()
						bx.size = sz
						box_shapes[sz] = bx
					var rd := MapData.v3(p.get("rot"))
					var bs := Basis.IDENTITY if rd == Vector3.ZERO else Basis.from_euler(rd * (PI / 180.0))
					var oid := body.create_shape_owner(body)
					body.shape_owner_set_transform(oid, Transform3D(bs, MapData.v3(p.get("pos"))))
					body.shape_owner_add_shape(oid, bx)
				continue
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = box
			mm.instance_count = mine.size()
			for i in mine.size():
				var p: Dictionary = mine[i]
				var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
				var rd := MapData.v3(p.get("rot"))
				var bs := Basis.IDENTITY if rd == Vector3.ZERO else Basis.from_euler(rd * (PI / 180.0))
				var origin := MapData.v3(p.get("pos"))
				mm.set_instance_transform(i, Transform3D(Basis.from_scale(sz) if rd == Vector3.ZERO else bs * Basis.from_scale(sz), origin))
				# (half -1: the surface shader's world-space mode, as a merged group was drawn)
				# (x -1 - mask: the faces no camera can see, HiddenFaces.Job sets it a few frames in;
				# the shader drops them)
				mm.set_instance_custom_data(i, Color(-1.0, -1.0, -1.0, float(p.get("tone", 1.0))))
				if job:
					job.blocks.append([mm, i, p, float(p.get("tone", 1.0))])
				var bx: BoxShape3D = box_shapes.get(sz)
				if bx == null:
					bx = BoxShape3D.new()
					bx.size = sz
					box_shapes[sz] = bx
				var oid := body.create_shape_owner(body)
				body.shape_owner_set_transform(oid, Transform3D(bs, origin))
				body.shape_owner_add_shape(oid, bx)
			var mi := MultiMeshInstance3D.new()
			mi.name = "blocks_%d_%d_%s" % [key.x, key.y, "small" if small else "big"]
			mi.multimesh = mm
			mi.material_override = mat
			if small:
				mi.visibility_range_end = FADE * 1.3 + BATCH_CELL * 0.71
			root.add_child(mi)
		root.add_child(body)
	return root


const SHAPE_CELL := 256.0  ## coarse cell for low-tri extrudes/cylinders (~4 cells/city vs 30, minimizing draw/shadow overhead)


## A big map's common extruded solids (buttresses, chamfers, arches): directly extruded per
## SHAPE_CELL into one ArrayMesh and one ConcavePolygonShape3D instead of 900+ CSGPolygon3D nodes
## and giant CSGCombiner3D boolean unions. Same geometry, normals, material and triangle collision.
static func extrudes_node(list: Array, panels := 0.0, abyss: Array = [], panel_size: Array = [], draw := true, cc: Dictionary = {}) -> Node3D:
	var root := Node3D.new()
	root.name = "Extrudes" if draw else "ExtrudesArt"
	var cells := {}
	for p in list:
		var pos := MapData.v3(p.get("pos"))
		var key := Vector2i(floori(pos.x / SHAPE_CELL), floori(pos.z / SHAPE_CELL))
		if not cells.has(key):
			cells[key] = []
		cells[key].append(p)
	var mat: ShaderMaterial = null
	if draw:
		mat = DimLayer.surface_material("concrete", Vector3.ZERO)
		mat.set_shader_parameter("panels", panels)
		if panel_size.size() == 2:
			mat.set_shader_parameter("panel_size", Vector2(float(panel_size[0]), float(panel_size[1])))
		_apply_concrete_overrides(mat, cc)
		if abyss.size() == 2:
			DimLayer.abyss(mat, abyss)
	for key in cells:
		var mine: Array = cells[key]
		var verts := PackedVector3Array()
		var norms := PackedVector3Array()
		for p in mine:
			var raw_prof: Array = MapData.get_v(p, "profile", [])
			var m := raw_prof.size()
			if m < 3:
				continue
			var prof := PackedVector2Array()
			prof.resize(m)
			for i in m:
				var q = raw_prof[i]
				prof[i] = Vector2(float(q[0]), float(q[1]))
			# Normalize to CCW in 3D XY (+Y up) so outward edge normals are (dy, -dx, 0).
			var area2 := 0.0
			for i in m:
				var a := prof[i]
				var b := prof[(i + 1) % m]
				area2 += a.x * b.y - b.x * a.y
			if area2 < 0.0:
				prof.reverse()
			var depth := float(MapData.get_v(p, "depth", 2.0))
			var bs := Basis.from_euler(MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])) * (PI / 180.0))
			var pos := MapData.v3(p.get("pos"))
			var xf := Transform3D(bs, pos)
			var front_pts := PackedVector3Array()
			var back_pts := PackedVector3Array()
			front_pts.resize(m)
			back_pts.resize(m)
			for i in m:
				var pt := prof[i]
				front_pts[i] = xf * Vector3(pt.x, pt.y, 0.0)
				back_pts[i] = xf * Vector3(pt.x, pt.y, -depth)
			var nf := (bs * Vector3.BACK).normalized()
			var nb := -nf
			var tris := Geometry2D.triangulate_polygon(prof)
			var nt := tris.size()
			var t := 0
			while t + 2 < nt:
				var i0 := tris[t]
				var i1 := tris[t + 1]
				var i2 := tris[t + 2]
				# Front cap (z = 0, outward normal +Z; Godot CW front faces: (b-a)x(c-a) . n < 0)
				var fa := front_pts[i0]
				var fb := front_pts[i1]
				var fc := front_pts[i2]
				if (fb - fa).cross(fc - fa).dot(nf) > 0.0:
					var tmp := fb
					fb = fc
					fc = tmp
				verts.append(fa); verts.append(fb); verts.append(fc)
				norms.append(nf); norms.append(nf); norms.append(nf)
				# Back cap (z = -depth, outward normal -Z)
				var ba := back_pts[i0]
				var bb := back_pts[i1]
				var bc := back_pts[i2]
				if (bb - ba).cross(bc - ba).dot(nb) > 0.0:
					var tmp2 := bb
					bb = bc
					bc = tmp2
				verts.append(ba); verts.append(bb); verts.append(bc)
				norms.append(nb); norms.append(nb); norms.append(nb)
				t += 3
			# Side walls connecting front (z = 0) and back (z = -depth)
			for i in m:
				var j := (i + 1) % m
				var e2 := prof[j] - prof[i]
				if e2.length_squared() < 1e-10:
					continue
				var ns := (bs * Vector3(e2.y, -e2.x, 0.0)).normalized()
				var p0 := front_pts[i]
				var p1 := front_pts[j]
				var q0 := back_pts[i]
				var q1 := back_pts[j]
				if (p1 - p0).cross(q1 - p0).dot(ns) > 0.0:
					verts.append(p0); verts.append(q1); verts.append(p1)
					verts.append(p0); verts.append(q0); verts.append(q1)
				else:
					verts.append(p0); verts.append(p1); verts.append(q1)
					verts.append(p0); verts.append(q1); verts.append(q0)
				for _k in 6:
					norms.append(ns)
		if verts.is_empty():
			continue
		if draw:
			var arr := []
			arr.resize(Mesh.ARRAY_MAX)
			arr[Mesh.ARRAY_VERTEX] = verts
			arr[Mesh.ARRAY_NORMAL] = norms
			var mesh := ArrayMesh.new()
			mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			var mi := MeshInstance3D.new()
			mi.name = "extrudes_%d_%d" % [key.x, key.y]
			mi.mesh = mesh
			mi.material_override = mat
			root.add_child(mi)
		var body := StaticBody3D.new()
		body.name = "extrudes_body_%d_%d" % [key.x, key.y]
		body.collision_layer = Dims.COMMON_LAYER_BIT
		body.collision_mask = 0
		var shp := ConcavePolygonShape3D.new()
		shp.set_faces(verts)
		var oid := body.create_shape_owner(body)
		body.shape_owner_add_shape(oid, shp)
		root.add_child(body)
	return root


## A big map's common concrete cylinders: per BATCH_CELL MultiMesh of unit cylinders + CylinderShape3D
## colliders, replacing ~100 individual CSGCylinder3D nodes and draw calls.
static func cyls_node(list: Array, panels := 0.0, abyss: Array = [], panel_size: Array = [], draw := true, cc: Dictionary = {}) -> Node3D:
	var root := Node3D.new()
	root.name = "Cyls" if draw else "CylsArt"
	var cells := {}
	for p in list:
		var pos := MapData.v3(p.get("pos"))
		var key := Vector2i(floori(pos.x / SHAPE_CELL), floori(pos.z / SHAPE_CELL))
		if not cells.has(key):
			cells[key] = []
		cells[key].append(p)
	var mat: ShaderMaterial = null
	var cm: CylinderMesh = null
	if draw:
		mat = DimLayer.surface_material("concrete", Vector3.ZERO)
		mat.set_shader_parameter("instanced", true)
		mat.set_shader_parameter("panels", panels)
		if panel_size.size() == 2:
			mat.set_shader_parameter("panel_size", Vector2(float(panel_size[0]), float(panel_size[1])))
		_apply_concrete_overrides(mat, cc)
		if abyss.size() == 2:
			DimLayer.abyss(mat, abyss)
		cm = CylinderMesh.new()
		cm.top_radius = 0.5
		cm.bottom_radius = 0.5
		cm.height = 1.0
		cm.radial_segments = 28
		cm.rings = 1
	for key in cells:
		var mine: Array = cells[key]
		var body := StaticBody3D.new()
		body.name = "cyls_body_%d_%d" % [key.x, key.y]
		body.collision_layer = Dims.COMMON_LAYER_BIT
		body.collision_mask = 0
		var mm: MultiMesh = null
		if draw:
			mm = MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = cm
			mm.instance_count = mine.size()
		for i in mine.size():
			var p: Dictionary = mine[i]
			var r := float(MapData.get_v(p, "radius", 1.5))
			var h := float(MapData.get_v(p, "height", 1.0))
			var bs := Basis.from_euler(MapData.v3(MapData.get_v(p, "rot", [0, 0, 0])) * (PI / 180.0))
			var pos := MapData.v3(p.get("pos"))
			var xf := Transform3D(bs, pos)
			if draw:
				mm.set_instance_transform(i, Transform3D(bs * Basis.from_scale(Vector3(r * 2.0, h, r * 2.0)), pos))
				mm.set_instance_custom_data(i, Color(-1.0, -1.0, -1.0, float(MapData.get_v(p, "tone", 1.0))))
			var cs := CylinderShape3D.new()
			cs.radius = r
			cs.height = h
			var oid := body.create_shape_owner(body)
			body.shape_owner_set_transform(oid, xf)
			body.shape_owner_add_shape(oid, cs)
		if draw:
			var mi := MultiMeshInstance3D.new()
			mi.name = "cyls_%d_%d" % [key.x, key.y]
			mi.multimesh = mm
			mi.material_override = mat
			root.add_child(mi)
		root.add_child(body)
	return root


const DRESS_CELL_MIN := 200  ## dressing pieces: more than this and they're drawn per BATCH_CELL cell
const DECO_SOLID_MIN := 0.2  ## m: dressing thinner than this (rods, wires, trims) has no collision, unless it's on a roof


# ---- roof objects (owner 2026-11-22: "need to add collision to all roof objects"): anything that
# stands on a roof is solid, thin or not and on a gear-only building too. A piece is on a roof when
# its centre is over a block and its bottom is between just under that block's top and ROOF_ABOVE
# over it (rooftop things stand on legs and frames). Thin trims on
# walls stay ghost (they'd snag a wall-run). BEZEL_ROOF_SOLID=0 turns it off (to compare routes).
static var ROOF_SOLID := OS.get_environment("BEZEL_ROOF_SOLID") != "0"
const ROOF_GAP := 0.3  ## m: a piece's bottom this far into the roof still counts
const ROOF_ABOVE := 6.0  ## m: ...and up to this far above it (panels on stands, tank lids, sign boards)
const ROOF_CELL := 16.0
static var _roofs := {}  ## the map being built: cell -> [[centre, half size, yaw rad]]
static var _braces := {}  ## the map being built: ids of the crossbars between water-tank legs
static var _open := {}  ## the map being built: roof pieces left open because a route runs through them
static var _open_all = null  ## data/roof_open.json: {city number: [piece ids]}


## The crossbars of rooftop tank frames (owner 2026-11-22: "tank frames stay open": routes run
## under the tanks, between the legs, and the bars sit at head height): a thin horizontal bar whose
## two ends each meet a leg (a tall thin upright piece).
static func tank_braces(pieces: Array) -> Dictionary:
	var legs := {}  # cell -> [[xz, y0, y1]]
	for p in pieces:
		if String(p.get("kind", "")) != "deco":
			continue
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		if sz.y < 2.0 or maxf(sz.x, sz.z) > 0.45:
			continue
		var c := MapData.v3(p.get("pos"))
		var k := Vector2i(floori(c.x / 4.0), floori(c.z / 4.0))
		if not legs.has(k):
			legs[k] = []
		legs[k].append([Vector2(c.x, c.z), c.y - sz.y * 0.5, c.y + sz.y * 0.5])
	var out := {}
	if legs.is_empty():
		return out
	var leg_at := func(at: Vector2, y: float) -> bool:
		for dx in [-1, 0, 1]:
			for dz in [-1, 0, 1]:
				for l in legs.get(Vector2i(floori(at.x / 4.0) + dx, floori(at.y / 4.0) + dz), []):
					if (l[0] as Vector2).distance_to(at) < 0.35 and y >= float(l[1]) - 0.2 and y <= float(l[2]) + 0.2:
						return true
		return false
	for p in pieces:
		if String(p.get("kind", "")) != "deco":
			continue
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		var long := maxf(sz.x, sz.z)
		if sz.y > 0.3 or long < 1.0 or minf(sz.x, sz.z) > 0.3:
			continue
		var c := MapData.v3(p.get("pos"))
		var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		var ax := Vector2(1, 0) if sz.x >= sz.z else Vector2(0, 1)
		ax = ax.rotated(-deg_to_rad(rot.y))
		var mid := Vector2(c.x, c.z)
		if String(p.get("id", "")) != "" and leg_at.call(mid + ax * long * 0.5, c.y) and leg_at.call(mid - ax * long * 0.5, c.y):
			out[String(p.get("id", ""))] = true
	return out


## Solid as a roof object: on a roof, and not a tank frame's crossbar, nor a piece a route runs
## through (data/roof_open.json, found by tests/roof_diverge.gd: as the tank frames, owner
## 2026-11-22 "tank frames stay open", the route wins over the dressing).
static func roof_solid(p: Dictionary) -> bool:
	var id := String(p.get("id", ""))
	return on_roof(p, _roofs) and not _braces.has(id) and not _open.has(id)


## The roof pieces left open in a city ({id: true}).
static func roof_open(city: String) -> Dictionary:
	if _open_all == null:
		var f := "res://data/roof_open.json"
		var d = JSON.parse_string(FileAccess.get_file_as_string(f)) if FileAccess.file_exists(f) else null
		_open_all = d if d is Dictionary else {}
	var out := {}
	for id in (_open_all as Dictionary).get(city, []):
		out[String(id)] = true
	return out


## A map's city number ("city_8146 (blended)" -> "8146"), or "".
static func city_of(map: Dictionary) -> String:
	var m := RegEx.create_from_string("city_(\\d+)").search(String(map.get("name", "")))
	return m.get_string(1) if m else ""


static func roof_index(pieces: Array) -> Dictionary:
	var idx := {}
	for p in pieces:
		if String(p.get("kind", "")) != "block":
			continue
		var c := MapData.v3(p.get("pos"))
		var h := MapData.v3(MapData.get_v(p, "size", [1, 1, 1])) * 0.5
		var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		if absf(rot.x) > 0.5 or absf(rot.z) > 0.5:
			continue  # (a tilted block's no roof)
		var reach := Vector2(h.x, h.z).length()
		for cx in range(floori((c.x - reach) / ROOF_CELL), floori((c.x + reach) / ROOF_CELL) + 1):
			for cz in range(floori((c.z - reach) / ROOF_CELL), floori((c.z + reach) / ROOF_CELL) + 1):
				var k := Vector2i(cx, cz)
				if not idx.has(k):
					idx[k] = []
				idx[k].append([c, h, deg_to_rad(rot.y)])
	return idx


static func on_roof(p: Dictionary, idx: Dictionary) -> bool:
	if idx.is_empty():
		return false
	var c := MapData.v3(p.get("pos"))
	var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
	var bottom := c.y - sz.y * 0.5
	for b in idx.get(Vector2i(floori(c.x / ROOF_CELL), floori(c.z / ROOF_CELL)), []):
		var bc: Vector3 = b[0]
		var bh: Vector3 = b[1]
		var top := bc.y + bh.y
		if bottom < top - ROOF_GAP or bottom > top + ROOF_ABOVE:
			continue
		var d := Vector2(c.x - bc.x, c.z - bc.z).rotated(float(b[2]))
		if absf(d.x) <= bh.x + 0.05 and absf(d.y) <= bh.z + 0.05:
			return true
	return false


## A gear-only building's roof piece, as a collider only (the band's layer makes it solid in its gear).
static func _roof_col(p: Dictionary) -> CSGShape3D:
	var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
	var s: CSGShape3D
	if String(MapData.get_v(p, "shape", "box")) == "cyl":
		var cy := CSGCylinder3D.new()
		cy.radius = maxf(sz.x, sz.z) * 0.5
		cy.height = sz.y
		cy.sides = 10
		s = cy
	else:
		var bx := CSGBox3D.new()
		bx.size = sz
		s = bx
	s.name = "band_roof_col_" + String(p.get("id", ""))
	s.position = MapData.v3(p.get("pos"))
	s.rotation_degrees = MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	s.set_meta("dl_collision_only", true)
	return s


## The city round a district (map "backdrop"): megastructures in the haze outside the district's
## rectangle ("rect" [x0, z0, x1, z1]), near ones about rooftop height, far ones looming.
static func backdrop_node(b: Dictionary) -> CityBackdrop:
	var bd := CityBackdrop.new()
	bd.name = "Backdrop"
	var r: Array = b.get("rect", [0, 0, 100, 100])
	bd.clear_rect = Rect2(float(r[0]), float(r[1]), float(r[2]) - float(r[0]), float(r[3]) - float(r[1]))
	bd.center = Vector3((float(r[0]) + float(r[2])) * 0.5, 0, (float(r[1]) + float(r[3])) * 0.5)
	bd.extent = bd.clear_rect.size * 0.5 + Vector2(float(b.get("margin", 520.0)), float(b.get("margin", 520.0)))
	bd.seed = int(b.get("seed", 1))
	bd.structures = int(b.get("structures", 200))
	bd.root_y = float(b.get("root_y", -200.0))
	bd.near_top = MapData.v3([b.get("near_lo", -30.0), b.get("near_hi", 25.0), 0.0])
	bd.pylons = false
	bd.haze = true
	bd.haze_floor = float(b.get("haze_floor", -6.0))
	bd.haze_gain = float(b.get("haze_gain", 1.75))
	if b.get("abyss") is Array:
		bd.abyss = Vector2(float(b["abyss"][0]), float(b["abyss"][1]))
	bd.clear_radius = float(b.get("clear", 40.0))
	var v := String(b.get("variant", ""))
	if v == "":
		v = OS.get_environment("BEZEL_ARCH_CAND")
	bd.variant = v
	return bd


## A decal: flat graphic paint ("size" [w, h] m, facing the piece's +z; "pattern" solid, hatch,
## chevrons (pointing +x) or symbol; "band" -1 for bone, 0-3 a band's colour; "ink": two-tone
## with ink, for hazard edges). Unshaded, no collision, a hair off the surface it's on.
static func decal_node(p: Dictionary) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = "decal_" + String(p.get("id", ""))
	var sz: Array = MapData.get_v(p, "size", [4.0, 1.0])
	var q := QuadMesh.new()
	q.size = Vector2(float(sz[0]), float(sz[1]))
	mi.mesh = q
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/decal.gdshader")
	var band := int(MapData.get_v(p, "band", -1))
	var dcol := Tuning.band_color(band) if band >= 0 else Color("#e6e4de")
	if p.has("color"):
		var cv = p["color"]
		if cv is Array and cv.size() >= 3:
			dcol = Color(float(cv[0]), float(cv[1]), float(cv[2]), 1.0)
		elif cv is String:
			dcol = Color(String(cv))
	m.set_shader_parameter("color", dcol)
	m.set_shader_parameter("color_b", Color(0.02, 0.02, 0.024, 1.0) if bool(MapData.get_v(p, "ink", false)) else Color(0, 0, 0, 0))
	m.set_shader_parameter("pattern", ["solid", "hatch", "chevrons", "symbol"].find(String(MapData.get_v(p, "pattern", "solid"))))
	m.set_shader_parameter("size", Vector2(float(sz[0]), float(sz[1])))
	m.set_shader_parameter("pitch", float(MapData.get_v(p, "pitch", 0.6)))
	m.set_shader_parameter("band_id", maxi(band, 0))
	m.set_shader_parameter("flip", bool(MapData.get_v(p, "flip", false)))
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_place(mi, p)
	return mi


static func _place(n: Node3D, p: Dictionary) -> void:
	n.position = MapData.v3(p.get("pos"))
	var r := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	n.rotation_degrees = r


## A solid piece's rough world bounds (for grouping the ones that touch).
static func _solid_aabb(p: Dictionary) -> AABB:
	var kind := String(p.get("kind", ""))
	var pos := MapData.v3(p.get("pos"))
	match kind:
		"block":
			return _box_aabb(p)
		"cyl":
			var r := float(MapData.get_v(p, "radius", 1.5))
			var h := float(MapData.get_v(p, "height", 1.0))
			return AABB(pos - Vector3(r, h * 0.5, r), Vector3(r * 2.0, h, r * 2.0))
		"extrude":
			var mn := Vector3(INF, INF, -float(MapData.get_v(p, "depth", 2.0)))
			var mx := Vector3(-INF, -INF, 0.0)
			for q in MapData.get_v(p, "profile", []):
				var qx := float(q[0])
				var qy := float(q[1])
				mn.x = minf(mn.x, qx)
				mn.y = minf(mn.y, qy)
				mx.x = maxf(mx.x, qx)
				mx.y = maxf(mx.y, qy)
			if mn.x == INF:
				return AABB(pos, Vector3.ZERO)
			var r := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
			var xf := Transform3D(Basis.from_euler(r * (PI / 180.0)), pos)
			return xf * AABB(mn, mx - mn)
	# sweep, loft: the path's box, grown by the section
	var box := AABB(pos, Vector3.ZERO)
	for q in MapData.get_v(p, "pts", []):
		box = box.expand(pos + MapData.v3(q))
	var w := 2.0
	var h := 1.0
	var ws = MapData.get_v(p, "w", 2.0)
	var hs = MapData.get_v(p, "h", 1.0)
	for v in (ws if ws is Array else [ws]):
		w = maxf(w, float(v))
	for v in (hs if hs is Array else [hs]):
		h = maxf(h, float(v))
	for q in MapData.get_v(p, "profile", []):
		w = maxf(w, absf(float(q[0])) * 2.0)
		h = maxf(h, absf(float(q[1])))
	return AABB(box.position - Vector3(w * 0.5, h, w * 0.5), box.size + Vector3(w, h, w))


## A piece's box in world space (its rotated size).
static func _box_aabb(p: Dictionary) -> AABB:
	var size := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
	var r := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
	var xf := Transform3D(Basis.from_euler(r * (PI / 180.0)), MapData.v3(p.get("pos")))
	return xf * AABB(-size * 0.5, size)


## A track down a polyline: a raised ballast bed with sloped shoulders, concrete sleepers, two
## rails (dark, rusted sides with a polished running head) and a covered third rail. One mesh per
## material (a handful of draw calls per run): tracks run for hundreds of metres, and a node per
## sleeper would be thousands.
const GAUGE := 0.72      ## half the gauge, m
const TIE_STEP := 0.7    ## sleeper spacing, m
const BED_TOP := 0.12    ## ballast crown above the floor (decorative: the floor is the collider)

static func track_node(p: Dictionary) -> Node3D:
	var root := Node3D.new()
	root.name = "track_" + String(p.get("id", ""))
	root.position = MapData.v3(p.get("pos"))
	var pts := []
	for q in MapData.get_v(p, "pts", []):
		pts.append(MapData.v3(q))
	var bal := _st()
	var ties := _st()
	var rail := _st()
	var head := _st()
	var third := _st()
	var carry := 0.0  # distance into the current sleeper pitch, so spacing runs on across corners
	for i in range(1, pts.size()):
		var a: Vector3 = pts[i - 1]
		var b: Vector3 = pts[i]
		var d := b - a
		d.y = 0.0
		if d.length() < 0.01:
			continue
		var fh := d.normalized()
		var r := Vector3(-fh.z, 0, fh.x)  # across the track: always level
		# Along the track in 3D: on a slope the sleepers and rails climb with it (owner: "the rails
		# don't handle slopes"; they were laid level at each point's height, a staircase).
		var L := (b - a).length()
		var f := (b - a) / L
		var ext := f * 0.2
		var up := Vector3.UP
		# Ballast: a crowned bed, flat top and sloped shoulders down to the floor.
		var a0 := a - ext
		var b0 := b + ext
		_quad(bal, a0 - r * 1.9 + up * BED_TOP, a0 + r * 1.9 + up * BED_TOP, b0 + r * 1.9 + up * BED_TOP, b0 - r * 1.9 + up * BED_TOP)
		for sd in [-1.0, 1.0]:
			var i0: Vector3 = r * (1.9 * sd) + up * BED_TOP
			var o0: Vector3 = r * (2.6 * sd) + up * -0.02
			if sd < 0.0:
				_quad(bal, a0 + o0, a0 + i0, b0 + i0, b0 + o0)
			else:
				_quad(bal, a0 + i0, a0 + o0, b0 + o0, b0 + i0)
		# Sleepers.
		var s := TIE_STEP - carry
		while s < L:
			var c := a + f * s
			_box(ties, c, f, r, 0.13, 1.3, BED_TOP - 0.02, BED_TOP + 0.04)
			s += TIE_STEP
		carry = L - (s - TIE_STEP)
		# Rails: foot, web and head; the head's top is the polished running surface.
		for side in [-GAUGE, GAUGE]:
			var o: Vector3 = r * side
			_box(rail, a + o, f, r, L * 0.5 + 0.2, 0.075, BED_TOP + 0.04, BED_TOP + 0.07, true)        # foot
			_box(rail, a + o, f, r, L * 0.5 + 0.2, 0.02, BED_TOP + 0.07, BED_TOP + 0.17, true)        # web
			_box(rail, a + o, f, r, L * 0.5 + 0.2, 0.038, BED_TOP + 0.17, BED_TOP + 0.21, true)       # head sides
			_quad(head, a0 + o - r * 0.038 + up * (BED_TOP + 0.211), a0 + o + r * 0.038 + up * (BED_TOP + 0.211),
				b0 + o + r * 0.038 + up * (BED_TOP + 0.211), b0 + o - r * 0.038 + up * (BED_TOP + 0.211))
		# Third rail on the right, under its cover board.
		var t := r * 1.38
		_box(third, a + t, f, r, L * 0.5 + 0.2, 0.05, BED_TOP + 0.08, BED_TOP + 0.24, true)
		_box(third, a + t + r * 0.03, f, r, L * 0.5 + 0.2, 0.13, BED_TOP + 0.3, BED_TOP + 0.33, true)
	_commit(root, bal, DimLayer.surface_material("ballast", Vector3.ZERO), FADE * 1.6)
	_commit(root, ties, _mat(Color(0.5, 0.46, 0.42), 0.0, 0.9), FADE)
	_commit(root, rail, _mat(Color(0.46, 0.25, 0.13), 0.1, 0.85), FADE)     # rusted
	_commit(root, head, _mat(Color(0.9, 0.9, 0.92), 0.3, 0.22), FADE)    # polished by wheels
	_commit(root, third, _mat(Color(0.85, 0.68, 0.2), 0.0, 0.7), FADE)   # the cover board
	return root


static func _st() -> SurfaceTool:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	return st


static func _mat(c: Color, metal: float, rough: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.metallic = metal
	m.roughness = rough
	return m


static func _commit(root: Node3D, st: SurfaceTool, mat: Material, fade: float) -> void:
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = mat
	mi.visibility_range_end = fade
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(mi)


## A box centred across r at c: half-length hl along f (from c if `from_start`), half-width hw
## across r, from y0 to y1. Top, two sides and the two ends.
static func _box(st: SurfaceTool, c: Vector3, f: Vector3, r: Vector3, hl: float, hw: float, y0: float, y1: float, from_start := false) -> void:
	var m := c + f * hl if from_start else c
	if from_start:
		m -= f * 0.2
	var a := m - f * hl
	var b := m + f * hl
	_strip(st, a, b, r, hw, y0, y1)
	var up := Vector3.UP
	_quad(st, a + r * hw + up * y1, a - r * hw + up * y1, a - r * hw + up * y0, a + r * hw + up * y0)
	_quad(st, b - r * hw + up * y1, b + r * hw + up * y1, b + r * hw + up * y0, b - r * hw + up * y0)


## A box along a-b, half-width hw across r, from y0 to y1 (top and two sides; no bottom).
static func _strip(st: SurfaceTool, a: Vector3, b: Vector3, r: Vector3, hw: float, y0: float, y1: float) -> void:
	var up := Vector3.UP
	var c := [a - r * hw + up * y1, a + r * hw + up * y1, b + r * hw + up * y1, b - r * hw + up * y1]
	_quad(st, c[0], c[1], c[2], c[3])
	_quad(st, a - r * hw + up * y0, a - r * hw + up * y1, b - r * hw + up * y1, b - r * hw + up * y0)
	_quad(st, a + r * hw + up * y1, a + r * hw + up * y0, b + r * hw + up * y0, b + r * hw + up * y1)


static func _quad(st: SurfaceTool, p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3) -> void:
	for v in [p0, p2, p1, p0, p3, p2]:  # Godot's front faces wind clockwise
		st.set_uv(Vector2(v.x, v.z) * 0.5)
		st.add_vertex(v)


## Where the city's ambience can sit (scripts/world/ambience.gd): every roof ([x, top, z, w, d]) and
## every bit of roof plant ([x, top, z]: steam vents off them).
static func _ambience_sites(lv: Level, pieces: Array) -> void:
	var roofs: Array = []
	var plant: Array = []
	for p in pieces:
		var k := String(p.get("kind", ""))
		if not (p.get("pos") is Array) or not (p.get("size") is Array):
			continue
		var pos: Array = p["pos"]
		var sz: Array = p["size"]
		if sz.size() < 3:
			continue
		var rot: Array = p.get("rot", [0.0, 0.0, 0.0])
		if absf(float(rot[0])) > 1.0 or absf(float(rot[2])) > 1.0:
			continue
		var top := float(pos[1]) + float(sz[1]) * 0.5
		var w := float(sz[0])
		var d := float(sz[2])
		if absf(fposmod(float(rot[1]), 180.0) - 90.0) < 1.0:
			var t := w
			w = d
			d = t
		if k == "block" and w >= 5.0 and d >= 5.0 and top > -3.0 and top < 160.0:
			roofs.append([float(pos[0]), top, float(pos[2]), w, d])
		elif k == "deco" and w < 6.0 and d < 6.0 and float(sz[1]) >= 0.6 and float(sz[1]) < 4.0 and top > 1.0:
			plant.append([float(pos[0]), top, float(pos[2])])
	lv.set_meta("amb_roofs", roofs)
	lv.set_meta("amb_props", plant)
