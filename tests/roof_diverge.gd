extends Node
## Which roof piece breaks a route (not a test): the bot runs a city's r1 with the roof collision off,
## then on; the first tick the two runs part is where the bot met something, and the solid roof
## pieces the player's body passed through around then (within PAD of the path) are the suspects.
## Prints ROOFDIV lines. Pieces named in data/roof_open.json are already open.
## --fix: leave the suspects open (or, with none on the path, the nearest solid roof pieces to where
## the runs part) and run again, up to TRIES times, till the route's done; prints the city's list
## for data/roof_open.json (ROOFDIV FIX <city> [ids] DONE|FAIL).
##   godot --headless --fixed-fps 120 --path . res://tests/roof_diverge.tscn -- --cities=8146,8202 [--fix]

const PAD := 0.45  ## m round the player's body points (its capsule's radius and a little)
const PART := 0.35  ## m: the runs have parted
const TRIES := 10
const NEAR := 2.5  ## m: nearest-piece fallback reach

var _path: Array = []
var _level: Level


func _ready() -> void:
	var cities := ["8148"]
	var fix := "--fix" in OS.get_cmdline_user_args()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--cities="):
			cities = Array(a.substr(9).split(","))
		elif a.begins_with("--part="):
			_part = float(a.substr(7))
	Boards.api = ""
	Menu.booted = true
	MapBuilder.roof_open("")  # (loads the list)
	for c in cities:
		var name := "city_%s_gear" % c
		var off := await _run(name, false)
		if not fix:
			await _diverge(c, name, off, await _run(name, true))
			continue
		var opened: Array = (MapBuilder._open_all as Dictionary).get(c, []).duplicate()
		var done := false
		for t in TRIES:
			(MapBuilder._open_all as Dictionary)[c] = opened
			var on := await _run(name, true)
			if _last_done:
				done = true
				break
			var more: Array = _diverge(c, name, off, on)
			if more.is_empty():
				break
			opened.append_array(more)
		print("ROOFDIV FIX %s %s %s" % [c, JSON.stringify(opened), "DONE" if done else "FAIL"])
	get_tree().quit()


var _last_done := false
var _part := PART  ## (--part=0.001: the very first difference)


## Prints where the runs part and the suspects; returns the pieces to open (suspects, or the nearest).
func _diverge(c: String, name: String, off: Array, on: Array) -> Array:
	if true:
		var part := -1
		for i in mini(off.size(), on.size()):
			if (off[i] as Vector3).distance_to(on[i]) > _part:
				part = i
				break
		if part < 0:
			print("ROOFDIV %s same path (%d ticks on, %d off)" % [c, on.size(), off.size()])
			return []
		print("ROOFDIV %s parts at tick %d (%.2f s) at %s" % [c, part, part / 120.0, on[part]])
		var m := _map(name)
		MapBuilder._roofs = MapBuilder.roof_index(m["pieces"])
		MapBuilder._braces = MapBuilder.tank_braces(m["pieces"])
		var open := MapBuilder.roof_open(c)
		var seen := {}
		# (the roof setting makes thin pieces solid, tilted ones too: each piece as its own rotated box,
		# against the player's body (points up from its feet) on both runs' paths)
		var cands := []
		for pc in m["pieces"]:
			if String(pc.get("kind", "")) == "deco" and not open.has(String(pc.get("id", ""))) and MapBuilder.roof_solid(pc):
				var rd := MapData.v3(MapData.get_v(pc, "rot", [0, 0, 0]))
				var b := Basis.from_euler(Vector3(deg_to_rad(rd.x), deg_to_rad(rd.y), deg_to_rad(rd.z)))
				cands.append([pc, b.inverse(), MapData.v3(pc.get("pos")), MapData.v3(MapData.get_v(pc, "size", [1, 1, 1])) * 0.5])
		for i in range(maxi(part - 90, 0), mini(part + 12, mini(off.size(), on.size()))):
			for at in [off[i], on[i]]:
				for cd in cands:
					var pc: Dictionary = cd[0]
					if seen.has(pc.get("id")):
						continue
					for up in [0.3, 0.9, 1.5]:
						var lp: Vector3 = (cd[1] as Basis) * ((at as Vector3) + Vector3.UP * up - (cd[2] as Vector3))
						var h: Vector3 = cd[3]
						if absf(lp.x) <= h.x + PAD and absf(lp.y) <= h.y + PAD and absf(lp.z) <= h.z + PAD:
							seen[pc.get("id")] = true
							print("ROOFDIV %s   %s size %s rot %s at %s (tick %d)" % [c, pc.get("id"), h * 2.0, MapData.get_v(pc, "rot", []), pc.get("pos"), i])
							break
		if not seen.is_empty():
			return seen.keys().map(func(k): return String(k))
		# (nothing on the path: the nearest solid roof pieces to where they part, both runs' spots)
		var near := []
		for pc in m["pieces"]:
			if String(pc.get("kind", "")) != "deco" or open.has(String(pc.get("id", ""))) or not MapBuilder.roof_solid(pc):
				continue
			var pp := MapData.v3(pc.get("pos"))
			var dd := minf(pp.distance_to(on[part]), pp.distance_to(off[part]))
			if dd < NEAR:
				near.append([dd, String(pc.get("id", "")), pc])
		near.sort_custom(func(x, y): return x[0] < y[0])
		var out := []
		for e in near.slice(0, 3):
			print("ROOFDIV %s   near %s size %s at %s (%.1f m)" % [c, e[1], MapData.get_v(e[2], "size", []), e[2].get("pos"), e[0]])
			out.append(e[1])
		return out
	return []


func _map(name: String) -> Dictionary:
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	return JSON.parse_string(mtext)


func _run(name: String, solid: bool) -> Array:
	MapBuilder.ROOF_SOLID = solid
	var m := _map(name)
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	_level = MapBuilder.build(m)
	_level.headless = true
	_level.map_path = "res://data/maps/%s.json" % name
	add_child(_level)
	var sim := Sim.new(get_tree()).use_player(_level.player)
	await sim.settle(20)
	var bot := RouteBot.new(_level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	_path = []
	get_tree().physics_frame.connect(_rec)
	var res: Dictionary = await bot.run_frames(routes["r1"])
	get_tree().physics_frame.disconnect(_rec)
	_last_done = bool(res["done"])
	print("ROOFDIV %s roof %s: %s %.2f s" % [name, "on" if solid else "off", "DONE" if res["done"] else "FAIL", res["secs"]])
	_level.queue_free()
	await get_tree().process_frame
	return _path.duplicate()


func _rec() -> void:
	_path.append(_level.player.global_position)
