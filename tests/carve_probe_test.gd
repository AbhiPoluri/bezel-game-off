extends Node
## carve-gen (docs/GEAR_BEATS.md): the real ground turn limits of a turn model, for the city
## generator's model (tools/procgen/city.py CARVE). A runner holding W at v flicks the view theta
## degrees and keeps holding W, flow held. Per (v, theta): off = how far past the turn point it
## runs along the old heading (the line it ends up on is this far off the new one: the real turn
## radius for a 90), d_align = distance along the new heading when the velocity is within 5 deg of
## it, v_min / v_align = speed lost. PROBE_TURN=carve:tight (default) or snap.
## Writes qa/out/turning/carve_probe.json.

var sim: Sim
var p: Player
var arena: Arena
const DT := 1.0 / 120.0
var _flow := 0.0


func _ready() -> void:
	var t := T.new("carve_probe")
	var made := Arena.make(self)
	arena = made[0]
	p = made[1]
	arena.box(-1, Vector3(0, -0.5, 0), Vector3(3000, 1, 3000))
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle()
	var cfg := OS.get_environment("PROBE_TURN") if OS.has_environment("PROBE_TURN") else "carve:tight"
	var parts := cfg.split(":")
	p.turn_model = parts[0]
	if parts.size() > 1:
		p.apply_carve_preset(parts[1])
	var out := {}
	for v in [8.0, 10.0, 12.0, 13.5, 15.0]:
		for th in [30.0, 45.0, 60.0, 90.0, 120.0, 150.0, 180.0]:
			var r := _flick(v, th)
			out["%d@%s" % [int(th), str(v)]] = r
			print("PROBE %-6s v %5.1f th %4d  off %5.2f  d_align %5.2f  t_align %4.2f  v_align %5.2f  v_min %5.2f" % [cfg, v, int(th), r["off"], r["d_align"], r["t_align"], r["v_align"], r["v_min"]])
	DirAccess.make_dir_recursive_absolute("res://qa/out/turning")
	var f := FileAccess.open("res://qa/out/turning/carve_probe.json", FileAccess.WRITE)
	f.store_string(JSON.stringify({cfg: out}, "  ", true))
	f.close()
	t.check("probe ran", out.size() > 0, "")
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _in(fwd: int, look := 0) -> Callable:
	return func(pl: Player, _k) -> PlayerInput:
		pl.flow = _flow
		var i := PlayerInput.make(0, fwd)
		i.look_yaw = look
		return i


func _flick(v: float, theta: float) -> Dictionary:
	_flow = clampf((v - p.max_speed_u * Player.UNIT) / p.flow_bonus, 0.0, 1.0)
	sim.place(Vector3(0, 0.02, 0), 0.0)
	sim.idle(20)
	p.flow = _flow
	p.speed_limit = v
	p.velocity = Vector3(0, 0, -v)
	sim.run(60, _in(1))
	var start := p.global_position
	var old_fwd := Vector3.FORWARD
	var target := Vector3.FORWARD.rotated(Vector3.UP, deg_to_rad(theta))
	var r := {"off": 0.0, "d_align": -1.0, "t_align": -1.0, "v_align": 0.0, "v_min": v}
	var look := -int(round(deg_to_rad(theta) * PlayerInput.LOOK_Q))
	for k in 480:
		sim.run(1, _in(1, look if k == 0 else 0))
		var hv := Vector3(p.velocity.x, 0, p.velocity.z)
		var s := hv.length()
		r["v_min"] = minf(r["v_min"], s)
		r["off"] = maxf(r["off"], (p.global_position - start).dot(old_fwd))
		if r["t_align"] < 0.0 and s > 1.0 and hv.normalized().dot(target) > cos(deg_to_rad(5.0)):
			r["t_align"] = (k + 1) * DT
			r["v_align"] = s
			r["d_align"] = (p.global_position - start).dot(target)
			break
	for key in r:
		r[key] = snappedf(float(r[key]), 0.01)
	return r
