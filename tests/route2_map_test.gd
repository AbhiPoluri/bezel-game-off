extends Node
## Route 2, the metro network (data/maps/route2.json, tools/gen_route2_map.py). A bot runs each
## way through (tests/route2_routes.json: waypoints with the gear, slide, jump, climb and waits
## each leg needs) and must reach Wren's shop alive. Then the times: the fast way has to beat the
## safe way clearly (owner: "trying to get the fastest route"), and each needs a gear decision.

var t := T.new("route2_map")
var level: Level
var p: Player
var sim: Sim
var _last := -100
var _shunter: Train

const BUDGET := 120 * 180  ## ticks per route


func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/route2.json"))
	level = MapBuilder.build(m)
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(30)
	for tr in level.find_children("*", "Train", true, false):
		if (tr as Train).speed < 6.0:
			_shunter = tr
	var routes = JSON.parse_string(FileAccess.get_file_as_string("res://tests/route2_routes.json"))
	var times := {}
	for name in ["fast", "middle", "line1", "safe"]:
		var r := await _run_route(routes[name])
		times[name] = r
		print("ROUTE %-7s %s  %6.1f s  deaths %d  shifts %d  reached %d/%d  at %s" % [name, "DONE" if r["done"] else "----", r["secs"], r["deaths"], r["shifts"], r["wp"], routes[name].size(), r["pos"]])
		t.check("%s: reached Wren's shop alive" % name, r["done"] and r["deaths"] == 0, str(r))
	if times["fast"]["done"] and times["safe"]["done"]:
		var gain: float = 1.0 - float(times["fast"]["secs"]) / float(times["safe"]["secs"])
		t.check("fast beats safe by %.0f%% (needs 15%%)" % (gain * 100.0), gain >= 0.15, str(times))
		t.check("fast needs gear decisions (%d shifts)" % times["fast"]["shifts"], int(times["fast"]["shifts"]) >= 3)
	if times["middle"]["done"] and times["fast"]["done"] and times["safe"]["done"]:
		t.check("middle sits between fast and safe", float(times["fast"]["secs"]) < float(times["middle"]["secs"]) and float(times["middle"]["secs"]) < float(times["safe"]["secs"]), str(times))
	# Every other way on reaches the goal too (no dead ends).
	for name in ["gallery", "old_passage", "west_branch"]:
		var r := await _run_route(routes[name])
		print("ROUTE %-12s %s  %6.1f s  deaths %d  reached %d/%d  at %s" % [name, "DONE" if r["done"] else "----", r["secs"], r["deaths"], r["wp"], routes[name].size(), r["pos"]])
		t.check("%s: reaches Wren's shop" % name, r["done"] and r["deaths"] == 0, str(r))
	# The depot's steps take you onto the first train's roof.
	level.restart()
	sim.place(Vector3(-58.0, -19.39, -256.0), 0.0, Vector3(0, 0, -6.0), 0)
	var top := {"y": -99.0}
	await sim.run(240, func(pl, _k):
		top["y"] = maxf(top["y"], pl.global_position.y if pl.on_floor else -99.0)
		return PlayerInput.make(0, 1), func(pl): return pl.global_position.z < -270.0)
	t.check("depot: the steps reach the train roof (%.1f m up)" % (float(top["y"]) + 19.44), float(top["y"]) > -19.44 + 3.0, str(top))
	# The gear decisions are real: the same ways in the wrong gear get you hit.
	var wrong := {"fast": [[1, 2]], "middle": [[0, 1]], "line1": [[0, 1]]}  # replace gear a with b on the route
	for name in wrong:
		var wps: Array = routes[name].duplicate(true)
		for w in wps:
			if w.size() > 3 and w[3] is Dictionary and w[3].has("gear"):
				for sw in wrong[name]:
					if int(w[3]["gear"]) == sw[0]:
						w[3]["gear"] = sw[1]
		var r := await _run_route(wps)
		print("WRONG %-7s deaths %d (%s)" % [name, r["deaths"], r["why"]])
		t.check("%s in the wrong gear gets you hit" % name, r["deaths"] > 0 and r["why"] == "train", str(r))
	t.check("oracles quiet", sim.oracles.failures.is_empty(), sim.oracles.summary())
	t.finish(get_tree())


func _run_route(wps: Array) -> Dictionary:
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	p.flow = 0.0
	_last = -100
	var st := {"i": 0, "shifts": 0, "best": INF, "stall": 0, "prev_dim": 0}
	var ticks := await sim.run(BUDGET, func(pl, _k): return _bot(pl, wps, st), func(pl):
		return not level.running or pl.deaths > 0 or int(st["stall"]) > 120 * 8)
	return {"done": not level.running, "secs": snappedf(ticks / 120.0, 0.1), "deaths": p.deaths, "shifts": st["shifts"],
		"wp": st["i"], "pos": p.global_position.snapped(Vector3.ONE * 0.1), "stalled": int(st["stall"]) > 120 * 8,
		"why": p.last_death_reason, "dim": Dims.dim(), "died_at": st.get("died_at", Vector3.ZERO)}


