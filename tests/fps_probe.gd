extends Node
## Frame-rate probe for a map (not a test). Windowed, vsync off, fixed cameras:
##   godot --path . --resolution 1600x900 res://tests/fps_probe.tscn -- --map=city_24 [--off=deco,backdrop,abyss,windows,shadows,decoshadow]
##   [--file=<map json>] [--set=dist=70,splits=2,pitch=-38,yaw=-40] (sun overrides) [--secs=3]
## Per view: 40 warm-up frames, then the mean frame time over 3 s, with draw calls, objects and
## primitives from RenderingServer.get_rendering_info. Prints "FPS <view> ..." lines.
const VIEWS := [  # name, eye position, yaw, pitch (qa/out/art_pass/shots.json)
	["01_spawn", Vector3(25.78, 30.75, 1.0), -108.2, -6.0],
	["02_mid_gear_row", Vector3(111.0, 17.7, 48.6), -90.0, -6.0],
	["03_mid_turn", Vector3(197.5, 12.7, 117.4), 130.0, -8.0],
	["07_overview_sw", Vector3(-30, 85, -30), -135.0, -26.0],
	["08_overview_ne", Vector3(270, 70, 270), 45.0, -20.0],
]

func _ready() -> void:
	var map_name := "city_24"
	var off: PackedStringArray = []
	var secs := 3.0
	var file := ""
	var hide: PackedStringArray = []  # node-name prefixes to hide (anywhere under the level)
	var sets: PackedStringArray = []  # sun overrides: dist=70, splits=2, pitch=-38, yaw=-40, blend=0
	var inks: PackedStringArray = []  # the finishing pass's uniforms: haze_reps=8,haze_mode=2 (shaders/post_ink)
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
		elif a.begins_with("--off="):
			off = a.substr(6).split(",")
		elif a.begins_with("--secs="):
			secs = float(a.substr(7))
		elif a.begins_with("--file="):
			file = a.substr(7)
		elif a.begins_with("--hide="):
			hide = a.substr(7).split(",")
		elif a.begins_with("--set="):
			sets = a.substr(6).split(",")
		elif a.begins_with("--ink="):
			inks.append_array(a.substr(6).split(","))  # (several --ink= add up)
	if OS.has_environment("PROBE_QUALITY"):  # (PROBE_QUALITY=high: no Auto stepping down mid-probe)
		Settings.set_value("video/quality", OS.get_environment("PROBE_QUALITY"))
	if OS.has_environment("PROBE_SHADOWS"):  # (PROBE_SHADOWS=off|low|high: Settings > Graphics > Shadows, the game's own path)
		Settings.set_value("video/shadows", OS.get_environment("PROBE_SHADOWS"))
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	var m = JSON.parse_string(FileAccess.get_file_as_string(file if file != "" else "res://data/maps/%s.json" % map_name))
	Menu.booted = true
	Level.pre_seen[String(m.get("story", ""))] = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	lv.player.manual = true
	if lv.hud:
		lv.hud.visible = false
	for kv in inks:
		var pr := kv.split("=")
		var ink_m: ShaderMaterial = lv.get("_ink_mat")
		if ink_m and pr.size() == 2:
			ink_m.set_shader_parameter(pr[0], int(pr[1]) if pr[1].is_valid_int() else float(pr[1]))
	await get_tree().create_timer(1.0).timeout
	if OS.has_environment("PROBE_DUMP"):
		var census := {}
		for g in lv.find_children("*", "GeometryInstance3D", true, false):
			var key := "%s/%s" % [g.get_parent().name, g.get_class()]
			census[key] = int(census.get(key, 0)) + 1
		for c in lv.get_children():
			print("CHILD %s %s %d" % [c.name, c.get_class(), c.find_children("*", "GeometryInstance3D", true, false).size()])
			for cc in c.get_children():
				if cc is Light3D:
					print("LIGHT %s %s shadow=%s" % [cc.name, cc.get_class(), (cc as Light3D).shadow_enabled])
		var pre := {}
		for c in lv.get_node("Common").get_children():
			var k2 := String(c.name).rstrip("0123456789_") + ":" + c.get_class()
			pre[k2] = int(pre.get(k2, 0)) + 1
		print("COMMON ", pre)
		for k in census:
			print("NODES %5d %s" % [census[k], k])
	if "arms" in off and lv.viewmodel:
		lv.viewmodel.visible = false
	var body := lv.player.get_node_or_null("Body")
	if body:
		for mi in body.find_children("*", "MeshInstance3D", true, false):
			if "bodyshadow" in off:
				(mi as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if "bodynpr" in off:
				for i in (mi as MeshInstance3D).mesh.get_surface_count():
					(mi as MeshInstance3D).set_surface_override_material(i, null)
			if "bodyink" in off:
				for i in (mi as MeshInstance3D).mesh.get_surface_count():
					var sm := (mi as MeshInstance3D).get_surface_override_material(i)
					if sm:
						sm.next_pass = null
	if "particles" in off:
		for g in lv.find_children("*", "CPUParticles3D", true, false):
			(g as Node3D).visible = false
			(g as CPUParticles3D).emitting = false
	for n in lv.find_children("*", "", true, false):
		for h in hide:
			if String(n.name).begins_with(h) and n is Node3D:
				(n as Node3D).visible = false
		if "deco" in off and n.name == "Dressing":
			(n as Node3D).visible = false
		if "backdrop" in off and n.name == "Backdrop":
			(n as Node3D).visible = false
		if "windows" in off and n is MeshInstance3D and String(n.name).begins_with("Windows"):
			(n as Node3D).visible = false
		if n == lv.sun():
			var sun := n as DirectionalLight3D
			if "shadows" in off:
				sun.shadow_enabled = false
			for kv in sets:
				var k := kv.get_slice("=", 0)
				var x := float(kv.get_slice("=", 1))
				match k:
					"dist": sun.directional_shadow_max_distance = x
					"splits": sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL if x == 1 else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS if x == 2 else DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
					"pitch": sun.rotation_degrees.x = x
					"yaw": sun.rotation_degrees.y = x
					"bias": sun.shadow_bias = x
					"nbias": sun.shadow_normal_bias = x
					"blur": sun.shadow_blur = x
					"emul": sun.light_energy *= x
			print("SUN mode=%d dist=%.0f rot=%s" % [sun.directional_shadow_mode, sun.directional_shadow_max_distance, sun.rotation_degrees])
		if "decoshadow" in off and n is GeometryInstance3D and String(n.name).begins_with("dress_"):
			(n as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if "abyss" in off and n is GeometryInstance3D:
			var sm := (n as GeometryInstance3D).material_override as ShaderMaterial
			if sm and sm.shader and sm.shader.resource_path.ends_with("world_surface_abyss.gdshader"):
				var keep := {}
				for u in sm.shader.get_shader_uniform_list():
					keep[u["name"]] = sm.get_shader_parameter(u["name"])
				sm.shader = preload("res://shaders/world_surface.gdshader")
				for k in keep:
					if keep[k] != null:
						sm.set_shader_parameter(k, keep[k])
	if OS.has_environment("PROBE_STDMAT"):  # (lit, opaque StandardMaterial3Ds in the level: the Mobile port's plain props)
		var seen := {}
		for g in lv.find_children("*", "GeometryInstance3D", true, false):
			var ms: Array = [(g as GeometryInstance3D).material_override]
			if g is MeshInstance3D and (g as MeshInstance3D).mesh:
				for i in (g as MeshInstance3D).mesh.get_surface_count():
					ms.append((g as MeshInstance3D).get_active_material(i))
			if g is MultiMeshInstance3D and (g as MultiMeshInstance3D).multimesh and (g as MultiMeshInstance3D).multimesh.mesh:
				var mm := (g as MultiMeshInstance3D).multimesh.mesh
				for i in mm.get_surface_count():
					ms.append(mm.surface_get_material(i))
			for mt in ms:
				if mt is BaseMaterial3D and (mt as BaseMaterial3D).shading_mode != BaseMaterial3D.SHADING_MODE_UNSHADED and (mt as BaseMaterial3D).transparency == BaseMaterial3D.TRANSPARENCY_DISABLED:
					var bm := mt as BaseMaterial3D
					var key := "%s %s met=%.2f rough=%.2f tex=%s emis=%s" % [String(g.get_path()).get_base_dir().get_file().rstrip("0123456789@_"), bm.albedo_color.to_html(false), bm.metallic, bm.roughness, bm.albedo_texture != null, bm.emission_enabled]
					seen[key] = int(seen.get(key, 0)) + 1
		for k in seen:
			print("STDMAT %4d %s" % [seen[k], k])
	if OS.has_environment("PROBE_VISIBLE"):
		var vis := {}
		for g in get_tree().root.find_children("*", "GeometryInstance3D", true, false):
			if (g as Node3D).is_visible_in_tree():
				var key := String(g.get_path()).get_base_dir().rstrip("0123456789@_") + " " + g.get_class()
				vis[key] = int(vis.get(key, 0)) + 1
		for k in vis:
			print("VISIBLE %4d %s" % [vis[k], k])
	# (the whole-game speed experiments, 2026-11-30: each a switch in --off)
	var root_vp := get_tree().root
	if "scale50" in off:
		root_vp.scaling_3d_scale = 0.5
	if "scale70" in off:
		root_vp.scaling_3d_scale = 0.7
	if "msaa" in off:
		root_vp.msaa_3d = Viewport.MSAA_DISABLED
	if "msaa2" in off:
		root_vp.msaa_3d = Viewport.MSAA_2X
	if "ink" in off and lv.get("_ink_quad"):
		(lv.get("_ink_quad") as Node3D).visible = false
		RenderMatch.sync(lv.get("_env"), lv.get("_ink_quad"))
	if ("inkcopy" in off or "inkcopyd" in off) and lv.get("_ink_quad"):
		# (speed work: the ink quad as a bare screen read, depth too with inkcopyd: what the copy costs alone)
		var sh := Shader.new()
		sh.code = "shader_type spatial;\nrender_mode unshaded, depth_test_disabled, depth_draw_never, cull_disabled, skip_vertex_transform;\nuniform sampler2D s : hint_screen_texture, filter_nearest;\n%s\nvoid vertex() { POSITION = vec4(VERTEX.xy, 0.0, 1.0); }\nvoid fragment() { ALBEDO = texture(s, SCREEN_UV).rgb%s; }\n" % [
			"uniform sampler2D d : hint_depth_texture, filter_nearest;" if "inkcopyd" in off else "",
			" + vec3(texture(d, SCREEN_UV).r * 1e-6)" if "inkcopyd" in off else ""]
		((lv.get("_ink_quad") as GeometryInstance3D).material_override as ShaderMaterial).shader = sh
	var env: Environment = lv.get("_env")
	if env:
		if "sky" in off:
			env.background_mode = Environment.BG_COLOR
			env.background_color = Color(0.03, 0.035, 0.05)
			env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		if "glow" in off:
			env.glow_enabled = false
		if "skyrad32" in off and env.sky:
			env.sky.radiance_size = Sky.RADIANCE_SIZE_32
		if "skyinc" in off and env.sky:
			env.sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL
		if "skyrefl" in off:
			env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
		if "fog" in off:
			env.fog_enabled = false
		if "glow0" in off:
			env.glow_intensity = 0.0
		if "glowadd" in off:
			env.glow_blend_mode = Environment.GLOW_BLEND_MODE_ADDITIVE
		if "glowscreen" in off:
			env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SCREEN
		if "envamb" in off:
			env.ambient_light_energy = 0.0
		if "nosun" in off and lv.sun():
			lv.sun().visible = false
		if "nolamps" in off:
			RenderingServer.global_shader_parameter_set("bz_lights_n", Vector4.ZERO)
	if "ambience" in off:
		for a in lv.find_children("*", "Ambience", true, false):
			(a as Node3D).visible = false
			a.process_mode = Node.PROCESS_MODE_DISABLED
	if "lamps0" in off:
		Ambience.max_lamps = 0
	if "lamps8" in off:
		Ambience.max_lamps = 8
	if "hands" in off:
		for v in get_tree().get_nodes_in_group(&"bz_vm_viewport"):
			(v as SubViewport).render_target_update_mode = SubViewport.UPDATE_DISABLED
	if "physics60" in off:
		Engine.physics_ticks_per_second = 60
	print("PROBE map=%s off=%s nodes=%d exposure=%.3f" % [map_name, ",".join(off), lv.find_children("*", "", true, false).size(), (lv.get("_env") as Environment).tonemap_exposure if lv.get("_env") else -1.0])
	var vp := get_viewport()
	RenderingServer.viewport_set_measure_render_time(vp.get_viewport_rid(), true)
	for v in VIEWS:
		lv.player.reset_full(v[1] - Vector3(0, 1.7, 0), deg_to_rad(v[2]), 0)
		lv.player.pitch = deg_to_rad(v[3])
		for i in 40:
			await get_tree().process_frame
		var n := 0
		var gpu := 0.0
		var cpu := 0.0
		var tproc := 0.0
		var tphys := 0.0
		var t := Time.get_ticks_usec()
		while Time.get_ticks_usec() - t < int(secs * 1e6):
			await get_tree().process_frame
			gpu += RenderingServer.viewport_get_measured_render_time_gpu(vp.get_viewport_rid())
			cpu += RenderingServer.viewport_get_measured_render_time_cpu(vp.get_viewport_rid())
			tproc += Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0
			tphys += Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0
			n += 1
		var dt := (Time.get_ticks_usec() - t) / 1000.0 / n
		print("FPS %-16s %6.1f fps %6.2f ms  gpu %5.2f ms  rcpu %5.2f ms  proc %5.2f ms  phys %5.2f ms  draws %5d  objects %5d  prims %8d" % [v[0], 1000.0 / dt, dt, gpu / n, cpu / n, tproc / n, tphys / n,
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME),
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_OBJECTS_IN_FRAME),
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME)])
		if OS.has_environment("PROBE_SHOTS"):
			vp.get_texture().get_image().save_png("%s/%s.png" % [OS.get_environment("PROBE_SHOTS"), v[0]])
	get_tree().quit()
