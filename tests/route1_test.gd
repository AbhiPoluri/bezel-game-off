extends Node
## Route 1 (levels/route1.tscn, tools/gen_route1.py) is beatable every way it's meant to be: a bot
## plays each beat from its start and must come out alive where the next begins; the two lines
## and the hand-off both work, a missed hand-off is never fatal, and the hill reaches the goal in
## Rush through the wall and in Still round by the door.

var sim: Sim
var p: Player
var level: Level
var t := T.new("route1")
var _last := -100

const Y_D := -5.9395
const Y_H := -2.9395


func _ready() -> void:
	level = load("res://levels/route1.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)
	level.restart()

	# 1-2: run, vault the AC boxes, jump the 4 m gap, climb the wall.
	var ab := {"climbed": false, "released": false}
	await sim.run(1200, func(pl, _i):
		var z: float = pl.global_position.z
		var gap: bool = pl.on_floor and z < -20.4 and z > -21.9
		var near_wall: bool = z < -29.0
		var on_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		if on_wall:
			ab["climbed"] = true
		var hold: bool = near_wall and not ab["released"] and pl.global_position.y < 1.6
		if ab["climbed"] and pl.global_position.y >= 1.6:
			ab["released"] = true
		var tap: bool = ab["released"] and on_wall and not pl.prev_jump
		return PlayerInput.make(0, 1, gap or hold or tap), func(pl): return (pl.global_position.z < -37.0 and pl.on_floor) or pl.deaths > 0)
	t.check("1-2: over the gap and up the wall", absf(p.global_position.y - 3.0) < 0.2 and p.deaths == 0, "pos %s deaths %d" % [p.global_position, p.deaths])

	# 3: the wall-run gap.
	_enter(Vector3(3.9, 3.05, -40.0), 0, 0.0, 0.0)
	var c := {"ran": false}
	await sim.run(600, func(pl, _i):
		if pl.move_state == Player.Move.WALLRUN:
			c["ran"] = true
		var jump: bool = pl.on_floor and pl.global_position.z < -45.0 and pl.global_position.z > -48.0
		return PlayerInput.make(0.3 if not c["ran"] else 0.0, 1, jump), func(pl):
		return (pl.global_position.z < -63.0 and pl.on_floor) or pl.deaths > 0)
	t.check("3: wall-ran the gap", c["ran"] and absf(p.global_position.y - 3.0) < 0.2 and p.deaths == 0, "ran %s pos %s" % [c["ran"], p.global_position])

	# 4-5: rooftops, the drop to Depot 9's roof, past the depot.
	_enter(Vector3(0, 3.05, -66.0), 0, 0.0, 0.0)
	await sim.run(1200, func(pl, _i):
		var z: float = pl.global_position.z
		return PlayerInput.make(0, 1, pl.on_floor and z < -82.4 and z > -83.8), func(pl):
		return (pl.global_position.z < -152.0 and pl.on_floor) or pl.deaths > 0)
	t.check("4-5: down to the depot roof and past Depot 9", absf(p.global_position.y - 1.5) < 0.2 and p.deaths == 0 and p.global_position.z < -152.0, "pos %s deaths %d" % [p.global_position, p.deaths])

	# 6: the slide, the first bezel turn on the bleed, the Drift lane over the street.
	_enter(Vector3(0, 1.55, -150.0), 0, 0.0, 0.0)
	var dd := {"dmax": 0}
	await sim.run(1000, func(pl, _i):
		dd["dmax"] = maxi(dd["dmax"], Dims.dim())
		var z: float = pl.global_position.z
		return PlayerInput.make(0, 1, false, z < -161.0 and z > -194.0, _bleed_up(pl)), func(pl):
		return (pl.global_position.z < -211.0 and pl.on_floor) or pl.deaths > 0)
	t.check("6: turned up into Drift and crossed the lane", dd["dmax"] >= 1 and p.deaths == 0 and p.global_position.z < -211.0, "max dim %d pos %s" % [dd["dmax"], p.global_position])
	# ...and without the turn, the lane isn't there.
	_enter(Vector3(0, 1.55, -150.0), 0, 0.0, 0.0)
	await sim.run(1000, func(pl, _i):
		var z: float = pl.global_position.z
		return PlayerInput.make(0, 1, false, z < -161.0 and z > -194.0, 0), func(pl):
		return (pl.global_position.z < -211.0 and pl.on_floor) or pl.deaths > 0)
	t.check("6: no turn, no lane (the first shift is the lesson)", p.deaths > 0)

	# 7-8 Drift line: up the catwalk, jump the chasm, turn down in the air onto the Still pad.
	_enter(Vector3(-4.5, Y_D + 0.05, -209.0), 1, 1.0, 12.0)
	var hd := {"street": false}
	await sim.run(900, func(pl, _i):
		var z: float = pl.global_position.z
		if z < -263.0 and pl.global_position.y < Y_D + 1.0:
			hd["street"] = true
		var air_down: bool = not pl.on_floor and z < -262.0
		return PlayerInput.make(0, 1, pl.on_floor and z < -260.3 and z > -261.9, false, _toward(pl, 0 if air_down else 1)), func(pl):
		return (pl.global_position.z < -288.0 and pl.on_floor) or pl.deaths > 0)
	t.check("7-8 Drift line: catwalk, hand-off onto the Still pad, no street", not hd["street"] and p.deaths == 0 and absf(p.global_position.y - Y_H) < 0.25, "%s pos %s dim %d" % [hd, p.global_position, Dims.dim()])

	# 7-8 Still line: the street, the box, the climb, a drop into the chasm street, the climb out.
	_enter(Vector3(1.0, Y_D + 0.05, -209.0), 0, 0.0, 6.0)
	var sl := {"climbs": 0, "was": false, "released": false}
	await sim.run(2400, func(pl, _i):
		var z: float = pl.global_position.z
		var on_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		if on_wall and not sl["was"]:
			sl["climbs"] += 1
		sl["was"] = on_wall
		var at_wall: bool = (z < -236.0 and z > -241.0) or (z < -279.0 and z > -284.0)
		var hold: bool = at_wall and (on_wall or pl.on_floor) and not (on_wall and not pl.prev_jump and pl.global_position.y > Y_D + 1.4)
		return PlayerInput.make(0, 1, hold), func(pl):
		return (pl.global_position.z < -288.0 and pl.on_floor) or pl.deaths > 0)
	t.check("7-8 Still line: up the block, down to the street, out again alive", p.deaths == 0 and p.global_position.z < -288.0 and absf(p.global_position.y - Y_H) < 0.25, "climbs %d pos %s" % [sl["climbs"], p.global_position])

	# 9-10: the hill into Rush, through the wall, to the subway mouth.
	_enter(Vector3(0, Y_H + 0.05, -290.0), 1, 1.0, 13.0)
	var f := {"dim_at_wall": -1}
	await sim.run(1500, func(pl, _i):
		var z: float = pl.global_position.z
		if f["dim_at_wall"] < 0 and z < -378.0:
			f["dim_at_wall"] = Dims.dim()
		return PlayerInput.make(0, 1, false, z < -301.0 and z > -360.0, _bleed_up(pl)), func(pl):
		return not level.running or pl.deaths > 0)
	t.check("9-10 Rush: through the wall to the goal", f["dim_at_wall"] >= 2 and not level.running and p.deaths == 0, "%s pos %s" % [f, p.global_position])

	# 9-10 Still: round by the door.
	_enter(Vector3(0, Y_H + 0.05, -290.0), 0, 0.0, 8.0)
	await sim.run(2000, func(pl, _i):
		var z: float = pl.global_position.z
		var mx := 0.0
		if z < -360.0 and z > -379.0:
			mx = clampf((6.5 - pl.global_position.x) * 0.6, -1.0, 1.0)
		return PlayerInput.make(mx, 1, pl.on_floor and z < -378.2 and z > -379.4 and pl.global_position.x > 4.5), func(pl):
		return not level.running or pl.deaths > 0)
	t.check("9-10 Still: round by the door to the goal", not level.running and p.deaths == 0, "pos %s" % [p.global_position])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _enter(pos: Vector3, dim: int, flow: float, speed: float) -> void:
	level.restart()
	sim.place(pos, 0.0, Vector3(0, 0, -speed), dim)
	p.flow = flow
	_last = -100


## Rule A: turn up when the watch bleeds (the prompt), at most every 12 ticks.
func _bleed_up(pl: Player) -> int:
	if Dims.bleed() > 0.3 and pl.tick_count - _last > 12 and Dims.dim() < Tuning.dim_count() - 1:
		_last = pl.tick_count
		return 1
	return 0


## One notch toward band `want`, at most every 8 ticks; up only when fast enough.
func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count < 3 or pl.tick_count - _last < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	_last = pl.tick_count
	return 1 if want > d else -1
