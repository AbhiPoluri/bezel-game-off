extends Node
## Ledge pop timing (owner: "something has to be wrong with the ledge pop maybe the mantle is
## overriding it"): run at the 3 m wall, jump from 1-3 m out, tap again 8-36 ticks later. Every
## tap must pop; early taps used to expire and the slow mantle took over.
var sim: Sim
var p: Player
var level: Level
var t := T.new("pop_timing")

func _ready() -> void:
	level = load("res://levels/demo_level.tscn").instantiate()
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)
	var counts := {}
	for jd in [1.0, 1.5, 2.0, 2.5, 3.0]:
		var row := "jump %.1fm out: " % jd
		for delay in [8, 12, 16, 20, 25, 30, 36]:
			for hold_first in [6]:
				sim.place(Vector3(0, 0.05, -20.0), 0.0, Vector3(0, 0, -8.0), 0)
				p.last_tech = ""
				var s := {"i": 0, "j": -1, "seq": "", "last": -1, "pop": false}
				await sim.run(300, func(pl, _i):
					s["i"] += 1
					var st: int = pl.move_state
					if pl.last_tech == "ledge pop": s["pop"] = true
					if st != s["last"]:
						s["seq"] += Player.Move.keys()[st].substr(0, 1) + ("%d" % (s["i"] - s["j"]) if s["j"] > 0 else "")
						s["last"] = st
					var jump := false
					if s["j"] < 0 and pl.on_floor and pl.global_position.z < -31.0 + jd + p.radius:
						s["j"] = s["i"]
					if s["j"] > 0:
						var k: int = s["i"] - s["j"]
						jump = k < hold_first or (k >= delay and k < delay + 5)
					return PlayerInput.make(0, 1, jump), func(pl): return s["i"] > 220)
				var tag := "POP" if s["pop"] else ("top" if p.global_position.y > 2.5 else "low")
				counts[tag] = counts.get(tag, 0) + 1
				row += "%d:%s(%s) " % [delay, tag, s["seq"]]
		print(row)
	print(counts)
	t.check("every second tap pops (35 of 35)", counts.get("POP", 0) == 35, str(counts))
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())
