extends Node
## Ledge pop and wall jump behave the way a person tries them (owner: "ledge pop sucks or
## doesnt work", "the wall jump feels uncontrollable"). On the demo level's 3 m wall and its
## wall-run wall (face at x 4.5).
var sim: Sim
var p: Player
var level: Level
var t := T.new("walltech")


## Run at the 3 m wall, hold space to climb, let go, tap. Returns [popped, landed on top, exit speed].
func _pop(hold_w: bool, tap_after: int) -> Array:
	sim.place(Vector3(0, 0.05, -27.0), 0.0, Vector3.ZERO, 0)
	p.last_tech = ""
	var s := {"i": 0, "climb_i": -1, "pop": false, "exit": 0.0, "done": false}
	await sim.run(300, func(pl, _i):
		s["i"] += 1
		if pl.move_state == Player.Move.CLIMB and s["climb_i"] < 0:
			s["climb_i"] = s["i"]
		if pl.last_tech == "ledge pop":
			s["pop"] = true
		var jump: bool = pl.global_position.z < -29.0
		var fwd := 1.0
		if s["climb_i"] >= 0:
			var since: int = s["i"] - s["climb_i"]
			fwd = 1.0 if hold_w else 0.0
			jump = since < 4 or (since >= 6 + tap_after and since < 9 + tap_after)
		if not s["done"] and pl.on_floor and pl.global_position.y > 2.5:
			s["done"] = true
			s["exit"] = pl.hspeed
		return PlayerInput.make(0, fwd, jump), func(pl): return s["done"] or (s["i"] > 60 and pl.on_floor and pl.global_position.y < 0.5))
	return [s["pop"], s["done"], s["exit"]]


## In the air beside the wall-run wall, moving at it at ang deg, looking look_off deg away
## from the motion (+ = away from the wall). Returns [jumped, out angle deg from the wall line].
func _wj(dist: float, ang: float, look_off: float, fwd := 0.0) -> Array:
	var a := deg_to_rad(ang)
	var v := Vector3(sin(a), 0, -cos(a)) * 9.0
	sim.place(Vector3(4.5 - p.radius - dist, 0.5, -50.0), atan2(-v.x, -v.z) + deg_to_rad(look_off), v + Vector3.UP, 0)
	p.move_state = Player.Move.AIR
	p.on_floor = false
	p.last_tech = ""
	p.air_walljumps = 0  # each probe is a fresh airtime
	var s := {"i": 0}
	await sim.run(2, func(pl, _i):
		s["i"] += 1
		return PlayerInput.make(0, fwd, s["i"] == 2), func(pl): return s["i"] >= 2)
	var h := Vector3(p.velocity.x, 0, p.velocity.z)
	return [p.last_tech == "wall jump", rad_to_deg(atan2(-h.x, -h.z))]


