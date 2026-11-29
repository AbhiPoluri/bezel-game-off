extends Node
## Endless's generator (scripts/modes/endless_gen.gd), static: over many seeds and several km each,
## every seam passes its sweep (every gap within its margin of the measured reach, nothing
## floats, the runner's body clear of every common solid along the line), seams and city chunks
## alternate, the course is the same for the same seed (a Daily Endless seed is one course for
## everyone), stays in a sane height band over the fog floor, gets harder with the stages (harder
## chunks, tighter seams), and asks for gears.
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_gen

const Gen := preload("res://scripts/modes/endless_gen.gd")
var t := T.new("endless_gen")


func _ready() -> void:
	var seeds := [1, 2, 3, 7, 42, 20261124, 99991, 31337]
	var km := float(OS.get_environment("ENDLESS_KM")) if OS.has_environment("ENDLESS_KM") else 4.0
	var faults := []
	var retried := 0
	var segs := 0
	var y_lo := INF
	var y_hi := -INF
	var kinds := {}
	var gears := {}
	var gap_by_stage := {}
	var moments := {}
	var chunk_diff := {}  ## stage -> [diff]
	var alternate := true
	var repeats := 0
	var l0 := Time.get_ticks_usec()
	var lib: Array = Gen.Chunks.all()
	var load_ms := (Time.get_ticks_usec() - l0) / 1000.0
	print("  chunk library: %d chunks, loaded in %.0f ms" % [lib.size(), load_ms])
	t.check("the chunk library loads", lib.size() >= 60, "%d chunks" % lib.size())
	var t0 := Time.get_ticks_usec()
	var worst_us := 0
	for sd in seeds:
		var g = Gen.new(sd)
		var seen := {}
		var last_kind := "chunk"
		while g._dist < km * 1000.0:
			var u0 := Time.get_ticks_usec()
			var s: Dictionary = g.next_segment()
			worst_us = maxi(worst_us, Time.get_ticks_usec() - u0)
			segs += 1
			if String(s["kind"]) == last_kind:
				alternate = false
			last_kind = String(s["kind"])
			if String(s["kind"]) == "chunk":
				var cid := String(s["chunk"]["id"])
				if seen.has(cid):
					repeats += 1
				seen[cid] = true
				if not chunk_diff.has(int(s["stage"])):
					chunk_diff[int(s["stage"])] = []
				chunk_diff[int(s["stage"])].append(float(s["chunk"]["diff"]))
			else:
				moments[s["moment"]] = int(moments.get(s["moment"], 0)) + 1
			if int(s["attempt"]) > 0:
				retried += 1
			for b in s["bad"]:
				faults.append("seed %d seg %d: %s" % [sd, s["i"], b])
			for w in s["wps"]:
				y_lo = minf(y_lo, float(w[1]))
				y_hi = maxf(y_hi, float(w[1]))
			for gp in s["gaps"]:
				kinds[gp["kind"]] = int(kinds.get(gp["kind"], 0)) + 1
				var st := int(s["stage"])
				if String(gp["kind"]) == "jump" and float(gp["dy"]) > -2.01:
					if not gap_by_stage.has(st):
						gap_by_stage[st] = []
					gap_by_stage[st].append(float(gp["need"]) / float(gp["reach"]))
			for p in s["pieces"]:
				var b := int(p.get("band", -1))
				if b >= 0:
					var role := String(p.get("role", ""))
					gears["%d %s" % [b, role]] = int(gears.get("%d %s" % [b, role], 0)) + 1
	var ms := (Time.get_ticks_usec() - t0) / 1000.0
	print("  %d segments, %.0f ms (%.1f ms a segment, worst %.1f ms), %d rebuilt" % [segs, ms, ms / segs, worst_us / 1000.0, retried])
	print("  gaps ", kinds)
	print("  gear pieces ", gears)
	print("  moments ", moments)
	for st in chunk_diff:
		print("  stage %d: %d chunks, mean difficulty %.2f" % [st, chunk_diff[st].size(), _mean(chunk_diff[st])])
	for st in gap_by_stage:
		var a: Array = gap_by_stage[st]
		var mean := 0.0
		for v in a:
			mean += float(v)
		print("  stage %d: %d jumps (up to 2 m down), mean need/reach %.2f" % [st, a.size(), mean / a.size()])
	for f in faults.slice(0, 12):
		print("    ", f)
	t.check("every segment passes its sweep", faults.is_empty(), "%d faults" % faults.size())
	t.check("the path stays over the fog floor and in a sane band", y_lo >= -6.0 and y_hi <= 50.0, "%.1f..%.1f" % [y_lo, y_hi])
	t.check("seams and city chunks alternate", alternate, "")
	t.check("no chunk repeats within a run (4 km)", repeats == 0, "%d repeats" % repeats)
	t.check("every moment appears", moments.has("drop") and moments.has("bridge") and moments.has("wallrun") and moments.has("gearwall") and moments.has("zipper"), str(moments))
	t.check("later stages run harder chunks", _mean(chunk_diff.get(3, [])) > _mean(chunk_diff.get(0, [])) + 0.3, "stage 0 %.2f, stage 3 %.2f" % [_mean(chunk_diff.get(0, [])), _mean(chunk_diff.get(3, []))])
	t.check("wall-runs, jumps and zippers all appear", kinds.has("wallrun") and kinds.has("jump") and kinds.has("zipper"), str(kinds))
	t.check("gear bridges, walls and ledges in both Drift and Rush", gears.has("1 catwalk") and gears.has("2 catwalk")
		and gears.has("1 gear_wall") and gears.has("2 gear_wall") and gears.has("1 ledge") and gears.has("2 ledge"), str(gears))
	var m0 := _mean(gap_by_stage.get(0, []))
	var m3 := _mean(gap_by_stage.get(3, []))
	t.check("later stages ask more of a jump", m3 > m0 + 0.05, "stage 0 %.2f, stage 3 %.2f" % [m0, m3])
	t.check("a segment builds in under 30 ms", worst_us < 30000, "%.1f ms" % (worst_us / 1000.0))
	# The same seed, the same course.
	var a1 = Gen.new(20261124)
	var a2 = Gen.new(20261124)
	var same := true
	for k in 12:
		var s1: Dictionary = a1.next_segment()
		var s2: Dictionary = a2.next_segment()
		if JSON.stringify(s1["pieces"]) != JSON.stringify(s2["pieces"]) or JSON.stringify(s1["wps"]) != JSON.stringify(s2["wps"]) \
				or str(s1.get("off")) != str(s2.get("off")):
			same = false
	t.check("the same seed is the same course", same, "")
	var b1 = Gen.new(20261125)
	var b2 = Gen.new(20261124)
	var ids1 := []
	var ids2 := []
	for k in 8:
		var x1: Dictionary = b1.next_segment()
		var x2: Dictionary = b2.next_segment()
		if x1.has("chunk"):
			ids1.append(x1["chunk"]["id"])
		if x2.has("chunk"):
			ids2.append(x2["chunk"]["id"])
	t.check("another seed is another course", ids1 != ids2, "%s vs %s" % [ids1, ids2])
	t.check("reach matches the envelope's table", absf(Gen.reach(14.0, 0.0) - 8.47) < 0.01 and absf(Gen.reach(15.0, -2.0) - 11.61) < 0.02,
		"%.2f %.2f" % [Gen.reach(14.0, 0.0), Gen.reach(15.0, -2.0)])
	t.finish(get_tree())


func _mean(a: Array) -> float:
	if a.is_empty():
		return 0.0
	var s := 0.0
	for v in a:
		s += float(v)
	return s / a.size()
