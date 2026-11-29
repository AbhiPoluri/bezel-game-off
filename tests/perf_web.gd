extends Node
## Web perf probe: a city in the browser build, frame time, draw calls and primitives at spots
## along r1 (not a test). Exported with the tests (see tools/web_perf.py) and started with
## index.html?scene=res://tests/perf_web.tscn&map=city_8393_gear ; prints PERFWEB lines to the
## console and leaves the summary in window.bezelPerf. Also runs on the desktop:
##   godot --path . --resolution 1280x720 res://tests/perf_web.tscn -- --map=city_8393_gear
func _ready() -> void:
	var map_name := "city_8148_gear"
	var opts := {}
	if OS.has_feature("web"):
		var q = JavaScriptBridge.eval("window.location.search", true)
		for kv in String(q if q != null else "").trim_prefix("?").split("&", false):
			var p := kv.split("=")
			opts[p[0]] = p[1].uri_decode() if p.size() > 1 else "1"
	for a in OS.get_cmdline_user_args():
		var p := a.trim_prefix("--").split("=")
		opts[p[0]] = p[1] if p.size() > 1 else "1"
	if opts.has("fetch"):  # fetch=<city>: load it as the game does (MapIO: packed, else fetched beside the page)
		var io := MapIO.new()
		add_child(io)
		var tf := Time.get_ticks_msec()
		var fm: Dictionary = await io.load_map(String(opts["fetch"]))
		_say("PERFWEB FETCH %s pieces %d routes %s in %d ms" % [opts["fetch"], (fm.get("pieces", []) as Array).size(), fm.has("routes") or fm.has("spawn"), Time.get_ticks_msec() - tf])
		if OS.has_feature("web"):
			JavaScriptBridge.eval("window.bezelPerf = 'fetch done'", true)
		else:
			get_tree().quit()
		return
	map_name = String(opts.get("map", map_name))
	var t0 := Time.get_ticks_usec()
	var m := {}
	var mp := "res://data/maps/%s.json" % map_name
	if FileAccess.file_exists(mp):
		m = JSON.parse_string(FileAccess.get_file_as_string(mp))
	elif FileAccess.file_exists(mp + ".gz"):
		m = JSON.parse_string(FileAccess.get_file_as_bytes(mp + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8())
	else:
		m = MapIO.MapPackDec.decode(FileAccess.get_file_as_bytes(MapIO.BZM_DIR + map_name + ".bzm"))
	Menu.booted = true
	MapBuilder.hide_faces = not opts.has("nohide")
	MapBuilder.ROOF_SOLID = not opts.has("noroof")  # (compare: the roof objects made solid 2026-11-22)
	Level.pre_seen[String(m.get("story", ""))] = true
	if opts.has("weather"):  # weather=rain|snow|clear|crisp: that weather in the city (before it's built)
		Weather.forced = String(opts["weather"])
	# a fixed quality level (Auto steps down as frames run long, so it measured whatever it had settled at):
	# quality=high|medium|low|lower|lowest|auto, high by default
	Settings.set_value("video/quality", String(opts.get("quality", "high")))
	for k in ["haze", "aa", "retina", "shadows", "glow", "post", "ambience"]:  # (Settings > Graphics: haze=low ...)
		if opts.has(k):
			var v = opts[k]
			Settings.set_value("video/" + k, v == "1" or v == "on" if k in ["glow", "post", "ambience"] else String(v))
	if opts.has("bare"):  # bare: no level at all, the browser's and engine's own frame (the floor)
		var c := Camera3D.new()
		add_child(c)
		var a0 := Time.get_ticks_usec()
		for i in 60:
			await get_tree().process_frame
		var a1 := Time.get_ticks_usec()
		var n0 := 0
		while Time.get_ticks_usec() - a1 < 4e6:
			await get_tree().process_frame
			n0 += 1
		var ms0 := (Time.get_ticks_usec() - a1) / 1000.0 / n0
		_say("PERFWEB AVG bare %.2f ms (%.0f fps)" % [ms0, 1000.0 / ms0])
		if OS.has_feature("web"):
			JavaScriptBridge.eval("window.bezelPerf = 'bare'", true)
		return
	var lv := MapBuilder.build(m)
	add_child(lv)
	lv.player.manual = true
	var load_ms := (Time.get_ticks_usec() - t0) / 1000.0
	# Switches for finding where the time goes (query or user args): noshadow, split2, shadowsize=N,
	# noglow, noink, msaa=0|2|4, nofog, scale=0.75, hide=Blocks,Windows,... (level children by name)
	var sun: DirectionalLight3D = lv.get("_sun")
	var env: Environment = lv.get("_env")
	if opts.has("noshadow"):
		sun.shadow_enabled = false
	if opts.has("split2"):
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	if opts.has("orth"):
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
	if opts.has("shadowsize"):
		RenderingServer.directional_shadow_atlas_set_size(int(opts["shadowsize"]), true)
	if opts.has("shadowdist"):
		sun.directional_shadow_max_distance = float(opts["shadowdist"])
	if opts.has("noglow"):
		env.glow_enabled = false
	if opts.has("nofog"):
		env.fog_enabled = false
	if opts.has("msaa"):
		get_viewport().msaa_3d = [Viewport.MSAA_DISABLED, Viewport.MSAA_DISABLED, Viewport.MSAA_2X, Viewport.MSAA_2X, Viewport.MSAA_4X][clampi(int(opts["msaa"]), 0, 4)]
	if opts.has("fxaa"):
		get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA
	if opts.has("vmmsaa"):  # the hands' own viewport (scripts/ui/viewmodel.gd, 4x)
		for v in get_tree().root.find_children("*", "SubViewport", true, false):
			(v as SubViewport).msaa_3d = [Viewport.MSAA_DISABLED, Viewport.MSAA_DISABLED, Viewport.MSAA_2X, Viewport.MSAA_2X, Viewport.MSAA_4X][clampi(int(opts["vmmsaa"]), 0, 4)]
	if opts.has("no3d"):  # no3d: the camera draws nothing (the sky and the screen passes still run)
		lv.player.camera.cull_mask = 0
	if opts.has("noui"):  # noui: every 2D layer and the hands' own viewport off
		for cl in get_tree().root.find_children("*", "CanvasLayer", true, false):
			(cl as CanvasLayer).visible = false
		for sv in get_tree().root.find_children("*", "SubViewport", true, false):
			(sv as SubViewport).render_target_update_mode = SubViewport.UPDATE_DISABLED
	if opts.has("nosky"):  # nosky: the environment's background a plain colour
		var we := lv.find_children("*", "WorldEnvironment", true, false)
		if not we.is_empty() and (we[0] as WorldEnvironment).environment:
			(we[0] as WorldEnvironment).environment.background_mode = Environment.BG_COLOR
	if opts.has("lamps"):  # lamps=N: the world shaders light with the nearest N lamps (16 in the game)
		Ambience.max_lamps = int(opts["lamps"])
	if opts.has("scale"):
		get_viewport().scaling_3d_scale = float(opts["scale"])
	if opts.has("noink"):
		for q in lv.player.camera.find_children("*", "MeshInstance3D", false, false):
			(q as Node3D).visible = false
	if opts.has("hide"):
		for nm in String(opts["hide"]).split(","):
			var n := lv.get_node_or_null(NodePath(nm))
			if n is Node3D:
				(n as Node3D).visible = false
	if opts.has("nomotes"):
		for c in lv.player.get_children():
			if c is CPUParticles3D:
				(c as CPUParticles3D).emitting = false
				(c as Node3D).visible = false
				c.process_mode = Node.PROCESS_MODE_DISABLED
	if opts.has("nophys"):
		lv.player.process_mode = Node.PROCESS_MODE_DISABLED
	if opts.has("census"):  # what the level is made of: per child, geometry nodes and triangles
		_say("PERFWEB CENSUS hidden faces/windows %s" % [lv.get_meta("hidden_faces", [])])
		for c in lv.get_children():
			var gs := c.find_children("*", "GeometryInstance3D", true, false)
			if c is GeometryInstance3D:
				gs.append(c)
			var tris := 0
			for g in gs:
				var mesh: Mesh = null
				var count := 1
				if g is MultiMeshInstance3D and (g as MultiMeshInstance3D).multimesh:
					mesh = (g as MultiMeshInstance3D).multimesh.mesh
					count = (g as MultiMeshInstance3D).multimesh.instance_count
				elif g is MeshInstance3D:
					mesh = (g as MeshInstance3D).mesh
				if mesh:
					for si in mesh.get_surface_count():
						var arr := mesh.surface_get_arrays(si)
						var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX] if arr[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
						tris += count * (idx.size() if idx.size() > 0 else (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array).size()) / 3
			_say("PERFWEB CENSUS %-30s %-22s geoms %5d  tris %8d" % [c.name, c.get_class(), gs.size(), tris])
	if opts.has("novsync"):  # (Settings turns vsync on; uncapped frames show the real cost on desktop)
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
		Engine.max_fps = 0
	if opts.has("early"):  # the first seconds after the load (the HiddenFaces job runs then): long frames
		var a0 := Time.get_ticks_usec()
		var l0 := a0
		var longs := []
		var nf := 0
		var job_end := -1.0
		var w0 := 0
		while Time.get_ticks_usec() - a0 < float(opts["early"]) * 1e6:
			await get_tree().process_frame
			var t1 := Time.get_ticks_usec()
			var d := t1 - l0
			l0 = t1
			nf += 1
			w0 = maxi(w0, d)
			if d > 20000:
				longs.append("%.1fs:%.0fms" % [(t1 - a0) / 1e6, d / 1000.0])
			if job_end < 0.0 and lv.has_meta("hidden_faces"):
				job_end = (t1 - a0) / 1e6
		_say("PERFWEB EARLY frames %d worst %.1f ms  hide job done at %.2f s  over 20 ms: %s" % [nf, w0 / 1000.0, job_end, " ".join(longs)])
	for i in 30:
		await get_tree().process_frame
	_say("PERFWEB %s load %.0f ms  adapter %s  %s  window %s  quality %s msaa %d scale %.2f" % [map_name, load_ms, RenderingServer.get_video_adapter_name(),
		RenderingServer.get_video_adapter_api_version(), get_viewport().get_visible_rect().size, Quality.level_name(), get_viewport().msaa_3d, get_viewport().scaling_3d_scale])
	var rp := "res://tests/%s_routes.json" % map_name
	if not FileAccess.file_exists(rp):
		rp = "res://data/bench/%s_routes.json" % map_name  # (the browser build: tools/web_perf.py)
	var r1: Array = (JSON.parse_string(FileAccess.get_file_as_string(rp)) as Dictionary)["r1"]
	opts_off = String(opts.get("off", ""))
	opts_procms = String(opts.get("procms", "0"))
	if opts.has("bot"):  # bot=r1,r2: the bot plays those routes in real time; every long frame is logged
		await _bot_play(lv, JSON.parse_string(FileAccess.get_file_as_string(rp)) as Dictionary, String(opts["bot"]).split(",", false), map_name)
		_say("PERFWEB DONE")
		if not OS.has_feature("web"):
			get_tree().quit()
		return
	var secs := float(opts.get("secs", "2"))
	var tot := 0.0
	var res := []
	var spots := int(opts.get("spots", "9"))
	for i in range(0, r1.size(), maxi(1, r1.size() / (spots - 1)) if spots > 1 else r1.size()):
		var w: Array = r1[i]
		var nx: Array = r1[mini(i + 3, r1.size() - 1)]
		lv.player.reset_full(Vector3(w[0], w[1], w[2]), atan2(-(float(nx[0]) - float(w[0])), -(float(nx[2]) - float(w[2]))), 2)
		for k in 30:
			await get_tree().process_frame
		if opts.has("shot") and not OS.has_feature("web"):
			# a still for comparing looks (with noink and nomotes, nothing on screen moves)
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s_wp%03d.png" % [opts["shot"], i])
		var a := Time.get_ticks_usec()
		var last := a
		var worst := 0
		var n := 0
		var phys := 0.0
		var proc := 0.0
		while Time.get_ticks_usec() - a < secs * 1e6:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxi(worst, now - last)
			last = now
			n += 1
			phys += Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS)
			proc += Performance.get_monitor(Performance.TIME_PROCESS)
		var avg := (last - a) / 1000.0 / n
		tot += avg
		var line := "PERFWEB wp%03d avg %.2f ms (%.0f fps) worst %.1f ms  draws %d  objs %d  prims %dk  process %.2f ms  physics %.2f ms" % [i, avg, 1000.0 / avg,
			worst / 1000.0, Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME), Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME),
			Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME) / 1000, proc / n * 1000.0, phys / n * 1000.0]
		_say(line)
		res.append(line)
	if opts.has("perfoff"):
		# which scripts cost the most: stop each script's nodes in turn at the last spot, re-time
		var by := {}
		for n in lv.find_children("*", "", true, false):
			if n.get_script() != null and (n.is_processing() or n.is_physics_processing()):
				var k := String((n.get_script() as Script).resource_path.get_file())
				if not by.has(k):
					by[k] = []
				by[k].append(n)
		var tm := func() -> float:
			for i in 20:
				await get_tree().process_frame
			var a2 := Time.get_ticks_usec()
			for i in 240:
				await get_tree().process_frame
			return (Time.get_ticks_usec() - a2) / 240000.0
		_say("PERFWEB OFF %-24s %.2f ms" % ["(none)", await tm.call()])
		for k in by:
			for n in by[k]:
				n.process_mode = Node.PROCESS_MODE_DISABLED
			_say("PERFWEB OFF %-24s x%-4d %.2f ms" % [k, (by[k] as Array).size(), await tm.call()])
			for n in by[k]:
				n.process_mode = Node.PROCESS_MODE_INHERIT
	var summary := "PERFWEB AVG %s %.2f ms (%.0f fps)  hidden faces/windows %s" % [map_name, tot / res.size(), 1000.0 / (tot / res.size()), lv.get_meta("hidden_faces", [])]
	_say(summary)
	if OS.has_feature("web"):
		JavaScriptBridge.eval("window.bezelPerf = %s" % JSON.stringify(res + [summary]), true)
	_say("PERFWEB DONE")
	if not OS.has_feature("web"):
		Client.quit_clean()  # (the way the game quits: the Windows client crashed quitting straight out of a level)