func _bot(pl: Player, wps: Array, st: Dictionary) -> PlayerInput:
	st["died_at"] = pl.global_position.snapped(Vector3.ONE * 0.1)
	if Dims.dim() != int(st["prev_dim"]):
		st["shifts"] += 1
		st["prev_dim"] = Dims.dim()
	var i: int = st["i"]
	if i >= wps.size():
		return PlayerInput.make(0, 1)
	var wp: Array = wps[i]
	var target := Vector3(wp[0], wp[1], wp[2])
	var f: Dictionary = wp[3] if wp.size() > 3 and wp[3] is Dictionary else {}
	var pos := pl.global_position
	var flat := Vector2(target.x - pos.x, target.z - pos.z)
	# Next waypoint: close enough, or passed (we're beyond it along the leg from the last one).
	var passed := false
	if i > 0:
		var prev: Array = wps[i - 1]
		var leg := Vector2(target.x - prev[0], target.z - prev[2])
		passed = leg.length() > 0.5 and leg.dot(Vector2(pos.x - target.x, pos.z - target.z)) > 0.0
	var level_ok := absf(target.y - pos.y) < 2.5
	if (flat.length() < 1.6 or passed) and level_ok:
		st["i"] = i + 1
		st["best"] = INF
		st["stall"] = 0
		return _bot(pl, wps, st)
	# Stall detector: no progress toward this waypoint for a while.
	if flat.length() < float(st["best"]) - 0.05:
		st["best"] = flat.length()
		st["stall"] = 0
	else:
		st["stall"] += 1
	# Pure pursuit: aim a few metres ahead along the leg, not straight at the waypoint (keeps the
	# bot on its line round corners and along platform edges).
	var aim := flat
	if i > 0:
		var prev: Array = wps[i - 1]
		var a := Vector2(prev[0], prev[2])
		var b := Vector2(target.x, target.z)
		var ab := b - a
		if ab.length() > 0.5:
			var u := clampf((Vector2(pos.x, pos.z) - a).dot(ab) / ab.length_squared(), 0.0, 1.0)
			var on := a + ab * u
			var ahead := on + ab.normalized() * minf(3.5, (b - on).length())
			aim = ahead - Vector2(pos.x, pos.z)
	var want_yaw := atan2(-aim.x, -aim.y)
	var dyaw := wrapf(want_yaw - pl.yaw, -PI, PI)
	var fwd := 1.0
	if f.has("wait") and String(f["wait"]) == "shunter" and _shunter and _shunter_near(pos):
		fwd = 0.0
		st["stall"] = 0
	elif f.has("wait") and String(f["wait"]) == "any" and _train_near(target, pl.tick_count):
		fwd = 0.0  # what a player does: read the lamps, let it go by
		st["stall"] = 0
	var jump := false
	if f.get("jump", false) and flat.length() < 2.0 and pl.on_floor:
		jump = true
	if f.get("climb", false) and flat.length() < 4.0:
		var on_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		jump = (on_wall or pl.on_floor) and not (on_wall and not pl.prev_jump and pos.y > target.y - 0.6)
	var sh := 0
	if f.has("gear"):
		sh = _toward(pl, int(f["gear"]))
	return PlayerInput.make(0, fwd, jump, bool(f.get("crouch", false)), sh, -clampf(dyaw, -0.09, 0.09))


## Is any train that could hit you now (its licence is your gear) within reach of where you're
## about to step?
func _train_near(at: Vector3, tick: int) -> bool:
	for n in level.find_children("*", "Train", true, false):
		var tr := n as Train
		if not tr.live():
			continue
		for x in tr.trains_at(tick):
			var pts: PackedVector3Array = tr._routes[x["route"]]
			for k in 8:  # from 40 m ahead of the nose (about 2.5 s at line speed) back along the train
				var c := Train._point(pts, maxf(float(x["s"]) + 40.0 - k * 12.0, 0.0))
				if Vector2(c.x - at.x, c.z - at.z).length() < 9.0:
					return true
	return false


func _shunter_near(pos: Vector3) -> bool:
	if Dims.dim() != _shunter.band:
		return false
	for x in _shunter.trains_at(p.tick_count):
		var pts: PackedVector3Array = _shunter._routes[0]
		var nose := Train._point(pts, x["s"])
		var tail := Train._point(pts, maxf(float(x["s"]) - _shunter._train_len, 0.0))
		var lo := minf(nose.x, tail.x) - 6.0
		var hi := maxf(nose.x, tail.x) + 6.0
		if pos.x > lo and pos.x < hi:
			return true
	return false


func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count - _last < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	_last = pl.tick_count
	return 1 if want > d else -1
