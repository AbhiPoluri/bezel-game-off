extends Node
## M1 (docs/PROCGEN_ARCHITECTURE.md section 1): what the movement can do, measured on the real
## Player (physics model, 120 Hz) in a plain arena, written to data/procgen/envelope.json for the
## generator to size every gap, wall and turn from. Then the table's predictions are checked
## against fresh runs it wasn't built from.
##
## Frames: every trial runs toward -z; d is horizontal distance from the takeoff or entry point,
## dy height above it. Speeds in m/s.

var sim: Sim
var p: Player
var arena: Arena
var t := T.new("envelope")
const DT := 1.0 / 120.0

# Arena zones (far apart so they never see each other).
const JUMP_X := 2000.0      # a high platform over nothing: its edge at z = -200, top y = 40
const JUMP_TOP := 40.0
const JUMP_EDGE := -200.0
const WALL_X := 2500.0      # a wall in the air: its face at x = 2500, y 10..50, z -200..200
const CLIMB_Z := 0.0        # a 20 m wall on the floor: its face at z = 0, x 396..404
const RAMP_X := 3000.0      # downhill ramps, one per angle, every 30 m in x
const RAMP_TOP := 100.0
const RAMP_LEN := 150.0
const ANGLES := [6.0, 12.0, 17.0, 25.0]


func _ready() -> void:
	Player.default_model = "physics"
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	_build()
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()
	var env := {
		"_about": "Measured by tests/envelope_test.gd on the real Player (physics model). Frames: toward -z; d = horizontal distance, dy = height. m, s, m/s.",
		"version": 1,
		"bands": Tuning.bands(),
		"gear_rules": _gear_rules(),
		"constants": _constants(),
	}
	env["build_up"] = _build_up()
	env["slopes"] = _slopes()
	env["jumps"] = _jumps()
	env["landings"] = _landings()
	env["wallruns"] = _wallruns()
	env["walljumps"] = _walljumps()
	env["climbs"] = _climbs()
	env["turns"] = _turns()
	env["braking"] = _braking()
	_down_clamp()
	DirAccess.make_dir_recursive_absolute("res://data/procgen")
	var f := FileAccess.open("res://data/procgen/envelope.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(env, " ", false))
	f.close()
	_summary(env)
	_verify(env)
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _build() -> void:
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(1200, 1, 1200))
	arena.box(-1, Vector3(JUMP_X, JUMP_TOP - 0.5, 0), Vector3(20, 1, 400))
	arena.box(-1, Vector3(WALL_X + 0.5, 30, 0), Vector3(1, 40, 400))
	arena.box(-1, Vector3(400, 10, CLIMB_Z - 0.5), Vector3(8, 20, 1))
	for k in ANGLES.size():
		var x := RAMP_X + k * 30.0
		var a: float = ANGLES[k]
		var drop := RAMP_LEN * tan(deg_to_rad(a))
		arena.box(-1, Vector3(x, RAMP_TOP - 0.5, 15), Vector3(10, 1, 30))                 # a flat pad above
		arena.ramp(-1, x, 0.0, RAMP_TOP, -RAMP_LEN, RAMP_TOP - drop, 10.0)
		arena.box(-1, Vector3(x, RAMP_TOP - drop - 0.5, -RAMP_LEN - 40), Vector3(10, 1, 80))  # and a run-out below


# ---- helpers -------------------------------------------------------------------------------------

func _band_for(v: float) -> int:
	var d := 0
	for k in Tuning.dim_count():
		if v >= Tuning.band_min(k):
			d = k
	return d


## Flow so the run speed is about v (above it, the ground would scrub you back to run speed).
func _flow_for(v: float) -> float:
	if p.flow_bonus <= 0.0:
		return 0.0
	return clampf((v - p.max_speed_u * Player.UNIT) / p.flow_bonus, 0.0, 1.0)


func _start(pos: Vector3, vel: Vector3, flow := -1.0) -> void:
	var h := Vector3(vel.x, 0, vel.z)
	var yaw := atan2(-h.x, -h.z) if h.length() > 0.01 else 0.0
	sim.place(pos, yaw, vel, _band_for(h.length()))
	p.flow = _flow_for(h.length()) if flow < 0.0 else flow
	p.last_tech = ""


func _r(x: float, k := 2) -> float:
	return snappedf(x, pow(10.0, -k))


