extends Node
## The cheap collision and clipping audits (tests/lib/clip_audit.gd), before a release:
## a fixture with one of each fault planted beside a clean lookalike (drawn with no collider,
## collider with nothing drawn, a prop sunk into a wall, a pit you can't climb out of, a jump whose
## flight meets a beam), then The Slot and the Gauntlet's hub with the cheap audits (no bot runs).
## The full sweep over the cities and Endless is tools/clip_audit.py.
##   godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=clip_audit

var t := T.new("clip_audit")


func _ready() -> void:
	Boards.api = ""
	await _fixture()
	for name in ([] if OS.has_environment("CLIP_DEBUG") else ["the_slot", "gauntlet"]):
		await _map(name)
	t.finish(get_tree())


static func _blk(id: String, pos: Array, size: Array) -> Dictionary:
	return {"id": id, "kind": "block", "pos": pos, "size": size, "rot": [0, 0, 0], "band": -1, "surface": "concrete"}


func _fixture() -> void:
	# a 60 m runway at y 0, the course along it; a pit beside it 1.2 m wide and 7 m deep
	var pieces := [
		_blk("floor", [0, -0.5, -30], [10, 1, 60]),
		_blk("pit_floor", [8.6, -7.5, -30], [1.2, 1, 8]),
		_blk("pit_wall_a", [7.5, -3.0, -30], [1.0, 8, 10]), _blk("pit_wall_b", [9.7, -3.0, -30], [1.0, 8, 10]),
		_blk("pit_end_a", [8.6, -3.0, -34.5], [1.2, 8, 1]), _blk("pit_end_b", [8.6, -3.0, -25.5], [1.2, 8, 1]),
		_blk("wall", [-4.5, 2.0, -45], [1, 4, 10]),
		# the jump: a roof 8 m on, a beam across the flight 1.6 m up, and a clean jump beside it
		_blk("roof_b", [0, -0.5, -76], [10, 1, 20]),
	]
	var m := {"name": "clip_fixture", "spawn": {"pos": [0, 1, -2], "yaw": 0.0}, "pieces": pieces, "merge_solids": false}
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	# planted: a drawn box with no collider, a collider with nothing drawn, a prop sunk 0.5 m into the
	# wall; clean: a drawn box with its collider, a prop standing clear
	_mesh(level, Vector3(-2, 1, -12), Vector3(2, 2, 2), false)
	_mesh(level, Vector3(2, 1, -12), Vector3(2, 2, 2), true)
	_body(level, "hidden_wall", Vector3(-2, 1.5, -20), Vector3(2, 3, 0.3), false)
	var prop := _body(level, "dress_body", Vector3(-4.1, 1.5, -45), Vector3(0.8, 1, 1.4), true)
	var clean_prop := _body(level, "dress_body", Vector3(2, 0.5, -40), Vector3(1, 1, 1), true)
	var beam := _body(level, "beam", Vector3(-3, 1.9, -63.5), Vector3(3, 0.4, 0.5), true)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var au := ClipAudit.new(level, m, "clip_fixture", 7)
	au.set_routes([[[0, 0, -2], [0, 0, -60], [0, 0, -70]]])
	au.collect_visuals()
	for k in 3:
		await get_tree().physics_frame
	au.audit_visual()
	au.audit_invisible()
	au.audit_pen()
	au.find_floors()
	au.link_floors()
	au.audit_stuck(sim)
	for f in au.findings:
		print("FIXTURE %-9s %-14s at %s  %s" % [f["audit"], f["kind"], f["pos"], f["note"]])
	var at := func(audit: String, x: float, z: float, r := 2.0) -> int:
		return au.findings.filter(func(f): return f["audit"] == audit and Vector2(f["pos"][0] - x, f["pos"][2] - z).length() < r).size()
	t.check("fixture: the drawn box with no collider is walk-through art", at.call("visual", -2, -12) >= 1, str(au.counts.get("visual")))
	t.check("fixture: the drawn box with its collider is fine", at.call("visual", 2, -12) == 0)
	t.check("fixture: the collider with nothing drawn is an invisible wall", at.call("invisible", -2, -20) >= 1, str(au.counts.get("invisible")))
	t.check("fixture: no other invisible walls (the map's own solids are all drawn)", au.findings.filter(func(f): return f["audit"] == "invisible").size() == at.call("invisible", -2, -20))
	t.check("fixture: the prop 0.5 m into the wall is sunk", at.call("pen", -3.7, -45) >= 1, str(au.counts.get("pen")))
	t.check("fixture: the prop standing clear isn't", at.call("pen", 2, -40) == 0)
	t.check("fixture: the 1.2 m pit is a pocket you can't leave", at.call("stuck", 8.6, -30, 5.0) >= 1, str(au.counts.get("stuck")))
	t.check("fixture: no other pockets", au.findings.filter(func(f): return f["audit"] == "stuck").size() == at.call("stuck", 8.6, -30, 5.0))
	# the jump off the runway's end (z -60) onto roof_b (lip at z -66): the beam sits on the line at x -3
	var hit := au.arc_check(Vector3(-3, 0, -59.4), Vector3(-3, 0, -67.5), Dims.COMMON_LAYER_BIT, [12.5, 14.0, 16.0])
	var clear := au.arc_check(Vector3(3, 0, -59.4), Vector3(3, 0, -67.5), Dims.COMMON_LAYER_BIT, [12.5, 14.0, 16.0])
	t.check("fixture: a jump whose flight meets the beam is caught", not hit.is_empty() and String(hit.get("what", "")).contains("beam"), str(hit))
	t.check("fixture: the same jump beside it is clear", clear.is_empty(), str(clear))
	prop.free()
	clean_prop.free()
	beam.free()
	level.queue_free()
	await get_tree().process_frame


