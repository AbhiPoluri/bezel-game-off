extends Node
## Frames of each twist (scripts/modes/mutators.gd) in a real city, and whether the route bot
## (tests/lib/route_bot.gd: pure pursuit along the city's recorded line, not recorded keys) still
## finishes it with the twist on. Plain first, for comparison. Nothing real is touched (ghosts and
## bests into a scratch folder; the twist bests file is put back).
##   godot --path . --resolution 1280x720 --fixed-fps 120 res://tests/capture_twists.tscn [-- --city=10000 --only=ice,tiny --out=<dir>]

const Mutators := preload("res://scripts/modes/mutators.gd")
const SHOTS := [300, 900, 1700]  ## run ticks a frame is saved at


func _ready() -> void:
	var out := "res://qa/out/twists"
	var city := "10000"
	var only := []
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
		elif a.begins_with("--city="):
			city = a.substr(7)
		elif a.begins_with("--only="):
			only = Array(a.substr(7).split(","))
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	Boards.ghost_dir = "user://capture_twists_%d" % OS.get_process_id()
	var keep_twist := FileAccess.get_file_as_string(Mutators.BEST_FILE) if FileAccess.file_exists(Mutators.BEST_FILE) else ""
	var name := "city_%s_gear" % city
	var mpath := "res://data/maps/%s.json" % name
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
	Menu.booted = true
	var level := MapBuilder.build(JSON.parse_string(mtext))
	level.map_path = mpath
	add_child(level)
	var sim := Sim.new(get_tree()).use_player(level.player)
	await sim.settle(30)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
	bot.probe = false
	for id in Mutators.IDS:
		var tag: String = id if id != "" else "plain"
		if not only.is_empty() and not only.has(tag):
			continue
		Mutators.pick = id
		Mutators.arm(mpath)
		var res := await _run(level, sim, bot, routes["r1"], out, tag)
		print("TWIST %-11s %s %6.2f s  wp %d/%d  deaths %d  clock x%.0f" % [tag, "DONE" if res["done"] else "----", res["secs"], res["wp"], res["of"], res["deaths"], res["clock"]])
	Mutators.pick = ""
	Mutators.armed = ""
	level.restart()
	if keep_twist != "":
		var f := FileAccess.open(Mutators.BEST_FILE, FileAccess.WRITE)
		f.store_string(keep_twist)
		f.close()
	get_tree().quit()


## RouteBot.run_frames, saving a frame at each of SHOTS (run ticks).
func _run(level: Level, sim: Sim, bot: RouteBot, wps: Array, out: String, tag: String) -> Dictionary:
	var p := level.player
	var tree := get_tree()
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	for k in 3:
		await tree.physics_frame
	bot.set("_last", -100)
	var st: Dictionary = bot.call("_fresh")
	p.last_tech = ""
	var n := 0
	var clock := 1.0
	var firsts := {}
	while n < 120 * 120:
		n += 1
		p.tick(bot.call("_step", p, wps, st, 3), Sim.DT)
		await tree.physics_frame
		clock = maxf(clock, Engine.time_scale)
		var ms := int(p.move_state)
		if ms in [Player.Move.SLIDE, Player.Move.MANTLE, Player.Move.CLIMB, Player.Move.WALLRUN] and not firsts.has(ms):
			firsts[ms] = true  # (the first of each move: the camera and arms there)
			for w in 6:
				await tree.physics_frame
				p.tick(bot.call("_step", p, wps, st, 3), Sim.DT)
				n += 1
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/%s_first_%s.png" % [out, tag, String(Player.Move.keys()[ms]).to_lower()])
		if SHOTS.has(n):
			await RenderingServer.frame_post_draw
			get_viewport().get_texture().get_image().save_png("%s/%s_%04d.png" % [out, tag, n])
		if bot.call("_over", p, st):
			break
	var r: Dictionary = bot.call("_result", p, n, wps, st)
	r["clock"] = clock
	var wr := (r["trace"] as Array).filter(func(x): return int(x.get("st", -1)) == Player.Move.WALLRUN).size()
	print("  %s: wall-run samples %d, death: %s at %s" % [tag, wr, p.last_death_reason, p.global_position])
	return r
