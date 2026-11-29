extends Node
## Ground turning, measured (owner 2026-11-18: "turns can be done on a dime"). For each turn model
## (snap, the default, and carve's tight / medium / loose presets) a runner holding W at a set speed
## flicks the view 45, 90 or 180 degrees left and keeps holding W. Flow is held fixed so the speed
## is the run speed. Writes qa/out/turning/turning.json and prints a table.
## TURN_ONLY=snap (or carve:medium) measures one config.

var sim: Sim
var p: Player
var arena: Arena
const DT := 1.0 / 120.0
var _flow := 0.0


func _ready() -> void:
	var t := T.new("turning")
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	t.check("default turn model is snap", p.turn_model == "snap" or OS.get_environment("BEZEL_TURN") != "", p.turn_model)
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(3000, 1, 3000))
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()
	var configs := ["snap", "carve:tight", "carve:medium", "carve:loose"]
	if OS.has_environment("TURN_ONLY"):
		configs = [OS.get_environment("TURN_ONLY")]
	var out := {}
	for c in configs:
		_use(c)
		var m := {}
		for v in [8.0, 12.0, 15.0]:
			for th in [45.0, 90.0, 180.0]:
				m["%d@%d" % [int(th), int(v)]] = _flick(v, th)
		var rates := {}
		for v in [3.0, 4.5, 6.0, 8.0, 10.0, 12.0, 15.0]:
			rates[str(int(v * 10) / 10.0)] = _flick(v, 90.0)["peak_rate"]
		m["peak_rate_90"] = rates
		m["sweep90@12"] = _flick(12.0, 90.0, 0.25)  # a quick mouse swing, not a flick
		m["start_t90"] = _start()
		m["stop_time"] = _stop(8.0, 0)
		m["strafe@8"] = _strafe(8.0)
		for v in [12.0, 15.0]:
			m["hop90@%d" % int(v)] = _flick(v, 90.0, 0.0, "hop")
			m["live90@%d" % int(v)] = _flick(v, 90.0, 0.0, "live")
			m["live180@%d" % int(v)] = _flick(v, 180.0, 0.0, "live")
			m["wd@%d" % int(v)] = _keys(v, 1, 1, 0.5)     # W+D held 0.5 s: how far right
			m["dtap@%d" % int(v)] = _keys(v, 0, 1, 0.2)   # D alone for 0.2 s, then W: how far right
			m["stop_s@%d" % int(v)] = _stop(v, -1)
			m["stop_let_go@%d" % int(v)] = _stop(v, 0)
		m["steady_turns"] = _steady()
		out[c] = m
	_print(out)
	DirAccess.make_dir_recursive_absolute("res://qa/out/turning")
	var f := FileAccess.open("res://qa/out/turning/turning.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  ", true))
	f.close()
	if out.has("snap") and out.has("carve:medium"):
		var s: Dictionary = out["snap"]
		var c: Dictionary = out["carve:medium"]
		t.check("carve: starting is as crisp as snap", absf(float(c["start_t90"]) - float(s["start_t90"])) < 0.06, "%s vs %s" % [c["start_t90"], s["start_t90"]])
		t.check("carve: stopping is as crisp as snap", absf(float(c["stop_time"]) - float(s["stop_time"])) < 0.02, "%s vs %s" % [c["stop_time"], s["stop_time"]])
		t.check("carve: slow turns stay tight (90 deg at 3 m/s)", float(c["peak_rate_90"]["3.0"]) > 8.0, str(c["peak_rate_90"]["3.0"]))
		t.check("carve: a 90 at 15 m/s is wider than snap", float(c["90@15"]["overshoot"]) > float(s["90@15"]["overshoot"]) + 2.0, "%s vs %s m" % [c["90@15"]["overshoot"], s["90@15"]["overshoot"]])
		t.check("carve: a 45 at 15 m/s keeps its speed", float(c["45@15"]["v_min"]) > 13.5, str(c["45@15"]["v_min"]))
		t.check("carve: a reversal at 12 m/s plants (costs speed)", float(c["180@12"]["v_min"]) < 4.5, str(c["180@12"]["v_min"]))
		t.check("carve: a reversal at 12 m/s still takes under a second", float(c["180@12"]["t_reverse"]) < 1.0, str(c["180@12"]["t_reverse"]))
		t.check("carve: holding back stops you as fast as letting go (15 m/s)", float(c["stop_s@15"]) <= float(c["stop_let_go@15"]) + 0.02, "%s vs %s" % [c["stop_s@15"], c["stop_let_go@15"]])
		t.check("carve: a hop turns no faster than a carve (90 at 15)", float(c["hop90@15"]["t_align"]) >= float(c["live90@15"]["t_align"]) - 0.1, "%s vs %s" % [c["hop90@15"]["t_align"], c["live90@15"]["t_align"]])
		t.check("carve: a hop-turn is no speed source (90 at 15)", float(c["hop90@15"]["v_1s"]) <= 15.3, str(c["hop90@15"]["v_1s"]))
		t.check("carve: a reversal at 15 takes longer to win back than snap", float(c["live180@15"]["t_back90"]) > float(s["live180@15"]["t_back90"]) + 0.3, "%s vs %s" % [c["live180@15"]["t_back90"], s["live180@15"]["t_back90"]])
		t.check("carve: strafing still moves you sideways", float(c["strafe@8"]["side_0.3s"]) > 0.6, str(c["strafe@8"]["side_0.3s"]))
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _use(c: String) -> void:
	var parts := c.split(":")
	p.turn_model = parts[0]
	if parts.size() > 1:
		p.apply_carve_preset(parts[1])


