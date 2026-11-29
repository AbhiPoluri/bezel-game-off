extends Node
## Collision and clipping audits (tests/lib/clip_audit.gd) over maps and Endless courses, headless.
## tools/clip_audit.py runs this in batches and ranks what it finds; run it by hand as:
##   godot --headless --fixed-fps 120 --path . res://tests/clip_audit.tscn -- --maps=city_8148_gear,gauntlet
##   ... -- --endless=54393559,99991 --km=3
##   ... -- --gen_seeds=1-60 --km=4          (Endless's generator alone: its own sweep faults per seed)
## --audits=visual,invisible,pen,stuck,snag,run (default all) --out=<file>: one JSON line per map or
## course (appended). Prints "CLIPAUDIT <map>: ..." per map and "CLIPAUDIT DONE" at the end.
## Maps: a data/maps name (json or json.gz), "route1" (levels/route1.tscn). Routes from
## tests/<map>_routes.json (r1 is the bot's run; every route's line is the course).

const E := preload("res://scripts/modes/endless.gd")
const Gen := preload("res://scripts/modes/endless_gen.gd")
const ALL := ["visual", "invisible", "pen", "stuck", "snag", "run"]

var audits: Array = ALL
var out := ""
var km := 3.0
var max_pockets := 60
var max_snags := 500


func _ready() -> void:
	Boards.api = ""
	Menu.booted = true
	var maps := []
	var seeds := []
	var gen_seeds := []
	var policies := ["ace"]
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--maps="):
			maps = Array(a.substr(7).split(",", false))
		elif a.begins_with("--endless="):
			seeds = Array(a.substr(10).split(",", false)).map(func(s): return int(s))
		elif a.begins_with("--gen_seeds="):
			gen_seeds = _range(a.substr(12))
		elif a.begins_with("--audits="):
			audits = Array(a.substr(9).split(",", false))
		elif a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--km="):
			km = float(a.substr(5))
		elif a.begins_with("--policies="):
			policies = Array(a.substr(11).split(",", false))
		elif a.begins_with("--pockets="):
			max_pockets = int(a.substr(10))
		elif a.begins_with("--snags="):
			max_snags = int(a.substr(8))
	for name in maps:
		var t0 := Time.get_ticks_msec()
		var r: Dictionary = await audit_map(String(name))
		r["wall_s"] = (Time.get_ticks_msec() - t0) / 1000.0
		_emit(r)
	for sd in seeds:
		var t0 := Time.get_ticks_msec()
		var r: Dictionary = await audit_endless(int(sd), policies)
		r["wall_s"] = (Time.get_ticks_msec() - t0) / 1000.0
		_emit(r)
	if not gen_seeds.is_empty():
		_emit(gen_faults(gen_seeds))
	print("CLIPAUDIT DONE")
	get_tree().quit()


static func _range(s: String) -> Array:
	var outv := []
	for part in s.split(",", false):
		if part.contains("-"):
			var ab := part.split("-")
			for i in range(int(ab[0]), int(ab[1]) + 1):
				outv.append(i)
		else:
			outv.append(int(part))
	return outv


func _emit(r: Dictionary) -> void:
	var by := {}
	for f in r.get("findings", []):
		by[f["audit"]] = int(by.get(f["audit"], 0)) + 1
	print("CLIPAUDIT %s: %s in %.1f s  %s" % [r["map"], by, float(r.get("wall_s", 0.0)), r.get("secs", {})])
	if out != "":
		var f := FileAccess.open(out, FileAccess.READ_WRITE) if FileAccess.file_exists(out) else FileAccess.open(out, FileAccess.WRITE)
		f.seek_end()
		f.store_line(JSON.stringify(r))
		f.close()


static func load_map(name: String) -> Dictionary:
	var mpath := "res://data/maps/%s.json" % name
	if FileAccess.file_exists(mpath):
		return JSON.parse_string(FileAccess.get_file_as_string(mpath))
	if FileAccess.file_exists(mpath + ".gz"):
		return JSON.parse_string(FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8())
	return {}


