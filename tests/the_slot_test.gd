extends Node
## The Slot (tools/gen_the_slot.py, data/maps/the_slot.json): the golden district. A bot runs every
## route (high, middle by the brake, middle by the Rush arch, the B-side) from the courtyard to
## the exit alive; the lit doorway is in sight from the spawn; the speed puzzles are real (run
## onto the Still caps at Drift speed and they aren't there; crawl up the Drift ramp and it goes).

var t := T.new("the_slot")
var level: Level
var p: Player
var sim: Sim
var _last := -100


func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/the_slot.json"))
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/the_slot_routes.json"))
	level = MapBuilder.build(m)
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	var space := level.get_world_3d().direct_space_state
	var lamp := Vector3.ZERO
	for pc in m["pieces"]:
		if pc["kind"] == "lamp" and float(pc.get("light", 0.0)) > 2.5:
			lamp = MapData.v3(pc["pos"])
	var eye := MapData.v3(m["spawn"]["pos"]) + Vector3(0, 1.7, 0)
	var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(eye, lamp, 0xFFFFFFFF))
	t.check("the lit doorway is in sight from the spawn", hit.is_empty() or (hit["position"] as Vector3).distance_to(lamp) < 4.5, str(hit.get("position", "clear")))
	var times := {}
	for name in ["high", "middle_brake", "middle_rush", "bside"]:
		var r := await _run(routes[name])
		times[name] = r["secs"]
		print("ROUTE %-13s %s %5.1f s deaths %d wp %d/%d at %s %s" % [name, "DONE" if r["done"] else "----", r["secs"], r["deaths"], r["wp"], routes[name].size(), r["pos"], r["why"]])
		t.check("%s: the bot reaches the exit alive" % name, r["done"] and r["deaths"] == 0, str(r))
	print("TIMES ", times)
	# The brake puzzle: run onto the Still caps at Drift speed and they aren't there.
	var fast := await _place_run(Vector3(14.2, 4.55, -55.0), 1, Vector3(0, 0, -12.0), 120)
	t.check("brake to enter: onto the Still caps at 12 m/s (Drift), you fall", fast < 0.0, "lowest %.1f" % fast)
	# The collapse sprint: on the Drift ramp, stop pushing; the speed bleeds away and so does the ramp.
	var slow := await _place_run(Vector3(-1.95, -9.5, -66.0), 1, Vector3(0, 0, -3.0), 360, false)
	t.check("collapse sprint: crawl up the Drift ramp and it drops you", slow < -15.0, "lowest %.1f" % slow)
	t.finish(get_tree())


func _place_run(at: Vector3, dim: int, vel: Vector3, ticks: int, push := true) -> float:
	level.restart()
	sim.place(at, atan2(-vel.x, -vel.z), vel, dim)
	var low := {"y": 99.0}
	await sim.run(ticks, func(pl, _k):
		low["y"] = minf(low["y"], pl.global_position.y)
		return PlayerInput.make(0, 1 if push else 0), func(pl): return pl.deaths > 0)
	return float(low["y"]) if p.deaths == 0 else -99.0


func _run(wps: Array) -> Dictionary:
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	_last = -100
	var st := {"i": 0, "shifts": 0, "best": INF, "stall": 0, "prev_dim": 0}
	var ticks := await sim.run(120 * 90, func(pl, _k):
		if OS.has_environment("SLOT_TRACE") and _k % 6 == 0 and pl.global_position.z < -70.0:
			print("T%d i%d pos %s v %.1f vy %.1f state %s floor %s" % [_k, st["i"], pl.global_position.snapped(Vector3.ONE * 0.01), pl.hspeed, pl.velocity.y, pl.move_state, pl.on_floor])
		return _bot(pl, wps, st), func(pl):
		return not level.running or pl.deaths > 0 or int(st["stall"]) > 120 * 5)
	return {"done": not level.running, "secs": snappedf(ticks / 120.0, 0.1), "deaths": p.deaths, "wp": st["i"],
		"pos": p.global_position.snapped(Vector3.ONE * 0.1), "why": p.last_death_reason}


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


func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count - _last < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	_last = pl.tick_count
	return 1 if want > d else -1