func _say(s: String) -> void:
	print(s)
	# (--out=<file>: each line written and flushed as it comes; the Windows client's log lost the
	# buffered prints when the game didn't close cleanly)
	if _out_path == "":
		for a in OS.get_cmdline_user_args():
			if a.begins_with("--out="):
				_out_path = a.substr(6)
		if _out_path == "":
			_out_path = "-"
	if _out_path != "-":
		var f := FileAccess.open(_out_path, FileAccess.READ_WRITE if FileAccess.file_exists(_out_path) else FileAccess.WRITE)
		if f:
			f.seek_end()
			f.store_line(s)
			f.close()


var _out_path := ""


## Frames over LONG_MS during play, with what was going on (the game's hitches: the bot plays the
## route as a player would, in real time, after the loading screen's warm-up).
const LONG_MS := 25.0


class FrameLog extends Node:
	var lv: Level
	var t0 := 0
	var last := 0
	var on := false
	var frames := 0
	var longs: Array[String] = []
	var sum_ms := 0.0
	var worst := 0.0
	var hist := {">25": 0, ">50": 0, ">100": 0}
	var steps := 0  ## physics steps since the last drawn frame
	var objs := 0

	var ph0 := 0  ## this frame's phases (us): first physics step, process start, draw start, draw end
	var pr0 := 0
	var dr0 := 0
	var dr1 := 0
	var split := ""  ## the last finished frame's split
	var proc_ms := 0.0  ## (opt procms=N) log every frame whose process phase is over N ms
	var procs: Array[String] = []

	func _ready() -> void:
		get_tree().physics_frame.connect(func() -> void:
			if steps == 0:
				ph0 = Time.get_ticks_usec()
			steps += 1)
		get_tree().process_frame.connect(func() -> void: pr0 = Time.get_ticks_usec())
		RenderingServer.frame_pre_draw.connect(func() -> void: dr0 = Time.get_ticks_usec())
		RenderingServer.frame_post_draw.connect(func() -> void:
			dr1 = Time.get_ticks_usec()
			split = "phys %.1f  proc %.1f  draw %.1f  pre %.1f" % [(pr0 - ph0) / 1000.0 if ph0 > 0 and pr0 > ph0 else 0.0, (dr0 - pr0) / 1000.0, (dr1 - dr0) / 1000.0, (ph0 - last) / 1000.0 if ph0 > last else 0.0]
			if on and proc_ms > 0.0 and (dr0 - pr0) / 1000.0 > proc_ms:
				procs.append("%.2fs proc %.1f ms  tip %s" % [(dr1 - t0) / 1e6, (dr0 - pr0) / 1000.0, lv.get("_tip_key") if "_tip_key" in lv else "?"]))

	func _process(_dt: float) -> void:
		var now := Time.get_ticks_usec()
		var ms := (now - last) / 1000.0
		last = now
		var st := steps
		steps = 0
		var ob := int(Performance.get_monitor(Performance.OBJECT_COUNT))
		var dob := ob - objs
		objs = ob
		if not on:
			return
		frames += 1
		sum_ms += ms
		worst = maxf(worst, ms)
		if ms > 25.0:
			hist[">25"] += 1
		if ms > 50.0:
			hist[">50"] += 1
		if ms > 100.0:
			hist[">100"] += 1
		if ms > LONG_MS:
			var p := lv.player
			longs.append("%.2fs %.0fms gear %d spd %.1f st %d tech %s draws %d  process %.1f physics %.1f ms  steps %d  new objs %d  pos %s  [prev frame %s]" % [(now - t0) / 1e6, ms, Dims.dim(), p.hspeed, p.move_state,
				p.last_tech, Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME), Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0,
				Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0, st, dob, p.global_position.snappedf(0.1), split])


