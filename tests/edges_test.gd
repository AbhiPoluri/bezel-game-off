extends Node
## No ugly edges on walkable surfaces (scripts/qa/edge_scan.gd): no lips, no floors poking through
## floors, no stubs sticking out of an outline, no notches bitten into one. Scans The Slot in
## every gear it uses and writes a plan of what it found to qa/out/edges_<map>.png.
## EDGE_MAPS="the_slot,race:2026" picks the maps (default: the_slot).

var t := T.new("edges")


func _ready() -> void:
	# The scanner itself: a fixture with one of each fault planted, and clean shapes beside them.
	var fx := await scan_dict(fixture())
	var kinds := {}
	for it in fx["issues"]:
		print("FIXTURE %-6s at (%.1f, %.1f, %.1f)  %s" % [it["kind"], it["pos"].x, it["pos"].y, it["pos"].z, it["note"]])
		kinds[it["kind"]] = kinds.get(it["kind"], 0) + 1
	for k in ["jog", "lip", "overlap", "stub", "notch"]:
		t.check("fixture: the planted %s is found" % k, kinds.has(k), str(kinds))
	var clean := 0
	for it in fx["issues"]:
		if (it["pos"] as Vector3).x > 60.0:
			clean += 1
	t.check("fixture: the clean shapes (a turned box, a T, a flush L, a joined ramp) raise nothing", clean == 0, "%d" % clean)
	var names := ["the_slot"]
	if OS.has_environment("EDGE_MAPS"):
		names = OS.get_environment("EDGE_MAPS").split(",")
	for name in names:
		var r := await scan_map(name)
		for it in r["issues"]:
			print("EDGE %-7s %-6s at (%.1f, %.1f, %.1f)  %s" % [name, it["kind"], it["pos"].x, it["pos"].y, it["pos"].z, it["note"]])
		print("EDGES %s: %d issues in %.1f s (plan origin %s, cell %.2f)" % [name, r["issues"].size(), r["secs"], r["origin"], r["cell"]])
		t.check("%s: no lips, overlaps, stubs or notches" % name, r["issues"].is_empty(), "%d found" % r["issues"].size())
	t.finish(get_tree())


static func map_for(name: String) -> Dictionary:
	if name.begins_with("race:"):
		return CourseGen.generate(int(name.substr(5)))["map"]
	return JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % name))


func scan_map(name: String) -> Dictionary:
	var r := await scan_dict(map_for(name), name)
	# Only what a runner meets on a route counts (EdgeScan.near_routes).
	var path := "res://tests/%s_routes.json" % name
	if FileAccess.file_exists(path):
		var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
		r["issues"] = EdgeScan.near_routes(r["issues"], routes)
	return r


static func _blk(id: String, pos: Array, size: Array, yaw := 0.0) -> Dictionary:
	return {"id": id, "kind": "block", "pos": pos, "size": size, "rot": [0, yaw, 0], "band": -1, "surface": "concrete"}


static func _lft(id: String, pos: Array, pts: Array, w: Array, h := 1.0, rnd := 0.3) -> Dictionary:
	var hs := []
	for _q in pts:
		hs.append(h)
	return {"id": id, "kind": "loft", "pos": pos, "pts": pts, "w": w, "h": hs, "round": rnd, "rot": [0, 0, 0], "band": -1, "surface": "concrete"}


## Faults at x < 60, clean shapes at x > 60.
static func fixture() -> Dictionary:
	var pc := [
		# jog: a beam starting in a hub but poking a metre out past its side
		_lft("hub", [0, 0, 0], [[0, 0, 10], [0, 0, 0]], [10.0, 10.0]),
		_lft("poke", [4.5, 0, 1], [[0, 0, 0], [0, 0, -9]], [3.0, 3.0]),
		# lip: two slabs side by side, 15 cm apart in height
		_blk("lipa", [-20, -0.5, 0], [6, 1, 6]), _blk("lipb", [-14, -0.35, 0], [6, 1, 6]),
		# overlap: a thin slab hovering 20 cm over a floor
		_blk("flr", [20, -0.5, 0], [8, 1, 8]), _blk("hov", [20, 0.3, 0], [3, 0.2, 3]),
		# stub: a 0.6 x 0.8 m tab on a slab's side
		_blk("stb", [0, -0.5, 40], [8, 1, 8]), _blk("tab", [4.3, -0.5, 40], [0.6, 1, 0.8]),
		# notch: a 0.8 x 0.8 m bite out of a slab's end
		_blk("nl", [-2.2, -0.5, 60], [3.6, 1, 8]), _blk("nr", [2.2, -0.5, 60], [3.6, 1, 8]), _blk("nm", [0, -0.5, 60.4], [0.8, 1, 7.2]),
		# clean: a turned box; a T (a beam leaving a hub's end from its middle); a flush L; a ramp run into a slab
		_blk("turned", [80, -0.5, 0], [7, 1, 11], 5.0),
		_lft("thub", [100, 0, 0], [[0, 0, 10], [0, 0, 0]], [10.0, 10.0]),
		_lft("tbeam", [100, 0, 1], [[0, 0, 0], [0, 0, -9]], [3.0, 3.0]),
		_lft("lhub", [130, 0, 0], [[0, 0, 10], [0, 0, 0]], [10.0, 10.0]),
		_lft("lbeam", [133.5, 0, 1], [[0, 0, 0], [0, 0, -9]], [3.0, 3.0]),
		_blk("rslab", [160, -0.5, 0], [8, 1, 8]),
		_lft("rramp", [160, -2.0, 14], [[0, 0, 0], [0, 1.8, -6.5], [0, 1.99, -8.5], [0, 1.99, -10.5]], [3.0, 3.0, 3.0, 3.0], 0.8, 0.2),
	]
	return {"name": "edge_fixture", "spawn": {"pos": [0, 2, 0], "yaw": 0.0}, "pieces": pc, "merge_solids": true}


func scan_dict(m: Dictionary, name := "fixture") -> Dictionary:
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	for _i in 4:
		await get_tree().physics_frame
	var bounds := AABB()
	var first := true
	var bands := {}
	for p in m["pieces"]:
		if not String(p.get("kind", "")) in ["block", "cyl", "extrude", "sweep", "loft"]:
			continue
		var b := MapBuilder._solid_aabb(p)
		bounds = b if first else bounds.merge(b)
		first = false
		if int(p.get("band", -1)) >= 0:
			bands[int(p["band"])] = true
	var masks := []
	for d in (bands.keys() if not bands.is_empty() else [0]):
		masks.append(Dims.mask_for(d))
	var t0 := Time.get_ticks_msec()
	var scan := EdgeScan.new()
	var issues := scan.scan(level.get_world_3d().direct_space_state, bounds.grow(1.0), masks)
	scan.check_ends(m["pieces"], masks)
	issues = scan.issues
	var secs := (Time.get_ticks_msec() - t0) / 1000.0
	scan.plan_image().save_png("res://qa/out/edges_%s.png" % name.replace(":", "_"))
	level.queue_free()
	await get_tree().process_frame
	return {"issues": issues, "secs": secs, "origin": scan.origin, "cell": scan.cell}
