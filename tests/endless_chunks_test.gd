extends Node
## Endless's chunk library (data/endless/chunks.json.gz, tools/endless_chunks.py) and the course it
## makes (scripts/modes/endless_gen.gd), static:
##   - the library: enough chunks from enough cities, every one run clean by the route bot
##     (tests/endless_chunk_verify.gd: "bot_s"), each normalised (entry on the chord's line, the chord
##     along -z, ends on solid ground over the fog floor), and every waypoint of its line standing on
##     one of its own pieces (a flat top under it; a ramp's or dressing's box in a pinch, as the cutter);
##   - the chained course, first ~3 km of several seeds: no solid of one segment overlaps a solid of
##     another (chunk against chunk, chunk against seam), every seam's sweep is clean (each gap within
##     its stage's margin of the measured reach: the jumps on and off the chunks too), and every gap
##     past a chunk roof's overhang.
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_chunks

const Gen := preload("res://scripts/modes/endless_gen.gd")
const Chunks := preload("res://scripts/modes/endless_chunks.gd")
var t := T.new("endless_chunks")


func _ready() -> void:
	var lib: Array = Chunks.all()
	var cities := {}
	var unverified := []
	var bad_frame := []
	var unsupported := []
	var pieces := 0
	for c in lib:
		cities[int(c["city"])] = true
		if not c.has("bot_s"):
			unverified.append(c["id"])
		var w0: Array = c["wps"][0]
		var w1: Array = c["wps"][-1]
		if absf(float(w0[0])) > 0.02 or absf(float(w1[0])) > 0.02 or absf(float(w0[2]) + float(c["b"])) > 0.05 \
				or absf(float(w1[2]) + float(c["len"]) - float(c["f"])) > 0.05 or float(c["y"][0]) < 0.0:
			bad_frame.append(c["id"])
		pieces += (c["blocks"] as Array).size() + (c["windows"] as Array).size() + (c["deco"] as Array).size() + (c["extrudes"] as Array).size()
		var ex := Chunks.expand(c, Vector3.ZERO)
		var tops := []  # [aabb, flat top?]
		for p in ex["blocks"] + ex["cyls"] + ex["extrudes"] + ex["deco"]:
			var a := _aabb(p)
			var flat := String(p["kind"]) in ["block", "cyl"] and absf(float(p.get("rot", [0, 0, 0])[0])) < 0.5 and absf(float(p.get("rot", [0, 0, 0])[2])) < 0.5
			tops.append([a, flat, p])
		for b in ex["band"]:
			for p in ex["band"][b]["blocks"]:
				tops.append([_aabb(p), true, p])
		for w in c["wps"]:
			if (w[3] as Dictionary).get("air", false):
				continue
			var at := Vector3(float(w[0]), float(w[1]), float(w[2]))
			if not _stands(at, tops):
				unsupported.append("%s %s" % [c["id"], str(w)])
	print("  library: %d chunks from %d cities, %.0f pieces a chunk (blocks, windows, dressing, ramps)" % [lib.size(), cities.size(), float(pieces) / maxf(lib.size(), 1)])
	t.check("the library has 60+ chunks from 60+ cities", lib.size() >= 60 and cities.size() >= 60, "%d chunks, %d cities" % [lib.size(), cities.size()])
	t.check("every chunk was run clean by the route bot", unverified.is_empty(), "%d unverified %s" % [unverified.size(), str(unverified.slice(0, 5))])
	t.check("every chunk is normalised (entry and exit on the chord, along -z, over the fog floor)", bad_frame.is_empty(), str(bad_frame.slice(0, 5)))
	t.check("every waypoint of every chunk's line stands on one of its pieces", unsupported.is_empty(), "%d: %s" % [unsupported.size(), str(unsupported.slice(0, 4))])
	# the chained course
	var overlaps := []
	var faults := []
	var over_gap := []
	var n_chunks := 0
	var shares := []
	var in_line := []
	var moments := {}
	for sd in [1, 7, 42, 20261124, 99991]:
		var g = Gen.new(sd)
		var segs := []
		while g._dist < 3000.0:
			segs.append(g.next_segment())
		var boxes := []  # per segment: [aabb...]
		for s in segs:
			var bs := []
			if String(s["kind"]) == "chunk":
				n_chunks += 1
				var o: Array = s["off"]
				var ex := Chunks.expand(s["chunk"], Vector3(float(o[0]), float(o[1]), float(o[2])))
				for p in ex["blocks"] + ex["cyls"] + ex["extrudes"]:
					bs.append(_aabb(p))
				for b in ex["band"]:
					for p in ex["band"][b]["blocks"]:
						bs.append(_aabb(p))
			else:
				for b in s["bad"]:
					faults.append("seed %d seg %d: %s" % [sd, s["i"], b])
				for p in s["pieces"]:
					if String(p["kind"]) in ["block", "cyl"]:
						bs.append(_aabb(p))
			boxes.append(bs)
		# the seams' share of the distance (owner: "fix the seams first"; aim <= ~15%), and their moments
		var seam_m := 0.0
		var tot_m := 0.0
		for s in segs:
			tot_m += float(s["d1"]) - float(s["d0"])
			if String(s["kind"]) == "seam" and int(s["i"]) > 0:
				seam_m += float(s["d1"]) - float(s["d0"])
				moments[String(s.get("moment", ""))] = int(moments.get(String(s.get("moment", "")), 0)) + 1
		shares.append(seam_m / maxf(tot_m, 1.0))
		print("  seed %d: seams %.0f of %.0f m (%.1f%%)" % [sd, seam_m, tot_m, 100.0 * seam_m / maxf(tot_m, 1.0)])
		# a seam's solids (its flank buildings too) clear of the neighbouring chunks' lines, legs and
		# jumps alike: the runner's body (0.3, 1.0, 1.7 m up, 0.3 m round) every metre
		for i in segs.size():
			if String(segs[i]["kind"]) != "seam":
				continue
			for j in [i - 1, i + 1]:
				if j < 0 or j >= segs.size() or String(segs[j]["kind"]) != "chunk":
					continue
				var w: Array = segs[j]["wps"]
				for k in range(1, w.size()):
					var a := Vector3(float(w[k - 1][0]), float(w[k - 1][1]), float(w[k - 1][2]))
					var b := Vector3(float(w[k][0]), float(w[k][1]), float(w[k][2]))
					var n := maxi(1, int(a.distance_to(b)))
					for m in n + 1:
						var q := a.lerp(b, float(m) / float(n))
						for hgt in [0.3, 1.0, 1.7]:
							var pt: Vector3 = q + Vector3.UP * float(hgt)
							for bx in boxes[i]:
								if (bx as AABB).grow(0.25).has_point(pt):
									in_line.append("seed %d seam %d in chunk %s's line at %s" % [sd, i, segs[j]["chunk"]["id"], str(pt.snapped(Vector3.ONE * 0.1))])
		for i in segs.size():
			# (each segment against the next two: a chunk, its seams, the chunk after)
			for j in range(i + 1, mini(i + 3, segs.size())):
				var hit := _first_overlap(boxes[i], boxes[j])
				if hit != "":
					overlaps.append("seed %d: seg %d (%s) x seg %d (%s) %s" % [sd, i, segs[i]["kind"], j, segs[j]["kind"], hit])
		# the jumps off and onto chunks clear their roofs' overhang
		for i in segs.size():
			var s: Dictionary = segs[i]
			if String(s["kind"]) != "seam" or (s["gaps"] as Array).is_empty():
				continue
			if i > 0 and String(segs[i - 1]["kind"]) == "chunk":
				var g0: Dictionary = s["gaps"][0]
				if float(g0["d"]) < float(segs[i - 1]["chunk"]["ov_out"]) + 0.45:
					over_gap.append("seed %d seg %d: off %s, gap %.2f, overhang %.2f" % [sd, i, segs[i - 1]["chunk"]["id"], g0["d"], segs[i - 1]["chunk"]["ov_out"]])
			if i + 1 < segs.size() and String(segs[i + 1]["kind"]) == "chunk":
				var g1: Dictionary = s["gaps"][-1]
				if float(g1["d"]) < float(segs[i + 1]["chunk"]["ov_in"]) + 0.45:
					over_gap.append("seed %d seg %d: onto %s, gap %.2f, overhang %.2f" % [sd, i, segs[i + 1]["chunk"]["id"], g1["d"], segs[i + 1]["chunk"]["ov_in"]])
	print("  %d chunks placed over 5 seeds x 3 km; seams %.1f%% of the distance (worst seed %.1f%%); moments %s" % [n_chunks, 100.0 * _mean(shares), 100.0 * shares.max(), moments])
	for x in (overlaps + faults + over_gap).slice(0, 10):
		print("    ", x)
	t.check("no chunk overlaps a neighbouring chunk or seam (5 seeds x 3 km)", overlaps.is_empty(), "%d overlaps" % overlaps.size())
	t.check("every seam passes its sweep (gaps within the measured reach, nothing floats, the line clear)", faults.is_empty(), "%d faults" % faults.size())
	t.check("every jump off or onto a chunk clears its roof's overhang", over_gap.is_empty(), "%d" % over_gap.size())
	t.check("no seam solid (nor flank building) stands in a neighbouring chunk's line", in_line.is_empty(), "%d %s" % [in_line.size(), str(in_line.slice(0, 3))])
	t.finish(get_tree())