var opts_off := ""
var opts_procms := "0"


func _bot_play(lv: Level, routes: Dictionary, names: PackedStringArray, map_name: String) -> void:
	var ld := get_node_or_null(^"/root/Loading")
	var w0 := Time.get_ticks_msec()
	# the game lifts the loading screen once the warm-up is done (Level._warm_shaders -> finish())
	while ld and int(ld.get("finished_ms")) == 0 and Time.get_ticks_msec() - w0 < 30000:
		await get_tree().process_frame
	_say("PERFWEB BOT warm-up done %.2f s after the level was added" % [(Time.get_ticks_msec() - w0) / 1000.0])
	var sim := Sim.new(get_tree()).use_player(lv.player)
	await sim.settle(20)
	var bot := RouteBot.new(lv, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	var off := String(opts_off)
	if off != "":  # off=hud.gd,viewmodel.gd: those scripts' nodes stop processing (which one costs the hitch)
		for n in get_tree().root.find_children("*", "", true, false):
			if n.get_script() != null and off.split(",").has(String((n.get_script() as Script).resource_path.get_file())):
				n.process_mode = Node.PROCESS_MODE_DISABLED
				_say("PERFWEB BOT off %s" % n.get_path())
	var fl := FrameLog.new()
	fl.lv = lv
	fl.proc_ms = float(opts_procms)
	add_child(fl)
	for r in names:
		if not routes.has(r):
			continue
		fl.longs.clear()
		fl.frames = 0
		fl.sum_ms = 0.0
		fl.worst = 0.0
		fl.hist = {">25": 0, ">50": 0, ">100": 0}
		fl.t0 = Time.get_ticks_usec()
		fl.last = fl.t0
		fl.on = true
		var res: Dictionary = await bot.run_frames(routes[r])
		fl.on = false
		var wall := (Time.get_ticks_usec() - fl.t0) / 1e6
		var playing := 0
		for a in get_node(^"/root/Music").find_children("*", "AudioStreamPlayer", true, false):
			playing += int((a as AudioStreamPlayer).playing)
		_say("PERFWEB BOT music players playing: %d" % playing)
		_say("PERFWEB BOT %s %s %s game %.1f s wall %.1f s  frames %d avg %.2f ms worst %.0f ms  long %s" % [map_name, r, "DONE" if res["done"] else "----",
			res["secs"], wall, fl.frames, fl.sum_ms / maxf(1.0, fl.frames), fl.worst, fl.hist])
		for l in fl.longs:
			_say("PERFWEB LONG %s %s" % [r, l])
		for l in fl.procs:
			_say("PERFWEB PROC %s %s" % [r, l])
		fl.procs.clear()
	if OS.has_feature("web"):
		JavaScriptBridge.eval("window.bezelPerf = 'bot done'", true)
