extends Node
## Flow (owner: "the point of the game is to keep moving but the only way to gain speed seems to
## be ledges and walls"): running builds your top speed, stopping loses it, bonks halve it, hop
## chains don't build it, landed moves add to it.
var sim: Sim
var p: Player
var arena: Arena
var t := T.new("flow")


func _ready() -> void:
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(1200, 1, 1200))
	arena.box(-1, Vector3(0, 2, -300), Vector3(40, 4, 1))  # a wall to run into
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()
	var base := p.max_speed_u * Player.UNIT

	# Running flat out, straight: speed climbs past run speed, through Still into Drift and beyond.
	sim.place(Vector3(0, 0.05, 250), 0.0)
	var r := {"i": 0, "at3": 0.0, "at8": 0.0}
	await sim.run(1000, func(pl, _i):
		r["i"] += 1
		if r["i"] == 360: r["at3"] = pl.hspeed
		if r["i"] == 960: r["at8"] = pl.hspeed
		return PlayerInput.make(0, 1), func(pl): return r["i"] >= 960)
	t.check("flat run: faster than run speed after 3 s", r["at3"] > base + 2.0, "%.2f m/s (run %.2f)" % [r["at3"], base])
	t.check("flat run: near full flow after 8 s (>14 m/s)", r["at8"] > 14.0 and p.flow > 0.95, "%.2f m/s flow %.2f" % [r["at8"], p.flow])
	t.check("flat run: top speed capped at run + bonus", r["at8"] < base + p.flow_bonus + 0.3, "%.2f" % r["at8"])

	# Stop: let go of the keys and it drains in about a second.
	var st := {"i": 0}
	await sim.run(240, func(pl, _i):
		st["i"] += 1
		return PlayerInput.make(0, 0), func(pl): return st["i"] >= 180)
	t.check("letting go drains flow within 1.5 s", p.flow < 0.05, "flow %.2f" % p.flow)

	# Bonk: run into the wall at speed, flow halves (or worse).
	sim.place(Vector3(0, 0.05, -250), 0.0)
	p.flow = 0.9
	var bk := {"i": 0, "before": 0.0}
	await sim.run(600, func(pl, _i):
		bk["i"] += 1
		if pl.global_position.z > -296.0: bk["before"] = pl.flow
		return PlayerInput.make(0, 1), func(pl): return pl.global_position.z < -299.0 or bk["i"] > 500)
	await sim.idle(2)
	t.check("running into a wall at speed halves flow", p.flow < bk["before"] * 0.6, "before %.2f after %.2f" % [bk["before"], p.flow])

	# Hop chain: perfect-timed bunny hops from a standing start don't build flow.
	sim.place(Vector3(100, 0.05, 250), 0.0)
	var hp := {"i": 0, "air": 0}
	await sim.run(1200, func(pl, _i):
		hp["i"] += 1
		var jump: bool = pl.on_floor and hp["i"] > 120  # run 1 s, then hop on every landing
		return PlayerInput.make(0, 1, jump), func(pl): return hp["i"] >= 1080)
	t.check("hop chain builds little flow (< 0.3 after 8 s of hopping)", p.flow < 0.3, "flow %.2f" % p.flow)

	# Landed moves add flow; the same move twice running gives half.
	sim.place(Vector3(200, 0.05, 250), 0.0)
	p.flow = 0.0
	p.tech.emit("ledge pop")
	var one := p.flow
	p.tech.emit("ledge pop")
	var two := p.flow - one
	p.tech.emit("perfect landing")
	t.check("a landed move adds flow, a repeat adds half, perfect landings add none",
		absf(one - p.flow_tech) < 0.001 and absf(two - p.flow_tech * 0.5) < 0.001 and absf(p.flow - one - two) < 0.001,
		"%.3f %.3f total %.3f" % [one, two, p.flow])
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())
