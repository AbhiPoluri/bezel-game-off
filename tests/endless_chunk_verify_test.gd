extends Node
## Every chunk of Endless's library (data/endless/chunks.json.gz), run by the route bot (the ace) the
## way the course meets it, twice: off a start roof at its height (in Rush, the jump onto its landing
## edge), and after the easiest chunk and a real seam (a moment, a runway, the jump on; the seed
## picks the moment). Each time its city line, its lip and the next seam's first jump. A chunk is
## good when the bot gets 15 m past its lip with no fall or stall, both times. Writes qa/out/endless/chunk_verify.json ({results: {id: {ok, secs, end, dist}}}),
## which tools/endless_chunks.py --verified turns into the shipped library (only the good ones, the
## bot's time in their difficulty).
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_chunk_verify
##   env: BEZEL_ENDLESS_CHUNKS=<abs path> (tools/endless_chunks.py's candidates, not the shipped library),
##   CHUNKS=<id,id> (just those), FROM=<k> COUNT=<n> (a slice of the library), OUT=<path>,
##   ONLY2=1 SEED_BASE=<n> (only the run after a seam, its seeds from n: another draw of moments)

const E := preload("res://scripts/modes/endless.gd")
const Gen := preload("res://scripts/modes/endless_gen.gd")
const Chunks := preload("res://scripts/modes/endless_chunks.gd")
var t := T.new("endless_chunk_verify")


func _ready() -> void:
	Boards.api = ""
	var pool: Array = Chunks.all()
	var ids: Array = pool.map(func(c): return String(c["id"]))
	if OS.has_environment("CHUNKS"):
		ids = Array(OS.get_environment("CHUNKS").split(","))
	var from := int(OS.get_environment("FROM")) if OS.has_environment("FROM") else 0
	var count := int(OS.get_environment("COUNT")) if OS.has_environment("COUNT") else ids.size()
	ids = ids.slice(from, from + count)
	var out_path := "res://qa/out/endless/chunk_verify%s.json" % (("_%d" % from) if OS.has_environment("FROM") else "")
	if OS.has_environment("OUT"):
		out_path = OS.get_environment("OUT")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://qa/out/endless"))
	var results := {}
	var good := 0
	var t0 := Time.get_ticks_msec()
	var lead := String(pool[0]["id"])
	for id in ids:
		var base := int(OS.get_environment("SEED_BASE")) if OS.has_environment("SEED_BASE") else 2
		var only2: bool = OS.get_environment("ONLY2") == "1" and String(id) != lead
		var r: Dictionary = {"ok": true} if only2 else await _run(String(id), "", 1)
		if r["ok"] and String(id) != lead:
			var r2: Dictionary = await _run(String(id), lead, int(OS.get_environment("SEED2")) if OS.has_environment("SEED2") else base + int(results.size()))
			r2["first"] = r.duplicate()
			r = r2
		results[id] = r
		if r["ok"]:
			good += 1
		print("CHUNK %s: %s %s at %.0f of %.0f m, %.1f s in it%s" % [id, "ok  " if r["ok"] else "FAIL", r["end"], r["dist"], r["need"], r["secs"],
			"" if r["ok"] else "  near %s" % r["near"]])
		var f := FileAccess.open(out_path, FileAccess.WRITE)
		f.store_string(JSON.stringify({"results": results}, " "))
		f.close()
	print("VERIFY %d of %d chunks ran clean (%.0f s)" % [good, ids.size(), (Time.get_ticks_msec() - t0) / 1000.0])
	t.check("most chunks run clean", good >= ids.size() * 0.6, "%d of %d" % [good, ids.size()])
	t.finish(get_tree())


func _run(id: String, lead: String, sd: int) -> Dictionary:
	Gen.force = [id] if lead == "" else [lead, id]
	var lib: Dictionary = {}
	for c in Chunks.all():
		if String(c["id"]) == (id if lead == "" else lead):
			lib = c
	Gen.start_y = clampf(float(lib["h_in"]) - 0.5, 3.0, 40.0)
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
		e.call("_fill", true)  # (the second chunk may not be generated yet)
	var need := float(seg["d1"]) + 15.0
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.probe = false
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var p := level.player
	var n := 0
	var end := "time"
	var t_in := -1.0
	var t_out := -1.0
	while n < 120 * 60:
		n += 1
		p.tick(bot._step(p, e.get("wps"), st, 30), Sim.DT)
		await get_tree().physics_frame
		var d := float(e.get("best_d"))
		if t_in < 0.0 and d >= float(seg["d0"]):
			t_in = n / 120.0
		if t_out < 0.0 and d >= float(seg["d1"]):
			t_out = n / 120.0
		if d >= need:
			end = "through"
			break
		if OS.get_environment("DUMP") == "1" and n % 30 == 0:
			print("   t %.2f pos %s best %.1f kill %.1f wp %d floor %s dim %d hs %.1f" % [n / 120.0, p.global_position.snapped(Vector3.ONE * 0.1), d, p.kill_y, st["i"], p.on_floor, Dims.dim(), p.hspeed])
		if bool(e.get("ended")):
			end = String(e.get("end_reason"))
			break
	var wl: Array = e.get("wps")
	var wi: int = st["i"]
	var r := {"ok": end == "through", "end": end, "dist": snappedf(float(e.get("best_d")), 0.1), "need": need,
		"secs": snappedf(t_out - t_in, 0.01) if t_out > 0.0 and t_in > 0.0 else -1.0,
		"near": str(wl[mini(wi, wl.size() - 1)]) if not wl.is_empty() else "", "d0": seg["d0"], "lead": lead}
	e.queue_free()
	await get_tree().process_frame
	Gen.force = []
	Gen.start_y = Gen.START_Y
	return r
