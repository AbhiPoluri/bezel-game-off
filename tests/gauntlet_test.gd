extends Node
## The Gauntlet's wings clear the intended way, and the obvious non-move fails (like the shift
## gym's test). Scripted inputs through tests/lib/sim.gd, one tick at a time, in each wing's own
## frame (tools/gauntlet/build_gauntlet.py: slot k of SLOTS round the hub, u along the wing from
## the hub wall at R_HUB, v across, positive to the right).
##   godot --headless --fixed-fps 120 --path . res://tests/gauntlet_test.tscn [-- --only=gears]

const R_HUB := 16.0
const SLOTS := 6
const UP := 2.6
const ROOF_Y := 6.0
var lv: Level
var sim: Sim
var fails := 0
var techs := []
var only := ""


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--only="):
			only = a.substr(7)
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/gauntlet.json"))
	Menu.booted = true
	lv = MapBuilder.build(m)
	lv.headless = true
	add_child(lv)
	# lessons' gates stay open for the test (they only shut the doorways)
	for g in get_tree().get_nodes_in_group("gate"):
		g.use_collision = false
	sim = Sim.new(get_tree()).use_player(lv.player)
	await sim.settle(20)
	lv.player.tech.connect(func(n): techs.append(n))
	lv.player.mantle_started.connect(func(v, h): techs.append("vault" if v else "mantle %.1f" % h))
	if only in ["", "legs"]:
		await _legs()
	if only in ["", "walls"]:
		await _walls()
	if only in ["", "gears"]:
		await _gears()
	if only in ["", "midair"]:
		await _midair()
	if only in ["", "city"]:
		await _city()
	if only in ["", "redline"]:
		await _redline()
	if only in ["", "final"]:
		await _final()
	print("GAUNTLET %s" % ("PASS" if fails == 0 else "FAIL %d" % fails))
	get_tree().quit()


# ---- Legs (slot 0): vault the lip, climb the wall, slide the bar, slide-jump the gap --------------
func _legs() -> void:
	var k := 0
	_place(k, 2.0)
	techs.clear()
	sim.run(2000, func(p, i):
		var inp := _fwd()
		var u := _u(k, p)
		inp.jump = u > 51.0 and u < 55.0
		return inp, func(p): return p.global_position.y > UP - 0.2 and _u(k, p) > 57.0)
	_check("legs: vaulted the lip", techs.has("vault"), str(techs))
	_check("legs: climbed the wall", lv.player.global_position.y > UP - 0.2, "y %.2f" % lv.player.global_position.y)
	_place(k, 44.0)
	sim.run(400, func(p, i): return _fwd())
	_check("legs: no climb without Space", lv.player.global_position.y < 1.5, "y %.2f" % lv.player.global_position.y)
	_place(k, 57.0, UP)
	sim.run(240, func(p, i): return _fwd())
	_check("legs: the bar blocks a standing run", _u(k, lv.player) < 64.0, "u %.2f" % _u(k, lv.player))
	var r := await _jump_run(k, 57.0, UP, 96.0, true, [60.0, 65.5])
	_check("legs: slide-jump clears the gap", r.y > UP - 0.3 and r.x > 107.5, "u %.2f y %.2f" % [r.x, r.y])
	# (a runner who slid the bar is still sliding at the edge, so any jump there is a slide-jump: the
	# plain jump is checked from a standing run after the bar)
	r = await _jump_run(k, 70.0, UP, 96.0, false, [])
	_check("legs: a plain jump falls short", r.y < 0.0, "u %.2f y %.2f" % [r.x, r.y])


# ---- Walls (slot 1): the pit takes a wall-run -------------------------------------------------------
func _walls() -> void:
	var k := 1
	var pit := Vector2(24.0, 40.0)
	# slide-jump at the edge: falls in
	var r := await _jump_run(k, 2.0, 0.0, pit.x, true, [])
	_check("walls: a slide-jump falls in the pit", r.y < -1.0, "u %.2f y %.2f" % [r.x, r.y])
	# wall-run: run up the left side, jump at the wall at an angle just before the edge, hold W
	_place(k, 2.0)
	techs.clear()
	var ran := [false]
	lv.player.wall_started.connect(func(side): ran[0] = true, CONNECT_ONE_SHOT)
	sim.run(1500, func(p, i):
		var inp := _fwd()
		var u := _u(k, p)
		var v := _v(k, p)
		if u < pit.x - 4.0:
			inp.move_x = -60 if v > -1.6 else 0      # drift toward the left wall on the run-up
		elif u < pit.x + 0.5:
			inp.move_x = -127                       # angle in at the wall
			inp.jump = u > pit.x - 2.0
		return inp, func(p): return _u(k, p) > pit.y + 3.0 or p.global_position.y < -3.0)
	_check("walls: a wall-run crosses the pit", lv.player.global_position.y > -0.5 and _u(k, lv.player) > pit.y, "ran %s u %.2f y %.2f" % [ran[0], _u(k, lv.player), lv.player.global_position.y])


