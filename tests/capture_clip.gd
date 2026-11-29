extends Node
## Screenshots of clip-audit findings (not a test; tools/clip_audit.py runs it windowed):
##   godot --path . res://tests/capture_clip.tscn -- --shots=res://qa/out/clip_audit/shots.json
## shots.json: [{"name", "map" (a data/maps name, "route1", or "endless:<seed>"), "pos": [x, y, z],
## "d" (Endless: m along the course), "size": [x, y, z] (optional)}]. Each is shot from a clear spot
## 6 m off, a red marker at the finding (drawn over everything), to qa/out/clip_audit/shots/<name>.png.

const E := preload("res://scripts/modes/endless.gd")
const CA := preload("res://tests/clip_audit.gd")


func _ready() -> void:
	Boards.api = ""
	Menu.booted = true
	var path := "res://qa/out/clip_audit/shots.json"
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--shots="):
			path = a.substr(8)
	var shots: Array = JSON.parse_string(FileAccess.get_file_as_string(path))
	DirAccess.make_dir_recursive_absolute("res://qa/out/clip_audit/shots")
	var by_map := {}
	for s in shots:
		var k := String(s["map"])
		if not by_map.has(k):
			by_map[k] = []
		by_map[k].append(s)
	for k in by_map:
		await _shoot_map(k, by_map[k])
	print("CAPTURE_CLIP DONE")
	get_tree().quit()


func _shoot_map(map_name: String, list: Array) -> void:
	var holder: Node = null
	var level: Level
	if map_name.begins_with("endless:"):
		E.seed = int(map_name.substr(8))
		E.daily = false
		E.redline = false
		E.headless = true
		holder = E.new()
		add_child(holder)
		level = holder.get("level")
		level.player.ticked.disconnect(Callable(holder, "_on_tick"))
		level.player.died.disconnect(Callable(holder, "_on_died"))
	elif map_name == "route1":
		level = load("res://levels/route1.tscn").instantiate()
		level.headless = true
		add_child(level)
	else:
		level = MapBuilder.build(CA.load_map(map_name))
		level.headless = true
		add_child(level)
	level.player.manual = true
	for i in 20:
		await get_tree().physics_frame
	if level.hud:
		level.hud.visible = false
	var cam := Camera3D.new()
	cam.fov = 70.0
	cam.far = 800.0
	add_child(cam)
	var mark := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 0.25
	sm.height = 0.5
	mark.mesh = sm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(1, 0.1, 0.1)
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.no_depth_test = true
	mark.material_override = mat
	add_child(mark)
	for s in list:
		var at := Vector3(s["pos"][0], s["pos"][1], s["pos"][2])
		if holder:
			holder.set("best_d", maxf(0.0, float(s.get("d", 0.0)) - 40.0))
			holder.call("_fill", true)
			for i in 6:
				await get_tree().physics_frame
		# park the runner at the finding (its own body and camera out of the way, the city drawn round it)
		level.player.reset_full(at + Vector3.UP * 30.0, 0.0, 0)
		mark.global_position = at
		cam.global_position = _view_from(level, at)
		cam.look_at(at, Vector3.UP)
		cam.current = true
		for i in 12:
			await get_tree().process_frame
		var img := get_viewport().get_texture().get_image()
		img.save_png("res://qa/out/clip_audit/shots/%s.png" % String(s["name"]))
		print("SHOT %s %s" % [s["name"], at])
	cam.queue_free()
	mark.queue_free()
	(holder if holder else level).queue_free()
	for i in 3:
		await get_tree().process_frame


## A spot 6 m off (or nearer) and a little above with a clear line to the finding.
func _view_from(level: Level, at: Vector3) -> Vector3:
	var space := level.get_world_3d().direct_space_state
	var best := at + Vector3(4, 3, 4)
	var best_d := -1.0
	for k in 12:
		var yaw := TAU * k / 12.0
		for dist in [6.0, 4.0, 2.5]:
			var from := at + Vector3(sin(yaw) * dist, 1.8, cos(yaw) * dist)
			var q := PhysicsRayQueryParameters3D.create(at + (from - at).normalized() * 0.4, from, 0x1F)
			var clear := space.intersect_ray(q).is_empty()
			var pq := PhysicsPointQueryParameters3D.new()
			pq.position = from
			pq.collision_mask = 0x1F
			if clear and space.intersect_point(pq, 1).is_empty():
				if dist > best_d:
					best_d = dist
					best = from
				break
		if best_d >= 6.0:
			break
	return best
