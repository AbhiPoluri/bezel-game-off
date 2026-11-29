extends Node
## City perf probe: load phases, then frame time and draw calls at points along r1.
##   godot --path . --resolution 1600x900 res://tests/perf_city.tscn -- --map=city_8148_gear
## Prints PERFLOAD (ms per phase) and PERF lines; with --headless only the load and a physics
## tick-rate probe (PERFPHYS: ms per physics tick with the player running r1's first leg).
func _ready() -> void:
	var map_name := "city_8148_gear"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
	var t0 := Time.get_ticks_usec()
	var mp := "res://data/maps/%s.json" % map_name
	# (the Studio cities are committed gzipped)
	var txt := FileAccess.get_file_as_string(mp) if FileAccess.file_exists(mp) \
			else FileAccess.get_file_as_bytes(mp + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var m = JSON.parse_string(txt)
	if "--nobatch" in OS.get_cmdline_user_args():
		m["batch"] = false
	var t1 := Time.get_ticks_usec()
	Menu.booted = true
	Level.pre_seen[String(m.get("story", ""))] = true
	var lv := MapBuilder.build(m)
	var t2 := Time.get_ticks_usec()
	add_child(lv)
	var t3 := Time.get_ticks_usec()
	await get_tree().process_frame
	var t4 := Time.get_ticks_usec()
	await get_tree().process_frame
	await get_tree().physics_frame
	var t5 := Time.get_ticks_usec()
	print("PERFLOAD %s parse %.0f ms  build %.0f ms  add %.0f ms  frame1 %.0f ms  frame2 %.0f ms  total %.0f ms  nodes %d" % [map_name,
		(t1 - t0) / 1000.0, (t2 - t1) / 1000.0, (t3 - t2) / 1000.0, (t4 - t3) / 1000.0, (t5 - t4) / 1000.0, (t5 - t0) / 1000.0,
		get_tree().get_node_count()])
	lv.player.manual = true
	if "--census" in OS.get_cmdline_user_args():
		var cen := {}
		for n in lv.find_children("*", "VisualInstance3D", true, false):
			var nm := String(n.name)
			var key := n.get_class() + ":" + nm.rstrip("0123456789_").left(14) + " <" + String(n.get_parent().name).rstrip("0123456789_").left(14)
			cen[key] = cen.get(key, 0) + 1
		var ks := cen.keys()
		ks.sort_custom(func(x, y): return cen[x] > cen[y])
		for k in ks.slice(0, 25):
			print("CENSUS %5d %s" % [cen[k], k])
		var shown := 0
		for n in lv.find_children("*", "MeshInstance3D", true, false):
			if String(n.get_parent().name).begins_with("@Node3D") and shown < 4:
				shown += 1
				var mi := n as MeshInstance3D
				print("SAMPLE mesh %s aabb %s  path %s  vis_end %.0f" % [mi.mesh.get_class() if mi.mesh else "-", mi.get_aabb().size, String(mi.get_path()).right(90), mi.visibility_range_end])
		get_tree().quit()
		return
	var rf := FileAccess.get_file_as_string("res://tests/%s_routes.json" % map_name)
	var r1: Array = (JSON.parse_string(rf) as Dictionary)["r1"]
	if DisplayServer.get_name() == "headless":
		# physics cost: the player dropped at spots and held there a few ticks
		var tp := Time.get_ticks_usec()
		var n := 0
		for i in range(0, r1.size(), maxi(1, r1.size() / 8)):
			var w: Array = r1[i]
			lv.player.reset_full(Vector3(w[0], w[1], w[2]), 0.0, 2)
			for k in 60:
				await get_tree().physics_frame
				n += 1
		print("PERFPHYS %s %.2f ms/tick over %d ticks" % [map_name, (Time.get_ticks_usec() - tp) / 1000.0 / n, n])
		get_tree().quit()
		return
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	RenderingServer.viewport_set_measure_render_time(get_viewport().get_viewport_rid(), true)
	if "--breakdown" in OS.get_cmdline_user_args():
		await _breakdown(lv, r1)
		get_tree().quit()
		return
	var tot := 0.0
	var cnt := 0
	for i in range(0, r1.size(), maxi(1, r1.size() / 8)):
		var w: Array = r1[i]
		var nx: Array = r1[mini(i + 3, r1.size() - 1)]
		var yaw := atan2(-(float(nx[0]) - float(w[0])), -(float(nx[2]) - float(w[2])))
		lv.player.reset_full(Vector3(w[0], w[1], w[2]), yaw, 2)
		for k in 20:
			await get_tree().process_frame
		var a := Time.get_ticks_usec()
		var worst := 0
		var last := a
		for k in 90:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			worst = maxi(worst, now - last)
			last = now
		var avg := (Time.get_ticks_usec() - a) / 90000.0
		var vr := get_viewport().get_viewport_rid()
		print("  cpu render %.2f ms  gpu %.2f ms  process %.2f ms  physics %.2f ms" % [RenderingServer.viewport_get_measured_render_time_cpu(vr) + RenderingServer.get_frame_setup_time_cpu(),
			RenderingServer.viewport_get_measured_render_time_gpu(vr), Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0, Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0])
		tot += avg
		cnt += 1
		print("PERF wp%03d avg %.1f ms (%.0f fps) worst %.1f ms  draws %d  objs %d  prims %dk  (shadow prims %dk)" % [i, avg, 1000.0 / avg, worst / 1000.0,
			Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME), Performance.get_monitor(Performance.RENDER_TOTAL_OBJECTS_IN_FRAME),
			Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME) / 1000,
			RenderingServer.viewport_get_render_info(vr, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME) / 1000])
	print("PERFAVG %s %.1f ms (%.0f fps)" % [map_name, tot / cnt, 1000.0 / (tot / cnt)])
	# Which scripts cost the most: stop each node type's processing in turn, re-time the last spot.
	var by := {}
	for n in lv.find_children("*", "", true, false):
		if n.get_script() != null and (n.is_processing() or n.is_physics_processing()):
			var k := String((n.get_script() as Script).resource_path.get_file())
			if not by.has(k):
				by[k] = []
			by[k].append(n)
	for k in by:
		for n in by[k]:
			n.process_mode = Node.PROCESS_MODE_DISABLED
		for i in 20:
			await get_tree().process_frame
		var a2 := Time.get_ticks_usec()
		for i in 90:
			await get_tree().process_frame
		print("PERFOFF %-24s x%-4d %.2f ms" % [k, (by[k] as Array).size(), (Time.get_ticks_usec() - a2) / 90000.0])
		for n in by[k]:
			n.process_mode = Node.PROCESS_MODE_INHERIT
	get_tree().quit()


