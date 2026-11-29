extends Node
## Screenshots of cosmetics in first person (not a test): gloves and a watch on, the hands at rest,
## then every Nth frame of the inspect (the hand comes up and turns: palm, then back). Nothing's
## saved (the equipment is set in memory only).
##   godot --path . --resolution 1280x720 --fixed-fps 30 res://tests/capture_cosmetics.tscn [-- --glove=glove_hazard --watch=watch_neon --out=<dir>] [--city] [--every=N]
## Studio by default (owner 2026-11-24: "make a scene with better lighting so u can see proper when
## iterating"): a plain grey backdrop and fixed key / fill / rim lights (Viewmodel.studio); --city
## keeps the city's own light. Saves rest.png and f_###.png (tools/cosmetics_sheet.sh makes the
## strip and the clip).

func _ready() -> void:
	var out := "res://qa/out/cosmetics"
	var studio := true
	var every := 2
	var eq := {"glove": "glove_hazard", "watch": "watch_neon"}
	for a in OS.get_cmdline_user_args():
		for k in ["glove", "watch"]:
			if a.begins_with("--%s=" % k):
				eq[k] = a.substr(k.length() + 3)
		if a.begins_with("--out="):
			out = a.substr(6)
		if a == "--city":
			studio = false
		if a.begins_with("--every="):
			every = int(a.substr(8))
	DirAccess.make_dir_recursive_absolute(out)
	Viewmodel.studio = studio
	Menu.booted = true
	Boards.api = ""
	# (a lit city, so the colours read as they do in a run)
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var lv := MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	for i in 10:
		await get_tree().process_frame
	if lv.menu:
		lv.menu.call("_close")
	get_tree().paused = false
	lv.player.manual = true
	if lv.hud:
		lv.hud.visible = false
	if studio:
		# a grey backdrop over the city (the arms draw on top, in their own layer)
		var bg := CanvasLayer.new()
		bg.layer = 1
		var rect := ColorRect.new()
		rect.set_anchors_preset(Control.PRESET_FULL_RECT)
		var g := Gradient.new()
		g.set_color(0, Color(0.36, 0.37, 0.39))
		g.set_color(1, Color(0.2, 0.205, 0.215))
		var gt := GradientTexture2D.new()
		gt.gradient = g
		gt.fill_from = Vector2(0.5, 0.0)
		gt.fill_to = Vector2(0.5, 1.0)
		var tr := TextureRect.new()
		tr.texture = gt
		tr.stretch_mode = TextureRect.STRETCH_SCALE
		tr.set_anchors_preset(Control.PRESET_FULL_RECT)
		bg.add_child(tr)
		add_child(bg)
		if lv.get("_weather_fx"):
			(lv.get("_weather_fx") as Node).queue_free()
	for k in eq:
		Cosmetics.owned[eq[k]] = true
		Cosmetics.equipped[k] = eq[k]
	Cosmetics.changed.emit()
	lv.player.pitch = deg_to_rad(-28.0)
	for i in 40:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(out + "/rest.png")
	if OS.has_environment("COS_DUMP"):  # (the arms' lights and grade, to compare renderers)
		var vm = lv.viewmodel
		(vm.get("_vp") as SubViewport).get_texture().get_image().save_png(out + "/vp_rest.png")
		for k in ["_key", "_lamp", "_rim", "_fill"]:
			var l = vm.get(k)
			if l:
				print("VMLIGHT %s e=%.4f c=%s rot=%s" % [k, l.light_energy, l.light_color, l.rotation_degrees])
		print("VMENV amb=%s e=%.3f" % [vm.get("_env").ambient_light_color, vm.get("_env").ambient_light_energy])
		var gr: ShaderMaterial = vm.get("_grade")
		for u in gr.shader.get_shader_uniform_list():
			print("VMGRADE %s=%s" % [u["name"], gr.get_shader_parameter(u["name"])])
		for g in ["dl_ambient", "bz_moon_soft"]:
			print("GLOBAL %s=%s" % [g, RenderingServer.global_shader_parameter_get(g)])
	var vm: Viewmodel = lv.viewmodel
	vm.set("_inspect_t", 0.0)
	var n := 0
	while float(vm.get("_inspect_t")) >= 0.0:
		await RenderingServer.frame_post_draw
		if n % every == 0:
			get_viewport().get_texture().get_image().save_png(out + "/f_%03d.png" % (n / every))
			if OS.has_environment("COS_DUMP"):
				(lv.viewmodel.get("_vp") as SubViewport).get_texture().get_image().save_png(out + "/vp_%03d.png" % (n / every))
		n += 1
		await get_tree().process_frame
	print("SHOTS done ", n)
	get_tree().quit()
