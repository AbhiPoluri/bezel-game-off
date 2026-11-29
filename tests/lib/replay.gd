class_name Replay
extends RefCounted
## Recording: {"level", "ticks": [[mx,my,yaw,pitch,buttons,shift], ...], "hashes": {"<k>": {part: int}}}
## k counts ticks since the level restart; hashes every EVERY ticks. Recording and playback are
## the same loop, so they can't disagree about when a hash is taken.

const EVERY := 60


## input_fn(player, k) -> PlayerInput. Pass rec_ticks to play back instead.
static func run(sim: Sim, level: Level, n: int, input_fn: Callable, rec_ticks: Array = []) -> Dictionary:
	level.restart()
	var out := {"level": level.scene_file_path, "model": level.player.model, "ticks": [], "hashes": {}, "trace": {}}
	var st := {"k": 0}
	var feed := func(p: Player, _i: int) -> PlayerInput:
		var inp: PlayerInput
		if rec_ticks.is_empty():
			inp = input_fn.call(p, st["k"])
		else:
			inp = PlayerInput.from_array(rec_ticks[mini(st["k"], rec_ticks.size() - 1)])
		out["ticks"].append(inp.to_array())
		st["k"] += 1
		return inp
	var on_tick := func(p: Player) -> void:
		if st["k"] % EVERY == 0:
			out["hashes"][str(st["k"])] = p.hash_parts()
			var q := p.global_position
			out["trace"][str(st["k"])] = [q.x, q.y, q.z, Dims.dim()]
	sim.player.ticked.connect(on_tick)
	await sim.run(n if rec_ticks.is_empty() else rec_ticks.size(), feed)
	sim.player.ticked.disconnect(on_tick)
	out["finished"] = not level.running
	out["run_ticks"] = level.run_ticks
	return out


## First mismatch between two hash dictionaries, or "" if they agree.
static func diff(a: Dictionary, b: Dictionary) -> String:
	var keys := a.keys()
	keys.sort_custom(func(x, y): return int(x) < int(y))
	for k in keys:
		if not b.has(k):
			return "tick %s missing" % k
		for part in a[k]:
			if int(a[k][part]) != int(b[k][part]):
				return "tick %s part '%s' differs" % [k, part]
	return ""


## Largest position gap between two traces (and any dimension mismatch), for in-process checks.
static func trace_gap(a: Dictionary, b: Dictionary) -> Array:
	var worst := 0.0
	var where := ""
	for k in a:
		if not b.has(k):
			return [INF, "tick %s missing" % k]
		var pa := Vector3(a[k][0], a[k][1], a[k][2])
		var pb := Vector3(b[k][0], b[k][1], b[k][2])
		if int(a[k][3]) != int(b[k][3]):
			return [INF, "tick %s dim %d vs %d" % [k, a[k][3], b[k][3]]]
		if pa.distance_to(pb) > worst:
			worst = pa.distance_to(pb)
			where = "tick %s" % k
	return [worst, where]


static func save(path: String, rec: Dictionary) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(rec))


static func load_file(path: String) -> Dictionary:
	return JSON.parse_string(FileAccess.get_file_as_string(path))