# ---- Gears (slot 2): Drift bridge, Still deck, Rush bridge ----------------------------------------
func _gears() -> void:
	var k := 2
	# no shift: falls through the Drift bridge
	var r := await _gear_run(k, 2.0, 0, {}, 58.0)
	_check("gears: in Still the Drift bridge isn't there", r.y < -1.0, "u %.2f y %.2f" % [r.x, r.y])
	# shift up before the bridge: crosses it
	r = await _gear_run(k, 2.0, 0, {38.0: 1}, 62.0)
	_check("gears: shift up and the Drift bridge holds", r.y > -0.5 and r.x > 58.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	# from the Still checkpoint in Drift: staying in Drift falls through the Still deck
	r = await _gear_run(k, 61.0, 1, {}, 86.0)
	_check("gears: in Drift the Still deck isn't there", r.y < -1.0, "u %.2f y %.2f" % [r.x, r.y])
	r = await _gear_run(k, 61.0, 1, {66.0: -1}, 88.0)
	_check("gears: shift down and the Still deck holds", r.y > -0.5 and r.x > 84.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	# from the Rush checkpoint: shift up to Drift, then up to Rush at the glow, cross the Rush bridge
	r = await _gear_run(k, 87.0, 0, {"glow": true, "v": 10.0}, 188.0)
	_check("gears: Drift then Rush at the glow crosses the Rush bridge", r.y > -0.5 and r.x > 186.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])


# ---- Mid-air (slot 3): shift in the air onto the Drift ledge; pop out of the Still block ----------
func _midair() -> void:
	var k := 3
	var r := await _gear_run(k, 2.0, 0, {"jump": 39.5}, 50.0)
	_check("midair: no shift falls past the ledge", r.y < -3.0, "u %.2f y %.2f" % [r.x, r.y])
	r = await _gear_run(k, 2.0, 0, {"jump": 39.5, "air_up": true}, 52.0)
	_check("midair: shift in the air lands on the Drift ledge", r.y > -1.9 and r.x > 46.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	# pop: in Drift, run into the Still block, shift down inside it
	r = await _gear_run(k, 52.0, 1, {"pop_at": 70.6, "y": -1.5}, 74.0)
	_check("midair: shift down inside the Still block pops you on top", r.y > 1.2, "u %.2f y %.2f" % [r.x, r.y])


# ---- Moving city (slot 4): the lift rises in Still; the see-saw flings you onto the roof ----------
func _city() -> void:
	var k := 4
	# in Drift, run at the 4.6 m wall past the lift without shifting: you stay down
	# (stopping on the lift drops you to Still anyway: a collapse is a shift down. So the check is
	# that the lift is down while you're in Drift: it doesn't carry a runner who stays in Drift.)
	var lift_y := [INF]
	var r := await _gear_run(k, 30.0, 1, {"v": 12.5}, 51.5)
	_check("city: in Drift the lift is down", r.y < 0.5 and Dims.dim() == 1, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	# onto the lift in Drift, stop, shift down: it rises; walk off onto the ledge
	_place(k, 30.0, 0.0, 1, 11.5)
	await sim.settle(2)
	var phase := [0]
	sim.run(1400, func(p, i):
		var inp := PlayerInput.new()
		var u := _u(k, p)
		if phase[0] == 0:
			inp.move_y = 127
			if u > 49.0:
				phase[0] = 1
				inp.shift = -1
		elif phase[0] == 1:
			if p.global_position.y > 4.0:
				phase[0] = 2
		else:
			inp.move_y = 127
		return inp, func(p): return _u(k, p) > 58.0 and p.global_position.y > 4.0)
	_check("city: shift down on the lift and it lifts you to the ledge", lv.player.global_position.y > 4.0 and _u(k, lv.player) > 52.0,
		"u %.2f y %.2f" % [_u(k, lv.player), lv.player.global_position.y])
	# the launch plate: run onto it in Drift, shift down, get thrown onto the roof
	var gr = lv.find_children("*", "", true, false).filter(func(n): return n.get("flings") != null)[0]
	var f0: int = gr.flings
	_place(k, 84.0, 0.0, 1, 11.5)
	await sim.settle(2)
	phase[0] = 0
	var top := [0.0]
	sim.run(1400, func(p, i):
		var inp := PlayerInput.new()
		var u := _u(k, p)
		top[0] = maxf(top[0], p.global_position.y)
		if phase[0] == 0:
			inp.move_y = 127
			if u > 102.5:
				phase[0] = 1
				inp.shift = -1
		else:
			inp.move_y = 127
		return inp, func(p): return (_u(k, p) > 121.0 and p.is_on_floor() and p.global_position.y > 3.0) or p.global_position.y < -3.0)
	_check("city: the launch plate throws you onto the roof", lv.player.global_position.y > ROOF_Y - 0.4,
		"u %.2f y %.2f peak %.2f flings +%d" % [_u(k, lv.player), lv.player.global_position.y, top[0], gr.flings - f0])
	# (the roof is 6 m and the raised plate 4.6 m: neither climbs from the floor)


# ---- Redline (slot 5): hold Drift over the deck; slide the chute and shift up to Redline ---------
func _redline() -> void:
	var k := 5
	var r := await _gear_run(k, 30.0, 1, {}, 76.0)
	_check("redline: holding Drift crosses the deck", r.y > -0.5 and r.x > 72.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	r = await _gear_run(k, 30.0, 1, {"stop_at": 46.0}, 76.0)
	_check("redline: slowing on the deck drops you through it", r.y < -3.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	r = await _gear_run(k, 74.0, 0, {"v": 9.0, "crouch_from": 80.0, "glow": true, "max_dim": 3, "floor_y": -24.0}, 190.0)
	_check("redline: slide the chute, shift up at each glow, cross the Redline bridge", r.y > -24.5 and r.x > 186.0,
		"u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])
	r = await _gear_run(k, 74.0, 0, {"v": 9.0, "crouch_from": 80.0, "glow": true, "max_dim": 2, "floor_y": -24.0}, 190.0)
	_check("redline: stopping at Rush falls at the bridge", r.y < -26.0, "u %.2f y %.2f dim %d" % [r.x, r.y, Dims.dim()])


# ---- The final Gauntlet: the whole course in one go, from the start line to the finish ------------
const FX := 600.0
const FZ := 0.0
func _final() -> void:
	var g = lv.get_node("Gauntlet")
	g.start("final")
	await sim.settle(2)
	var marks := {0.0: "start line", 41.0: "lip", 61.0: "wall top", 70.0: "under the bar", 112.0: "slide-jump gap",
		171.0: "wall-run pit", 215.0: "Drift bridge", 239.0: "Still deck", 270.0: "mid-air ledge", 313.0: "Still pop",
		347.0: "launch roof", 443.0: "chute", 469.0: "Redline bridge", 486.0: "finish"}
	var passed := []
	var st := {"air": 0, "pop": false, "up1": false, "dn1": false, "up2": false, "dn2": false, "air_up": false}
	var finished := [false]
	lv.finished.connect(func(_t): finished[0] = true, CONNECT_ONE_SHOT)
	for i in 9000:
		sim.run(1, func(p, _k):
			var inp := _fwd()
			var u: float = FZ - p.global_position.z
			var v: float = p.global_position.x - FX
			inp.jump = (u > 57.0 and u < 61.0) or (u > 99.0 and u < 100.5) or (u > 261.0 and u < 262.2)
			inp.crouch = (u > 64.0 and u < 69.5) or (u > 95.0 and u < 100.0) or (u > 362.0 and u < 450.0)
			if u > 135.0 and u < 150.0:
				inp.move_x = -60 if v > -1.6 else 0
			elif u >= 150.0 and u < 154.6:
				inp.move_x = -127
				inp.jump = u > 152.0
			if u > 185.0 and not st["up1"]:
				st["up1"] = true
				inp.shift = 1
			if u > 220.0 and not st["dn1"]:
				st["dn1"] = true
				inp.shift = -1
			if u > 262.0 and not p.is_on_floor() and not st["air_up"]:
				st["air"] += 1
				if st["air"] == 3:
					st["air_up"] = true
					inp.shift = 1
			if u > 296.6 and not st["pop"]:
				st["pop"] = true
				inp.shift = -1
			if u > 318.0 and Dims.dim() == 0 and not st["up2"]:
				if Dims.bleed() > 0.05 or p.hspeed > 9.6:
					st["up2"] = true
					inp.shift = 1
			if u > 342.5 and not st["dn2"]:
				st["dn2"] = true
				inp.shift = -1
			if u > 362.0 and Dims.bleed() > 0.05 and Dims.dim() < 3:
				inp.shift = 1
			return inp)
		await get_tree().physics_frame
		var u := FZ - lv.player.global_position.z
		for mk in marks:
			if u > mk and not passed.has(marks[mk]):
				passed.append(marks[mk])
		if finished[0] or lv.player.global_position.y < -40.0 or (i > 60 and u < -9.0):
			break
	var u_end := FZ - lv.player.global_position.z
	print("  final: reached %s; end u %.1f y %.1f gear %d speed %.1f time %.2f s" % [passed.back() if passed else "-", u_end,
		lv.player.global_position.y, Dims.dim(), lv.player.hspeed, lv.run_ticks / 120.0])
	_check("final: start line to finish in one run", finished[0], ", ".join(passed))


# ---- helpers ----------------------------------------------------------------------------------------
func _dir(k: int) -> Vector2:
	var th := TAU * k / SLOTS
	return Vector2(sin(th), -cos(th))


func _rightv(k: int) -> Vector2:
	var th := TAU * k / SLOTS
	return Vector2(cos(th), sin(th))


func _u(k: int, p: Node3D) -> float:
	return Vector2(p.global_position.x, p.global_position.z).dot(_dir(k)) - R_HUB


func _v(k: int, p: Node3D) -> float:
	return Vector2(p.global_position.x, p.global_position.z).dot(_rightv(k))


func _place(k: int, u: float, y := 0.0, dim := 0, speed := 0.0) -> void:
	var d := _dir(k) * (R_HUB + u)
	var f := _dir(k) * speed
	Dims.reset(dim)
	sim.place(Vector3(d.x, y + 0.05, d.y), -TAU * k / SLOTS, Vector3(f.x, 0.0, f.y), dim)


func _fwd() -> PlayerInput:
	var inp := PlayerInput.new()
	inp.move_y = 127
	return inp


## Run from u0 (at height y), crouch through `crouch` [from, to] (a bar), then at the edge either
## slide-jump or plain-jump. Returns (u, y) once past or fallen.
func _jump_run(k: int, u0: float, y: float, edge: float, slide_jump: bool, crouch: Array) -> Vector2:
	_place(k, u0, y)
	sim.run(1500, func(p, i):
		var inp := _fwd()
		var u := _u(k, p)
		inp.crouch = (crouch.size() == 2 and u > crouch[0] and u < crouch[1]) or (slide_jump and u > edge - 5.0 and u < edge)
		inp.jump = u > edge - 1.0 and u < edge + 0.5
		return inp, func(p): return _u(k, p) > edge + 19.0 or p.global_position.y < y - 3.0)
	return Vector2(_u(k, lv.player), lv.player.global_position.y)


## Run from u0 in gear `dim`. plan: {u: +1/-1} shifts when passing u; "glow": shift up whenever the
## bleed shows; "jump": u to jump at; "air_up": shift up one tick after leaving the ground;
## "pop_at": u to shift down at; "y": start height. Stops past u_end or after a fall.
func _gear_run(k: int, u0: float, dim: int, plan: Dictionary, u_end: float) -> Vector2:
	var y0 := float(plan.get("y", 0.0))
	# (you reach a gear's ground at its speed: a runner standing still in Drift collapses to Still)
	_place(k, u0, y0, dim, float(plan.get("v", 11.5 if dim > 0 else 0.0)))
	await sim.settle(2)
	var done := {}
	var air_t := [0]
	sim.run(3000, func(p, i):
		var inp := _fwd()
		var u := _u(k, p)
		for key in plan:
			if key is float and u > key and not done.has(key):
				done[key] = true
				inp.shift = int(plan[key])
		if plan.has("crouch_from") and u > float(plan["crouch_from"]):
			inp.crouch = true
		if plan.has("stop_at") and u > float(plan["stop_at"]):
			inp.move_y = 0
		if plan.get("glow", false) and Dims.bleed() > 0.05 and Dims.dim() < int(plan.get("max_dim", 2)):
			inp.shift = 1
		if plan.has("jump") and u > float(plan["jump"]) - 0.6 and u < float(plan["jump"]) + 0.4:
			inp.jump = true
		if plan.get("air_up", false) and not p.is_on_floor() and u > float(plan.get("jump", 0.0)):
			air_t[0] += 1
			if air_t[0] == 3:
				inp.shift = 1
		if plan.has("pop_at") and u > float(plan["pop_at"]) and not done.has("pop"):
			done["pop"] = true
			inp.shift = -1
		return inp, func(p): return _u(k, p) > u_end or p.global_position.y < float(plan.get("floor_y", y0)) - 4.0)
	return Vector2(_u(k, lv.player), lv.player.global_position.y)


func _check(what: String, ok: bool, detail: String) -> void:
	print("  %s %s  (%s)" % ["ok  " if ok else "FAIL", what, detail])
	if not ok:
		fails += 1
