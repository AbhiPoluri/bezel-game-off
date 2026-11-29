extends RefCounted
## Endless's chunk library (data/endless/chunks.json.gz, cut by tools/endless_chunks.py): stretches of
## the generated cities round the ace bot's proven line, normalised so the landing edge is the
## origin, the chunk runs toward -z, and heights are over its city's fog floor.
##
## A chunk: {id, city, len (m along -z from the landing edge to the lip), h_in, h_out (the heights
## of its first and last waypoints), b (landing edge to first waypoint), f (last waypoint to the
## lip), ov_in / ov_out (how far its end roofs overhang their edges), kill (the city's kill height),
## x [lo, hi], y [lo, hi], gears, diff (difficulty), wps [[x, y, z, flags]], and its pieces as
## compact rows: blocks [x y z sx sy sz rx ry rz band tone], cyls [x y z r h band tone],
## extrudes [x y z rx ry rz depth band [profile]], windows [x y z w h ry cw ch ww wh lit seed band],
## deco [x y z sx sy sz rx ry rz cyl tone band], pipes [x y z r cr cg cb [pts]],
## lamps [x y z sx sy sz rx ry rz cr cg cb], open (deco rows a route runs through: never solid)}.

const PATH := "res://data/endless/chunks.json.gz"
## (tools/endless_chunks.py's candidates, for tests/endless_chunk_verify.gd: env BEZEL_ENDLESS_CHUNKS)
static var path := OS.get_environment("BEZEL_ENDLESS_CHUNKS") if OS.has_environment("BEZEL_ENDLESS_CHUNKS") else PATH

static var _all = null  ## the chunks, sorted by difficulty (easiest first), once loaded


static func all() -> Array:
	if _all == null:
		_all = []
		if FileAccess.file_exists(path):
			var raw := FileAccess.get_file_as_bytes(path)
			var txt := raw.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
			var d = JSON.parse_string(txt)
			if d is Dictionary and d.get("chunks") is Array:
				_all = d["chunks"]
				(_all as Array).sort_custom(func(a, b): return float(a["diff"]) < float(b["diff"]) or (float(a["diff"]) == float(b["diff"]) and String(a["id"]) < String(b["id"])))
		if (_all as Array).is_empty():
			push_warning("Endless: no chunk library at %s: the course is seams only" % path)
	return _all


static func _v(r: Array, i: int, off: Vector3) -> Array:
	return [float(r[i]) + off.x, float(r[i + 1]) + off.y, float(r[i + 2]) + off.z]


## A chunk's pieces in the world (moved by off), as MapBuilder's dicts, sorted for the builders:
## {blocks, cyls, extrudes, windows, deco, pipes, lamps, open: {id: true}, band: {b: {blocks, windows, deco}}}.
static func expand(c: Dictionary, off: Vector3) -> Dictionary:
	var out := {"blocks": [], "cyls": [], "extrudes": [], "windows": [], "deco": [], "pipes": [], "lamps": [], "open": {}, "band": {}}
	var band_of := func(b: int) -> Dictionary:
		if not out["band"].has(b):
			out["band"][b] = {"blocks": [], "windows": [], "deco": []}
		return out["band"][b]
	var k := 0
	for r in c["blocks"]:
		var p := {"id": "c%d" % k, "kind": "block", "pos": _v(r, 0, off), "size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]],
			"band": int(r[9]), "surface": "concrete", "tone": r[10]}
		k += 1
		if int(r[9]) >= 0:
			band_of.call(int(r[9]))["blocks"].append(p)
		else:
			out["blocks"].append(p)
	for r in c["cyls"]:
		out["cyls"].append({"id": "c%d" % k, "kind": "cyl", "pos": _v(r, 0, off), "radius": r[3], "height": r[4], "rot": [0.0, 0.0, 0.0],
			"band": -1, "surface": "concrete", "tone": r[6]})
		k += 1
	for r in c["extrudes"]:
		var prof := []
		var fl: Array = r[8]
		for i in range(0, fl.size() - 1, 2):
			prof.append([fl[i], fl[i + 1]])
		out["extrudes"].append({"id": "c%d" % k, "kind": "extrude", "pos": _v(r, 0, off), "rot": [r[3], r[4], r[5]], "depth": r[6],
			"band": -1, "surface": "concrete", "profile": prof})
		k += 1
	for r in c["windows"]:
		var p := {"kind": "windows", "pos": _v(r, 0, off), "size": [r[3], r[4]], "rot": [0.0, r[5], 0.0], "cell": [r[6], r[7]],
			"win": [r[8], r[9]], "lit": r[10], "seed": int(r[11])}
		if int(r[12]) >= 0:
			band_of.call(int(r[12]))["windows"].append(p)
		else:
			out["windows"].append(p)
	var opened := {}
	for i in c.get("open", []):
		opened[int(i)] = true
	var di := 0
	for r in c["deco"]:
		var p := {"id": "d%d" % di, "kind": "deco", "pos": _v(r, 0, off), "size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]],
			"shape": "cyl" if int(r[9]) == 1 else "box", "tone": r[10]}
		if opened.has(di):
			out["open"]["d%d" % di] = true
		di += 1
		if int(r[11]) >= 0:
			band_of.call(int(r[11]))["deco"].append(p)
		else:
			out["deco"].append(p)
	for r in c["pipes"]:
		var pts := []
		var fl: Array = r[7]
		for i in range(0, fl.size() - 2, 3):
			pts.append(Vector3(float(r[0]) + off.x + float(fl[i]), float(r[1]) + off.y + float(fl[i + 1]), float(r[2]) + off.z + float(fl[i + 2])))
		out["pipes"].append({"pts": pts, "r": float(r[3]), "color": Color(float(r[4]), float(r[5]), float(r[6])), "brackets": 2.0})
	for r in c["lamps"]:
		out["lamps"].append({"kind": "lamp", "pos": _v(r, 0, off), "size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]],
			"color": [r[9], r[10], r[11]]})
	return out