static func _mean(a: Array) -> float:
	var s := 0.0
	for v in a:
		s += float(v)
	return s / maxf(a.size(), 1)


static func _aabb(p: Dictionary) -> AABB:
	match String(p.get("kind", "")):
		"block", "deco":
			return MapBuilder._box_aabb(p)
		_:
			return MapBuilder._solid_aabb(p)


## On a flat top within 0.45 m (a block's or cylinder's, its real footprint), or a ramp's or
## dressing's box top within -0.9 .. +0.6 m (as the cutter).
static func _stands(at: Vector3, tops: Array) -> bool:
	for tp in tops:
		var a: AABB = tp[0]
		if at.x < a.position.x - 0.3 or at.x > a.end.x + 0.3 or at.z < a.position.z - 0.3 or at.z > a.end.z + 0.3:
			continue
		var p: Dictionary = tp[2]
		if tp[1] and absf(a.end.y - at.y) <= 0.45:
			if String(p["kind"]) == "cyl":
				var c := MapData.v3(p["pos"])
				if Vector2(at.x - c.x, at.z - c.z).length() <= float(p["radius"]) + 0.02:
					return true
			else:
				var xf := Transform3D(Basis.from_euler(MapData.v3(p["rot"]) * (PI / 180.0)), MapData.v3(p["pos"]))
				var l := xf.affine_inverse() * Vector3(at.x, a.end.y - 0.01, at.z)
				var h := MapData.v3(p["size"]) * 0.5
				if absf(l.x) <= h.x + 0.02 and absf(l.z) <= h.z + 0.02:
					return true
		if a.end.y >= at.y - 0.9 and a.end.y <= at.y + 0.6:
			return true
	return false


static func _first_overlap(a: Array, b: Array) -> String:
	for x in a:
		var xa: AABB = (x as AABB).grow(-0.05)
		for y in b:
			if xa.intersects((y as AABB).grow(-0.05)):
				return "%s x %s" % [str(x), str(y)]
	return ""
