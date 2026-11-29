extends Node
## Smoke test on the real test level: CSG dimension collision exists, the three puzzle
## sections play the way the design says, oracles quiet.

var sim: Sim
var p: Player
var level: Level
var t := T.new("level")


func _ready() -> void:
	level = load("res://levels/test_level.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	# The test level teaches the pre-flow rules (e.g. its chute needs a slide, not a run), so it
	# is checked with flow off; the demo level is checked with flow on.
	p.flow_bonus = 0.0
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)

	# Section A: the tour slides ramp 1 and must end up on the Drift bridge, not in the void.
	level.restart()
	# (Lambdas capture locals by value, so track through a dictionary.)
	var st := {"on_bridge": false, "dim": -1}
	await sim.run(2400, Tour.input, func(pl):
		if pl.global_position.z < -82.0 and pl.global_position.z > -90.0:
			if pl.on_floor and absf(pl.global_position.y - (-7.44)) < 0.2:
				st["on_bridge"] = true
				st["dim"] = Dims.dim()
		return pl.global_position.z < -97.0)
	t.check("A: standing on the Drift bridge mid-gap", st["on_bridge"], "pos %s dim %d" % [p.global_position, Dims.dim()])
	t.check("A: in Drift on the bridge", st["dim"] == 1, "dim %d" % st["dim"])
	t.check("A: no deaths reaching the island", p.deaths == 0, "deaths %d" % p.deaths)

	# The key is on a Still-only tower: in Drift you walk straight through where it stands.
	var key: Trigger = level.get_node("Triggers/key")
	t.check("A: key needs Still", not key.active_for(1) and key.active_for(0))

	# Section B: drop in at the top of the chute in Drift, sliding. Hold crouch, hop the gaps.
	sim.place(Vector3(0, _top_y("Drift/chute", -154.0) + 0.05, -154.0), 0.0, Vector3(0, 0, -10.5), 1)
	var dims := {"min": 9, "max": -1}
	var chute_in := func(pl: Player, i: int) -> PlayerInput:
		var z := pl.global_position.z
		var near_gap := (z < -166.6 and z > -168.0) or (z < -184.6 and z > -186.0)
		return PlayerInput.make(0, 0, near_gap and pl.on_floor, true)
	await sim.run(900, chute_in, func(pl):
		dims["min"] = mini(dims["min"], Dims.dim())
		dims["max"] = maxi(dims["max"], Dims.dim())
		return pl.global_position.z < -205.0 or pl.deaths > 0)
	t.check("B: slid the whole chute", p.global_position.z < -205.0 and p.deaths == 0, "pos %s deaths %d" % [p.global_position, p.deaths])
	t.check("B: stayed in Drift", dims["min"] == 1 and dims["max"] == 1, "dims %d..%d" % [dims["min"], dims["max"]])

	# Standing up on the chute must collapse you out of Drift (no floor in Still).
	sim.place(Vector3(0, _top_y("Drift/chute", -154.0) + 0.05, -154.0), 0.0, Vector3(0, 0, -10.5), 1)
	await sim.run(600, func(_pl, _i): return PlayerInput.make(0, 1), func(pl): return pl.deaths > 0)
	t.check("B: running (not sliding) the chute collapses and falls", p.deaths > 0, "deaths %d" % p.deaths)

	# Section C: slide the steep ramp from Drift; turn up into Rush as the watch bleeds (rule A:
	# nothing forces it) before the wall.
	sim.place(Vector3(0, _top_y("Common/plat_c", -212.0) + 0.05, -212.0), 0.0, Vector3(0, 0, -10.0), 1)
	var wall := {"dim": -1, "last": -100}
	await sim.run(900, func(pl, _i):
		var up := 0
		if Dims.bleed() > 0.3 and pl.tick_count - int(wall["last"]) > 12 and Dims.dim() < 2:
			wall["last"] = pl.tick_count
			up = 1
		return PlayerInput.make(0, 0, false, true, up), func(pl):
		if wall["dim"] < 0 and pl.global_position.z < -270.0:
			wall["dim"] = Dims.dim()
		return pl.global_position.z < -276.0 or pl.hspeed < 0.5)
	t.check("C: through the wall", p.global_position.z < -276.0, "pos %s speed %.2f" % [p.global_position, p.hspeed])
	t.check("C: in Rush or higher at the wall", wall["dim"] >= 2, "dim %d" % wall["dim"])

	# Side stairs (owner: "the stairs also dont work", and holding jump on them "climbing the
	# air"). Walk them, then run them holding jump and hopping: up onto the 1.2 m ledge, down
	# the far side, never a wall-climb, never higher than a normal jump off the ledge.
	for mode in ["walk", "hold_jump", "hop"]:
		sim.place(Vector3(8.5, 0.05, -6.0), 0.0, Vector3.ZERO, 0)
		var sr := {"top": 0.0, "climb": false, "ledge": false}
		var stair_in := func(pl: Player, _i: int) -> PlayerInput:
			var j: bool = mode == "hold_jump" or (mode == "hop" and pl.on_floor and not pl.prev_jump)
			return PlayerInput.make(0, 1, j)
		await sim.run(600, stair_in, func(pl):
			sr["top"] = maxf(sr["top"], pl.global_position.y)
			if pl.move_state == Player.Move.CLIMB:
				sr["climb"] = true
			if pl.on_floor and absf(pl.global_position.y - 1.2) < 0.05:
				sr["ledge"] = true
			return pl.global_position.z < -17.0 and pl.on_floor)
		t.check("stairs %s: up onto the ledge" % mode, sr["ledge"], "top %.2f pos %s" % [sr["top"], p.global_position])
		t.check("stairs %s: down the far side" % mode, p.global_position.z < -17.0 and p.global_position.y < 0.1, "pos %s" % p.global_position)
		t.check("stairs %s: no wall-climb, no air-climbing" % mode, not sr["climb"] and sr["top"] < 1.2 + 1.45, "climb %s top %.2f" % [sr["climb"], sr["top"]])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


## Height of the walkable top of a level box at this z (works for ramps too), via a ray.
func _top_y(node_path: String, z: float) -> float:
	var n: Node3D = level.get_node(node_path)
	var from := Vector3(0, n.global_position.y + 20.0, z)
	var q := PhysicsRayQueryParameters3D.create(from, from + Vector3.DOWN * 60.0, 0xFFFFFFFF)
	var hit := level.get_world_3d().direct_space_state.intersect_ray(q)
	assert(not hit.is_empty(), "no ground under " + node_path)
	return hit["position"].y