func _mesh(level: Node, pos: Vector3, size: Vector3, solid: bool) -> void:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.position = pos
	level.add_child(mi)
	if solid:
		_body(level, "solid", pos, size, true)


func _body(level: Node, name: String, pos: Vector3, size: Vector3, drawn: bool) -> StaticBody3D:
	var b := StaticBody3D.new()
	b.name = name
	b.collision_layer = Dims.COMMON_LAYER_BIT
	b.collision_mask = 0
	var cs := CollisionShape3D.new()
	var bx := BoxShape3D.new()
	bx.size = size
	cs.shape = bx
	b.add_child(cs)
	b.position = pos
	level.add_child(b)
	if drawn and name != "solid":
		var mi := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = size
		mi.mesh = bm
		b.add_child(mi)
	return b


func _map(name: String) -> void:
	const CA := preload("res://tests/clip_audit.gd")
	var m := CA.load_map(name)
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var routes := CA.routes_for(name)
	var lines := []
	for k in routes:
		if not String(k).begins_with("_") and routes[k] is Array:
			lines.append(routes[k])
	var au := ClipAudit.new(level, m, name, 3)
	if lines.is_empty():
		var b := AABB()
		var first := true
		for p in m["pieces"]:
			if String(p.get("kind", "")) == "block":
				b = MapBuilder._solid_aabb(p) if first else b.merge(MapBuilder._solid_aabb(p))
				first = false
		au.region = b.grow(2.0)
		au.reach = 1e9
	else:
		au.set_routes(lines)
	var t0 := Time.get_ticks_msec()
	au.collect_visuals()
	for k in 3:
		await get_tree().physics_frame
	au.audit_visual()
	au.audit_invisible()
	au.audit_pen()
	au.find_floors()
	au.link_floors()
	au.audit_stuck(sim, 30)
	var secs := (Time.get_ticks_msec() - t0) / 1000.0
	var by := {}
	for f in au.findings:
		by["%s %s" % [f["audit"], f["kind"]]] = int(by.get("%s %s" % [f["audit"], f["kind"]], 0)) + 1
		if f["kind"] in ["walk_through", "invisible_wall", "pocket", "spawn_inside"]:
			print("  %s %s %s at %s  %s" % [name, f["audit"], f["kind"], f["pos"], f["note"]])
	print("CLIP %s: %s in %.1f s (%s)" % [name, by, secs, au.counts])
	t.check("%s: no walk-through art near the course" % name, int(by.get("visual walk_through", 0)) == 0, "%d" % int(by.get("visual walk_through", 0)))
	t.check("%s: no invisible walls near the course" % name, int(by.get("invisible invisible_wall", 0)) == 0, "%d" % int(by.get("invisible invisible_wall", 0)))
	t.check("%s: no pockets the runner can't leave" % name, int(by.get("stuck pocket", 0)) == 0, "%d" % int(by.get("stuck pocket", 0)))
	t.check("%s: the spawn is clear" % name, int(by.get("pen spawn_inside", 0)) == 0)
	t.check("%s: the audits take under 30 s" % name, secs < 30.0, "%.1f s" % secs)
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
