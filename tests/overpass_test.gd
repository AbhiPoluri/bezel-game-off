extends Node
## Overpass (levels/overpass.tscn, tools/gen_overpass.py): a bot runs every beat the intended way
## under rule A, and the obvious no-shift attempt fails where a beat needs the shift.

var sim: Sim
var p: Player
var level: Level
var t := T.new("overpass")
var last_shift := -100

const BLOCKS := [[0, -352.0, -362.0, 0.0], [1, -358.0, -368.0, 2.4], [2, -364.0, -374.0, 4.8]]


func _ready() -> void:
	level = load("res://levels/overpass.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)

	# 1 Overpass, Drift line: from a standing start, turn up for the catwalk.
	_enter(Vector3(-5, 0.05, 5), 0, 0.0, 0.0)
	var o := {"cat": false}
	await sim.run(1500, func(pl, _i):
		if pl.global_position.z < -85.0 and pl.global_position.z > -90.0 and pl.global_position.y > 3.5:
			o["cat"] = true
		var bz: float = pl.global_position.z
		var hop: bool = pl.on_floor and ((bz < -101.0 and bz > -102.6) or (bz < -111.0 and bz > -112.6))
		return PlayerInput.make(0, 1, hop, false, _toward(pl, 1 if pl.global_position.z < -6.0 else 0)), func(pl):
		return (pl.global_position.z < -121.0 and pl.on_floor) or pl.deaths > 0)
	t.check("1 Drift line: on the catwalk, over the barriers, to the deck", o["cat"] and p.deaths == 0 and p.global_position.z < -121.0, "%s pos %s" % [o, p.global_position])
	var drift_ticks := p.tick_count

	# 1 Overpass, Rush line: keep turning up as speed allows; on the rooftops by z -95.
	_enter(Vector3(-5, 0.05, 5), 0, 0.0, 0.0)
	var r := {"roof": false}
	await sim.run(1500, func(pl, _i):
		if pl.global_position.z < -84.0 and pl.global_position.z > -90.0 and pl.global_position.y > 7.0:
			r["roof"] = true
		if OS.has_environment("OP_DEBUG") and pl.tick_count % 12 == 0 and pl.global_position.z < -55.0 and pl.global_position.z > -96.0:
			print("  R z%.1f y%.2f s%.1f dim%d %s" % [pl.global_position.z, pl.global_position.y, pl.hspeed, Dims.dim(), Player.Move.keys()[pl.move_state]])
		var want := 0 if pl.global_position.z > -6.0 else (2 if pl.global_position.z < -62.0 else 1)
		var z: float = pl.global_position.z
		var edge: bool = pl.on_floor and pl.global_position.y > 7.0 and (z < -90.8 and z > -92.0)
		return PlayerInput.make(0, 1, edge, false, _toward(pl, want)), func(pl):
		return (pl.global_position.z < -121.0 and pl.on_floor) or pl.deaths > 0)
	t.check("1 Rush line: on the rooftops, down to the deck", r["roof"] and p.deaths == 0 and p.global_position.z < -121.0, "%s pos %s speed %.1f" % [r, p.global_position, p.hspeed])
	t.check("1 Rush line is quicker than Drift", p.tick_count < drift_ticks, "rush %d drift %d ticks" % [p.tick_count, drift_ticks])

	# 2a Hand-off: Drift bridge, jump, turn down in the air onto the Still pad.
	await _handoff(-118.0, 1, -131.0, 0, -152.0, "2a Drift bridge to Still pad")
	# 2b: Rush bridge to the Drift pad.
	await _handoff(-158.0, 2, -172.0, 1, -195.0, "2b Rush bridge to Drift pad")
	# ...and staying in the bridge's band means falling past the pad.
	_enter(Vector3(0, 0.05, -118), 1, 1.0, 15.0)
	await sim.run(600, func(pl, _i): return PlayerInput.make(0, 1, pl.on_floor and pl.global_position.z < -131.0), func(pl): return pl.deaths > 0 or (pl.on_floor and pl.global_position.z < -152.0))
	t.check("2a no turn down: fall through the Still pad", p.deaths > 0)

	# 3 Braid: turn at each overlap, never slowing.
	_enter(Vector3(0, 0.05, -198), 1, 1.0, 15.0)
	var bmin := {"s": 99.0}
	await sim.run(900, func(pl, _i):
		var z: float = pl.global_position.z
		var want := 0 if z > -218.0 else (1 if z > -232.0 else (2 if z > -246.0 else (1 if z > -254.0 else (0 if z > -262.0 else 1))))
		if z < -205.0 and z > -277.0:
			bmin["s"] = minf(bmin["s"], pl.hspeed)
		return PlayerInput.make(0, 1, false, false, _toward(pl, want)), func(pl): return (pl.global_position.z < -282.0 and pl.on_floor) or pl.deaths > 0)
	t.check("3 Braid: across alive", p.deaths == 0 and p.global_position.z < -282.0, "pos %s" % [p.global_position])
	t.check("3 Braid: never slowed under 13 m/s", bmin["s"] > 13.0, "min %.1f" % bmin["s"])

	# 4 Wall braid: run the wall, turn at each seam, jump off onto the deck.
	_enter(Vector3(3.3, 0.05, -280), 1, 1.0, 15.0)
	var w := {"ran": false, "rush_on_wall": false, "jumped": false}
	await sim.run(900, func(pl, _i):
		var z: float = pl.global_position.z
		var on_wall: bool = pl.move_state == Player.Move.WALLRUN
		if on_wall:
			w["ran"] = true
			if Dims.dim() == 2:
				w["rush_on_wall"] = true
		var want := 1 if z > -302.0 else (2 if z > -312.0 else 1)
		if OS.has_environment("OP_DEBUG") and pl.tick_count % 6 == 0:
			print("  W z%.1f x%.2f y%.2f s%.1f dim%d %s" % [z, pl.global_position.x, pl.global_position.y, pl.hspeed, Dims.dim(), Player.Move.keys()[pl.move_state]])
		var jump: bool = (pl.on_floor and z < -290.5 and z > -293.0) or (on_wall and z < -314.0 and not w["jumped"])
		if on_wall and z < -314.0:
			w["jumped"] = true
		return PlayerInput.make(0.3 if not w["ran"] and z < -288.0 else 0.0, 1, jump, false, _toward(pl, want)), func(pl):
		return (pl.global_position.z < -328.0 and pl.on_floor) or pl.deaths > 0)
	t.check("4 Wall braid: ran the wall in Rush and landed", w["ran"] and w["rush_on_wall"] and p.deaths == 0 and p.global_position.z < -328.0,
		"%s pos %s" % [w, p.global_position])
	_enter(Vector3(3.3, 0.05, -280), 1, 1.0, 15.0)
	var w2 := {"ran": false}
	await sim.run(900, func(pl, _i):
		if pl.move_state == Player.Move.WALLRUN: w2["ran"] = true
		var z: float = pl.global_position.z
		return PlayerInput.make(0.3 if not w2["ran"] and z < -288.0 else 0.0, 1, pl.on_floor and z < -290.5 and z > -293.0), func(pl):
		return (pl.global_position.z < -328.0 and pl.on_floor) or pl.deaths > 0)
	t.check("4 Wall braid: staying in Drift loses the wall", p.deaths > 0)

	# 5 Pop stairs: down, up, up.
	_enter(Vector3(0, 0.05, -335), 1, 1.0, 15.0)
	var pops := {"n": 0}
	p.tech.connect(func(n): if n == "phase pop": pops["n"] += 1)
	await sim.run(900, func(pl, _i): return PlayerInput.make(0, 1, false, false, _pop(pl)), func(pl): return not level.running or pl.deaths > 0)
	t.check("5 Pop stairs: three pops onto the goal", pops["n"] == 3 and not level.running and p.deaths == 0, "pops %d pos %s" % [pops["n"], p.global_position])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _handoff(start_z: float, bridge: int, jump_z: float, pad: int, end_z: float, label: String) -> void:
	_enter(Vector3(0, 0.05, start_z), bridge, 1.0, 15.0)
	await sim.run(600, func(pl, _i):
		var z: float = pl.global_position.z
		var want := bridge if pl.on_floor or z > jump_z else pad
		return PlayerInput.make(0, 1, pl.on_floor and z < jump_z, false, _toward(pl, want)), func(pl):
		return (pl.on_floor and pl.global_position.z < end_z) or pl.deaths > 0)
	t.check(label, p.deaths == 0 and p.global_position.z < end_z, "pos %s dim %d" % [p.global_position, Dims.dim()])


func _enter(pos: Vector3, dim: int, flow: float, speed: float) -> void:
	level.restart()
	sim.place(pos, 0.0, Vector3(0, 0, -speed), dim)
	p.flow = flow
	last_shift = -100


## One notch toward band `want` per request, at most every 8 ticks (rule A: down is always
## allowed; up only when fast enough, else the request is refused and we try again).
func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count < 3 or pl.tick_count - last_shift < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	last_shift = pl.tick_count
	return 1 if want > d else -1


## Inside a pop block of another band: turn toward it.
func _pop(pl: Player) -> int:
	var z: float = pl.global_position.z
	var y: float = pl.global_position.y
	for b in BLOCKS:
		if z <= float(b[1]) - 0.3 and z >= float(b[2]) and y >= float(b[3]) - 0.2 and y < float(b[3]) + 2.4:
			return _toward(pl, int(b[0]))
	return 0