# ---- gear rules and constants (read, not measured) -------------------------------------------------

func _gear_rules() -> Dictionary:
	return {
		"shift_up_needs_band_min": true,
		"free_down": Tuning.flag("free_down"),
		"forced_up": Tuning.flag("forced_up", true),
		"collapse_time": Tuning.num("collapse_time"),
		"bleed_range": Tuning.num("bleed_range"),
		"down_clamp": Tuning.flag("down_clamp"),
		"note": "With free_down a downshift is allowed at any speed; with down_clamp it drops you to the lower band's max. A Still-only line can always be entered, but costs everything over 10 m/s: the puzzle is the trade, not a gate. Up is enforced by the band minimum, and collapse (under the minimum for collapse_time) drops a gear.",
	}


func _constants() -> Dictionary:
	var u := Player.UNIT
	return {
		"run_speed": _r(p.max_speed_u * u), "run_speed_full_flow": _r(p.max_speed_u * u + p.flow_bonus),
		"flow_build_s": p.flow_build, "stand_height": p.stand_height, "crouch_height": p.crouch_height,
		"radius": p.radius, "step_height": _r(p.step_height_u * u), "mantle_reach": p.mantle_reach,
		"vault_max": p.vault_max, "ledge_pop_reach": p.ledge_pop_reach, "phase_pop_reach": p.phase_pop_reach,
		"phase_pop_speed": p.phase_pop_speed, "wallrun_catch_angle": p.wallrun_catch_angle,
		"wallrun_min_speed": p.wallrun_min_speed, "wallrun_max_time": p.wallrun_max_time,
		"climb_min_entry": p.climb_min_entry, "climb_min_wall": p.climb_min_wall,
		"air_turn_rate": p.air_turn_rate, "slide_min_speed": _r(p.slide_min_speed_u * u),
		"coyote_time": p.coyote_time, "jump_buffer_time": p.jump_buffer_time,
	}


# ---- speed build-up on the flat ---------------------------------------------------------------------

func _build_up() -> Dictionary:
	_start(Vector3(0, 0.05, 500), Vector3.ZERO, 0.0)
	var start := p.global_position
	var rows := []
	var reach := {}
	var s := {"i": 0}
	sim.run(1440, func(pl, _k):
		s["i"] += 1
		var i: int = s["i"]
		var d := Vector2(pl.global_position.x - start.x, pl.global_position.z - start.z).length()
		if i % 6 == 0:
			rows.append([_r(i * DT), _r(d, 1), _r(pl.hspeed)])
		for target in [9.5, 13.5, 15.0]:
			if not reach.has(str(target)) and pl.hspeed >= target:
				reach[str(target)] = [_r(i * DT), _r(d, 1)]
		return PlayerInput.make(0, 1))
	return {"what": "standstill, hold forward on the flat, flow building: [t, d, v]", "rows": rows, "reach": reach,
		"top": rows[rows.size() - 1][2]}


# ---- slopes -----------------------------------------------------------------------------------------

func _slope_y(a: float, z: float) -> float:
	return RAMP_TOP + z * tan(deg_to_rad(a))  # z <= 0 down the ramp


func _slopes() -> Dictionary:
	var out := {}
	for k in ANGLES.size():
		var a: float = ANGLES[k]
		var x := RAMP_X + k * 30.0
		var row := {}
		# Downhill from 8 m/s: running, and sliding (crouch held).
		for mode in ["run", "slide"]:
			_start(Vector3(x, RAMP_TOP + 0.05, 2.0), Vector3(0, 0, -8.0), 0.0)
			var samples := []
			var last := {"d": -10.0}
			sim.run(1800, func(pl, _i):
				var d: float = 2.0 - pl.global_position.z
				if d - float(last["d"]) >= 5.0:
					last["d"] = d
					samples.append([_r(d, 1), _r(pl.hspeed)])
				return PlayerInput.make(0, 1, false, mode == "slide"), func(pl): return pl.global_position.z < -RAMP_LEN + 2.0)
			row["down_" + mode] = samples
		# Uphill: arrive at the foot at 10, 14 or 18 m/s, run up: how far before you're under 9.5?
		var up := {}
		for v0 in [10.0, 14.0, 18.0]:
			var zf := -RAMP_LEN + 1.0
			_start(Vector3(x, _slope_y(a, zf) + 0.1, zf), Vector3(0, 0, v0), _flow_for(v0))
			var info := {"d_under_9_5": -1.0, "v_after_20m": -1.0}
			sim.run(1200, func(pl, _i):
				var d: float = pl.global_position.z - zf
				if info["d_under_9_5"] < 0.0 and pl.hspeed < 9.5:
					info["d_under_9_5"] = _r(d, 1)
				if info["v_after_20m"] < 0.0 and d >= 20.0:
					info["v_after_20m"] = _r(pl.hspeed)
				return PlayerInput.make(0, 1), func(pl): return pl.global_position.z > -5.0 or pl.hspeed < 3.0)
			up[str(v0)] = info
		row["up"] = up
		out[str(a)] = row
	return {"what": "per angle (deg): down_run / down_slide = [d, v] from 8 m/s at the top; up = from v0 at the foot, running up", "angles": out}


