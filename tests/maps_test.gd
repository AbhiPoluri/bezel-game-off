extends Node
## The map editor's pipeline (scripts/maps): a JSON map builds into a level you can play (blocks,
## a gear-only bridge, the goal), a carved map holds you up, a map's licensed train kills only in
## its gear, a map saves and loads back the same, and the editor scene places, undoes and turns.

var t := T.new("maps")


func _ready() -> void:
	# 1. Blocks: a runway, a gap with a Drift-only bridge, the goal.
	var m := {
		"name": "_t1", "look": "day",
		"spawn": {"pos": [0, 0.05, 0], "yaw": 0},
		"pieces": [
			{"id": "a", "kind": "block", "pos": [0, -0.5, -15], "size": [8, 1, 34]},
			{"id": "b", "kind": "block", "pos": [0, -0.5, -40], "size": [4, 1, 16], "band": 1},
			{"id": "c", "kind": "block", "pos": [0, -0.5, -60], "size": [8, 1, 24]},
			{"id": "g", "kind": "trigger", "trigger": "goal", "pos": [0, 0, -62], "size": [8, 4, 2]},
		],
	}
	var r := await _run(m, 1, 12.0, 1200, func(lv: Level, p: Player): return not lv.running or p.deaths > 0)
	t.check("blocks: across the Drift bridge to the goal in Drift", not r["running"] and r["deaths"] == 0, str(r))
	r = await _run(m, 0, 8.0, 1200, func(lv: Level, p: Player): return not lv.running or p.deaths > 0)
	t.check("blocks: in Still the bridge isn't there", r["deaths"] > 0, str(r))

	# 2. Carves: a room cut from rock; you stand on its floor and can run its length.
	var mc := {
		"name": "_t2", "look": "sublevel",
		"spawn": {"pos": [0, 0.05, 0], "yaw": 0},
		"pieces": [
			{"id": "r", "kind": "carve", "pos": [0, 3.5, -20], "size": [10, 7, 50]},
			{"id": "g", "kind": "trigger", "trigger": "goal", "pos": [0, 0, -40], "size": [10, 4, 2]},
		],
	}
	r = await _run(mc, 0, 8.0, 900, func(lv: Level, p: Player): return not lv.running or p.deaths > 0)
	t.check("carves: the room's floor holds, the goal's reachable", not r["running"] and r["deaths"] == 0 and absf(float(r["y"])) < 0.2, str(r))

	# 3. Trains: a Still-licensed line kills you in Still and not in Rush.
	var mt := {
		"name": "_t3", "look": "day",
		"spawn": {"pos": [0, 0.05, -50], "yaw": 0},
		"pieces": [
			{"id": "f", "kind": "block", "pos": [0, -0.5, -50], "size": [8, 1, 120]},
			{"id": "tr", "kind": "train", "pos": [0, 0, -110], "path": [[0, 0, 0], [0, 0, 110]], "band": 0, "speed": 15, "period": 8},
		],
	}
	r = await _run(mt, 0, 0.0, 120 * 20, func(_lv: Level, p: Player): return p.deaths > 0, true)
	t.check("trains: a Still line kills you in Still", r["deaths"] > 0, str(r))
	r = await _run(mt, 2, 0.0, 120 * 20, func(_lv: Level, p: Player): return p.deaths > 0, true)
	t.check("trains: and passes through you in Rush", r["deaths"] == 0, str(r))

	# 3b. Water slows you to a wade.
	var mw := {"name": "_tw", "look": "day", "spawn": {"pos": [0, 0.05, 0], "yaw": 0}, "pieces": [
		{"id": "f", "kind": "block", "pos": [0, -0.5, -30], "size": [8, 1, 70]},
		{"id": "w", "kind": "water", "pos": [0, 0, -30], "size": [8, 0.6, 30]}]}
	var wr := await _probe_run(mw, 0, 9.0, 1200, func(p: Player): return p.global_position.z < -40.0, func(p: Player): return Vector2(p.velocity.x, p.velocity.z).length())
	t.check("water: wading slows you to %.1f m/s" % wr["probe"], float(wr["probe"]) <= WaterZone.WADE_SPEED + 0.3 and wr["deaths"] == 0, str(wr))

	# 3c. Sliding under a parked train through an inspection pit (standing won't fit).
	var ms := {"name": "_ts", "look": "day", "spawn": {"pos": [0, 0.05, 0], "yaw": 0}, "pieces": [
		{"id": "a", "kind": "block", "pos": [0, -0.5, -5], "size": [8, 1, 10]},
		{"id": "pit", "kind": "block", "pos": [0, -1.7, -20], "size": [8, 1, 20]},
		{"id": "b", "kind": "block", "pos": [0, -0.5, -40], "size": [8, 1, 20]},
		{"id": "car", "kind": "block", "pos": [0, 1.8, -20], "size": [8, 3.1, 16]},
		{"id": "g", "kind": "trigger", "trigger": "goal", "pos": [0, 0, -45], "size": [8, 4, 2]}]}
	var sr := await _run(ms, 0, 9.0, 1200, func(lv: Level, p: Player): return not lv.running or p.deaths > 0, false, func(pl: Player):
		var z := pl.global_position.z
		return PlayerInput.make(0, 1, z < -29.0 and z > -31.5 and pl.on_floor, z < -9.0 and z > -29.5))
	t.check("pits: slid under the parked train and out", not sr["running"] and sr["deaths"] == 0, str(sr))

	# 3d. A blast door stops you when no train's coming.
	var md := {"name": "_td", "look": "day", "spawn": {"pos": [0, 0.05, 0], "yaw": 0}, "pieces": [
		{"id": "f", "kind": "block", "pos": [0, -0.5, -40], "size": [8, 1, 90]},
		{"id": "tr", "kind": "train", "pos": [0, 0, -80], "path": [[0, 0, 0], [0, 0, -100]], "band": -1, "speed": 15, "period": 300, "offset": 200, "doors": [[0, 0, 0]]}]}
	var dr := await _run(md, 0, 8.0, 900, func(_lv: Level, p: Player): return p.global_position.z < -85.0 or p.deaths > 0)
	t.check("doors: a closed blast door stops you", float(dr["z"]) > -81.0 and dr["deaths"] == 0, str(dr))

	# 4. Saving: a map saves and loads back the same.
	var io := MapIO.new()
	add_child(io)
	var ok := await io.save_map("_roundtrip_test", m)
	var back := await io.load_map("_roundtrip_test")
	var same := JSON.stringify(JSON.parse_string(JSON.stringify(m))) == JSON.stringify(back)  # JSON numbers come back as floats
	t.check("io: saved and loaded back the same", ok and same, JSON.stringify(back).left(120))
	var mt1 := await io.mtime("_roundtrip_test")
	t.check("io: knows when the file changed", mt1 > 0, str(mt1))
	DirAccess.remove_absolute(ProjectSettings.globalize_path(MapData.DIR + "_roundtrip_test.json"))

	# 5. The editor: open a map, place, undo, redo, turn, delete.
	var ed: MapEditor = (load("res://scenes/map_editor.tscn") as PackedScene).instantiate()
	add_child(ed)
	await get_tree().process_frame
	await ed.open_map("_editor_test")
	var n0: int = ed.map["pieces"].size()
	ed.add_piece({"kind": "block", "pos": [0, 0, -5], "size": [2, 2, 2], "band": -1})
	t.check("editor: placed a block", ed.map["pieces"].size() == n0 + 1 and ed.selected != "", str(ed.map["pieces"].size()))
	ed.turn_selected(90.0)
	t.check("editor: turned it", absf(MapData.v3(ed.selected_piece()["rot"]).y - 90.0) < 0.01 or absf(MapData.v3(ed.selected_piece()["rot"]).y + 270.0) < 0.01, str(ed.selected_piece()))
	ed.undo()
	ed.undo()
	t.check("editor: undo takes it back", ed.map["pieces"].size() == n0, str(ed.map["pieces"].size()))
	ed.redo()
	t.check("editor: redo puts it back", ed.map["pieces"].size() == n0 + 1, str(ed.map["pieces"].size()))
	ed.select(String(ed.map["pieces"][-1]["id"]))
	ed.delete_selected()
	t.check("editor: deleted", ed.map["pieces"].size() == n0, str(ed.map["pieces"].size()))
	ed.queue_free()
	for i in 4:
		await get_tree().process_frame
	t.finish(get_tree())


