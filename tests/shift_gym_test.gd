extends Node
## The shift gym (levels/shift_gym.tscn, docs/SHIFT_DESIGN.md): a bot clears each room the
## intended way, and the rooms really need the shift (the obvious non-shift attempt fails).

var sim: Sim
var p: Player
var level: Level
var t := T.new("shift_gym")
var last_shift := -100


func _ready() -> void:
	level = load("res://levels/shift_gym.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)
	level.restart()
	t.check("gym turns on the band cap", p.flow_band_cap)

	# A: Gearbox. Shift up whenever you can; in Rush at the wall, through it.
	_enter(Vector3(0, 0.05, 5), 0, 0.0, 0.0)
	var a := {"dim_at_wall": -1}
	await sim.run(1500, func(pl, i):
		if a["dim_at_wall"] < 0 and pl.global_position.z < -70.5:
			a["dim_at_wall"] = Dims.dim()
		return PlayerInput.make(0, 1, false, false, _up(pl, i, 2)), func(pl): return pl.global_position.z < -80.0 or pl.deaths > 0)
	t.check("A gearbox: shifted to Rush and through the wall", a["dim_at_wall"] == 2 and p.global_position.z < -80.0 and p.deaths == 0,
		"dim at wall %d pos %s" % [a["dim_at_wall"], p.global_position])
	_enter(Vector3(0, 0.05, 5), 0, 0.0, 0.0)
	await sim.run(1200, func(_pl, _i): return PlayerInput.make(0, 1))
	t.check("A gearbox: running alone stays in Still and the wall stops you", Dims.dim() == 0 and p.global_position.z > -72.0,
		"dim %d pos %s speed %.1f" % [Dims.dim(), p.global_position, p.hspeed])

	# B: Brake to enter. Arrive in Rush, let go, turn down twice, cross the Still bridge.
	_enter(Vector3(0, 0.05, -84), 2, 1.0, 17.4)
	await sim.run(900, func(pl, i):
		var down := _down(pl, i, 0)
		return PlayerInput.make(0, 1 if Dims.dim() == 0 else 0, false, false, down), func(pl): return (pl.global_position.z < -128.0 and pl.on_floor) or pl.deaths > 0)
	t.check("B brake: slowed, turned down to Still, crossed", p.deaths == 0 and p.global_position.z < -128.0, "pos %s deaths %d" % [p.global_position, p.deaths])
	_enter(Vector3(0, 0.05, -84), 2, 1.0, 17.4)
	await sim.run(900, func(_pl, _i): return PlayerInput.make(0, 1), func(pl): return pl.deaths > 0 or (pl.on_floor and pl.global_position.z < -128.0))
	t.check("B brake: holding W in Rush falls through the bridge", p.deaths > 0, "pos %s deaths %d" % [p.global_position, p.deaths])

	# C1: Drift-only landing: jump from Still, turn up in the air.
	_enter(Vector3(0, 0.05, -138), 0, 1.0, 9.6)
	await sim.run(600, func(pl, i):
		var jump: bool = pl.on_floor and pl.global_position.z < -145.0
		var sh: int = _up(pl, i, 1) if not pl.on_floor else 0
		return PlayerInput.make(0, 1, jump, false, sh), func(pl): return (pl.global_position.z < -166.0 and pl.on_floor) or pl.deaths > 0)
	t.check("C1 mid-air up: landed on the Drift-only platform", p.deaths == 0 and p.global_position.z < -166.0, "pos %s deaths %d dim %d" % [p.global_position, p.deaths, Dims.dim()])

	# C2: drop to a Still-only landing: brake in the air, turn down before landing.
	_enter(Vector3(0, 0.05, -166), 1, 1.0, 13.6)
	await sim.run(600, func(pl, i):
		var jump: bool = pl.on_floor and pl.global_position.z < -175.0
		var air: bool = not pl.on_floor and pl.global_position.z < -175.0
		var sh: int = _down(pl, i, 0) if air else 0
		var my: float = -1.0 if air and Dims.dim() > 0 else 1.0
		return PlayerInput.make(0, my, jump, false, sh), func(pl): return (pl.global_position.y < -3.0 and pl.on_floor) or pl.deaths > 0)
	t.check("C2 mid-air down: braked, turned down, landed in Still", p.deaths == 0 and absf(p.global_position.y - (-4.0)) < 0.3, "pos %s deaths %d" % [p.global_position, p.deaths])

	# D: Tempo lane. In Drift every gate is open when you reach it; in Still they've shut.
	var lane: TempoLane = level.get_node("TempoLane")
	_enter(Vector3(0, -3.95, -212), 0, 1.0, 9.6)
	await sim.run(1200, func(pl, i): return PlayerInput.make(0, 1, false, false, _up(pl, i, 1)), func(pl): return pl.global_position.z < -302.0 or pl.deaths > 0)
	t.check("D tempo lane: Drift runs it clean", p.global_position.z < -302.0 and p.deaths == 0 and p.flow > 0.5, "pos %s flow %.2f" % [p.global_position, p.flow])
	_enter(Vector3(0, -3.95, -212), 0, 1.0, 9.6)
	await sim.run(1200, func(_pl, _i): return PlayerInput.make(0, 1), func(pl): return pl.global_position.z < -302.0)
	t.check("D tempo lane: Still is too slow, a gate stops you", p.global_position.z > -300.0, "pos %s" % [p.global_position])
	t.check("D tempo lane: gates shut after you", not lane.is_open(0))

	# E: Phase pop. In Still, into the Drift block, turn up inside it, climb out.
	_enter(Vector3(0, -3.95, -306), 0, 1.0, 9.6)
	var e := {"popped": false}
	p.tech.connect(func(n): if n == "phase pop": e["popped"] = true)
	await sim.run(900, func(pl, i):
		var inside: bool = pl.global_position.z < -331.2 and Dims.dim() == 0
		return PlayerInput.make(0, 1, e["popped"], false, _up(pl, i, 1) if inside else 0), func(pl): return not level.running or pl.deaths > 0)
	t.check("E phase pop: popped out of the block and reached the top", e["popped"] and not level.running and p.deaths == 0,
		"popped %s pos %s running %s" % [e["popped"], p.global_position, level.running])

	# E, the way round: in Drift the block is solid; climb it, then the wall from its top.
	_enter(Vector3(0, -3.95, -306), 1, 1.0, 13.6)
	await sim.run(900, func(pl, _i):
		return PlayerInput.make(0, 1, pl.global_position.z < -326.0), func(pl): return not level.running or pl.deaths > 0)
	t.check("E phase pop: climbing in Drift without the pop doesn't reach the top", level.running and p.global_position.y < 1.5,
		"pos %s running %s" % [p.global_position, level.running])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _enter(pos: Vector3, dim: int, flow: float, speed: float) -> void:
	level.restart()
	sim.place(pos, 0.0, Vector3(0, 0, -speed), dim)
	p.flow = flow
	last_shift = -100


## Turn up (once every 12 ticks) while there's a higher band you're fast enough for, up to `top`.
func _up(pl: Player, i: int, top: int) -> int:
	if pl.tick_count > 2 and Dims.dim() < top and i - last_shift > 12 and pl.hspeed >= Tuning.band_min(Dims.dim() + 1) + 0.05:
		last_shift = i
		return 1
	return 0


## Turn down while you're slow enough for the band below, down to `bottom`.
func _down(pl: Player, i: int, bottom: int) -> int:
	if pl.tick_count > 2 and Dims.dim() > bottom and i - last_shift > 12 and pl.hspeed <= Tuning.band_max(Dims.dim() - 1) - 0.05:
		last_shift = i
		return -1
	return 0
