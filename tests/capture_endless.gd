extends Node
## Endless, windowed (not a test): the route bot runs the streamed course in the real game (HUD,
## look, weather off), frames saved every --every frames, and the real frame time measured, worst
## frames by when a segment was built. With --stop=S the bot lets go at S s, so the run stalls and
## the results come up (captured too). Nothing's saved: bests and boards go to scratch files.
##   godot --path . --resolution 1280x720 res://tests/capture_endless.tscn [-- --secs=40 --every=30 --seed=7 --redline --stop=30 --out=<dir>]
## --aerials=S,S,... also takes a shot from high behind and above the runner at those seconds (a
## chained stretch from the air: the side options round the line), a<frame>.png.
## --city=N runs city N's own line instead (the same bot, frames and aerials): the look to compare
## (its frame times printed too, the control for Endless's).
## --seams=K: for the first K seams (each seam between two chunks), a first-person frame 4 m into the
## seam (s<i>_<moment>_fp.png) and an aerial 25 m before it (s<i>_<moment>_air.png): the same seams
## whatever the timing, so before and after line up.

const E := preload("res://scripts/modes/endless.gd")
const Store := preload("res://scripts/modes/endless_store.gd")


func _ready() -> void:
	var out := "res://qa/out/endless/frames"
	var secs := 40.0
	var every := 30
	var sd := 7
	var red := false
	var stop := -1.0
	var shots: Array = []
	var nohud := false
	var aerials: Array = []
	var city := ""
	var seams := 0
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--secs="):
			secs = float(a.substr(7))
		elif a.begins_with("--every="):
			every = int(a.substr(8))
		elif a.begins_with("--seed="):
			sd = int(a.substr(7))
		elif a == "--redline":
			red = true
		elif a.begins_with("--stop="):
			stop = float(a.substr(7))
		elif a == "--nohud":
			nohud = true
		elif a.begins_with("--seams="):
			seams = int(a.substr(8))
		elif a.begins_with("--city="):
			city = a.substr(7)
		elif a.begins_with("--aerials="):
			aerials = Array(a.substr(10).split(",")).map(func(x): return float(x))
		elif a.begins_with("--shots="):
			shots = Array(a.substr(8).split(",")).map(func(x): return float(x))
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	Store.file = "user://capture_endless_%d.json" % OS.get_process_id()
	Store.streak_file = "user://capture_endless_streak_%d.json" % OS.get_process_id()
	Menu.booted = true
	E.seed = sd
	E.redline = red
	E.daily = false
	E.headless = false
	if city != "":
		await _city(city, out, secs, every, aerials)
		return
	var e: Node = E.new()
	add_child(e)
	var level: Level = e.get("level")
	if nohud and e.get("hud"):
		(e.get("hud") as CanvasItem).visible = false  # (a frame for the mockups: Endless's own HUD off)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(30)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var p := level.player
	var n := 0
	var frames := []  ## [ms, segs built so far]
	var last_us := Time.get_ticks_usec()
	var saved := 0
	var ended_at := -1
	var seam_done := {}  # "<i>fp" / "<i>air" -> true
	while n < int(secs * 120.0):
		n += 1
		var inp: PlayerInput = bot._step(p, e.get("wps"), st, 6)
		if stop > 0.0 and n > int(stop * 120.0):
			inp = PlayerInput.new()
		if not bool(e.get("ended")):
			p.tick(inp, Sim.DT)
		elif ended_at < 0:
			ended_at = n
		await get_tree().physics_frame
		if n % 2 == 0:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			var fw: Array = e.get("_frame_what")
			frames.append([(now - last_us) / 1000.0, (e.get("_frame_ms") as Array).size(), fw[-1] if not fw.is_empty() else "", float(e.get("best_d"))])
			var pr: Array = e.get("prof")
			if (now - last_us) / 1000.0 > 35.0:
				print("SLOW frame %.1f ms at %.1f s (%.0f m, tech %s, rank %s): built %d segs; streaming work %s; dim %d; process %.1f ms physics %.1f ms, draws %d, objects %d, nodes %d, speed %.1f" % [(now - last_us) / 1000.0, n / 120.0, float(e.get("best_d")), p.last_tech, level.stats.style_rank(),
					(e.get("_frame_ms") as Array).size(), pr.slice(maxi(0, pr.size() - 4)), Dims.dim(),
					Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0, Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0,
					int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)), int(Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME)),
					int(Performance.get_monitor(Performance.OBJECT_NODE_COUNT)), p.hspeed])
			last_us = now
		var shoot := (every > 0 and n % every == 0) or shots.any(func(s): return int(s * 120.0) == n)
		if shoot:
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/f%05d.png" % [out, n])
			saved += 1
			last_us = Time.get_ticks_usec()  # (a save isn't a frame)
		if aerials.any(func(s): return int(s * 120.0) == n):
			await _aerial(p, "%s/a%05d.png" % [out, n], e.get("hud"))
			last_us = Time.get_ticks_usec()
		if seams > 0:
			var bd := float(e.get("best_d"))
			var k := 0
			for sg in e.get("segs"):
				if String(sg["kind"]) != "seam" or int(sg["i"]) == 0:
					continue
				k += 1
				if k > seams:
					break
				var tag := "s%02d_%s" % [int(sg["i"]), String(sg.get("moment", ""))]
				if not seam_done.has(tag + "air") and bd >= float(sg["d0"]) - 25.0 and bd < float(sg["d0"]):
					seam_done[tag + "air"] = true
					await _aerial(p, "%s/%s_air.png" % [out, tag], e.get("hud"))
					print("SEAM SHOT %s air at %.0f m (seam %.0f..%.0f m)" % [tag, bd, float(sg["d0"]), float(sg["d1"])])
					last_us = Time.get_ticks_usec()
				if not seam_done.has(tag + "fp") and bd >= float(sg["d0"]) + 4.0 and bd < float(sg["d1"]):
					seam_done[tag + "fp"] = true
					await RenderingServer.frame_post_draw
					get_viewport().get_texture().get_image().save_png("%s/%s_fp.png" % [out, tag])
					print("SEAM SHOT %s fp at %.0f m" % [tag, bd])
					last_us = Time.get_ticks_usec()
		if ended_at > 0 and n - ended_at > 720:
			break
	# frame times (the first second is the start's loading)
	var ms := frames.slice(60).map(func(f): return float(f[0]))
	var sorted := ms.duplicate()
	sorted.sort()
	var mean := 0.0
	for v in ms:
		mean += v
	mean /= maxf(ms.size(), 1)
	var at_build := 0.0
	var builds := []  # [ms, what, m] the frames a build step ran in, and the frame after it
	for i in range(61, frames.size()):
		if int(frames[i][1]) != int(frames[i - 1][1]):
			at_build = maxf(at_build, float(frames[i][0]))
			builds.append([float(frames[i][0]), String(frames[i][2]), float(frames[i][3]), float(frames[mini(i + 1, frames.size() - 1)][0])])
	builds.sort_custom(func(a, b): return float(a[0]) > float(b[0]))
	for b in builds.slice(0, 6):
		print("BUILD FRAME %.1f ms (next %.1f ms) at %.0f m: %s" % [b[0], b[3], b[2], b[1]])
	var worst_any := []
	for i in range(61, frames.size()):
		worst_any.append([float(frames[i][0]), i])
	worst_any.sort_custom(func(a, b): return float(a[0]) > float(b[0]))
	for w in worst_any.slice(0, 4):
		var i: int = w[1]
		print("WORST FRAME %.1f ms at %.0f m: steps built so far %d, last %s" % [w[0], float(frames[i][3]), int(frames[i][1]), frames[i][2]])
	print("CAPTURE endless seed %d: %.0f m, %s, %d frames saved; frame mean %.2f ms, p95 %.2f, p99 %.2f, worst %.2f; worst at a segment build %.2f ms; seg builds %s"
		% [sd, float(e.get("best_d")), e.get("end_reason") if bool(e.get("ended")) else "running", saved, mean,
		sorted[int(sorted.size() * 0.95)], sorted[int(sorted.size() * 0.99)], sorted[-1], at_build,
		(e.get("_frame_ms") as Array).map(func(x): return snappedf(x, 0.1))])
	for f in [Store.file, Store.streak_file]:
		if FileAccess.file_exists(f):
			DirAccess.remove_absolute(f)
	get_tree().quit()