## --breakdown: at three spots on r1, the frame's draws and primitives (main pass, shadow pass),
## then the same with each part of the level hidden in turn (and the sun's shadow, glow and the
## ink pass off): what each part costs.
func _breakdown(lv: Level, r1: Array) -> void:
	var vr := get_viewport().get_viewport_rid()
	var info := func() -> String:
		var t := RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE
		var s := RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW
		return "draws %4d prims %5dk | shadow draws %4d prims %5dk" % [
			RenderingServer.viewport_get_render_info(vr, t, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
			RenderingServer.viewport_get_render_info(vr, t, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME) / 1000,
			RenderingServer.viewport_get_render_info(vr, s, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
			RenderingServer.viewport_get_render_info(vr, s, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME) / 1000]
	var settle := func() -> float:
		for k in 10:
			await get_tree().process_frame
		var a := Time.get_ticks_usec()
		for k in 60:
			await get_tree().process_frame
		return (Time.get_ticks_usec() - a) / 60000.0
	# parts: the level's children, and each DimLayer's children grouped by name stem
	var parts := []
	for c in lv.get_children():
		if c is DimLayer:
			var groups := {}
			for g in c.get_children():
				if g is Node3D:
					var k := String(g.name).rstrip("0123456789_").left(12)
					if not groups.has(k):
						groups[k] = []
					groups[k].append(g)
			for k in groups:
				parts.append(["%s/%s x%d" % [c.name, k, groups[k].size()], groups[k]])
		elif c is Node3D and c != lv.player:
			parts.append([String(c.name).left(24), [c]])
	var sun: DirectionalLight3D = lv.get("_sun")
	var env: Environment = lv.get("_env")
	for i in [r1.size() / 4, r1.size() / 2, (r1.size() * 3) / 4]:
		var w: Array = r1[i]
		var nx: Array = r1[mini(i + 3, r1.size() - 1)]
		lv.player.reset_full(Vector3(w[0], w[1], w[2]), atan2(-(float(nx[0]) - float(w[0])), -(float(nx[2]) - float(w[2]))), 2)
		var base: float = await settle.call()
		print("BREAK wp%03d all  %.2f ms  %s" % [i, base, info.call()])
		for p in parts:
			var was := []
			for n in p[1]:
				was.append((n as Node3D).visible)
				(n as Node3D).visible = false
			var ms: float = await settle.call()
			print("BREAK   -%-34s %.2f ms  %s" % [p[0], ms, info.call()])
			for j in (p[1] as Array).size():
				(p[1][j] as Node3D).visible = was[j]
		if sun:
			sun.shadow_enabled = false
			print("BREAK   -%-34s %.2f ms  %s" % ["sun shadow", await settle.call(), info.call()])
			sun.shadow_enabled = true
		if env:
			env.glow_enabled = false
			print("BREAK   -%-34s %.2f ms  %s" % ["glow", await settle.call(), info.call()])
			env.glow_enabled = true
		var ink := lv.player.camera.find_children("*", "MeshInstance3D", false, false)
		for q in ink:
			(q as Node3D).visible = false
		print("BREAK   -%-34s %.2f ms  %s" % ["camera quads (ink)", await settle.call(), info.call()])
		for q in ink:
			(q as Node3D).visible = true
