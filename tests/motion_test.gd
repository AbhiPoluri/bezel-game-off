extends Node
## Movement metrics measured on a plain arena and checked against tests/motion_spec.json.
## Writes qa/out/motion_metrics.json so tuning changes show up as a diff.

var sim: Sim
var p: Player
var arena: Arena
const DT := 1.0 / 120.0
## Which movement model and spec. motion_rules_test.gd overrides these.
var model := "physics"
var spec_path := "res://tests/motion_spec.json"
var suite := "motion"


func _ready() -> void:
	Player.default_model = model
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	# These metrics pin the movement rules underneath flow (run speed, hop and strafe guards), so
	# they run with flow off; tests/flow_test.gd covers flow itself.
	p.flow_bonus = 0.0
	_build()
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()
	var m := {}
	await _run_metrics(m)
	await _jump_metrics(m)
	await _slide_metrics(m)
	await _hop_metrics(m)
	await _step_metrics(m)
	await _slope_metrics(m)
	await _parkour_metrics(m)
	await _stair_metrics(m)
	await _slidehop_metrics(m)
	await _climb_hold_metrics(m)
	await _tech_metrics(m)
	await _shift_cancel_metric(m)
	await _slide_spam_metric(m)
	await _momentum_metrics(m)
	await _air_tech_metrics(m)
	await _crouch_hop_metric(m)
	await _walljump_aim_metric(m)
	await _boost_bleed_metric(m)
	await _cancel_metrics(m)

	var t := T.new(suite)
	var spec: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(spec_path))
	for k in spec:
		if k.begins_with("_"):
			continue
		if not m.has(k):
			t.check(k, false, "metric missing")
			continue
		t.in_range(k, float(m[k]), float(spec[k][0]), float(spec[k][1]))
	for k in m:
		if not spec.has(k):
			print("  NOTE metric without spec: %s = %s" % [k, m[k]])
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	DirAccess.make_dir_recursive_absolute("res://qa/out")
	var f := FileAccess.open("res://qa/out/%s_metrics.json" % suite, FileAccess.WRITE)
	f.store_string(JSON.stringify(m, "  ", true))
	t.finish(get_tree())


func _build() -> void:
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(1200, 1, 1200))
	arena.box(-1, Vector3(200, 0.2, -20), Vector3(12, 0.4, 4))  # 0.4 m step
	arena.box(-1, Vector3(230, 0.3, -20), Vector3(12, 0.6, 4))  # 0.6 m ledge
	# Parkour lanes (x 300+): long wall, a wall pair, a tall wall, ledges at 2.0 and 3.2 m.
	arena.box(-1, Vector3(300.5, 4, 0), Vector3(1, 8, 120))
	arena.box(-1, Vector3(339.5, 4, 0), Vector3(1, 8, 120))
	arena.box(-1, Vector3(345.0, 4, 0), Vector3(1, 8, 120))
	arena.box(-1, Vector3(400, 3, -0.5), Vector3(8, 6, 1))
	arena.box(-1, Vector3(430, 1.0, -3), Vector3(6, 2.0, 6))
	arena.box(-1, Vector3(460, 1.6, -3), Vector3(6, 3.2, 6))
	# Stairs: 0.3 m risers (should just walk) and 0.6 m risers (too tall to step, too short
	# to climb: the old level bug). Both run toward -Z from z = 0, 8 steps, 0.5 m treads.
	for i in 8:
		arena.box(-1, Vector3(500, 0.15 * (i + 1), -0.25 - i * 0.5), Vector3(4, 0.3 * (i + 1), 0.5))
		arena.box(-1, Vector3(530, 0.3 * (i + 1), -0.25 - i * 0.5), Vector3(4, 0.6 * (i + 1), 0.5))
	arena.box(-1, Vector3(500, 1.2, -12), Vector3(4, 2.4, 16))  # long, so a hopping bot gaining speed still lands on it
	arena.box(-1, Vector3(530, 2.4, -6), Vector3(4, 4.8, 4))
	# Ramps on raised pads far away.
	for spec in [[-200.0, 8.0, 80.0], [-240.0, 17.0, 45.0]]:
		var x: float = spec[0]
		var drop: float = spec[2] * tan(deg_to_rad(spec[1]))
		var top := 60.0
		arena.box(-1, Vector3(x, top - 0.5, 210), Vector3(8, 1, 20))
		arena.ramp(-1, x, 200.0, top, 200.0 - spec[2], top - drop)


func _fwd(_p, _i) -> PlayerInput:
	return PlayerInput.make(0, 1)


func _run_metrics(m: Dictionary) -> void:
	sim.place(Vector3(0, 0.05, 250))
	await sim.idle(10)
	var t90 := -1.0
	var top := 0.0
	for i in 360:
		await sim.run(1, _fwd)
		top = maxf(top, p.hspeed)
		if t90 < 0 and p.hspeed >= 0.9 * p.max_speed:
			t90 = (i + 1) * DT
	m["run_top"] = top
	m["run_t90"] = t90
	var stop := -1.0
	for i in 240:
		await sim.idle(1)
		if p.hspeed < 0.1:
			stop = (i + 1) * DT
			break
	m["stop_time"] = stop


