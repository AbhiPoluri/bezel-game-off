extends Node
## Screenshots of a map from given viewpoints (not a test):
##   godot --path . res://tests/capture_map.tscn -- --map=<name> --shots=<file.json> [--out=<dir>]
## shots: [{"name", "pos": [x, y, z] (eye), "yaw": deg, "pitch": deg, "dim": 0, "tick": 0}]
## "tick" moves the trains to where they'd be at that tick; "hud": true shows the HUD; "death": "<reason>" shows the death screen.
func _ready() -> void:
	var map_name := ""
	var shots_path := ""
	var out := "res://qa/out/map_shots"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--map="):
			map_name = a.substr(6)
		elif a.begins_with("--shots="):
			shots_path = a.substr(8)
		elif a.begins_with("--out="):
			out = a.substr(6)
	var m
	var shots
	if map_name.begins_with("race:"):
		# A procedural race course (scripts/procgen/course_gen.gd): a shot at the start of each chunk
		# kind, looking down the line.
		var c := CourseGen.generate(int(map_name.substr(5)))
		m = c["map"]
		shots = []
		var seen := {}
		var r: Array = CourseGen.route_for(c, int(OS.get_environment("RACE_ROAD")) if OS.has_environment("RACE_ROAD") else 0)
		for i in range(0, r.size() - 3):
			var ch := String(r[i][3].get("chunk", ""))
			if ch == "start" or seen.has(ch):
				continue
			seen[ch] = true
			var a := Vector3(r[i][0], r[i][1], r[i][2])
			var b := Vector3(r[i + 2][0], r[i + 2][1], r[i + 2][2])
			var d := (b - a)
			shots.append({"name": "race_%02d_%s" % [shots.size() + 1, ch], "pos": [a.x, a.y + 2.2, a.z], "yaw": rad_to_deg(atan2(-d.x, -d.z)),
				"pitch": -8.0, "dim": 1 if ch in ["drift_bridge", "still_wall", "fork"] else 0, "tick": 0})
			if ch == "split":
				# And from above, behind the fan: the roads spreading over the rows of buildings.
				var back := a - d.normalized() * 22.0
				shots.append({"name": "race_%02d_split_above" % (shots.size() + 1), "pos": [back.x, a.y + 26.0, back.z],
					"yaw": rad_to_deg(atan2(-d.x, -d.z)), "pitch": -38.0, "dim": 0, "tick": 0})
	else:
		m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % map_name))
		shots = JSON.parse_string(FileAccess.get_file_as_string(shots_path))
	if map_name.begins_with("race:") and OS.has_environment("CAP_SHOTS"):
		shots = JSON.parse_string(FileAccess.get_file_as_string(OS.get_environment("CAP_SHOTS")))
	Menu.booted = true
	Level.pre_seen[String(m.get("story", ""))] = true
	var lv := MapBuilder.build(m)
	add_child(lv)
	if map_name.begins_with("race:"):
		lv.add_child(Race.backdrop_for(CourseGen.generate(int(map_name.substr(5)))))
	lv.player.manual = true
	if lv.hud:
		lv.hud.visible = false
	DirAccess.make_dir_recursive_absolute(out)
	await get_tree().create_timer(0.6).timeout
	for s in shots:
		var dim := int(s.get("dim", 0))
		Dims.reset(dim)
		lv.player.reset_full(MapData.v3(s["pos"]) - Vector3(0, 1.7, 0), deg_to_rad(float(s.get("yaw", 0.0))), dim)
		lv.player.pitch = deg_to_rad(float(s.get("pitch", 0.0)))
		lv.player.tick_count = int(s.get("tick", 0))
		if bool(s.get("ground", false)):
			# (the player is manual here, so it never lands by itself: "ground" stands it on
			# the floor, for the idle arms; owner 2026-11-20, the captures showed the fall pose)
			lv.player.move_state = Player.Move.GROUND
			lv.player.velocity = Vector3.ZERO
		for tr in lv.find_children("*", "Train", true, false):
			(tr as Train)._update(int(s.get("tick", 0)))
		if lv.hud:
			lv.hud.visible = bool(s.get("hud", false))
			if s.has("death"):
				lv.hud.show_death(String(s["death"]), 47.31, 3)
		if OS.has_environment("CAP_NOARMS"):
			if lv.viewmodel:
				lv.viewmodel.visible = false
		if OS.has_environment("CAP_SILHOUETTE"):
			_apply_silhouette(lv)
		for i in int(s.get("frames", 24)):
			await get_tree().process_frame
		if OS.has_environment("CAP_SILHOUETTE"):
			_apply_silhouette(lv)
		# (wait for a drawn frame: an occluded window can skip draws, and the save got the last shot)
		await RenderingServer.frame_post_draw
		get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, s["name"]])
	get_tree().quit()


var _sil_mat: StandardMaterial3D = null


func _apply_silhouette(lv: Node) -> void:
	if _sil_mat == null:
		_sil_mat = StandardMaterial3D.new()
		_sil_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_sil_mat.albedo_color = Color("#0c0e13")
		_sil_mat.disable_fog = true
		_sil_mat.disable_receive_shadows = true
		_sil_mat.cull_mode = BaseMaterial3D.CULL_BACK
	if lv.has_method("env") and lv.env() != null:
		var e: Environment = lv.env()
		e.background_mode = Environment.BG_COLOR
		e.background_color = Color("#f0f2f5")
		e.fog_enabled = false
		e.glow_enabled = false
		e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
		e.adjustment_enabled = false
	# Hide post-ink fullscreen quad & camera attachments on lv.player.camera (and viewmodel/body)
	if lv.player:
		var pstack: Array[Node] = [lv.player]
		while not pstack.is_empty():
			var pn: Node = pstack.pop_back()
			for ch in pn.get_children():
				pstack.append(ch)
			if pn is GeometryInstance3D:
				(pn as GeometryInstance3D).visible = false
	var stack: Array[Node] = [lv]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n == lv.player:
			continue
		for ch in n.get_children():
			stack.append(ch)
		if n is CanvasLayer:
			(n as CanvasLayer).visible = false
			continue
		if n is Light3D:
			(n as Light3D).visible = false
			continue
		if n is CPUParticles3D or n is GPUParticles3D:
			(n as Node3D).visible = false
			continue
		var nm := n.name.to_lower()
		var hide_me := (
			nm.contains("win") or nm.contains("decal") or nm.contains("shaft")
			or nm.contains("lamp") or nm.contains("beacon") or nm.contains("ghost")
			or nm.contains("wire") or nm.contains("abyss_floor") or nm.contains("core")
			or nm.contains("hazard") or nm.contains("weather") or nm.contains("trail")
			or nm.contains("spark") or nm.contains("dust") or nm.contains("speed")
			or nm.contains("sky") or nm.contains("viewmodel") or nm.contains("stencil")
			or nm.contains("symbol") or nm.contains("line") or nm.contains("mote")
		)
		if n is GeometryInstance3D:
			var gi := n as GeometryInstance3D
			if hide_me:
				gi.visible = false
			elif gi.visible:
				gi.material_override = _sil_mat
				gi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		elif hide_me and n is Node3D:
			(n as Node3D).visible = false