# ---- jumps ------------------------------------------------------------------------------------------

## Off the platform's edge at about v: kind "jump" (a running jump at the lip), "long" (slide, then
## jump at the lip), "runoff" (no jump). Returns the flight relative to the takeoff point.
func _flight(v: float, kind: String) -> Dictionary:
	var lead := 1.2 if kind != "long" else v * (8.0 * DT + 0.4) + 0.5   # (a slide must be pressed on the ground and last 0.25 s)
	_start(Vector3(JUMP_X, JUMP_TOP + 0.05, JUMP_EDGE + lead), Vector3(0, 0, -v), _flow_for(v))
	var s := {"take": Vector3.ZERO, "took": false, "v": 0.0, "traj": [], "apex": 0.0, "i": 0, "k": 0, "tech": ""}
	sim.run(900, func(pl, _i):
		s["k"] += 1
		var pos: Vector3 = pl.global_position
		var jump := false
		if not s["took"]:
			if kind != "runoff" and pl.on_floor and pos.z < JUMP_EDGE + 0.35:
				jump = true
				s["took"] = true
				s["take"] = pos
				s["v"] = pl.hspeed
			elif kind == "runoff" and not pl.on_floor and pos.z < JUMP_EDGE:
				s["took"] = true
				s["take"] = pos
				s["v"] = pl.hspeed
		else:
			s["i"] += 1
			var tk: Vector3 = s["take"]
			var dy: float = pos.y - tk.y
			s["apex"] = maxf(s["apex"], dy)
			if s["i"] % 3 == 0:
				(s["traj"] as Array).append([_r(Vector2(pos.x - tk.x, pos.z - tk.z).length()), _r(dy)])
		if s["took"] and s["tech"] == "":
			s["tech"] = pl.last_tech
		return PlayerInput.make(0, 1, jump, kind == "long" and (not s["took"] or jump) and s["k"] >= 8), func(pl):
			return s["took"] and pl.global_position.y < JUMP_TOP - 30.0)
	return {"v": _r(s["v"]), "apex": _r(s["apex"]), "tech": s["tech"], "traj": s["traj"]}


func _jumps() -> Dictionary:
	var out := {}
	for kind in ["jump", "long", "runoff"]:
		var rows := {}
		for v in [6.0, 8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0]:
			rows[str(v)] = _flight(v, kind)
		out[kind] = rows
	return {"what": "flights off a lip: traj = [d, dy] every 25 ms from takeoff; v = speed at takeoff", "kinds": out}


## Horizontal reach of a flight at height dy (on the way down; -1 if it never gets that high).
static func reach_at(traj: Array, dy: float) -> float:
	var best := -1.0
	for k in range(1, traj.size()):
		var a: Array = traj[k - 1]
		var b: Array = traj[k]
		if float(a[1]) >= dy and float(b[1]) < dy:
			var f := (float(a[1]) - dy) / maxf(float(a[1]) - float(b[1]), 0.0001)
			best = lerpf(float(a[0]), float(b[0]), f)
	return best


# ---- landings ---------------------------------------------------------------------------------------

