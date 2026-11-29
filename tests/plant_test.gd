extends Node
## Each oracle must catch its planted bug, and stay quiet on the same scenario without it.

var sim: Sim
var p: Player
var arena: Arena
var t := T.new("plants")


func _ready() -> void:
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(800, 1, 800))
	arena.box(1, Vector3(-300, 10, -16), Vector3(6, 30, 28))  # Drift-only column for the crush case
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()

	await _case("nan", "nan", _nan)
	await _case("speed_cap", "no_cap", _cap)
	await _case("bounds", "no_respawn", _fall)
	await _case("solid", "no_crush", _crush)
	await _case("shift_rule", "shift_anywhere", _shift)
	t.finish(get_tree())


func _case(oracle: String, plant: String, scenario: Callable) -> void:
	for planted in [false, true]:
		p.plant = plant if planted else ""
		Dims.state.plant = plant if planted else ""
		sim.oracles.failures.clear()
		await scenario.call()
		var fired: Array = sim.oracles.failures.filter(func(f): return f["oracle"] == oracle)
		var others: Array = sim.oracles.failures.filter(func(f): return f["oracle"] != oracle)
		if planted:
			t.check("%s catches %s" % [oracle, plant], not fired.is_empty(), sim.oracles.summary())
		else:
			t.check("%s quiet without %s" % [oracle, plant], sim.oracles.failures.is_empty(), sim.oracles.summary())
	p.plant = ""
	Dims.state.plant = ""


func _nan() -> void:
	sim.place(Vector3(0, 0.05, 0))
	await sim.run(30, func(_p, _i): return PlayerInput.new(), func(_pl): return not sim.oracles.failures.is_empty())
	var keep: Array = sim.oracles.failures.duplicate()
	p.plant = ""
	sim.place(Vector3(0, 0.05, 0))  # clear the NaN before anything else ticks
	sim.oracles.failures = keep


func _cap() -> void:
	sim.place(Vector3(100, 40, 0), 0.0, Vector3(0, 0, -40))
	await sim.idle(5)


func _fall() -> void:
	sim.place(Vector3(2000, -30, 0))
	await sim.idle(300)


func _crush() -> void:
	# Only a forced shift can crush (rule A has none by default): turn the old rule on for this.
	Dims.state.forced_up = true
	sim.place(Vector3(-300, 20, 0), 0.0, Vector3(0, 0, -13))
	p.set_checkpoint(Vector3(-300, 0.05, 40), 0.0, 0)
	await sim.idle(120)
	Dims.state.forced_up = Tuning.flag("forced_up", true)
	if p.plant == "":
		t.check("crush kills", p.last_death_reason == "crushed", "reason '%s'" % p.last_death_reason)


func _shift() -> void:
	sim.place(Vector3(50, 0.05, 50))
	await sim.idle(10)
	await sim.run(1, func(_p, _i): return PlayerInput.make(0, 0, false, false, 1))
	await sim.idle(5)