static func routes_for(name: String) -> Dictionary:
	var rp := "res://tests/%s_routes.json" % name
	return JSON.parse_string(FileAccess.get_file_as_string(rp)) if FileAccess.file_exists(rp) else {}


## Build a map (or a level scene), audit it, free it.
func audit_map(name: String) -> Dictionary:
	var level: Level
	var m := {}
	if name == "route1":
		level = load("res://levels/route1.tscn").instantiate()
	else:
		m = load_map(name)
		if m.is_empty():
			return {"map": name, "error": "no map"}
		level = MapBuilder.build(m)
		level.map_path = "res://data/maps/%s.json" % name
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var routes := routes_for(name)
	var lines := []
	for k in routes:
		if not String(k).begins_with("_") and routes[k] is Array:
			lines.append(routes[k])
	var au := ClipAudit.new(level, m, name, hash(name))
	if lines.is_empty():
		# no routes (the Gauntlet's hub, a level scene): the whole map, its solid bounds
		au.region = _bounds(level, m)
		au.reach = 1e9
	else:
		au.set_routes(lines)
	await run_audits(au, level, sim, routes)
	var r := au.report()
	r["routes"] = lines.size()
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	return r


func run_audits(au: ClipAudit, level: Level, sim: Sim, routes: Dictionary) -> void:
	if "visual" in audits or "invisible" in audits or "run" in audits:
		au.collect_visuals()
		for k in 3:
			await get_tree().physics_frame
	if "visual" in audits:
		au.audit_visual()
	if "invisible" in audits:
		au.audit_invisible()
	if "pen" in audits:
		au.audit_pen()
	if "stuck" in audits or "snag" in audits:
		au.find_floors()
		au.link_floors()
		if "stuck" in audits:
			au.audit_stuck(sim, max_pockets)
		if "snag" in audits:
			au.audit_snag(sim, max_snags)
	if "run" in audits and routes.has("r1"):
		var t0 := Time.get_ticks_msec()
		var res := await bot_run(au, level, sim, routes["r1"], bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false)))
		au.secs["run"] = (Time.get_ticks_msec() - t0) / 1000.0
		au.counts["run_r1"] = res
		if not bool(res["done"]):
			var at: Array = res["at"]
			au.add("run", "bot_stuck", Vector3(at[0], at[1], at[2]), 50.0, "the bot's r1 run %s after %.1f s at waypoint %d of %d" % ["died" if int(res["deaths"]) > 0 else "stalled", res["secs"], res["wp"], res["of"]])


## The route bot's run (RouteBot.run_frames, one physics frame a tick) with the audit watching.
func bot_run(au: ClipAudit, level: Level, sim: Sim, wps: Array, auto_up: bool) -> Dictionary:
	var bot := RouteBot.new(level, sim)
	bot.auto_up = auto_up
	var p := level.player
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	for k in 3:
		await get_tree().physics_frame
	var st := bot._fresh()
	p.last_tech = ""
	au.watch_reset(p)
	var n := 0
	while n < 120 * 120:
		n += 1
		p.tick(bot._step(p, wps, st, 3), Sim.DT)
		await get_tree().process_frame
		au.watch(p)
		if bot._over(p, st):
			break
	au.watch_end("r1")
	var r := bot._result(p, n, wps, st)
	r.erase("trace")
	r.erase("held")
	var at := p.global_position
	r["at"] = [snappedf(at.x, 0.01), snappedf(at.y, 0.01), snappedf(at.z, 0.01)]
	return r


func _bounds(level: Level, m: Dictionary) -> AABB:
	var b := AABB()
	var first := true
	for p in m.get("pieces", []):
		if String(p.get("kind", "")) in ["block", "cyl", "extrude", "sweep", "loft"]:
			var bb := MapBuilder._solid_aabb(p)
			b = bb if first else b.merge(bb)
			first = false
	if first:
		for n in level.find_children("*", "CSGShape3D", true, false):
			if (n as CSGShape3D).is_root_shape():
				var bb := (n as CSGShape3D).global_transform * (n as CSGShape3D).get_aabb()
				b = bb if first else b.merge(bb)
				first = false
	return b.grow(2.0)