func _landings() -> Dictionary:
	var out := {}
	for k in range(-1, ANGLES.size()):
		var a := 0.0 if k < 0 else float(ANGLES[k])
		var row := {}
		for h in [2.0, 4.0, 6.0, 9.0, 12.0]:
			var pos: Vector3
			if k < 0:
				pos = Vector3(0, h, 300)
			else:
				var z := -60.0
				pos = Vector3(RAMP_X + k * 30.0, _slope_y(a, z) + h, z)
			_start(pos, Vector3(0, 0, -10.0), _flow_for(10.0))
			p.move_state = Player.Move.AIR
			p.on_floor = false
			var s := {"landed": -1, "i": 0, "v_land": 0.0, "v_after": 0.0}
			sim.run(600, func(pl, _i):
				s["i"] += 1
				if s["landed"] < 0 and pl.on_floor:
					s["landed"] = s["i"]
					s["v_land"] = pl.hspeed
				return PlayerInput.make(0, 1), func(pl):
					if s["landed"] >= 0 and s["i"] - s["landed"] >= 30:
						s["v_after"] = pl.hspeed
						return true
					return false)
			row[str(h)] = {"v_land": _r(s["v_land"]), "v_after_0_25s": _r(s["v_after"])}
		out[str(a)] = row
	return {"what": "drop h m at 10 m/s onto ground of angle a (downhill): speed on touching down and 0.25 s later", "angles": out}


# ---- wall-runs --------------------------------------------------------------------------------------

func _wallrun(v: float, ang: float, jump_at := -1, look_off := 0.0, vy := 1.0) -> Dictionary:
	var a := deg_to_rad(ang)
	var vel := Vector3(sin(a), 0, -cos(a)) * v + Vector3(0, vy, 0)
	_start(Vector3(WALL_X - p.radius - 0.35, 30.0, 150.0), vel, _flow_for(v))
	p.move_state = Player.Move.AIR
	p.on_floor = false
	p.air_walljumps = 0
	var s := {"i": 0, "run_i": 0, "on": false, "done": false, "y0": 0.0, "z0": 0.0, "ymax": -1e9, "z1": 0.0, "v_exit": 0.0,
		"jumped": false, "jpos": Vector3.ZERO, "traj": [], "ji": 0, "v_enter": 0.0}
	sim.run(900, func(pl, _i):
		s["i"] += 1
		var pos: Vector3 = pl.global_position
		var jump := false
		var look := 0.0
		if pl.move_state == Player.Move.WALLRUN:
			if not s["on"]:
				s["on"] = true
				s["y0"] = pos.y
				s["z0"] = pos.z
				s["v_enter"] = pl.hspeed
			s["run_i"] += 1
			s["ymax"] = maxf(s["ymax"], pos.y)
			s["z1"] = pos.z
			s["v_exit"] = pl.hspeed
			if jump_at >= 0 and s["run_i"] == jump_at:
				jump = true
				look = deg_to_rad(look_off)  # positive: turn away from the wall (to -x)
				s["jumped"] = true
				s["jpos"] = pos
		elif s["on"] and not s["jumped"]:
			s["done"] = true
		if s["jumped"]:
			s["ji"] += 1
			if s["ji"] % 3 == 0:
				var jp: Vector3 = s["jpos"]
				(s["traj"] as Array).append([_r(pos.x - jp.x), _r(pos.z - jp.z), _r(pos.y - jp.y)])
		return PlayerInput.make(0, 1, jump, false, 0, -look), func(pl):
			return s["done"] or (s["jumped"] and pl.global_position.y < 10.0) or (not s["on"] and s["i"] > 120))
	var on: bool = s["on"]
	return {"caught": on, "time": _r(s["run_i"] * DT), "length": _r(absf(float(s["z1"]) - float(s["z0"])), 1) if on else 0.0,
		"rise": _r(float(s["ymax"]) - float(s["y0"])) if on else 0.0,
		"v_enter": _r(s["v_enter"]), "v_exit": _r(s["v_exit"]), "traj": s["traj"]}


func _wallruns() -> Dictionary:
	var out := {}
	for v in [6.0, 8.0, 10.0, 12.0, 14.0, 16.0]:
		var row := {}
		for ang in [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]:
			var r := _wallrun(v, ang)
			r.erase("traj")
			row[str(ang)] = r
		out[str(v)] = row
	# How the rise depends on how you arrive: falling, level, or still rising from a jump.
	var by_vy := {}
	for v in [8.0, 11.0, 14.0]:
		var row := {}
		for vy in [-3.0, 1.0, 4.0, 7.0]:
			var r := _wallrun(v, 20.0, -1, 0.0, vy)
			row[str(vy)] = {"caught": r["caught"], "rise": r["rise"], "length": r["length"], "time": r["time"]}
		by_vy[str(v)] = row
	return {"what": "airborne at v (m/s) toward a wall at ang (deg off the wall line), rising at 1 m/s, holding forward: did it catch, run time, length along the wall, rise, speeds; by_vy: the same at 20 deg arriving at vy m/s (falling < 0, a fresh jump ~ +7)",
		"runs": out, "by_vy": by_vy}