## A chunk's solids as world boxes (the generator's checks, the tests): [xf, half, piece, inv, aabb]
## rows as endless_gen.gd _box_xf makes them.
static func solid_boxes(c: Dictionary, off: Vector3, z_lo := -INF, z_hi := INF) -> Array:
	var out := []
	for r in c["blocks"]:
		var z := float(r[2]) + off.z
		var reach := Vector3(float(r[3]), float(r[4]), float(r[5])).length() * 0.5
		if z + reach < z_lo or z - reach > z_hi:
			continue
		out.append(preload("res://scripts/modes/endless_gen.gd")._box_xf({"id": "chunk %s" % c["id"], "kind": "block", "pos": _v(r, 0, off),
			"size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]], "band": int(r[9])}))
	return out


## A chunk's solids (blocks, cylinders, ramps) as world AABBs with their centre z in [z_lo, z_hi]
## (give or take their size): what a seam's flank buildings keep clear of (the same boxes
## tests/endless_chunks_test.gd checks for overlaps). Ramps by their profile and depth, any yaw.
## Each chunk's boxes are worked out once, where it was cut, and moved (a seam's data took 10 ms).
static var _aabbs := {}  ## chunk id -> [AABB] at its origin


static func solid_aabbs(c: Dictionary, off: Vector3, z_lo := -INF, z_hi := INF) -> Array:
	var id := String(c["id"])
	if not _aabbs.has(id):
		var all := []
		for r in c["blocks"]:
			all.append(MapBuilder._box_aabb({"pos": [r[0], r[1], r[2]], "size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]]}))
		for r in c["cyls"]:
			var p := Vector3(float(r[0]), float(r[1]), float(r[2]))
			var rr := float(r[3])
			all.append(AABB(p - Vector3(rr, float(r[4]) * 0.5, rr), Vector3(rr * 2.0, float(r[4]), rr * 2.0)))
		for r in c["extrudes"]:
			var p := Vector3(float(r[0]), float(r[1]), float(r[2]))
			var ext := float(r[6])
			for v in r[8]:
				ext = maxf(ext, absf(float(v)))
			all.append(AABB(p - Vector3(ext, ext, ext), Vector3.ONE * ext * 2.0))
		_aabbs[id] = all
	var out := []
	for a in _aabbs[id]:
		var ab := AABB((a as AABB).position + off, (a as AABB).size)
		if ab.end.z < z_lo or ab.position.z > z_hi:
			continue
		out.append(ab)
	return out


## The clear height over c's landing (m over h_in): the lowest underside of a solid (common, or a Rush
## piece: the jump on is taken in Rush) over the first 7 m past its landing edge and the 1.5 m before
## it, within 1.2 m of the line. INF when nothing's overhead. A jump dropping onto c must pass under it
## with the runner's arc and body (seed 99991 at 2,811 m: a drop onto 9548_26 hit the upper storey 6 m
## over its landing roof and mantled up on top of it).
static var _head := {}


static func headroom(c: Dictionary) -> float:
	var id := String(c["id"])
	if _head.has(id):
		return _head[id]
	var h_in := float(c["h_in"])
	var best := INF
	var zone := AABB(Vector3(-1.2, h_in + 0.5, -7.0), Vector3(2.4, 200.0, 8.5))
	for r in c["blocks"]:
		var band := int(r[9])
		if band >= 0 and band != 2:
			continue
		var a := MapBuilder._box_aabb({"pos": [r[0], r[1], r[2]], "size": [r[3], r[4], r[5]], "rot": [r[6], r[7], r[8]]})
		if a.intersects(zone) and a.position.y > h_in + 0.5:
			best = minf(best, a.position.y - h_in)
	for r in c["cyls"]:
		var a := AABB(Vector3(float(r[0]) - float(r[3]), float(r[1]) - float(r[4]) * 0.5, float(r[2]) - float(r[3])), Vector3(float(r[3]) * 2.0, float(r[4]), float(r[3]) * 2.0))
		if a.intersects(zone) and a.position.y > h_in + 0.5:
			best = minf(best, a.position.y - h_in)
	_head[id] = best
	return best
