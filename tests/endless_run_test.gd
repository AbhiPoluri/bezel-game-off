extends Node
## Endless, played: the route bot (tests/lib/route_bot.gd, the ace) runs the streamed course one
## physics frame a tick (so each segment's colliders exist as they would in play) for RUN_S
## seconds or until the run ends, on several seeds. Reports the distance, the stage, how and where
## a run ended, the segments built and freed, the time each segment's nodes took, and the frame
## time (headless: physics and script, no drawing).
##   godot --headless --path . res://tests/test_main.tscn -- --test=endless_run
##   env: ENDLESS_SEEDS=1,2  RUN_S=150  POLICY=ace|sloppy  REDLINE=1  ENDLESS_MOMENT=gap
##   (with --fixed-fps 120 it runs ~10x faster than real time; its frame times are then meaningless)
##   TRACE_Z=<z>: the runner every 25 ms within 14 m of that z (a jump, a landing)

const E := preload("res://scripts/modes/endless.gd")
var t := T.new("endless_run")


func _ready() -> void:
	Boards.api = ""
	var seeds := (OS.get_environment("ENDLESS_SEEDS") if OS.has_environment("ENDLESS_SEEDS") else "7,20261124").split(",")
	var run_s := float(OS.get_environment("RUN_S")) if OS.has_environment("RUN_S") else 130.0
	var policy := OS.get_environment("POLICY") if OS.has_environment("POLICY") else "ace"
	# (ENDLESS_MOMENT=gap: every seam a direct join where one fits: the chunk-to-chunk jumps, proven)
	E.Gen.only_moment = OS.get_environment("ENDLESS_MOMENT") if OS.has_environment("ENDLESS_MOMENT") else ""
	var all_ok := true
	var reached := []
	for sd in seeds:
		var r: Dictionary = await _run(int(sd), run_s, policy, OS.get_environment("REDLINE") == "1")
		reached.append(r)
		print("RUN seed %s: %s at %.0f m (stage %d) after %.1f s; %d segs built, %d live at the end; seg build mean %.1f ms worst %.1f ms; frame mean %.2f ms p99 %.2f ms worst %.2f ms; min speed after 10 s %.1f m/s, time under 11 m/s %.1f s"
			% [sd, r["end"], r["dist"], r["stage"], r["secs"], r["built"], r["live"], r["seg_mean"], r["seg_worst"], r["f_mean"], r["f_p99"], r["f_worst"], r["vmin"], r["under"]])
		if r["end"] != "time":
			print("   ended at %s, last waypoint %d of %d %s" % [r["pos"], r["wp"], r["of"], r["near"]])
	if OS.get_environment("REDLINE") == "1":
		for r in reached:
			print("REDLINE seed %d: %s at %.0f m, meter low %.2f, %.1f s draining" % [r["seed"], r["end"], r["dist"], r["m_low"], r["m_drain"]])
			t.check("seed %d: the ace keeps Redline or bust going %d s" % [r["seed"], int(run_s)], r["end"] == "time", "%s at %.0f m" % [r["end"], r["dist"]])
		# a bad line: stop dead, or jog (9 m/s), 25 s in
		for mode in ["stop", "jog", "slow"]:
			var r2: Dictionary = await _run(int(seeds[0]), 60.0, "ace", true, mode)
			# (from the first moment under the line after 25 s: a held-back runner slows over ~2 s, and
			# the city chunks' drops and slides lift them over the line again now and then)
			var after := float(r2["secs"]) - maxf(25.0, float(r2["t_under"]))
			print("REDLINE %s at 25 s: %s %.1f s after first under the line at %.1f s (meter %.2f, %.1f s draining)" % [mode, r2["end"], after, r2["t_under"], r2["m_low"], r2["m_drain"]])
			t.check("redline: a runner who %s busts within a few seconds" % {"stop": "stops dead", "jog": "jogs at 9 m/s", "slow": "runs at 11 m/s"}[mode],
				(r2["end"] == "redline" or (mode != "stop" and r2["end"] == "fell" and (mode == "slow" or float(r2["m_low"]) <= 0.1))) and after > 1.0 and after < 7.0,
				"%s after %.1f s, meter %.2f" % [r2["end"], after, r2["m_low"]])
			# (version 3: a 9 m/s jog meets a seam's one jump between two districts sooner than a runway,
			# so it may fall short with its meter all but dry: a bust either way)
	if policy == "ace" and OS.get_environment("REDLINE") != "1":
		for r in reached:
			t.check("seed %d: the ace runs %d s of Endless" % [r["seed"], int(run_s)], r["end"] == "time", "%s at %.0f m" % [r["end"], r["dist"]])
			t.check("seed %d: past stage 1 in that time" % r["seed"], int(r["stage"]) >= 2, "stage %d, %.0f m" % [r["stage"], r["dist"]])
			t.check("seed %d: what's behind is freed" % r["seed"], int(r["live"]) <= 8, "%d live" % r["live"])
			t.check("seed %d: every build step (a seam, a fifth of a chunk) under 25 ms" % r["seed"], float(r["seg_worst"]) < 25.0, "%.1f ms" % r["seg_worst"])
	t.finish(get_tree())


