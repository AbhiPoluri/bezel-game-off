extends Node
## Every chunk of Endless's library, entered each way a version 3 seam can bring you in (owner
## 2026-11-24: "fix the seams first"; the seams got short, and a chunk proven off version 2's runway
## roof could lose the bot when met off a short roof or straight off another chunk's lip):
##   direct   off a lead chunk's lip, one jump onto its landing edge (only where its own side of a
##            direct join fits: Gen.joins_in), twice (two draws of the jump)
##   pad      off a short roof (8-11 m), twice
##   runway   off a 13-16 m roof (run only when a pad lost the bot: version 2's way in, verified then)
## The lead is a short, easy chunk that leaves straight (its exit leg within 10 deg, 8 m+ of run-out),
## met off the start roof. A way in is good when the bot gets 15 m past the chunk's lip, no fall, no
## stall. Writes qa/out/endless/entries[_FROM].json ({results: {id: {way: [{ok, end, dist, need}]}}});
## tools/endless_chunks.py --entries <files> turns them into data/endless/entries.json (Gen.allows).
##   godot --headless --fixed-fps 120 --audio-driver Dummy --path . res://tests/test_main.tscn -- --test=endless_entry
##   env: CHUNKS=<id,id>  FROM=<k> COUNT=<n> (a slice: run slices side by side)  OUT=<path>  DUMP=1

const E := preload("res://scripts/modes/endless.gd")
const Gen := preload("res://scripts/modes/endless_gen.gd")
const Chunks := preload("res://scripts/modes/endless_chunks.gd")
var t := T.new("endless_entry")


func _ready() -> void:
	Boards.api = ""
	var pool: Array = Chunks.all()
	var by_id := {}
	for c in pool:
		by_id[String(c["id"])] = c
	var ids: Array = pool.map(func(c): return String(c["id"]))
	if OS.has_environment("CHUNKS"):
		ids = Array(OS.get_environment("CHUNKS").split(","))
	var from := int(OS.get_environment("FROM")) if OS.has_environment("FROM") else 0
	var count := int(OS.get_environment("COUNT")) if OS.has_environment("COUNT") else ids.size()
	ids = ids.slice(from, from + count)
	var out_path := "res://qa/out/endless/entries%s.json" % (("_%d" % from) if OS.has_environment("FROM") else "")
	if OS.has_environment("OUT"):
		out_path = OS.get_environment("OUT")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://qa/out/endless"))
	# the leads: short, easy, leaving straight
	var leads := []
	for c in pool:
		if float(c["f"]) >= 8.0 and Gen._leg_deg(c["wps"], true) <= 10.0 and float(c["ov_out"]) <= 0.6 and float(c["len"]) <= 150.0 and not Gen._setup(c):
			leads.append(c)
	leads.sort_custom(func(a, b): return float(a["diff"]) + float(a["len"]) * 0.02 < float(b["diff"]) + float(b["len"]) * 0.02)
	print("ENTRY leads %s" % [leads.slice(0, 2).map(func(c): return "%s (%.0f m)" % [c["id"], c["len"]])])
	var results := {}
	var t0 := Time.get_ticks_msec()
	for id in ids:
		var c: Dictionary = by_id[id]
		var lead: Dictionary = leads[0] if String(leads[0]["id"]) != id else leads[1]
		var row := {}
		for way in ["direct", "pad", "runway"]:
			row[way] = []
			if way == "direct" and not Gen.joins_in(c):
				continue
			if way == "runway" and (row["pad"] as Array).all(func(r): return r["ok"]):
				continue
			for k in (1 if way == "runway" else 2):
				var r: Dictionary = await _run(c, lead, way, hash([id, way, k]) % 100000 + 1)
				if way == "direct" and Gen.entry_used != "direct":
					r = {"ok": false, "end": "no fit (heights)", "dist": 0.0, "need": 0.0}
				row[way].append(r)
				if not r["ok"]:
					break
		results[id] = row
		var say := func(w: String) -> String:
			var rs: Array = row[w]
			if rs.is_empty():
				return "-"
			return "ok" if rs.all(func(r): return r["ok"]) else String(rs[-1]["end"])
		print("ENTRY %s: direct %s, pad %s, runway %s" % [id, say.call("direct"), say.call("pad"), say.call("runway")])
		var f := FileAccess.open(out_path, FileAccess.WRITE)
		f.store_string(JSON.stringify({"lead": [leads[0]["id"], leads[1]["id"]], "results": results}, " "))
		f.close()
	print("ENTRY %d chunks in %.0f s" % [ids.size(), (Time.get_ticks_msec() - t0) / 1000.0])
	t.check("every chunk ran", results.size() == ids.size(), "%d of %d" % [results.size(), ids.size()])
	t.finish(get_tree())


func _run(c: Dictionary, lead: Dictionary, way: String, sd: int) -> Dictionary:
	var id := String(c["id"])
	Gen.force = [String(lead["id"]), id]
	Gen.entry_mode = way
	Gen.entry_used = ""
	# (the start roof so the lead leaves near c's height: a direct join needs the two to fit)
	# (met at the hardest stage it can come up in: the stage's margins and cruise speed)
	var q := float(Chunks.all().find(c)) / float(Chunks.all().size())
	var stg := 0
	for k in Gen.POOL.size():
		if q >= float(Gen.POOL[k][0]) - 0.001 and q <= float(Gen.POOL[k][1]) + 0.001:
			stg = k
	Gen.dist0 = float(Gen.STAGE_AT[stg]) + 20.0
	Gen.start_y = clampf(float(c["h_in"]) - (float(lead["h_out"]) - float(lead["h_in"])), 3.0, 40.0)
	E.seed = sd
	E.daily = false
	E.redline = false
	E.headless = true
	var e: Node = E.new()
	add_child(e)
	var level: Level = e.get("level")
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(6)
	var seg: Dictionary = {}
	for k in 40:
		for s in e.get("segs"):
			if String(s.get("kind", "")) == "chunk" and String(s["chunk"]["id"]) == id:
				seg = s
				break
		if not seg.is_empty():
			break
		e.call("_fill", true)
	var need := float(seg["d1"]) + 15.0
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.probe = false
	bot.rng.seed = sd
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var p := level.player
	var n := 0
	var end := "time"
	while n < 120 * 70:
		n += 1
		p.tick(bot._step(p, e.get("wps"), st, 6), Sim.DT)
		await get_tree().physics_frame
		var d := float(e.get("best_d"))
		if d >= need:
			end = "through"
			break
		if OS.get_environment("DUMP") == "1" and n % 30 == 0:
			print("   t %.2f pos %s best %.1f wp %d floor %s dim %d hs %.1f" % [n / 120.0, p.global_position.snapped(Vector3.ONE * 0.1), d, st["i"], p.on_floor, Dims.dim(), p.hspeed])
		if bool(e.get("ended")):
			end = "%s at %.0f m (%.0f into it)" % [String(e.get("end_reason")), d, d - float(seg["d0"])]
			break
	var r := {"ok": end == "through", "stage": stg, "end": end, "dist": snappedf(float(e.get("best_d")), 0.1), "need": snappedf(need, 0.1)}
	e.queue_free()
	await get_tree().process_frame
	Gen.force = []
	Gen.entry_mode = ""
	Gen.dist0 = 0.0
	Gen.start_y = Gen.START_Y
	return r
