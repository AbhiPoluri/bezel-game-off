extends Node
## The Fulcrum kind (tools/procgen/pieces/fulcrum.py) proved in the game, on the fixture maps
## tools/procgen/gen_fulcrum_fixture.py writes from the kind's own fit (not in the menu):
##   - the ace (arriving in Drift) finishes the fast line with its upshift made standing on the
##     beam; the hold control (locks its Drift through the piece) dead-ends at B's blank wall, as
##     does drift_only, and a Drift holder who climbs the wall fails or loses >= 1.0 s; the fit's
##     slowest arrival (12.1 m/s) still gets the upshift in before the wall; the safe line finishes;
##   - shifts over the keyed ends (on A's roof at the lip, on B's floor over the crest) never carry
##     the runner down into the building;
##   - shifting anywhere along the beam (upshifts in Drift, downshifts in Rush, either side of the
##     pivot) never throws the runner through it and never kills them;
## every tick of every run is checked in the beam's own frame. FULCRUM=seesaw runs one variant;
## FULCRUM_TRACE prints the ace's ticks around the beam.

var t := T.new("fulcrum")
var meta := {}
var gr: Node
var through := []     ## [label, t, local y] each time feet were found inside the beam's top


func _ready() -> void:
	var only := OS.get_environment("FULCRUM")
	for v in ["seesaw", "gantry"]:
		if only != "" and only != v:
			continue
		await _variant(v)
	t.finish(get_tree())


