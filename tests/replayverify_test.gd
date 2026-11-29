extends Node
## Replays recordings and checks their hashes. With --verify=<path>, that one file; otherwise
## every tests/golden/*.json. Golden routes recorded with F9 must also still finish the level;
## hash drift after a deliberate tuning change is reported but only the finish is required.

var t := T.new("replayverify")


func _ready() -> void:
	var files: Array[String] = []
	var strict := false
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--verify="):
			files.append(a.substr(9))
			strict = true
	if files.is_empty():
		for f in DirAccess.get_files_at("res://tests/golden"):
			if f.ends_with(".json"):
				files.append("res://tests/golden/" + f)
	t.check("found recordings", true, "%d files" % files.size())
	for path in files:
		var rec := Replay.load_file(path)
		Player.default_model = rec.get("model", "rules")  # recordings from before the physics model are rules
		Player.default_turn = String(rec.get("turn", "snap")).split(":")[0]  # recordings from before carve are snap
		Player.default_carve_preset = String(rec.get("turn", "snap:medium") + ":medium").split(":")[1]
		var level: Level = load(rec["level"]).instantiate()
		level.headless = true
		add_child(level)
		var sim := Sim.new(get_tree()).use_player(level.player)
		await sim.settle(30)
		var got := await Replay.run(sim, level, 0, Callable(), rec["ticks"])
		var d := Replay.diff(rec["hashes"], got["hashes"])
		if strict:
			t.check("hashes match: " + path.get_file(), d == "", d)
		elif d != "":
			print("  NOTE hash drift in %s (%s) — expected after a tuning change" % [path.get_file(), d])
		if rec.get("finished", false):
			t.check("still finishes: " + path.get_file(), got["finished"], "run_ticks %d" % got["run_ticks"])
		t.check("oracles quiet: " + path.get_file(), sim.oracles.failures.is_empty(), sim.oracles.summary())
		level.queue_free()
		await get_tree().process_frame
	t.finish(get_tree())