# ---- Endless --------------------------------------------------------------------------------

## A course built segment by segment to km (the streamed build, run ahead of a parked runner): each
## jump's flight swept through the real colliders, each segment's pockets and flat runs; then the bot
## runs it (each policy) with the audit watching.
func audit_endless(sd: int, policies: Array) -> Dictionary:
	E.seed = sd
	E.daily = false
	E.redline = false
	E.headless = true
	var e: Node = E.new()
	add_child(e)
	var level: Level = e.get("level")
	var p := level.player
	p.ticked.disconnect(Callable(e, "_on_tick"))
	p.died.disconnect(Callable(e, "_on_died"))
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(12)
	var au := ClipAudit.new(level, {}, "endless:%d" % sd, sd)
	au.flight_dy = Gen.FLIGHT_DY
	var all := ClipAudit.new(level, {}, "endless:%d" % sd, sd)
	var segs: Array = e.get("segs")
	var done := {}
	var arcs := 0
	var t_arc := 0
	var t_static := 0
	var d := 0.0
	var last_wps := 0
	while d < km * 1000.0:
		e.set("best_d", d)
		e.call("_fill", true)
		for k in 3:
			await get_tree().physics_frame
		var off := 0
		for i in segs.size():
			var s: Dictionary = segs[i]
			var nw := (s["wps"] as Array).size()
			var ready: bool = s.has("root") and i + 1 < segs.size() and segs[i + 1].has("root") and not done.has(i)
			if ready:
				done[i] = true
				var ta := Time.get_ticks_msec()
				var wl: Array = e.get("wps")
				for j in nw:
					var w: Array = wl[off + j]
					var fl: Dictionary = w[3] if w.size() > 3 and w[3] is Dictionary else {}
					if not bool(fl.get("jump", false)) or off + j + 1 >= wl.size():
						continue
					var c: Array = wl[off + j + 1]
					var mask := Dims.mask_for(int(fl["gear"])) if fl.has("gear") else Dims.COMMON_LAYER_BIT
					arcs += 1
					var a3 := Vector3(w[0], w[1], w[2])
					var hit := au.arc_check(a3, Vector3(c[0], c[1], c[2]), mask, [Gen.V_DRIFT, 14.0, 16.0], Gen.TAKEOFF)
					if not hit.is_empty():
						var before := float(hit["along"]) < float(hit["span"]) - 0.2
						all.add("arc", "jump_clips" if before else "jump_clips_landing", hit["at"], 40.0 if before else 25.0,
							"the jump from %s (seg %d %s, %.0f m) meets %s at %.1f m/s, %.1f m into a %.1f m flight" % [str(a3.snapped(Vector3.ONE * 0.1)), i, s["kind"] + (" " + String(s["chunk"]["id"]) if s.has("chunk") else " " + String(s.get("moment", ""))),
								float(s["d0"]), hit["what"], hit["v"], hit["along"], hit["span"]], {"d": snappedf(float(s["d0"]), 1.0), "seg": i, "along": snappedf(float(hit["along"]), 0.1), "span": snappedf(float(hit["span"]), 0.1)})
				t_arc += Time.get_ticks_msec() - ta
				# the segment's own pockets and flat runs
				if "stuck" in audits or "snag" in audits:
					var ts := Time.get_ticks_msec()
					au.findings = []
					au.counts = {}
					au.region = AABB()
					au.set_routes([(s["wps"] as Array) + ((segs[i + 1]["wps"] as Array).slice(0, 1))])
					p.kill_y = float(s.get("y_lo", 0.0)) - E.KILL_UNDER
					au.find_floors()
					au.link_floors()
					if "stuck" in audits:
						au.audit_stuck(sim, 12)
					if "snag" in audits:
						au.audit_snag(sim, 40)
					for f in au.findings:
						f["d"] = snappedf(float(s["d0"]), 1.0)
						f["seg"] = i
						all.findings.append(f)
					for a in au.counts:
						if au.counts[a] is Dictionary:
							for k in au.counts[a]:
								all._count(a, k, int(au.counts[a][k]))
						else:
							all.counts[a] = int(all.counts.get(a, 0)) + int(au.counts[a])
					t_static += Time.get_ticks_msec() - ts
			off += nw
		d += 120.0
	all.counts["arcs"] = arcs
	all.counts["segs"] = done.size()
	all.secs["arc"] = t_arc / 1000.0
	all.secs["static"] = t_static / 1000.0
	e.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	# the bot's runs
	if "run" in audits:
		for pol in policies:
			var tr := Time.get_ticks_msec()
			var res := await endless_run(sd, pol, all)
			all.secs["run_" + pol] = (Time.get_ticks_msec() - tr) / 1000.0
			all.counts["run_" + pol] = res
	return all.report()