func _variant(v: String) -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/fulcrum_%s.json" % v))
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/fulcrum_%s_routes.json" % v))
	meta = routes["_meta"]
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	gr = level.get_node_or_null("GearRules")
	t.check("%s: city+midmove rules with the beam" % v, gr != null and gr.has_mode("city") and gr.morphs.size() == 1)
	through = []
	var ace := await _drive(level, sim, routes["fast"], "ace", v + " ace")
	var shifts: Array = ace["shifts"]
	t.check("%s: the ace finishes the fast line" % v, ace["done"], str(ace))
	t.check("%s: the ace arrives in Drift and turns up to Rush standing on the beam" % v, _shift_ok(shifts), str(shifts))
	var hold := await _drive(level, sim, routes["fast"], "hold", v + " hold (Drift)")
	var he: Vector3 = hold["end"]
	# (ends at the wall, or falls off the dead end into the street: never a stall back on A)
	t.check("%s: holding Drift fails at the blank wall (not a stall on A)" % v, not hold["done"] and (hold["deaths"] > 0 or
		(he.x > float(meta["a_lip"]) + 2.0 and he.x < float(meta["b_near"]) + 0.5 and he.y < float(meta["B_h"]) - 2.0)), str(hold))
	var lu_x := float(meta["lineup"][0])
	t.check("%s: the hold control made no manual shift in the piece" % v, (hold["shifts"] as Array).filter(func(s): return float(s[2]) > lu_x - 1.0 \
		and float(s[2]) < float(meta["b_near"]) + 2.0 and bool(s[3])).is_empty(), str(hold["shifts"]))
	var dcl := await _drive(level, sim, routes["drift_climb"], "ace", v + " hold Drift, climbing the wall")
	t.check("%s: holding Drift and climbing the dead-end wall fails or loses >= 1.0 s" % v, not dcl["done"] or dcl["secs"] >= ace["secs"] + 1.0,
		"ace %.2f climb %.2f done %s" % [ace["secs"], dcl["secs"], dcl["done"]])
	var early := await _drive(level, sim, routes["early_up"], "ace", v + " early upshift (on A)")
	print("INFO %s early upshift on A: done %s %.2f s (ace %.2f)" % [v, early["done"], early["secs"], ace["secs"]])
	var dro := await _drive(level, sim, routes["drift_only"], "ace", v + " downshift only")
	t.check("%s: never turning up (drift_only) dead-ends at B's blank wall" % v, not dro["done"], str(dro))
	# Slow: the fit's lowest accepted arrival (12.1 m/s in Drift at the line-up), Rush asked from there.
	var slow := await _slow(level, sim)
	t.check("%s: arriving at 12.1 m/s, the upshift still goes in before the wall and makes B" % v, slow["done"] and \
		(slow["shifts"] as Array).any(func(s): return s[1] == 2 and bool(s[3]) and float(s[2]) < float(meta["b_near"])), str(slow))
	# Positive control for the through-beam check: feet 0.3 m under the beam's top at the pivot.
	var n0 := through.size()
	level.player.global_position = Vector3(meta["pivot"][0], float(meta["pivot"][1]) + float(meta["thick"]) / 2.0 - 0.3, meta["pivot"][2])
	_beam_check(level.player, "control", 0)
	t.check("%s: the through-beam check fires on feet inside the beam (control)" % v, through.size() == n0 + 1, str(through.size() - n0))
	through.resize(n0)
	var safe := await _drive(level, sim, routes["safe"], "ace", v + " safe")
	t.check("%s: the safe line finishes" % v, safe["done"], str(safe))
	t.check("%s: fast beats safe" % v, ace["done"] and safe["done"] and ace["secs"] < safe["secs"], "ace %.2f safe %.2f" % [ace["secs"], safe["secs"]])
	# Shift stations: anywhere along the beam, either way, the beam carries you and never lets you
	# through it.
	var deaths := 0
	var up_ok := []
	var piv: Vector3 = Vector3(meta["pivot"][0], meta["pivot"][1], meta["pivot"][2])
	for off in [-6.0, -4.0, -2.0, -1.0, -0.3, 0.0, 0.3, 1.0, 2.0, 4.0, 6.0]:
		for up in [true, false]:
			var r := await _station(level, sim, piv, off, up, "%s station %+.0f %s" % [v, off, "up" if up else "down"])
			deaths += int(r["deaths"])
			if up and r["done"]:
				up_ok.append([off, r["secs"]])
	print("STATIONS %s upshifts that make B (offset from the pivot, s): %s" % [v, str(up_ok)])
	var best := 1.0e9
	for u in up_ok:
		best = minf(best, float(u[1]))
	var window := up_ok.filter(func(u): return float(u[1]) <= best + 0.3).map(func(u): return u[0])
	t.check("%s: an upshift anywhere from 2 m before to 4 m past the pivot makes B at full pace" % v,
		window.has(-2.0) and window.has(-1.0) and window.has(0.0) and window.has(1.0) and window.has(2.0) and window.has(4.0), str(up_ok))
	t.check("%s: no deaths at any shift station" % v, deaths == 0, str(deaths))
	# Shifts over the keyed ends: an upshift on A's roof at its lip (the near end drops 4-5 m under
	# you), a downshift on B's floor over the far end's crest (it drops into B's face): the beam
	# must not carry the runner down into the building.
	var sunk := []
	for off in [-1.2, -0.6, -0.2, 0.0, 0.4]:
		var r := await _end_station(level, sim, true, off, v)
		deaths += int(r["deaths"])
		if r["sunk"]:
			sunk.append(["A", off, r["low"]])
	for off in [-0.4, 0.0, 0.4, 1.0]:
		var r := await _end_station(level, sim, false, off, v)
		deaths += int(r["deaths"])
		if r["sunk"]:
			sunk.append(["B", off, r["low"]])
	t.check("%s: a shift over either keyed end never carries the runner into the building" % v, sunk.is_empty(), str(sunk))
	t.check("%s: no deaths at the end stations" % v, deaths == 0, str(deaths))
	t.check("%s: never thrown through the beam (every tick, every run)" % v, through.is_empty(), str(through.slice(0, 6)))
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame


func _shift_ok(shifts: Array) -> bool:
	# [t, gear, x, manual]: in Drift at the lip (no Rush on A), then a manual Rush shift on the beam
	var on_a := 1
	for s in shifts:
		if float(s[2]) < float(meta["a_lip"]):
			on_a = int(s[1])
		elif s[1] == 2 and bool(s[3]) and float(s[2]) < float(meta["b_near"]):
			return on_a == 1
	return false


