extends Node
## Unit tests for the dimension rules (pure state machine, no physics).

func _ready() -> void:
	var t := T.new("dims")
	var s := DimState.new()
	var dt := 1.0 / 120.0
	var E := DimState.Event
	# The old rules first (forced up, brake to go down), still available as flags.
	s.free_down = false
	s.forced_up = true

	t.check("bands overlap (hysteresis)", Tuning.band_min(1) < Tuning.band_max(0) and Tuning.band_min(2) < Tuning.band_max(1) and Tuning.band_min(3) < Tuning.band_max(2))
	t.check("running speed stays in Still", 8.13 < Tuning.band_min(1))

	s.reset()
	t.check("refuse up when too slow", s.step(5.0, 1, dt)[0] == E.REFUSED and s.dim == 0)
	t.check("allow up at band min", s.step(Tuning.band_min(1), 1, dt)[0] == E.MANUAL_UP and s.dim == 1)
	t.check("refuse down when too fast", s.step(Tuning.band_max(0) + 0.5, -1, dt)[0] == E.REFUSED and s.dim == 1)
	t.check("allow down at band max", s.step(Tuning.band_max(0), -1, dt)[0] == E.MANUAL_DOWN and s.dim == 0)
	t.check("can't go below dim 0", s.step(0.0, -1, dt)[0] == E.REFUSED and s.dim == 0)

	# Bleed ramps over bleed_range.
	s.reset()
	s.step(Tuning.band_max(0) + Tuning.num("bleed_range") * 0.5, 0, dt)
	t.in_range("half bleed", s.bleed, 0.49, 0.51)
	s.step(Tuning.band_max(0) - 1.0, 0, dt)
	t.check("bleed clears under max", s.bleed == 0.0)

	# Forced shift after force_time at full bleed.
	s.reset()
	var full := Tuning.band_max(0) + Tuning.num("bleed_range")
	var n := 0
	var ev = E.NONE
	while ev == E.NONE and n < 1000:
		ev = s.step(full, 0, dt)[0]
		n += 1
	t.check("forced up", ev == E.FORCED_UP and s.dim == 1)
	t.in_range("force time", n * dt, Tuning.num("force_time") - 0.01, Tuning.num("force_time") + 0.02, "s")

	# Dipping out of full bleed resets the force timer.
	s.reset()
	for i in 30: s.step(full, 0, dt)
	s.step(full - 0.5, 0, dt)
	t.check("force timer resets", s.force_timer == 0.0)

	# Collapse after collapse_time under the band min.
	s.reset(1)
	n = 0
	ev = E.NONE
	while ev == E.NONE and n < 1000:
		ev = s.step(Tuning.band_min(1) - 0.1, 0, dt)[0]
		n += 1
	t.check("collapse", ev == E.COLLAPSE and s.dim == 0)
	t.in_range("collapse time", n * dt, Tuning.num("collapse_time") - 0.01, Tuning.num("collapse_time") + 0.02, "s")

	# No flapping: hovering between Drift's min and Still's max causes no events either way.
	for start in [0, 1]:
		s.reset(start)
		var events := 0
		for i in 600:
			var sp := (Tuning.band_min(1) + Tuning.band_max(0)) * 0.5 + sin(i * 0.3) * 0.2
			if s.step(sp, 0, dt)[0] != E.NONE: events += 1
		t.check("no flapping from dim %d" % start, events == 0, "%d events" % events)

	# Top dimension never bleeds.
	s.reset(3)
	s.step(40.0, 0, dt)
	t.check("no bleed in top dim", s.bleed == 0.0)
	# Rule A (data/tuning.json defaults, owner 2026-11-14): down is free at any speed, and
	# bleeding never shifts you on its own.
	var a := DimState.new()
	t.check("rule A is the default", a.free_down and not a.forced_up)
	a.reset(2)
	t.check("A: down at full speed", a.step(17.0, -1, dt)[0] == E.MANUAL_DOWN and a.dim == 1)
	t.check("A: down again, still fast", a.step(17.0, -1, dt)[0] == E.MANUAL_DOWN and a.dim == 0)
	var forced := false
	for k in 240:
		if a.step(Tuning.band_max(0) + Tuning.num("bleed_range") + 1.0, 0, dt)[0] == E.FORCED_UP:
			forced = true
	t.check("A: full bleed for 2 s doesn't force a shift", not forced and a.dim == 0 and a.bleed >= 1.0)
	t.check("A: up still needs the speed", a.step(Tuning.band_min(1) - 1.0, 1, dt)[0] == E.REFUSED)
	t.finish(get_tree())