func _jump_metrics(m: Dictionary) -> void:
	sim.place(Vector3(40, 0.05, 250))
	await sim.idle(20)
	var y0 := p.global_position.y
	var apex := y0
	await sim.run(1, func(_p, _i): return PlayerInput.make(0, 0, true))
	var air := 1
	while not p.on_floor and air < 600:
		await sim.idle(1)
		air += 1
		apex = maxf(apex, p.global_position.y)
	m["jump_apex"] = apex - y0
	m["air_time"] = air * DT


func _slide_metrics(m: Dictionary) -> void:
	sim.place(Vector3(80, 0.05, 250))
	await sim.idle(5)
	await sim.run(240, _fwd)
	var z0 := p.global_position.z
	var peak := 0.0
	var n := 0
	await sim.run(1, func(_p, _i): return PlayerInput.make(0, 1, false, true))
	while p.move_state == Player.Move.SLIDE and n < 2000:
		await sim.run(1, func(_p, _i): return PlayerInput.make(0, 1, false, true))
		peak = maxf(peak, p.hspeed)
		n += 1
	m["slide_peak"] = peak
	m["slide_flat_dist"] = absf(p.global_position.z - z0)
	m["slide_flat_time"] = n * DT


## Strafe-jumping bot: hops on every landing and keeps its wish direction just past
## perpendicular to its velocity, the textbook optimum for Quake air acceleration.
func _strafe(pl: Player, _i: int) -> PlayerInput:
	var v := Vector3(pl.velocity.x, 0, pl.velocity.z)
	var inp := PlayerInput.make(1, 0, pl.on_floor and not pl.prev_jump)
	if v.length() > 0.5:
		var d := v.normalized()
		var w := Vector3(-d.z, 0, d.x)
		var target := atan2(-w.z, w.x)
		inp.look_yaw = int(round(wrapf(pl.yaw - target, -PI, PI) * PlayerInput.LOOK_Q))
	return inp


func _hop_metrics(m: Dictionary) -> void:
	# Straight bunny hops holding forward: speed should carry through landings.
	sim.place(Vector3(120, 0.05, 250))
	await sim.idle(5)
	await sim.run(240, _fwd)
	var before := p.hspeed
	var hops := 0
	await sim.run(600, func(pl, _i):
		var jump: bool = pl.on_floor and not pl.prev_jump
		return PlayerInput.make(0, 1, jump), func(pl): return false)
	m["hop_keep_ratio"] = p.hspeed / before

	# Strafe jumping from running speed.
	sim.place(Vector3(-100, 0.05, -100))
	await sim.idle(5)
	await sim.run(240, _fwd)
	var reached := -1.0
	for i in 1200:
		await sim.run(1, _strafe)
		if reached < 0 and p.hspeed >= Tuning.band_min(1):
			reached = (i + 1) * DT
	m["strafe_final_10s"] = p.hspeed
	m["strafe_time_to_drift"] = reached


func _step_metrics(m: Dictionary) -> void:
	sim.place(Vector3(200, 0.05, -10), 0.0)
	await sim.idle(5)
	await sim.run(300, _fwd)
	print("  step probe: pos ", p.global_position, " speed ", p.hspeed)
	m["step_low_passes"] = 1.0 if p.global_position.z < -22.5 and p.global_position.y < 0.2 else 0.0
	sim.place(Vector3(230, 0.05, -10), 0.0)
	await sim.idle(5)
	await sim.run(300, func(_p, _i): return PlayerInput.make(0, 0.4))  # walking: too slow to vault
	m["step_high_blocks"] = 1.0 if p.global_position.z > -18.0 else 0.0


func _slope_metrics(m: Dictionary) -> void:
	# Slide (crouch held, no input) down an 8 deg and a 14 deg ramp; take the speed at the foot.
	for spec in [[-200.0, 80.0, "slide8_terminal"], [-240.0, 45.0, "slide17_45m_end"]]:
		sim.place(Vector3(spec[0], 60.3, 205), 0.0, Vector3(0, 0, -8.0))
		var foot: float = 200.0 - spec[1]
		var last := 0.0
		var crouch := func(_pl, _i): return PlayerInput.make(0, 0, false, true)
		for i in 1500:
			await sim.run(1, crouch)
			if p.global_position.z < 200.0 and p.global_position.z > foot and p.on_floor:
				last = p.hspeed
			if p.global_position.z <= foot:
				break
		m[spec[2]] = last
	# Running (not sliding) down the 17 deg ramp holding forward: no snowballing past run speed.
	sim.place(Vector3(-240.0, 60.3, 205), 0.0, Vector3(0, 0, -8.0))
	var top_run := {"v": 0.0}
	await sim.run(1500, _fwd, func(pl):
		if pl.global_position.z < 200.0 and pl.on_floor:
			top_run["v"] = maxf(top_run["v"], pl.hspeed)
		return pl.global_position.z <= 155.0)
	m["run17_downhill_top"] = top_run["v"]


func _state_name() -> String:
	return Player.Move.keys()[p.move_state]


## Run toward -Z and jump when z passes jump_z, holding forward (and an optional strafe).
func _run_jump(jump_z: float, strafe := 0.0) -> Callable:
	return func(pl: Player, _i: int) -> PlayerInput:
		var go: bool = pl.global_position.z < jump_z and pl.on_floor
		return PlayerInput.make(strafe, 1, go)


