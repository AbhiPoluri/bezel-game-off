extends Node
## The demo level ("Rooftop Run") is beatable: a bot plays each section from its start and must
## come out alive where the next one begins. The last section must reach the goal.

var sim: Sim
var p: Player
var level: Level
var t := T.new("demo_level")


func _ready() -> void:
	level = load("res://levels/demo_level.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)
	level.restart()
	await _sections("", 0.0)
	# Same again entering every section at full flow, as a continuous run carries it.
	await _sections("full flow ", 1.0)
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


var start_flow := 0.0


## Put the player at a section start carrying `start_flow` (and the speed that goes with it).
func _enter(pos: Vector3) -> void:
	sim.place(pos, 0.0, Vector3.ZERO, 0)
	_last_up = -100
	p.flow = start_flow
	if start_flow > 0.0:
		p.velocity = Vector3(0, 0, -p.max_speed)


func _sections(tag: String, f0: float) -> void:
	start_flow = f0
	if f0 > 0.0:
		level.restart()  # the first pass ended at the goal
		await sim.settle(5)
		_enter(level.get_node("Spawn").global_position)

	# A + B: run from the spawn, vault the boxes, hold space at the wall, tap again to pop over.
	var ab := {"i": 0, "climbed": false, "released": false}
	await sim.run(900, func(pl, _i):
		ab["i"] += 1
		var near_wall: bool = pl.global_position.z < -27.0
		var on_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		if on_wall:
			ab["climbed"] = true
		var hold: bool = near_wall and not ab["released"] and pl.global_position.y < 1.6
		if ab["climbed"] and pl.global_position.y >= 1.6:
			ab["released"] = true
		var tap: bool = ab["released"] and on_wall and not pl.prev_jump
		return PlayerInput.make(0, 1, hold or tap), func(pl): return pl.global_position.z < -36.0 and pl.on_floor)
	t.check(tag + "A/B: up the wall onto the upper deck", absf(p.global_position.y - 3.0) < 0.2 and p.global_position.z < -35.0 and p.deaths == 0,
		"pos %s deaths %d" % [p.global_position, p.deaths])

	# C: from the upper deck, jump alongside the right wall and wall-run across the gap.
	_enter(Vector3(3.4, 3.05, -40.0))
	var c := {"ran": false}
	await sim.run(600, func(pl, _i):
		if pl.move_state == Player.Move.WALLRUN:
			c["ran"] = true
		var jump: bool = pl.on_floor and pl.global_position.z < -45.0 and pl.global_position.z > -48.0
		return PlayerInput.make(0.3 if not c["ran"] else 0.0, 1, jump), func(pl):
		return (pl.global_position.z < -62.0 and pl.on_floor) or pl.deaths > 0)
	t.check(tag + "C: wall-ran the gap to the far deck", c["ran"] and absf(p.global_position.y - 3.0) < 0.2 and p.deaths == 0,
		"ran %s pos %s deaths %d" % [c["ran"], p.global_position, p.deaths])

	# D: slide the ramp, bleed into Drift, cross the Drift bridge to the island.
	_enter(Vector3(0, 3.05, -68.0))
	var dd := {"dmax": 0}
	await sim.run(900, func(pl, _i):
		dd["dmax"] = maxi(dd["dmax"], Dims.dim())
		return PlayerInput.make(0, 1, false, pl.global_position.z < -72.0 and pl.global_position.z > -112.0, _bleed_up(pl)), func(pl):
		return (pl.global_position.z < -124.0 and pl.on_floor) or pl.deaths > 0)
	t.check(tag + "D: slid into Drift and crossed the bridge", dd["dmax"] >= 1 and p.global_position.z < -120.0 and p.deaths == 0,
		"max dim %d pos %s deaths %d" % [dd["dmax"], p.global_position, p.deaths])

	# E: the wall-run chain: right wall to the pad, then the left wall to the deck.
	for leg in [[1.0, -128.0, -133.5, -136.0, -150.0], [-1.0, -150.0, -155.5, -158.0, -174.0]]:
		var side: float = leg[0]
		_enter(Vector3(side * 3.4, -4.39, float(leg[1])))
		var ee := {"ran": false}
		await sim.run(600, func(pl, _i):
			if pl.move_state == Player.Move.WALLRUN:
				ee["ran"] = true
			if OS.has_environment("DEMO_DEBUG") and pl.global_position.z < -150.8 and pl.global_position.z > -153.5:
				print("  E2 ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " n ", pl.wall_normal, " flow ", pl.flow, " last ", pl.last_tech)
			var z: float = pl.global_position.z
			var jump: bool = pl.on_floor and z < float(leg[2]) and z > float(leg[3])
			var steer: float = side * 0.3  # lean slightly into the wall, as in section C
			return PlayerInput.make(steer if not ee["ran"] else 0.0, 1, jump), func(pl):
			return (pl.global_position.z < float(leg[4]) + 4.0 and pl.on_floor and pl.global_position.z < float(leg[3]) - 8.0) or pl.deaths > 0)
		t.check(tag + "E: wall-ran the %s wall" % ("right" if side > 0 else "left"), ee["ran"] and p.deaths == 0 and absf(p.global_position.y - (-4.44)) < 0.2,
			"ran %s pos %s deaths %d" % [ee["ran"], p.global_position, p.deaths])

	# F: slide the long ramp, reach Rush, phase through the wall, reach the goal.
	_enter(Vector3(0, -4.39, -175.0))
	var f := {"dim_at_wall": -1}
	await sim.run(1500, func(pl, _i):
		if f["dim_at_wall"] < 0 and pl.global_position.z < -245.0:
			f["dim_at_wall"] = Dims.dim()
		return PlayerInput.make(0, 1, false, pl.global_position.z < -181.0 and pl.global_position.z > -249.0, _bleed_up(pl)), func(pl):
		return not level.running or pl.deaths > 0)
	t.check(tag + "F: in Rush or higher at the phase wall", f["dim_at_wall"] >= 2, "dim %d" % f["dim_at_wall"])
	t.check(tag + "F: reached the goal alive", not level.running and p.deaths == 0, "pos %s deaths %d running %s" % [p.global_position, p.deaths, level.running])
	var st := level.stats
	t.check(tag + "results: run stats recorded (trace, ticks, peak, rank)",
		st.ticks == level.run_ticks and st.trace.size() == st.ticks / RunStats.SAMPLE and st.peak_speed > 9.0 and st.run_rank() >= 0,
		"ticks %d/%d trace %d peak %.1f rank %d" % [st.ticks, level.run_ticks, st.trace.size(), st.peak_speed, st.run_rank()])



var _last_up := -100


## Rule A: nothing shifts you up any more. Turn up when the watch bleeds (that's the prompt),
## not more often than every 12 ticks.
func _bleed_up(pl: Player) -> int:
	if Dims.bleed() > 0.3 and pl.tick_count - _last_up > 12 and Dims.dim() < Tuning.dim_count() - 1:
		_last_up = pl.tick_count
		return 1
	return 0