## A runner running at a lip, shifting as it passes off m from the face (A: upshift in Drift on A's
## roof; B: downshift in Rush coming off the beam onto B's floor). Sunk = feet ever more than
## 0.3 m under that roof while over its footprint.
func _end_station(level: Level, sim: Sim, at_a: bool, off: float, v: String) -> Dictionary:
	var face := float(meta["a_lip"]) if at_a else float(meta["b_near"])
	var roof := float(meta["A_h"]) if at_a else float(meta["B_h"])
	var piv: Vector3 = Vector3(meta["pivot"][0], meta["pivot"][1], meta["pivot"][2])
	var start: Vector3
	var d := 1 if at_a else 2
	if at_a:
		start = Vector3(face - 8.0, roof + 0.05, piv.z)
	else:
		var th := deg_to_rad(float(meta["theta"][1]))
		var x0 := face - 4.0
		start = Vector3(x0, piv.y + (x0 - piv.x) * tan(th) + float(meta["thick"]) / 2.0 / cos(th) + 0.02, piv.z)
	var wps := [[face + 30.0, roof, piv.z, {}]]
	var st := {"fired": false, "low": 99.0}
	var at := face + off
	var hook := func(pl: Player, inp: PlayerInput) -> PlayerInput:
		inp.shift = 0
		var pos := pl.global_position
		if not st["fired"] and pos.x >= at:
			st["fired"] = true
			inp.shift = 1 if at_a else -1
		var over := pos.x < face - 0.05 if at_a else pos.x > face + 0.05
		if st["fired"] and over:
			st["low"] = minf(float(st["low"]), pos.y - roof)
		return inp
	var r := await _drive(level, sim, wps, "station", "%s end %s %+.1f" % [v, "A up" if at_a else "B down", off],
		[start, Vector3(14.6, 0, 0), d, hook])
	r["low"] = snappedf(float(st["low"]), 0.01)
	r["sunk"] = float(st["low"]) < -0.3
	return r


## A runner at the line-up at 12.1 m/s in Drift (flow to match: the fit accepts 12.04 and up),
## asked for Rush from there on.
func _slow(level: Level, sim: Sim) -> Dictionary:
	var wps := [[float(meta["a_lip"]) - 1.0, float(meta["A_h"]), meta["pivot"][2], {"gear": 2}],
		[float(meta["a_lip"]) + 3.0, float(meta["A_h"]) - 1.0, meta["pivot"][2], {"gear": 2}],
		[meta["pivot"][0], meta["pivot"][1], meta["pivot"][2], {"gear": 2}],
		[float(meta["b_near"]) + 2.0, float(meta["B_h"]), meta["pivot"][2], {"gear": 2}],
		[float(meta["b_near"]) + 20.0, float(meta["B_h"]), meta["pivot"][2], {}]]
	var hook := func(_pl: Player, inp: PlayerInput) -> PlayerInput:
		return inp
	return await _drive(level, sim, wps, "ace", "slow onto the beam",
		[Vector3(float(meta["a_lip"]) - 11.0, float(meta["A_h"]) + 0.05, meta["pivot"][2]), Vector3(12.1, 0, 0), 1, hook, 0.567])


## The beam's frame: feet inside its footprint and between its top and its underside means the
## runner has gone into it (the top is +half.y; a runner on it stands at about +half.y).
func _beam_check(p: Player, label: String, n: int) -> void:
	var m: Dictionary = gr.morphs[0]
	var xf: Transform3D = (m["body"] as Node3D).transform
	var half: Vector3 = m["size"] * 0.5
	var lo := xf.affine_inverse() * p.global_position
	if absf(lo.x) < half.x - 0.05 and absf(lo.z) < half.z - 0.05 and lo.y < half.y - 0.2 and lo.y > -half.y - 1.6:
		through.append([label, snappedf(n / 120.0, 0.01), snappedf(lo.y, 0.01)])