func _parkour_metrics(m: Dictionary) -> void:
	# Wall-run along a wall on the right, caught mid-air at 2.5 m (so touching down early
	# doesn't cut the measurement short).
	sim.place(Vector3(299.45, 2.5, 50), 0.0, Vector3(0, 0, -8.0))
	var st := {"start": -1, "end": -1, "y0": 0.0, "ymin": 99.0, "ymax": -99.0, "speed_end": 0.0, "n": Vector3.ZERO}
	var k := {"i": 0}
	await sim.run(600, func(pl, _i):
		k["i"] += 1
		var inp: PlayerInput = _run_jump(40.0).call(pl, 0)
		if pl.move_state == Player.Move.WALLRUN:
			if st["start"] < 0:
				st["start"] = k["i"]
				st["y0"] = pl.global_position.y
			st["ymin"] = minf(st["ymin"], pl.global_position.y)
			st["ymax"] = maxf(st["ymax"], pl.global_position.y)
			st["speed_end"] = pl.hspeed
		elif st["start"] >= 0 and st["end"] < 0:
			st["end"] = k["i"]
		return inp, func(pl): return st["end"] >= 0)
	m["wallrun_time"] = (st["end"] - st["start"]) * DT if st["start"] >= 0 and st["end"] >= 0 else -1.0
	m["wallrun_end_speed"] = st["speed_end"]
	m["wallrun_rise"] = st["ymax"] - st["y0"] if st["start"] >= 0 else -9.0
	m["wallrun_drop"] = st["y0"] - st["ymin"] if st["start"] >= 0 else 9.0

	# Wall-jump at 0.5 s into the run, then steer back at the same wall: no second run on it.
	sim.place(Vector3(299.45, 0.05, 50), 0.0)
	await sim.idle(5)
	var wj := {"t": 0, "jumped": false, "out": 0.0, "up": 0.0, "rerun": false, "after": 0, "before": 0.0, "h": 0.0}
	await sim.run(900, func(pl, _i):
		if not wj["jumped"]:
			var inp: PlayerInput = _run_jump(40.0).call(pl, 0)
			if pl.move_state == Player.Move.WALLRUN:
				wj["t"] += 1
				wj["before"] = pl.hspeed
				if wj["t"] == 60:
					inp.jump = true
					inp.move_x = 127  # steer as well: must bend the jump, not add speed
			return inp
		wj["after"] += 1
		if pl.move_state == Player.Move.WALLRUN:
			wj["rerun"] = true
		return PlayerInput.make(1, 1), func(pl):
		if not wj["jumped"] and pl.since_jump == 0.0 and wj["t"] >= 60:
			wj["jumped"] = true
			wj["out"] = pl.velocity.x * -1.0
			wj["up"] = pl.velocity.y
			wj["h"] = pl.hspeed
		return wj["jumped"] and pl.on_floor and wj["after"] > 10)
	m["walljump_out"] = wj["out"]
	m["walljump_up"] = wj["up"]
	m["walljump_speed_gain"] = wj["h"] / Vector2(wj["before"], p.walljump_out).length()
	m["walljump_same_wall_refused"] = 0.0 if wj["rerun"] else 1.0

	# Wall to wall: run on the right wall of a 4.5 m corridor, jump, catch the left wall.
	sim.place(Vector3(344.05, 0.05, 50), 0.0)
	await sim.idle(5)
	var ww := {"runs": 0, "was": false, "t": 0}
	await sim.run(900, func(pl, _i):
		var on: bool = pl.move_state == Player.Move.WALLRUN
		if OS.has_environment("WW_DEBUG") and pl.tick_count % 6 == 0:
			print("  ww ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " runs ", ww["runs"])
		if on and not ww["was"]:
			ww["runs"] += 1
			ww["t"] = 0
		ww["was"] = on
		var inp: PlayerInput = _run_jump(40.0).call(pl, 0)
		if on:
			ww["t"] += 1
			inp.jump = ww["t"] == 30 and ww["runs"] == 1
		if ww["runs"] >= 1 and not on:
			inp.move_x = -127  # steer toward the other wall
		return inp, func(pl): return ww["runs"] >= 2 or (pl.on_floor and ww["runs"] >= 1))
	m["wall_to_wall"] = 1.0 if ww["runs"] >= 2 else 0.0

	# Wall-climb a 6 m wall: height gained, and no mantle (too tall), so you drop back down.
	sim.place(Vector3(400, 0.05, 8), 0.0)
	await sim.idle(5)
	var cl := {"top": 0.0, "climbed": false}
	await sim.run(400, func(pl, _i):
		if pl.move_state == Player.Move.CLIMB:
			cl["climbed"] = true
		cl["top"] = maxf(cl["top"], pl.global_position.y)
		return _run_jump(1.6).call(pl, 0), func(pl): return cl["climbed"] and pl.on_floor)
	m["climb_top"] = cl["top"] if cl["climbed"] else -1.0
	m["climb_6m_no_mantle"] = 1.0 if p.global_position.y < 0.5 else 0.0

	# Mantle a 2.0 m ledge from a running jump.
	sim.place(Vector3(430, 0.05, 8), 0.0)
	await sim.idle(5)
	var mt := {"mantled": false}
	await sim.run(400, func(pl, _i):
		if pl.move_state == Player.Move.MANTLE:
			mt["mantled"] = true
		return _run_jump(1.4).call(pl, 0), func(pl): return mt["mantled"] and pl.move_state != Player.Move.MANTLE and pl.on_floor)
	m["mantle_2m_ok"] = 1.0 if mt["mantled"] and absf(p.global_position.y - 2.0) < 0.1 else 0.0

	# Climb then mantle onto a 3.2 m ledge.
	sim.place(Vector3(460, 0.05, 8), 0.0)
	await sim.idle(5)
	var cm := {"climbed": false, "mantled": false}
	await sim.run(500, func(pl, _i):
		if pl.move_state == Player.Move.CLIMB: cm["climbed"] = true
		if pl.move_state == Player.Move.MANTLE: cm["mantled"] = true
		return _run_jump(1.6).call(pl, 0), func(pl): return cm["mantled"] and pl.move_state != Player.Move.MANTLE and pl.on_floor)
	m["climb_mantle_3m_ok"] = 1.0 if cm["climbed"] and cm["mantled"] and absf(p.global_position.y - 3.2) < 0.1 else 0.0

	# Vault the 0.6 m ledge at run speed: speed kept.
	sim.place(Vector3(230, 0.05, -10), 0.0)
	await sim.idle(5)
	var vt := {"before": 0.0, "vaulted": false}
	await sim.run(300, func(pl, _i):
		if pl.move_state == Player.Move.MANTLE:
			vt["vaulted"] = true
		elif not vt["vaulted"]:
			vt["before"] = pl.hspeed
		return PlayerInput.make(0, 1), func(pl): return vt["vaulted"] and pl.move_state == Player.Move.GROUND)
	await sim.run(2, _fwd)
	m["vault_keep_ratio"] = p.hspeed / maxf(vt["before"], 0.01) if vt["vaulted"] else 0.0



## Owner: "if i hold space on a staircase i start climbing the air and the stairs also dont work".
func _stair_metrics(m: Dictionary) -> void:
	for spec in [[500.0, "walk", 2.4], [500.0, "hop", 2.4], [530.0, "hop", 4.8]]:
		sim.place(Vector3(spec[0], 0.05, 3.0), 0.0)
		await sim.idle(5)
		var sr := {"top": 0.0, "climb": 0, "mantle": 0}
		var hop: bool = spec[1] == "hop"
		await sim.run(720, func(pl, _i):
			sr["top"] = maxf(sr["top"], pl.global_position.y)
			if pl.move_state == Player.Move.CLIMB: sr["climb"] += 1
			if pl.move_state == Player.Move.MANTLE: sr["mantle"] += 1
			if OS.has_environment("STAIR_DEBUG") and pl.tick_count % 10 == 0:
				print("  stair ", spec[1], " ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " floor ", pl.on_floor)
			return PlayerInput.make(0, 1, hop and pl.on_floor and not pl.prev_jump), func(pl): return pl.global_position.z < -5.0 and pl.on_floor)
		var key := "stairs%s_%s" % ["30" if spec[0] == 500.0 else "60", spec[1]]
		m[key + "_climbs"] = float(sr["climb"])
		if spec[0] == 500.0:
			m[key + "_reach_top"] = 1.0 if p.global_position.z < -5.0 and absf(p.global_position.y - 2.4) < 0.05 else 0.0
			m[key + "_mantles"] = float(sr["mantle"])
		m[key + "_max_over_floor"] = sr["top"] - p.global_position.y if p.global_position.z < -5.0 else sr["top"]


## Owner: wall-run / climb "lock u into the action and dont allow u to cancel quickly or jump out".
func _cancel_metrics(m: Dictionary) -> void:
	# Wall-run (wall on the right), then steer left, away from it: off within a few ticks.
	sim.place(Vector3(299.45, 2.5, 50), 0.0, Vector3(0, 0, -8.0))
	var wr := {"on": -1, "off": -1, "i": 0}
	await sim.run(400, func(pl, _i):
		wr["i"] += 1
		if pl.move_state == Player.Move.WALLRUN and wr["on"] < 0:
			wr["on"] = wr["i"]
		var steer: bool = wr["on"] >= 0 and wr["i"] >= wr["on"] + 30
		if steer and wr["off"] < 0 and pl.move_state != Player.Move.WALLRUN:
			wr["off"] = wr["i"]
		return PlayerInput.make(-1 if steer else 0, 1), func(pl): return wr["off"] >= 0)
	m["wallrun_steer_off_ticks"] = float(wr["off"] - wr["on"] - 30) if wr["off"] >= 0 else 999.0

	# Wall-climb the 6 m wall, crouch 0.1 s in: off the wall the next tick.
	sim.place(Vector3(400, 0.05, 8), 0.0)
	await sim.idle(5)
	var cc := {"t": 0, "off": -1}
	await sim.run(400, func(pl, _i):
		var inp: PlayerInput = _run_jump(1.6).call(pl, 0)
		if pl.move_state == Player.Move.CLIMB or cc["t"] > 0:
			cc["t"] += 1
		if cc["t"] >= 12:
			inp.crouch = true
			if cc["off"] < 0 and pl.move_state != Player.Move.CLIMB:
				cc["off"] = cc["t"] - 12
		return inp, func(pl): return cc["off"] >= 0)
	m["climb_crouch_off_ticks"] = float(cc["off"]) if cc["off"] >= 0 else 999.0

	# Wall-climb, turn 135 deg and jump: kicks off toward where you look (+X+Z), not straight
	# back (+Z only).
	sim.place(Vector3(400, 0.05, 8), 0.0)
	await sim.idle(5)
	var tk := {"t": 0, "vz": 0.0, "done": false}
	await sim.run(400, func(pl, _i):
		var inp: PlayerInput = _run_jump(1.6).call(pl, 0)
		if pl.move_state == Player.Move.CLIMB:
			tk["t"] += 1
			if tk["t"] == 10:
				inp.look_yaw = int(round(0.75 * PI * PlayerInput.LOOK_Q))
			elif tk["t"] == 12:
				inp.jump = true
		return inp, func(pl):
		if tk["t"] >= 12 and not tk["done"] and pl.since_jump == 0.0:
			tk["done"] = true
			tk["vz"] = pl.velocity.x
		return tk["done"])
	m["climb_turn_kick_vx"] = tk["vz"]

	# Mantle the 2 m ledge, pull back early: let go and drop to the floor.
	sim.place(Vector3(430, 0.05, 8), 0.0)
	await sim.idle(5)
	var mc := {"t": 0}
	await sim.run(400, func(pl, _i):
		if pl.move_state == Player.Move.MANTLE or mc["t"] > 0:
			mc["t"] += 1
		if mc["t"] >= 6:
			return PlayerInput.make(0, -1)
		return _run_jump(1.4).call(pl, 0), func(pl): return mc["t"] >= 6 and pl.on_floor)
	m["mantle_back_drops"] = 1.0 if p.global_position.y < 0.2 else 0.0

	# Mantle the 2 m ledge and press jump mid-pull-up: you jump off the top straight away.
	sim.place(Vector3(430, 0.05, 8), 0.0)
	await sim.idle(5)
	var mj := {"t": 0, "end": -1, "jumped": -1, "i": 0}
	await sim.run(400, func(pl, _i):
		mj["i"] += 1
		if pl.move_state == Player.Move.MANTLE:
			mj["t"] += 1
		elif mj["t"] > 0 and mj["end"] < 0:
			mj["end"] = mj["i"]
			mj["exit"] = pl.hspeed
		if mj["t"] > 0:
			return PlayerInput.make(0, 1, mj["t"] == 15 and pl.move_state == Player.Move.MANTLE)
		return _run_jump(1.4).call(pl, 0), func(pl):
		if mj["end"] >= 0 and mj["jumped"] < 0 and pl.since_jump == 0.0:
			mj["jumped"] = mj["i"]
		return mj["jumped"] >= 0 or (mj["end"] >= 0 and mj["i"] > mj["end"] + 60))
	m["mantle_jump_delay_ticks"] = float(mj["jumped"] - mj["end"]) if mj["jumped"] >= 0 else 999.0
	m["mantle_pop_exit_speed"] = mj.get("exit", 0.0)



## Owner: "u lose too much speed jumping out of a slide". A human lets go of crouch and then
## presses jump a few ticks later, so measure that, not just a perfect same-tick jump.
## Speed kept = speed 10 ticks after landing (holding forward) / speed when the slide ends.
func _slidehop_metrics(m: Dictionary) -> void:
	for gap in [0, 4, 8]:
		sim.place(Vector3(160, 0.05, 250), 0.0)
		await sim.idle(5)
		await sim.run(240, _fwd)
		var sh := {"t": 0, "v0": 0.0, "phase": 0, "after": 0}
		await sim.run(900, func(pl, _i):
			sh["t"] += 1
			var slide_ticks := 36
			if sh["t"] <= slide_ticks:
				return PlayerInput.make(0, 1, false, true)
			if sh["phase"] == 0:
				sh["v0"] = pl.hspeed
				sh["phase"] = 1
			var k: int = sh["t"] - slide_ticks - 1
			var crouch: bool = gap == 0 and k == 0
			var jump: bool = k == gap
			if sh["phase"] == 1 and k > gap and pl.on_floor:
				sh["phase"] = 2
			if sh["phase"] == 2:
				sh["after"] += 1
			return PlayerInput.make(0, 1, jump, crouch), func(_pl): return sh["after"] >= 10)
		m["slidehop_keep_gap%d" % gap] = p.hspeed / maxf(sh["v0"], 0.01)



## Owner: "holding jump should cause climbing no matter what when facing a wall". From a
## standstill at the 6 m wall, and from a slow walk with no forward key once airborne.
func _climb_hold_metrics(m: Dictionary) -> void:
	for spec in [["climb_hold_standing", 0.0], ["climb_hold_walk_noforward", 2.0]]:
		sim.place(Vector3(400, 0.05, 0.8), 0.0, Vector3(0, 0, -float(spec[1])))
		await sim.idle(3)
		var ch := {"climbed": false, "top": 0.0}
		await sim.run(240, func(pl, _i):
			if pl.move_state == Player.Move.CLIMB:
				ch["climbed"] = true
			ch["top"] = maxf(ch["top"], pl.global_position.y)
			if OS.has_environment("CLIMB_DEBUG") and spec[0] == "climb_hold_standing" and pl.tick_count % 3 == 0:
				print("  ch ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " floor ", pl.on_floor, " wt ", pl.wall_time)
			return PlayerInput.make(0, 0, true), func(pl): return ch["climbed"] and pl.on_floor)
		m[spec[0]] = 1.0 if ch["climbed"] else 0.0
		m[spec[0] + "_top"] = ch["top"]



## Wall jump: slide (and run) into the long wall at an angle and press jump: off it at once,
## speed kept. Then the Bezel tech.
func _tech_metrics(m: Dictionary) -> void:
	# Running in (no crouch), a shallow approach is a wall-run now (wall-run first), and a press in
	# its first wallrun_settle is eaten as the run starting: the run case presses once that's over,
	# a deliberate jump off the run. Crouch held in the slide lets go of a run, so it bounces.
	for spec in [["slide", true], ["run", false]]:
		sim.place(Vector3(297.5, 0.05, 40), 0.0, Vector3.ZERO, 0)
		await sim.run(10, _fwd)
		p.velocity = Vector3(3.5, 0, -8.0)  # heading for the wall on the right at an angle
		var wb := {"i": 0, "before": 0.0, "after": 0.0, "vx": 0.0, "done": false, "named": false, "press": -1}
		await sim.run(200, func(pl, _i):
			wb["i"] += 1
			# Jump off the ground first (a ground press is a normal jump), then press again in the
			# air as you reach the wall.
			var hop: bool = pl.on_floor and pl.global_position.x > 298.3 and wb["press"] < 0
			var near: bool = pl.global_position.x > 299.3 and not pl.on_floor \
					and (pl.move_state != Player.Move.WALLRUN or pl.wall_time >= pl.wallrun_settle)
			var jump: bool = hop or (near and not wb["done"] and wb["press"] < 0 and not pl.prev_jump)
			if jump and near:
				wb["press"] = wb["i"]
				wb["before"] = pl.hspeed
				if OS.has_environment("WJ_DEBUG"):
					print("  wj press ", spec[0], " pos ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " floor ", pl.on_floor)
			if OS.has_environment("WJ_DEBUG") and pl.global_position.x > 298.0 and wb["i"] % 2 == 0 and wb["i"] < 120:
				print("  wj t ", spec[0], " ", pl.global_position, " v ", pl.velocity, " ", Player.Move.keys()[pl.move_state], " floor ", pl.on_floor, " jump ", jump)
			if OS.has_environment("WJ_DEBUG") and wb["press"] >= 0 and wb["i"] <= wb["press"] + 3:
				print("  wj after ", spec[0], " v ", pl.velocity, " tech '", pl.last_tech, "' ", Player.Move.keys()[pl.move_state])
			return PlayerInput.make(0.4, 1, jump, spec[1] and not wb["done"]), func(pl):
			if wb["press"] >= 0 and not wb["done"] and pl.last_tech == "wall jump":
				wb["done"] = true
				wb["named"] = true
				wb["after"] = pl.hspeed
				wb["vx"] = pl.velocity.x
				wb["delay"] = wb["i"] - wb["press"]
			return wb["done"] or (wb["press"] >= 0 and wb["i"] > wb["press"] + 20))
		m["walljump_%s_fires" % spec[0]] = 1.0 if wb["named"] else 0.0
		m["walljump_%s_keep" % spec[0]] = wb["after"] / maxf(wb["before"], 0.01) if wb["named"] else 0.0
		m["walljump_%s_out_vx" % spec[0]] = -wb["vx"]
		m["walljump_%s_delay_ticks" % spec[0]] = float(wb.get("delay", 99))

	# Perfect shift: bleeding in Still at 11 m/s, shift up yourself: a speed kick.
	sim.place(Vector3(0, 0.05, -300), 0.0, Vector3.ZERO, 0)
	await sim.run(12, func(_pl, _i): return PlayerInput.make(0, 1))  # land first
	p.velocity = Vector3(0, 0, -11.0)  # bleeding in Still (over its 10 m/s)
	var before := p.hspeed
	await sim.run(1, func(_pl, _i): return PlayerInput.make(0, 1, false, false, 1))
	m["perfect_shift_gain"] = p.hspeed - before
	m["perfect_shift_named"] = 1.0 if p.last_tech.contains("perfect") else 0.0
	# A plain shift (in band, not bleeding) gives nothing.
	sim.place(Vector3(0, 0.05, -300), 0.0, Vector3.ZERO, 0)
	await sim.run(12, func(_pl, _i): return PlayerInput.make(0, 1))  # land first
	p.velocity = Vector3(0, 0, -9.8)  # in Still's band, shiftable, not bleeding
	before = p.hspeed
	await sim.run(1, func(_pl, _i): return PlayerInput.make(0, 1, false, false, 1))
	m["plain_shift_gain"] = p.hspeed - before

	# Phase slide: slide at ~9.8, shift up: a burst.
	sim.place(Vector3(40, 0.05, -300), 0.0, Vector3(0, 0, -8.0), 0)  # the slide boost lands it near 9.8: no bleed, no perfect shift
	await sim.run(12, func(_pl, _i): return PlayerInput.make(0, 1))  # land first
	await sim.run(3, func(_pl, _i): return PlayerInput.make(0, 1, false, true))
	before = p.hspeed
	await sim.run(1, func(_pl, _i): return PlayerInput.make(0, 1, false, true, 1))
	m["phase_slide_gain"] = p.hspeed - before



## Shift cancel: climb the 6 m wall in Drift, shift down mid-air after the climb, and you can
## climb again before landing.
func _shift_cancel_metric(m: Dictionary) -> void:
	sim.place(Vector3(400, 0.05, 0.7), 0.0, Vector3.ZERO, 1)
	var sc := {"i": 0, "climbs": 0, "was": false, "shifted": false}
	await sim.run(240, func(pl, _i):
		sc["i"] += 1
		var on: bool = pl.move_state == Player.Move.CLIMB
		if on and not sc["was"]:
			sc["climbs"] += 1
		sc["was"] = on
		var shift := 0
		if sc["climbs"] == 1 and not on and not sc["shifted"]:
			shift = -1
			sc["shifted"] = true
		# Hold jump for the first climb, let go, then hold again after the shift.
		var hold: bool = sc["i"] < 45 or (sc["shifted"] and sc["i"] > 60)
		return PlayerInput.make(0, 0, hold, false, shift), func(pl): return sc["climbs"] >= 2 or (pl.on_floor and sc["i"] > 20))
	m["shift_cancel_reclimb"] = 1.0 if sc["climbs"] >= 2 else 0.0



## Owner: "slide is too spammy". Tap crouch every 0.25 s for 3 s while running: at most one
## slide per second gets through.
func _slide_spam_metric(m: Dictionary) -> void:
	sim.place(Vector3(80, 0.05, 260), 0.0, Vector3(0, 0, -8.0), 0)
	var sp := {"i": 0, "slides": 0}
	var cb := func(): sp["slides"] += 1
	p.slide_started.connect(cb)
	await sim.run(360, func(_pl, _i):
		sp["i"] += 1
		return PlayerInput.make(0, 1, false, sp["i"] % 30 < 6))
	p.slide_started.disconnect(cb)
	m["slide_spam_count_3s"] = float(sp["slides"])



## Momentum tech: perfect landing (vs a late jump), slope boost, slide long-jump.
func _momentum_metrics(m: Dictionary) -> void:
	# Three hops from a run; jump on the landing tick vs 10 ticks after landing.
	for spec in [["perfect", 0], ["late", 10]]:
		sim.place(Vector3(140, 0.05, 250), 0.0, Vector3.ZERO, 0)
		await sim.run(200, _fwd)
		var v0 := p.hspeed
		var hp := {"hops": 0, "wait": 0, "techs": 0, "air": false}
		await sim.run(600, func(pl, _i):
			if not pl.on_floor:
				hp["air"] = true
			var jump := false
			if pl.on_floor:
				if hp["air"]:
					hp["wait"] += 1
				jump = hp["hops"] == 0 or (hp["air"] and hp["wait"] > int(spec[1]))
				if jump:
					hp["hops"] += 1
					hp["air"] = false
					hp["wait"] = 0
			if pl.last_tech == "perfect landing":
				hp["techs"] += 1
			return PlayerInput.make(0, 1, jump and not pl.prev_jump), func(pl): return hp["hops"] > 3 and pl.on_floor and not hp["air"])
		m["hops_%s_keep" % spec[0]] = p.hspeed / maxf(v0, 0.01)
		m["hops_%s_techs" % spec[0]] = float(hp["techs"])

	# Slope boost: falling onto the 17 deg ramp while moving down it.
	sim.place(Vector3(-240.0, 63.0, 185.0), 0.0, Vector3(0, -2.0, -6.0))
	var sb := {"before": 0.0, "after": 0.0, "landed": false, "t": ""}
	await sim.run(240, func(pl, _i):
		if not pl.on_floor:
			sb["before"] = pl.hspeed
		elif not sb["landed"]:
			sb["landed"] = true
			sb["after"] = pl.hspeed
			sb["t"] = pl.last_tech
		return PlayerInput.make(0, 1), func(pl): return sb["landed"])
	m["slope_boost_gain"] = sb["after"] - sb["before"]

	# Slide long-jump vs a running jump from the same speed: distance in the air.
	for spec in [["run_jump", false], ["slide_jump", true]]:
		sim.place(Vector3(60, 0.05, -100), 0.0, Vector3(0, 0, -8.0), 0)
		await sim.run(12, _fwd)
		p.velocity = Vector3(0, 0, -8.5)
		var lj := {"i": 0, "z0": 0.0, "dist": 0.0, "up": false}
		await sim.run(240, func(pl, _i):
			lj["i"] += 1
			var crouch: bool = spec[1] and lj["i"] <= 4
			var jump: bool = lj["i"] == 4
			if lj["i"] == 5:
				lj["z0"] = pl.global_position.z
				lj["up"] = true
			return PlayerInput.make(0, 1, jump, crouch), func(pl): return lj["up"] and lj["i"] > 8 and pl.on_floor)
		m[spec[0] + "_dist"] = absf(p.global_position.z - lj["z0"])
	m["long_jump_extra"] = m["slide_jump_dist"] - m["run_jump_dist"]



## Ledge pop from a climb, coil, side dodge.
func _air_tech_metrics(m: Dictionary) -> void:
	# Climb the 3.2 m ledge holding jump, let go, press again: pop over the top at speed.
	sim.place(Vector3(460, 0.05, 1.0), 0.0, Vector3.ZERO)
	var lp := {"i": 0, "climbing": false, "released": false, "popped": false, "exit": 0.0}
	await sim.run(300, func(pl, _i):
		lp["i"] += 1
		if pl.move_state == Player.Move.CLIMB:
			lp["climbing"] = true
		var hold: bool = lp["i"] < 30
		var up_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		var press: bool = lp["climbing"] and lp["i"] >= 34 and up_wall and not lp["popped"]
		if pl.last_tech == "ledge pop":
			lp["popped"] = true
		return PlayerInput.make(0, 1, hold or press), func(pl):
		if lp["popped"] and pl.move_state != Player.Move.MANTLE and pl.on_floor:
			lp["exit"] = pl.hspeed
			return true
		return false)
	m["ledge_pop_climb"] = 1.0 if lp["popped"] and absf(p.global_position.y - 3.2) < 0.15 else 0.0
	m["dodge_named"] = 0.0
	m["ledge_pop_exit_speed"] = lp["exit"]

	# Coil: a standing jump, crouch near the apex: feet rise about 0.8 m above a plain jump's.
	for spec in [["plain", false], ["coil", true]]:
		sim.place(Vector3(60, 0.05, -160), 0.0, Vector3.ZERO)
		await sim.idle(15)
		var cl := {"i": 0, "top": 0.0}
		await sim.run(200, func(pl, _i):
			cl["i"] += 1
			cl["top"] = maxf(cl["top"], pl.global_position.y)
			return PlayerInput.make(0, 0, cl["i"] == 1, spec[1] and cl["i"] > 15), func(pl): return cl["i"] > 10 and pl.on_floor)
		m["coil_%s_feet_top" % spec[0]] = cl["top"]
	m["coil_lift"] = m["coil_coil_feet_top"] - m["coil_plain_feet_top"]

	# Side dodge: standing, jump with only D held: a sideways hop.
	sim.place(Vector3(80, 0.05, -160), 0.0, Vector3.ZERO)
	await sim.idle(15)
	var dg := {"i": 0}
	await sim.run(2, func(_pl, _i):
		dg["i"] += 1
		return PlayerInput.make(1, 0, dg["i"] == 1))
	m["dodge_side_speed"] = p.velocity.x
	m["dodge_named"] = 1.0 if p.last_tech == "dodge" or p.velocity.x > 4.0 else 0.0
	# Running at 8 m/s, dodge: no speed gained overall.
	sim.place(Vector3(100, 0.05, -160), 0.0, Vector3.ZERO)
	await sim.run(150, _fwd)
	var before := p.hspeed
	var dr := {"i": 0}
	await sim.run(2, func(_pl, _i):
		dr["i"] += 1
		return PlayerInput.make(1, 0, dr["i"] == 1))
	m["dodge_run_keep"] = p.hspeed / maxf(before, 0.01)



## Owner: "a dominant strat of just holding slide and b hopping". Hold crouch, hop on every
## landing for 6 s from 9 m/s: you must end slower than you started.
func _crouch_hop_metric(m: Dictionary) -> void:
	sim.place(Vector3(-300, 0.05, 300), 0.0, Vector3.ZERO)
	await sim.run(12, _fwd)
	p.velocity = Vector3(0, 0, -9.0)
	var crouch_hop := func(pl, _i): return PlayerInput.make(0, 1, pl.on_floor and not pl.prev_jump, true)
	await sim.run(120, crouch_hop)  # past the first (real, boosted) slide
	var v1 := p.hspeed
	await sim.run(600, crouch_hop)
	m["crouch_hop_6s_ratio"] = p.hspeed / v1



## Directional wall jump: wall-running with the wall on the right, look 50 deg left (away)
## and jump: you leave closer to where you look than a straight jump would.
func _walljump_aim_metric(m: Dictionary) -> void:
	for spec in [["straight", 0.0], ["aimed", 50.0]]:
		sim.place(Vector3(299.45, 2.5, 50), 0.0, Vector3(0, 0, -8.0))
		var wa := {"t": 0, "dir": Vector3.ZERO, "look": Vector3.ZERO, "done": false}
		await sim.run(200, func(pl, _i):
			var inp := PlayerInput.make(0, 1)
			if pl.move_state == Player.Move.WALLRUN:
				wa["t"] += 1
				if wa["t"] == 30:
					inp.look_yaw = -int(round(deg_to_rad(float(spec[1])) * PlayerInput.LOOK_Q))
				elif wa["t"] == 32:
					inp.jump = true
			return inp, func(pl):
			if wa["t"] >= 32 and not wa["done"] and pl.since_jump == 0.0:
				wa["done"] = true
				wa["dir"] = Vector3(pl.velocity.x, 0, pl.velocity.z).normalized()
				wa["look"] = Basis(Vector3.UP, pl.yaw) * Vector3.FORWARD
			return wa["done"])
		m["walljump_%s_look_dot" % spec[0]] = (wa["dir"] as Vector3).dot(wa["look"])
		m["walljump_%s_out" % spec[0]] = -(wa["dir"] as Vector3).x



## Owner: Bezel boosts pushed you into the next band's bleed. Sliding in Drift at 9.3 m/s
## (collapsing), shift down to catch it: a perfect shift and a phase slide at once (+2.2 m/s
## uncapped) would put you over Still's 10 m/s top. You must land under it.
func _boost_bleed_metric(m: Dictionary) -> void:
	sim.place(Vector3(40, 0.05, -400), 0.0, Vector3.ZERO, 1)
	await sim.run(12, _fwd)
	p.velocity = Vector3(0, 0, -8.0)
	await sim.run(3, func(_pl, _i): return PlayerInput.make(0, 1, false, true))  # slide
	p.velocity = Vector3(0, 0, -9.3)
	await sim.run(1, func(_pl, _i): return PlayerInput.make(0, 1, false, true, -1))
	m["boost_shifted_down"] = 1.0 if Dims.dim() == 0 and p.last_tech.contains("perfect") else 0.0
	m["boost_stays_under_band_top"] = 1.0 if p.hspeed <= Tuning.band_max(Dims.dim()) else 0.0