## Build the map, play it from its spawn in a gear at a speed, until stop(level, player).
## Like _run, but records the lowest value of probe(player) seen while feet are in water.
func _probe_run(m: Dictionary, dim: int, speed: float, ticks: int, stop: Callable, probe: Callable) -> Dictionary:
	var lv := MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	var p := lv.player
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	lv.restart()
	sim.place(MapData.v3(m["spawn"]["pos"]), 0.0, Vector3(0, 0, -speed), dim)
	var lo := {"v": 99.0}
	await sim.run(ticks, func(pl, _i):
		if pl.global_position.z < -22.0 and pl.global_position.z > -40.0:
			lo["v"] = minf(lo["v"], probe.call(pl))
		return PlayerInput.make(0, 1), func(pl): return stop.call(pl))
	var out := {"probe": snappedf(lo["v"], 0.01), "deaths": p.deaths}
	lv.queue_free()
	await get_tree().process_frame
	return out


func _run(m: Dictionary, dim: int, speed: float, ticks: int, stop: Callable, stand := false, input := Callable()) -> Dictionary:
	var lv := MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	var p := lv.player
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	lv.restart()
	sim.place(MapData.v3(m["spawn"]["pos"]), 0.0, Vector3(0, 0, -speed), dim)
	p.flow = 1.0 if speed > 10.0 else 0.0
	await sim.run(ticks, func(_pl, _i):
		if stand:
			Dims.state.collapse_timer = 0.0
		if input.is_valid():
			return input.call(_pl)
		return PlayerInput.make(0, 0 if stand else 1), func(pl): return stop.call(lv, pl))
	var out := {"running": lv.running, "deaths": p.deaths, "y": snappedf(p.global_position.y, 0.01), "z": snappedf(p.global_position.z, 0.1)}
	lv.queue_free()
	await get_tree().process_frame
	return out