func _walljumps() -> Dictionary:
	var out := {}
	for look in [0.0, 30.0, 60.0, 90.0]:
		var r := _wallrun(11.0, 20.0, 30, look)
		out[str(look)] = {"traj": r["traj"]}
	return {"what": "wall-run at 11 m/s, 20 deg; jump 0.25 s in, looking look deg away from the wall: traj = [out from the wall, along it (-z), dy] every 25 ms",
		"looks": out}


# ---- climbs -----------------------------------------------------------------------------------------

func _climbs() -> Dictionary:
	var out := {}
	for v in [4.0, 6.0, 8.0, 10.0, 12.0, 14.0]:
		_start(Vector3(400, 0.05, CLIMB_Z + 0.5 + 3.0), Vector3(0, 0, -v), _flow_for(v))
		var s := {"top": 0.0, "climbed": false}
		sim.run(480, func(pl, _i):
			s["top"] = maxf(s["top"], pl.global_position.y)
			if pl.move_state == Player.Move.CLIMB:
				s["climbed"] = true
			var near: bool = pl.global_position.z < CLIMB_Z + 1.6
			return PlayerInput.make(0, 1, near), func(pl): return s["climbed"] and pl.on_floor)
		out[str(v)] = {"climbed": s["climbed"], "feet_height": _r(s["top"])}
	return {"what": "run at a 20 m wall at v, hold jump from 1.6 m out: highest the feet get (add ledge_pop_reach for the highest lip you can pop over)",
		"runs": out}


# ---- turning ----------------------------------------------------------------------------------------

func _turns() -> Dictionary:
	var out := {}
	for v in [8.0, 11.0, 14.0]:
		var row := {}
		for w in [0.5, 1.0, 1.5, 2.0, 3.0, 4.0]:
			_start(Vector3(-300, 0.05, 0), Vector3(0, 0, -v), _flow_for(v))
			var s := {"vmin": 99.0, "i": 0}
			sim.run(240, func(pl, _i):
				s["i"] += 1
				if s["i"] > 12:
					s["vmin"] = minf(s["vmin"], pl.hspeed)
				return PlayerInput.make(0, 1, false, false, 0, w * DT))
			row[str(w)] = {"radius": _r(v / w, 1), "v_min": _r(s["vmin"]), "kept": _r(float(s["vmin"]) / v)}
		out[str(v)] = row
	return {"what": "on the ground at v, holding forward and turning at w rad/s for 2 s: the radius (v / w) and the speed kept",
		"air_radius_per_speed": _r(1.0 / p.air_turn_rate, 3), "ground": out}


# ---- braking ----------------------------------------------------------------------------------------

func _braking() -> Dictionary:
	var out := {}
	for v in [10.0, 12.0, 14.0, 16.0, 18.0, 20.0]:
		var row := {}
		for mode in ["coast", "back", "slide"]:
			_start(Vector3(300, 0.05, 400), Vector3(0, 0, -v), _flow_for(v))
			var s := {"d": -1.0, "t": -1.0, "i": 0}
			var z0 := p.global_position.z
			sim.run(1200, func(pl, _i):
				s["i"] += 1
				if s["d"] < 0.0 and pl.hspeed < 9.5:
					s["d"] = _r(z0 - pl.global_position.z, 1)
					s["t"] = _r(s["i"] * DT)
				var my := 0.0 if mode != "back" else -1.0
				return PlayerInput.make(0, my, false, mode == "slide"), func(_pl): return s["d"] >= 0.0)
			row[mode] = {"d_under_9_5": s["d"], "t": s["t"]}
		out[str(v)] = row
	return {"what": "on the flat at v with the flow that speed takes: distance and time to get under 9.5 m/s coasting (no keys), holding back, or sliding", "from": out}