## A shot from 70 m up and 55 m behind the runner, looking down the course (the HUD hidden for it).
func _aerial(p: Node3D, path: String, ehud) -> void:
	var prev := get_viewport().get_camera_3d()
	var cam := Camera3D.new()
	cam.far = 1500.0
	cam.fov = 70.0
	add_child(cam)
	cam.global_position = p.global_position + Vector3(20.0, 70.0, 55.0)
	cam.look_at(p.global_position + Vector3(0.0, 0.0, -90.0))
	cam.current = true
	var huds := get_tree().root.find_children("*", "CanvasLayer", true, false)
	var shown := []
	for h in huds:
		if (h as CanvasLayer).visible:
			shown.append(h)
			(h as CanvasLayer).visible = false
	for k in 3:
		await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(path)
	for h in shown:
		(h as CanvasLayer).visible = true
	cam.current = false
	if prev:
		prev.current = true
	cam.queue_free()


## A city's own line, for comparison (--city=N).
func _city(city: String, out: String, secs: float, every: int, aerials: Array) -> void:
	var name := "city_%s_gear" % city
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	var level := MapBuilder.build(JSON.parse_string(mtext))
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(40)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.probe = false
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}
	var p := level.player
	var ms: Array = []
	var last_us := Time.get_ticks_usec()
	for n in range(1, int(secs * 120.0)):
		p.tick(bot._step(p, routes["r1"], st, 6), Sim.DT)
		await get_tree().physics_frame
		if n % 2 == 0:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			if n > 120:
				ms.append((now - last_us) / 1000.0)
				if (now - last_us) / 1000.0 > 40.0:
					print("SLOW frame %.1f ms at %.1f s (city)" % [(now - last_us) / 1000.0, n / 120.0])
			last_us = now
		if every > 0 and n % every == 0:
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/f%05d.png" % [out, n])
		if aerials.any(func(s): return int(s * 120.0) == n):
			await _aerial(p, "%s/a%05d.png" % [out, n], null)
		if every > 0 and n % every == 0 or aerials.any(func(s): return int(s * 120.0) == n):
			last_us = Time.get_ticks_usec()
		if not level.running and n > 600:
			break
	var sorted := ms.duplicate()
	sorted.sort()
	var mean := 0.0
	for v in ms:
		mean += v
	if not ms.is_empty():
		print("CAPTURE city %s: frame mean %.2f ms, p95 %.2f, p99 %.2f, worst %.2f, frames over 35 ms %d" % [city, mean / ms.size(),
			sorted[int(sorted.size() * 0.95)], sorted[int(sorted.size() * 0.99)], sorted[-1], ms.filter(func(v): return v > 35.0).size()])
	get_tree().quit()
