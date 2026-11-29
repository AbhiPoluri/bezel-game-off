extends Node
## Procedural race courses (scripts/procgen/course_gen.gd): every seed's course can be finished.
## For a batch of seeds: build the course, run a bot down the generator's own line (the gear,
## slide and climb each chunk needs), and it must cross the finish alive. Also: the same seed makes
## the same course, and a wrong gear on a band chunk gets you killed (the shifts are real).

var t := T.new("procgen")
var level: Level
var p: Player
var sim: Sim
var _last := -100

const SEEDS := [1, 2, 3, 4, 5, 6, 7, 8, 77, 2026]
const BUDGET := 120 * 150


func _ready() -> void:
	var a := CourseGen.generate(42)
	var b := CourseGen.generate(42)
	t.check("the same seed makes the same course", JSON.stringify(a["map"]) == JSON.stringify(b["map"]))
	t.check("different seeds make different courses", JSON.stringify(a["map"]) != JSON.stringify(CourseGen.generate(43)["map"]))
	t.check("courses have splits", int(a["splits"]) >= 2, str(a["splits"]))
	# Every road of every split: the bot takes road k at every split (k = 0, 1, 2).
	for seed in SEEDS:
		var c := CourseGen.generate(seed)
		var roads := []
		for it in c["route"]:
			if it is Dictionary:
				roads.append(",".join(it["roads"]))
		var line := []
		for k in 3:
			var wps := CourseGen.route_for(c, k)
			var r := await _run(c, wps)
			line.append("%s %.1f" % ["ok" if r["done"] and r["deaths"] == 0 else "--", r["secs"]])
			if not (r["done"] and r["deaths"] == 0):
				var wi: int = mini(int(r["wp"]), wps.size() - 1)
				print("   seed %d road %d stuck going to wp %d %s (prev %s) died %s" % [seed, k, wi, str(wps[wi]), str(wps[maxi(wi - 1, 0)]), r["why"]])
			t.check("seed %d, road %d at every split: the bot finishes alive" % [seed, k], r["done"] and r["deaths"] == 0, str(r))
		print("SEED %-6d  roads 0/1/2: %s   splits [%s]   %s" % [seed, " | ".join(line), "; ".join(roads), ",".join(c["chunks"])])
	# Wrong gear: hold Still where the line wants Drift, on a course with a Drift bridge.
	for seed in SEEDS:
		var c := CourseGen.generate(seed)
		if not c["chunks"].has("drift_bridge"):
			continue
		var wps: Array = CourseGen.route_for(c, 0).duplicate(true)
		for w in wps:
			if w[3] is Dictionary and w[3].get("gear", -1) >= 1:
				w[3]["gear"] = 0
		var r := await _run(c, wps)
		t.check("seed %d in Still all the way: you fall (the gears matter)" % seed, r["deaths"] > 0, str(r))
		break
	t.finish(get_tree())


func _run(c: Dictionary, wps: Array) -> Dictionary:
	if level:
		level.queue_free()
		await get_tree().process_frame
	level = MapBuilder.build(c["map"])
	level.headless = true
	add_child(level)
	p = level.player
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	_last = -100
	var st := {"i": 0, "shifts": 0, "best": INF, "stall": 0, "prev_dim": 0}
	var ticks := await sim.run(BUDGET, func(pl, _k): return _bot(pl, wps, st), func(pl):
		return not level.running or pl.deaths > 0 or int(st["stall"]) > 120 * 6)
	return {"done": not level.running, "secs": snappedf(ticks / 120.0, 0.1), "deaths": p.deaths, "shifts": st["shifts"],
		"wp": st["i"], "pos": p.global_position.snapped(Vector3.ONE * 0.1), "why": p.last_death_reason}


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