func _in_live(fwd: int, side := 0, look := 0, jump := false) -> Callable:
	return func(_pl: Player, _k) -> PlayerInput:
		var i := PlayerInput.make(side, fwd, jump)
		i.look_yaw = look
		return i


func _in(fwd: int, side := 0, look := 0) -> Callable:
	return func(pl: Player, _k) -> PlayerInput:
		pl.flow = _flow
		var i := PlayerInput.make(side, fwd)
		i.look_yaw = look
		return i


## live: flow is set once and then left to the sim (so a turn can cost flow), no speed limit.
func _setup(v: float, live := false) -> void:
	_flow = clampf((v - p.max_speed_u * Player.UNIT) / p.flow_bonus, 0.0, 1.0)
	sim.place(Vector3(0, 0.02, 0), 0.0)
	sim.idle(20)
	p.flow = _flow
	if not live:
		p.speed_limit = v  # run speed is exactly v (below 8.1 m/s too)
	p.velocity = Vector3(0, 0, -v)
	sim.run(60, _in(1) if not live else _in_live(1))


## Turn theta degrees left (spread over `over` seconds; 0 = one-tick flick) holding W.
## style "live": flow left to the sim; "hop": flow live and jump pressed on the flick tick.
func _flick(v: float, theta: float, over := 0.0, style := "") -> Dictionary:
	var live := style != ""
	_setup(v, live)
	var v0 := p.hspeed
	var start := p.global_position
	var target := Vector3.FORWARD.rotated(Vector3.UP, deg_to_rad(theta))
	var old_fwd := Vector3.FORWARD
	var n_turn := maxi(1, int(round(over / DT)))
	var total := -int(round(deg_to_rad(theta) * PlayerInput.LOOK_Q))
	var r := {"flow_1s": 0.0, "v0": snappedf(v0, 0.01), "v_min": v0, "t_align": -1.0, "v_align": 0.0, "v_1s": 0.0, "overshoot": 0.0,
		"t_reverse": -1.0, "t_back90": -1.0, "peak_rate": 0.0}
	var prev_h := atan2(-p.velocity.x, -p.velocity.z)
	var given := 0
	for k in 360:
		var look := 0
		if k < n_turn:
			look = int(round(float(total) * (k + 1) / n_turn)) - given
			given += look
		sim.run(1, _in_live(1, 0, look, style == "hop" and k < 2) if live else _in(1, 0, look))
		var hv := Vector3(p.velocity.x, 0, p.velocity.z)
		var s := hv.length()
		var tt := (k + 1) * DT
		r["v_min"] = minf(r["v_min"], s)
		r["overshoot"] = maxf(r["overshoot"], (p.global_position - start).dot(old_fwd))
		if s > 0.5:
			var h := atan2(-hv.x, -hv.z)
			var dh := absf(wrapf(h - prev_h, -PI, PI))
			if s > 1.0 and k > 0:
				r["peak_rate"] = maxf(r["peak_rate"], dh / DT)
			prev_h = h
		var aligned := s > 1.0 and hv.normalized().dot(target) > cos(deg_to_rad(5.0))
		if r["t_align"] < 0.0 and aligned:
			r["t_align"] = tt
			r["v_align"] = s
		if r["t_reverse"] < 0.0 and hv.dot(target) > 4.0:
			r["t_reverse"] = tt
		if r["t_back90"] < 0.0 and aligned and s >= 0.9 * v0:
			r["t_back90"] = tt
		if absf(tt - 1.0) < DT * 0.5:
			r["v_1s"] = s
			r["flow_1s"] = p.flow
	for key in r:
		r[key] = snappedf(float(r[key]), 0.01)
	if theta < 170.0:
		r.erase("t_reverse")
	return r