## RouteBot.run_frames' loop, with the beam checked every tick and every gear change logged.
func _drive(level: Level, sim: Sim, wps: Array, policy: String, label: String, start = null) -> Dictionary:
	var bot := RouteBot.new(level, sim)
	bot.probe = false
	bot.auto_up = policy != "station"
	bot.policy = policy
	var p := level.player
	level.restart()
	if start == null:
		sim.place(level.get_node("Spawn").global_position, deg_to_rad(-90.0), Vector3.ZERO, 0)
	else:
		sim.place(start[0], deg_to_rad(-90.0), start[1], start[2])
		p.flow = 0.95 if start.size() < 5 else float(start[4])
	for k in 3:
		await get_tree().physics_frame
	var st := bot._fresh()
	var shifts := []
	var events := []
	var on_shift := func(d: int, _prev: int, e: int) -> void:
		events.append([d, e])
	Dims.shifted.connect(on_shift)
	var d0 := Dims.dim()
	var n := 0
	var trace := OS.has_environment("FULCRUM_TRACE") and policy != "station"
	while n < 120 * 60:
		n += 1
		var inp: PlayerInput = bot._step(p, wps, st, 3)
		if start != null and start.size() > 3:
			inp = start[3].call(p, inp)
		p.tick(inp, Sim.DT)
		if Dims.dim() != d0:
			var manual := false
			for ev in events:
				manual = manual or int(ev[1]) == DimState.Event.MANUAL_UP or int(ev[1]) == DimState.Event.MANUAL_DOWN
			events.clear()
			shifts.append([snappedf(n / 120.0, 0.01), Dims.dim(), snappedf(p.global_position.x, 0.1), manual])
			d0 = Dims.dim()
		_beam_check(p, label, n)
		if trace and p.global_position.x > -14.0 and p.global_position.x < float(meta["b_near"]) + 4.0 and n % 6 == 0:
			print("  %s t %5.2f pos %s hs %.2f vy %.2f flow %.2f dim %d st %d fl %s" % [label, n / 120.0, p.global_position.snapped(Vector3.ONE * 0.01),
				p.hspeed, p.velocity.y, p.flow, Dims.dim(), p.move_state, p.on_floor])
		await get_tree().physics_frame
		if bot._over(p, st):
			break
	Dims.shifted.disconnect(on_shift)
	var r := {"events": events, "done": not level.running and p.deaths == 0, "secs": snappedf(n / 120.0, 0.01), "deaths": p.deaths,
		"wp": st["i"], "of": wps.size(), "shifts": shifts, "end": p.global_position.snapped(Vector3.ONE * 0.1)}
	print("ROUTE %-28s %s %6.2f s  deaths %d  wp %d/%d  end %s  shifts %s" % [label, "DONE" if r["done"] else "----", r["secs"],
		r["deaths"], r["wp"], r["of"], r["end"], str(shifts)])
	return r


## Stand on the beam in Drift (up) or Rush (down) running at B, shift at `off` m past the pivot.
func _station(level: Level, sim: Sim, piv: Vector3, off: float, up: bool, label: String) -> Dictionary:
	var d := 1 if up else 2
	var th: float = deg_to_rad(float(meta["theta"][0 if up else 1]))
	var x0 := piv.x - 7.0
	var y0 := piv.y + (x0 - piv.x) * tan(th) + float(meta["thick"]) / 2.0 / cos(th) + 0.02
	var wps := [[piv.x - 3.0, piv.y, piv.z, {}], [piv.x + 3.0, piv.y, piv.z, {}],
		[float(meta["b_near"]) + 2.0, float(meta["B_h"]), piv.z, {}], [float(meta["b_near"]) + 20.0, float(meta["B_h"]), piv.z, {}]]
	var fired := {"v": false}
	var at := piv.x + off
	var hook := func(pl: Player, inp: PlayerInput) -> PlayerInput:
		inp.shift = 0
		if not fired["v"] and pl.global_position.x >= at:
			fired["v"] = true
			inp.shift = 1 if up else -1
		return inp
	var spd := 14.0 if up else 15.0
	return await _drive(level, sim, wps, "station", label, [Vector3(x0, y0, piv.z), Vector3(spd, 0, 0), d, hook])