func _run(sd: int, run_s: float, policy: String, red: bool, bad := "") -> Dictionary:
	E.seed = sd
	E.daily = false
	E.redline = red
	E.headless = true
	var e: Node = E.new()
	add_child(e)
	var level: Level = e.get("level")
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(12)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.policy = policy
	bot.rng.seed = sd
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var p := level.player
	var n := 0
	var times := []
	var vmin := INF
	var under := 0.0
	var built := 0
	var m_low := 1.0
	var m_drain := 0.0
	var t_under := -1.0
	var end := "time"
	while n < int(run_s * 120.0):
		n += 1
		var f0 := Time.get_ticks_usec()
		var inp: PlayerInput = bot._step(p, e.get("wps"), st, 6)
		if bad != "" and n > 25 * 120:
			if bad == "stop":
				inp = PlayerInput.new()
			elif bad == "jog":
				p.speed_limit = 9.0
			elif bad == "slow":
				p.speed_limit = 11.0
		p.tick(inp, Sim.DT)
		var mt = e.get("meter")
		if mt and bad != "" and OS.get_environment("DUMP") == "1" and n > 24 * 120 and n % 30 == 0:
			print("   %s t %.2f hs %.1f meter %.2f grace %.2f draining %s line %.1f st %d fl %s y %.1f" % [bad, n / 120.0, p.hspeed, float(mt.value), float(mt.grace), mt.draining, float(mt.line), int(p.move_state), p.on_floor, p.global_position.y])
		if mt and t_under < 0.0 and n > 25 * 120 and p.hspeed < float(mt.line):
			t_under = n / 120.0
		if mt:
			m_low = minf(m_low, float(mt.value))
			if bool(mt.draining):
				m_drain += Sim.DT
		var nsegs := 0
		for s in e.get("segs"):
			if s.has("root") or s.has("freed"):
				nsegs += 1
		built = nsegs
		await get_tree().physics_frame
		times.append((Time.get_ticks_usec() - f0) / 1000.0)
		if times[-1] > 30.0:
			var fw: Array = e.get("_frame_what")
			var pr2: Array = e.get("prof")
			print("   SLOW tick %.1f ms at %.1f s (%.0f m): last step %s, last work %s" % [times[-1], n / 120.0, float(e.get("best_d")), fw[-1] if not fw.is_empty() else "-", pr2.slice(maxi(0, pr2.size() - 3))])
		if n > 1200 and p.on_floor:
			vmin = minf(vmin, p.hspeed)
		if OS.has_environment("TRACE_Z"):
			var tz := float(OS.get_environment("TRACE_Z"))
			if absf(p.global_position.z - tz) < 14.0 and n % 3 == 0:
				print("   TRACE t %.2f pos %s vy %.2f hs %.1f dim %d st %d fl %s" % [n / 120.0, p.global_position.snapped(Vector3.ONE * 0.01), p.velocity.y, p.hspeed, Dims.dim(), int(p.move_state), p.on_floor])
		if n > 1200 and p.hspeed < 11.0:
			under += Sim.DT
		if bool(e.get("ended")):
			end = String(e.get("end_reason"))
			break
	if end != "time" and OS.get_environment("DUMP") == "1":
		var tr: Array = st["trace"]
		for smp in tr.slice(maxi(0, tr.size() - int(OS.get_environment("DUMP_N") if OS.has_environment("DUMP_N") else "18"))):
			print("   t %.2f pos %.1f %.1f %.1f hs %.1f vy %.1f dim %d st %d fl %s %s" % [smp["t"], smp["x"], smp["y"], smp["z"], smp["hs"], smp["vy"], smp["dim"], smp["st"], smp["fl"], smp["tech"]])
		var wl0: Array = e.get("wps")
		var wi: int = st["i"]
		for k in range(maxi(0, wi - 4), mini(wl0.size(), wi + 3)):
			print("   wp %d %s" % [k, wl0[k]])
		for s in e.get("segs"):
			if float(s["d0"]) <= float(e.get("best_d")) and float(s["d1"]) >= float(e.get("best_d")):
				print("   in seg %d (%s%s) d %.0f..%.0f" % [s["i"], s["kind"], (" " + String(s["chunk"]["id"])) if s.has("chunk") else (" " + String(s.get("moment", ""))), s["d0"], s["d1"]])
			for g in s["gaps"]:
				if absf(float(g["at"]) - float(e.get("best_d"))) < 40.0:
					print("   gap ", g)
			for h in s["hosts"]:
				if absf(float(h["d0"]) - float(e.get("best_d"))) < 40.0:
					print("   host ", h)
	var live := 0
	for s in e.get("segs"):
		if s.has("root"):
			live += 1
	var seg_ms: Array = e.get("_frame_ms")
	print("   build step ms ", seg_ms.map(func(x): return snappedf(x, 0.1)))
	var what: Array = e.get("_frame_what")
	var order := range(seg_ms.size())
	order.sort_custom(func(a, b): return float(seg_ms[a]) > float(seg_ms[b]))
	var pr: Array = e.get("prof")
	var pw := {}
	for x in pr:
		pw[x[0]] = maxf(float(pw.get(x[0], 0.0)), float(x[1]))
	print("   other streaming work, worst ms: ", pw)
	print("   worst steps ", order.slice(0, 4).map(func(k): return "%s %.1f ms" % [what[k] if k < what.size() else "?", float(seg_ms[k])]))
	var sorted := times.duplicate()
	sorted.sort()
	var wpi: int = st["i"]
	var wl: Array = e.get("wps")
	var r := {"seed": sd, "end": end, "dist": float(e.get("best_d")), "stage": int(e.call("stage")), "secs": n / 120.0,
		"built": built, "live": live, "seg_mean": _mean(seg_ms), "seg_worst": seg_ms.max() if not seg_ms.is_empty() else 0.0,
		"f_mean": _mean(times), "f_p99": sorted[int(sorted.size() * 0.99)] if not sorted.is_empty() else 0.0,
		"f_worst": sorted[-1] if not sorted.is_empty() else 0.0, "vmin": vmin, "under": under,
		"pos": str(p.global_position.snapped(Vector3.ONE * 0.1)), "wp": wpi, "of": wl.size(),
		"near": str(wl[mini(wpi, wl.size() - 1)]) if not wl.is_empty() else "", "m_low": m_low, "m_drain": m_drain, "t_under": t_under}
	e.queue_free()
	await get_tree().process_frame
	return r


func _mean(a: Array) -> float:
	if a.is_empty():
		return 0.0
	var s := 0.0
	for v in a:
		s += float(v)
	return s / a.size()