## Down-clamp, checked on the real player: a downshift from Rush at 17 m/s lands you at
## Drift's max, and a second one at Still's.
func _down_clamp() -> void:
	_start(Vector3(300, 0.05, 800), Vector3(0, 0, -17.0))
	t.check("starts in Rush", Dims.dim() == 2, str(Dims.dim()))
	sim.run(1, func(_pl, _i): return PlayerInput.make(0, 1, false, false))  # let the respawn check see dim 2
	var seen := []
	for k in 2:
		var st := {"n": 0}
		sim.run(2, func(_pl, _i):
			st["n"] += 1
			return PlayerInput.make(0, 1, false, false, -1 if st["n"] == 1 else 0, 0.0))
		seen.append([Dims.dim(), _r(p.hspeed)])
	var ok: bool = seen[0][0] == 1 and seen[0][1] <= Tuning.band_max(1) + 0.05 and seen[1][0] == 0 and seen[1][1] <= Tuning.band_max(0) + 0.05
	t.check("downshift clamps speed to the lower band's max", ok == Tuning.flag("down_clamp"), str(seen))


# ---- summary and verification -------------------------------------------------------------------------

func _summary(env: Dictionary) -> void:
	var b: Dictionary = env["build_up"]
	print("BUILD-UP reach %s top %.1f" % [b["reach"], b["top"]])
	for kind in ["jump", "long", "runoff"]:
		var line := ""
		for v in env["jumps"]["kinds"][kind]:
			var r: Dictionary = env["jumps"]["kinds"][kind][v]
			line += "  %s:%.1f/%.2f" % [v, reach_at(r["traj"], 0.0), r["apex"]]
		print("JUMP %-6s (v: reach at dy 0 / apex)%s" % [kind, line])
	for v in env["wallruns"]["runs"]:
		var line := ""
		for ang in env["wallruns"]["runs"][v]:
			var r: Dictionary = env["wallruns"]["runs"][v][ang]
			line += "  %s:%s" % [ang, ("%.1fm/%.2f" % [r["length"], r["rise"]]) if r["caught"] else "--"]
		print("WALLRUN v%s%s" % [v, line])
	print("WALLRUN by vy ", env["wallruns"]["by_vy"])
	print("CLIMB ", env["climbs"]["runs"])
	print("BRAKE ", env["braking"]["from"])
	print("LAND ", env["landings"]["angles"])
	print("TURN ", env["turns"]["ground"])
	print("SLOPE ", env["slopes"]["angles"])


## The table predicts; fresh runs at speeds it wasn't measured at must agree.
func _verify(env: Dictionary) -> void:
	# Jumps: reach at a fresh speed, interpolated from the neighbours, vs a fresh flight.
	for kind in ["jump", "long"]:
		for v in [9.0, 13.0, 17.0]:
			for dy in [0.0, -2.0, -6.0]:
				var lo: Dictionary = env["jumps"]["kinds"][kind][str(v - 1.0)]
				var hi: Dictionary = env["jumps"]["kinds"][kind][str(v + 1.0)]
				var pred := 0.5 * (reach_at(lo["traj"], dy) + reach_at(hi["traj"], dy))
				var got := reach_at(_flight(v, kind)["traj"], dy)
				t.check("%s at %.0f m/s, landing %+.0f m: predicted reach %.2f m, flown %.2f m (within 5%%)" % [kind, v, dy, pred, got],
					got > 0.0 and absf(pred - got) <= 0.05 * got + 0.1, "")
	# Wall-runs: length at a fresh speed vs the neighbours.
	for v in [9.0, 13.0]:
		var lo: Dictionary = env["wallruns"]["runs"][str(v - 1.0)]["20.0"]
		var hi: Dictionary = env["wallruns"]["runs"][str(v + 1.0)]["20.0"]
		if lo["caught"] and hi["caught"]:
			var pred := 0.5 * (float(lo["length"]) + float(hi["length"]))
			var got: float = _wallrun(v, 20.0)["length"]
			t.check("wall-run at %.0f m/s, 20 deg: predicted length %.1f m, ran %.1f m (within 10%%)" % [v, pred, got],
				absf(pred - got) <= 0.1 * got + 0.3, "")
	# The basics the generator leans on exist at all.
	t.check("a running jump at 10 m/s clears 4 m on the level", reach_at(env["jumps"]["kinds"]["jump"]["10.0"]["traj"], 0.0) > 4.0, "")
	t.check("wall-runs catch at 10 m/s, 20 deg", env["wallruns"]["runs"]["10.0"]["20.0"]["caught"], "")
	t.check("climbing gets the feet over 2 m at 8 m/s", float(env["climbs"]["runs"]["8.0"]["feet_height"]) > 2.0, "")