func endless_run(sd: int, policy: String, all: ClipAudit) -> Dictionary:
	E.seed = sd
	E.headless = true
	var e: Node = E.new()
	add_child(e)
	var level: Level = e.get("level")
	var p := level.player
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(12)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.policy = policy
	bot.rng.seed = sd
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var au := ClipAudit.new(level, {}, "endless:%d" % sd, sd)
	au.watch_reset(p)
	var n := 0
	var run_s := 130.0
	var end := "time"
	while n < int(run_s * 120.0):
		n += 1
		p.tick(bot._step(p, e.get("wps"), st, 6), Sim.DT)
		await get_tree().process_frame
		au.watch(p)
		if bool(e.get("ended")):
			end = String(e.get("end_reason"))
			break
	au.watch_end("endless %s" % policy)
	var at := p.global_position
	var dist := float(e.get("best_d"))
	if end == "stall" or (end != "time" and policy == "ace"):
		au.add("run", "endless_" + end, at, 60.0 if end == "stall" else 30.0, "the %s bot's run ended (%s) at %.0f m after %.1f s" % [policy, end, dist, n / 120.0], {"d": snappedf(dist, 1.0)})
	for f in au.findings:
		if not f.has("d"):
			f["d"] = snappedf(float(e.call("progress_at", Vector3(f["pos"][0], f["pos"][1], f["pos"][2]))), 1.0)
		f["policy"] = policy
		all.findings.append(f)
	for a in au.counts:
		if au.counts[a] is Dictionary:
			for k in au.counts[a]:
				all._count(a, k, int(au.counts[a][k]))
	e.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	return {"end": end, "dist": snappedf(dist, 1.0), "secs": snappedf(n / 120.0, 0.1)}


## Endless's generator alone over many seeds: its own sweep (reach, floats, the line clear, the arc
## onto the next chunk) per segment, as the game streams it (bad segments are rebuilt, so this
## counts what's left after the rebuilds: what a player would meet).
func gen_faults(seeds: Array) -> Dictionary:
	var au := ClipAudit.new(Level.new(), {}, "endless_gen", 1)
	var t0 := Time.get_ticks_msec()
	var segs := 0
	var faulty := 0
	for sd in seeds:
		var g = Gen.new(int(sd))
		while g._dist < km * 1000.0:
			var s: Dictionary = g.next_segment()
			segs += 1
			if not (s["bad"] as Array).is_empty():
				faulty += 1
				var w: Array = s["wps"][0] if not (s["wps"] as Array).is_empty() else [0, 0, 0]
				au.add("gen", "seg_fault", Vector3(w[0], w[1], w[2]), 30.0, "seed %d seg %d (%s, %.0f m): %s" % [sd, s["i"], s["kind"], float(s["d0"]), "; ".join(s["bad"])],
					{"seed": sd, "d": snappedf(float(s["d0"]), 1.0)})
	au.counts["gen"] = {"seeds": seeds.size(), "segments": segs, "faulty": faulty}
	au.secs["gen"] = (Time.get_ticks_msec() - t0) / 1000.0
	au.level.free()
	return au.report()
