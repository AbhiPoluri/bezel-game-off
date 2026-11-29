extends Node
## Picks the easter-egg cities (owner 2026-11-24: "hide tiny runner blackout and ice as easter egg
## cities"): cities in a fixed shuffled order, each run by the route bot (its recorded line, one
## physics frame a tick) with a twist on; the first WANT that finish are that twist's cities.
## Blackout changes only the light, so its cities need no run. Prints EGG lines and writes
## qa/out/egg_sweep.json (copy the result into data/twist_cities.json). Not part of the gate:
##   godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=egg_sweep [--want=8 --tries=30]

const Mutators := preload("res://scripts/modes/mutators.gd")

var want := 8
var tries := 30
var only := []  ## --only=ice: just these twists (the rest's cities are skipped over, as in a full sweep)


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--want="):
			want = int(a.substr(7))
		elif a.begins_with("--tries="):
			tries = int(a.substr(8))
		elif a.begins_with("--only="):
			only = Array(a.substr(7).split(","))
	Boards.api = ""
	Boards.ghost_dir = "user://egg_sweep_%d" % OS.get_process_id()
	Menu.booted = true
	var keep_twist := FileAccess.get_file_as_string(Mutators.BEST_FILE) if FileAccess.file_exists(Mutators.BEST_FILE) else ""
	var cities := []
	for r in Level.routes_list():
		var p := String(r.get("path", ""))
		var n := p.get_file().get_basename().trim_suffix(".json")
		if String(r.get("menu", "")) == "city" and FileAccess.file_exists("res://tests/%s_routes.json" % n):
			cities.append(p)
	cities.sort_custom(func(a, b): return hash("bezel-egg:" + a) < hash("bezel-egg:" + b))
	var out := {"tiny": [], "ice": [], "blackout": []}
	var used := {}
	var ci := 0
	for id in ["tiny", "ice"]:
		if not only.is_empty() and not only.has(id):
			ci += want  # (as if that twist's cities were taken: a full sweep gave it the first ones)
			continue
		var tried := 0
		while (out[id] as Array).size() < want and tried < tries and ci < cities.size():
			var path: String = cities[ci]
			ci += 1
			tried += 1
			var res := await _run(path, id)
			print("EGG %-5s %s  %s  %.1f s  wp %d/%d" % [id, "DONE" if res["done"] else "----", path.get_file(), res["secs"], res["wp"], res["of"]])
			if res["done"]:
				out[id].append(path)
				used[path] = true
	while (out["blackout"] as Array).size() < want and ci < cities.size():
		out["blackout"].append(cities[ci])
		ci += 1
	print("EGGS %s" % JSON.stringify(out))
	DirAccess.make_dir_recursive_absolute("res://qa/out")
	var f := FileAccess.open("res://qa/out/egg_sweep.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out, "  "))
	f.close()
	Mutators.pick = ""
	Mutators.armed = ""
	if keep_twist != "":
		var g := FileAccess.open(Mutators.BEST_FILE, FileAccess.WRITE)
		g.store_string(keep_twist)
		g.close()
	get_tree().quit()


func _run(mpath: String, id: String) -> Dictionary:
	var name := mpath.get_file().get_basename().trim_suffix(".json")
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	var level := MapBuilder.build(JSON.parse_string(mtext))
	level.map_path = mpath
	level.headless = true
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(20)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	bot.probe = false
	Mutators.pick = id
	Mutators.arm(mpath)
	Mutators.force = id
	level.restart()
	var res: Dictionary = await bot.run_frames(routes["r1"])
	Mutators.force = ""
	var r := {"done": bool(res.get("done", false)), "secs": float(res.get("secs", 0.0)), "wp": int(res.get("wp", 0)), "of": int(res.get("of", 0)),
		"twist": Mutators.current}
	level.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	return r