func _ready() -> void:
	level = load("res://levels/demo_level.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)

	for w in [true, false]:
		for tap in [0, 12, 24]:
			var r: Array = await _pop(w, tap)
			t.check("ledge pop: W %s, tap %d ticks after letting go: pops over at a run" % [w, tap],
				r[0] and r[1] and r[2] > 7.0, "popped %s landed %s exit %.1f" % r)

	# Pop from a jump: run at the 3 m wall, jump, tap jump again in the air near the top.
	sim.place(Vector3(0, 0.05, -24.0), 0.0, Vector3.ZERO, 0)
	p.last_tech = ""
	var pj := {"i": 0, "jumped_i": -1, "pop": false, "on_top": false}
	await sim.run(400, func(pl, _i):
		pj["i"] += 1
		if pl.last_tech == "ledge pop":
			pj["pop"] = true
		var z: float = pl.global_position.z
		var jump := false
		if pj["jumped_i"] < 0 and pl.on_floor and z < -29.3:
			pj["jumped_i"] = pj["i"]
			jump = true
		elif pj["jumped_i"] > 0 and pj["i"] - pj["jumped_i"] in [12, 13]:
			jump = true  # a quick second tap (not a hold, so no climb)
		if pl.on_floor and pl.global_position.y > 2.5:
			pj["on_top"] = true
		return PlayerInput.make(0, 1, jump), func(pl): return pj["on_top"] or pj["i"] > 300)
	t.check("ledge pop from a jump: run, jump, tap again at the lip, land on top", pj["pop"] and pj["on_top"],
		"pop %s on top %s y %.2f" % [pj["pop"], pj["on_top"], p.global_position.y])

	# Air control: a standing jump holding D drifts sideways; a running jump holding A turns.
	sim.place(Vector3(0, 0.05, 0.0), 0.0, Vector3.ZERO, 0)
	await sim.idle(10)
	var sj := {"i": 0}
	await sim.run(200, func(pl, _i):
		sj["i"] += 1
		return PlayerInput.make(1 if sj["i"] > 1 else 0, 0, sj["i"] == 1), func(pl): return sj["i"] > 5 and pl.on_floor)
	t.check("air control: standing jump with D drifts over a metre sideways", p.global_position.x > 1.0, "x %.2f" % p.global_position.x)
	sim.place(Vector3(0, 0.05, 6.0), 0.0, Vector3(0, 0, -8.0), 0)
	var rj := {"i": 0, "top": 0.0, "j": -1}
	await sim.run(200, func(pl, _i):
		rj["i"] += 1
		var jump := false
		if rj["j"] < 0 and pl.on_floor:
			rj["j"] = rj["i"]
			jump = true
		if rj["j"] > 0:
			rj["top"] = maxf(rj["top"], pl.hspeed)
		return PlayerInput.make(-1 if rj["j"] > 0 and not jump else 0, 1, jump), func(pl):
		return rj["j"] > 0 and rj["i"] > rj["j"] + 5 and pl.on_floor)
	var turn := rad_to_deg(atan2(-p.velocity.x, -p.velocity.z))
	t.check("air control: running jump holding W+A turns at least 30 deg", turn > 30.0, "%.1f deg" % turn)
	t.check("air control adds no speed", rj["top"] < 8.0 * 1.04 + 0.05, "top %.2f" % rj["top"])

	var far: Array = await _wj(1.0, 30, 0)
	t.check("wall jump: no jump off a wall 1 m away", not far[0], "fired at %.0f deg" % far[1])
	for ang in [10, 25]:
		var r: Array = await _wj(0.05, ang, 0, 1.0)
		t.check("glancing %d deg: a press at the wall starts a wall-run, not a bounce" % ang, not r[0] and p.move_state == Player.Move.WALLRUN,
			"jumped %s state %s" % [r[0], Player.Move.keys()[p.move_state]])
	var outs := []
	for ang in [45, 55, 65]:
		var r: Array = await _wj(0.05, ang, 0)
		outs.append(r[1])
		t.check("wall jump fires at %d deg in" % ang, r[0], "")
	t.check("wall jump: same look, same jump, whatever the approach angle", outs.max() - outs.min() < 3.0, str(outs))
	var prev := -1.0
	var mono := true
	var seen := []
	for lo in [0, 30, 60, 90, 120, 150]:
		var r: Array = await _wj(0.05, 50, lo)
		seen.append(snappedf(r[1], 0.1))
		mono = mono and r[0] and r[1] >= prev - 0.5
		prev = r[1]
	t.check("wall jump: looking further out never sends you closer to the wall", mono, str(seen))
	t.check("wall jump: looking far out goes straight out", absf(prev - 90.0) < 2.0, "%.1f" % prev)
	# One wall jump per airtime: a second bounce before landing is refused.
	var first: Array = await _wj(0.05, 60, 0)
	var s2 := {"i": 0}
	# Back at the wall in the same airtime (no place(): that resets the player).
	p.global_position = Vector3(4.5 - p.radius - 0.05, 0.5, -50.0)
	p.velocity = Vector3(sin(deg_to_rad(60.0)), 0, -cos(deg_to_rad(60.0))) * 9.0 + Vector3.UP
	p.move_state = Player.Move.AIR
	p.on_floor = false
	p.last_tech = ""
	await sim.run(2, func(pl, _i):
		s2["i"] += 1
		return PlayerInput.make(0, 0, s2["i"] == 2), func(pl): return s2["i"] >= 2)
	t.check("one wall jump per airtime: the second is refused", first[0] and p.last_tech != "wall jump", "first %s second %s" % [first[0], p.last_tech])

	# Brother's playtest: jumping along a wall while holding space (and glancing at it) runs it,
	# never climbs it or bounces off it.
	for look in [0.0, 25.0, 40.0]:
		sim.place(Vector3(3.2, 3.05, -40.0), deg_to_rad(-look), Vector3(0, 0, -8.0), 0)
		var ww := {"i": 0, "ran": false, "climbed": false, "bounced": false}
		p.last_tech = ""
		await sim.run(240, func(pl, _i):
			ww["i"] += 1
			if pl.move_state == Player.Move.WALLRUN: ww["ran"] = true
			if pl.move_state == Player.Move.CLIMB: ww["climbed"] = true
			if pl.last_tech == "wall jump": ww["bounced"] = true
			var jump: bool = ww["i"] >= 6 and ww["i"] < 40  # a long, sloppy hold from takeoff
			return PlayerInput.make(0.4, 1, jump), func(pl): return ww["ran"] or ww["climbed"] or ww["i"] > 200)
		t.check("running along the wall holding space, looking %d deg in: wall-runs" % int(look), ww["ran"] and not ww["climbed"] and not ww["bounced"],
			"ran %s climbed %s bounced %s" % [ww["ran"], ww["climbed"], ww["bounced"]])

	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())