func _start() -> float:
	_flow = 0.0
	sim.place(Vector3(0, 0.02, 0), 0.0)
	sim.idle(20)
	for k in 240:
		sim.run(1, _in(1))
		if p.hspeed >= 0.9 * p.max_speed:
			return snappedf((k + 1) * DT, 0.001)
	return -1.0


func _stop(v: float, fwd: int) -> float:
	_setup(v)
	for k in 240:
		sim.run(1, _in(fwd))
		if (p.hspeed < 0.1 if fwd == 0 else -p.velocity.z < 0.1):  # holding S: until you stop going forward
			return snappedf((k + 1) * DT, 0.001)
	return -1.0


## Running forward at v, switch to holding D only: how far sideways in 0.3 s and the speed kept.
func _strafe(v: float) -> Dictionary:
	_setup(v)
	var x0 := p.global_position.x
	sim.run(36, _in(0, 1))
	return {"side_0.3s": snappedf(p.global_position.x - x0, 0.01), "v_0.3s": snappedf(p.hspeed, 0.01)}


## Running forward at v (live flow), hold (side, fwd) keys for `secs`, then W: metres moved right
## after 0.6 s and the speed then.
func _keys(v: float, fwd: int, side: int, secs: float) -> Dictionary:
	_setup(v, true)
	var x0 := p.global_position.x
	var n := int(round(secs / DT))
	sim.run(n, _in_live(fwd, side))
	sim.run(72 - n, _in_live(1))
	return {"right_0.6s": snappedf(p.global_position.x - x0, 0.01), "v_0.6s": snappedf(p.hspeed, 0.01)}


## The envelope's turn table (tests/envelope_test.gd _turns): at v, hold W and turn the view at w
## rad/s for 2 s. Speed kept, and the turn the body actually made in the last second: its rate,
## radius (v / rate) and sideways acceleration (v x rate).
func _steady() -> Dictionary:
	var out := {}
	for v in [8.0, 11.0, 14.0]:
		var row := {}
		for w in [1.0, 1.5, 2.0, 3.0, 4.0]:
			_setup(v, true)
			var vmin := 99.0
			var turned := 0.0
			var hp := 0.0
			var vs := 0.0
			for k in 240:
				sim.run(1, _in_live(1, 0, -int(round(w * DT * PlayerInput.LOOK_Q))))
				if k > 12:
					vmin = minf(vmin, p.hspeed)
				var h := atan2(-p.velocity.x, -p.velocity.z)
				if k >= 120:
					vs += p.hspeed / 120.0
					turned += absf(wrapf(h - hp, -PI, PI))
				hp = h
			var rate := turned / (120.0 * DT)
			row[str(w)] = {"kept": snappedf(vmin / v, 0.01), "rate": snappedf(rate, 0.01),
				"radius": snappedf(vs / maxf(rate, 0.001), 0.1), "lat": snappedf(vs * rate, 0.1)}
		out[str(int(v))] = row
	return out


func _print(out: Dictionary) -> void:
	print("\nconfig          turn@v   v_min  t_align v_align  v_1s  overshoot  t_rev  t_back90  flow_1s")
	for c in out:
		for key in out[c]:
			var r = out[c][key]
			if key.contains("@") and r is Dictionary and r.has("v_min"):
				print("%-14s %8s  %5.2f   %5.2f   %5.2f  %5.2f   %6.2f   %5.2f  %5.2f   %4.2f" % [c, key, r["v_min"], r["t_align"], r["v_align"], r["v_1s"],
					r["overshoot"], r.get("t_reverse", 0.0), r["t_back90"], r["flow_1s"]])
		print("%-14s peak heading rate on a 90 (rad/s by m/s): %s" % [c, JSON.stringify(out[c]["peak_rate_90"])])
		var extra := {}
		for key in out[c]:
			if key.begins_with("wd") or key.begins_with("dtap") or key.begins_with("stop_"):
				extra[key] = out[c][key]
		print("%-14s keys %s" % [c, JSON.stringify(extra)])
		print("%-14s steady (v: w: kept/rate/radius/lat) %s" % [c, JSON.stringify(out[c]["steady_turns"])])
		print("%-14s start_t90 %.3f  stop %.3f  strafe %s" % [c, out[c]["start_t90"], out[c]["stop_time"], JSON.stringify(out[c]["strafe@8"])])
