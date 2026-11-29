extends Node
## Can the weekly shift challenges be done? (not a test): the route bot runs cities with its shifts
## held back after `cap` (as a shift limit does: out of shifts, the gears stay where they are; the
## bot's input skips the player's own block, so it's done here) and says which finish.
## Vertical cities at 3 ("Finish a Vertical city with 3 shifts or fewer"), others at 6 ("Finish 2
## cities with 6 shifts or fewer"). The bests and the Locker go back after.
##   godot --headless --fixed-fps 120 --path . res://tests/challenge_shifts.tscn [-- --cities=9389,9256 --cap=3]

func _ready() -> void:
	var cities := ["9389", "9256", "8315", "9109", "9233", "9510"]
	var cap := 3
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--cities="):
			cities = Array(a.substr(9).split(","))
		elif a.begins_with("--cap="):
			cap = int(a.substr(6))
	var keep := {}
	for f in [Cosmetics.FILE, RunStats.BESTS]:
		keep[f] = FileAccess.get_file_as_string(f) if FileAccess.file_exists(f) else null
	Boards.api = ""
	Boards.ghost_dir = "user://challenge_shifts_%d" % OS.get_process_id()
	Menu.booted = true
	var done := 0
	for city in cities:
		var name := "city_%s_gear" % city
		var mpath := "res://data/maps/%s.json" % name
		var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
				else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var routes: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/%s_routes.json" % name))
		var level := MapBuilder.build(JSON.parse_string(mtext))
		level.map_path = mpath
		level.headless = true
		add_child(level)
		var sim := Sim.new(get_tree()).use_player(level.player)
		await sim.settle(20)
		var bot := CappedBot.new(level, sim)
		bot.auto_up = bool((routes.get("_meta", {}) as Dictionary).get("auto_up", false))
		bot.probe = false
		for c in [0, cap]:
			bot.cap = c
			var res: Dictionary = await bot.run_frames(routes["r1"])
			print("SHIFTS city %s cap %2d  %s %6.2f s  shifts %d  tags %s" % [city, c, "DONE" if res["done"] else "----", res["secs"],
				level.stats.manual_shifts, CityTags.of(mpath)])
			if c == cap and res["done"]:
				done += 1
		level.queue_free()
		await get_tree().process_frame
	print("SHIFTS %d of %d finish with %d shifts or fewer" % [done, cities.size(), cap])
	for f in keep:
		if keep[f] == null:
			if FileAccess.file_exists(f):
				DirAccess.remove_absolute(ProjectSettings.globalize_path(f))
		else:
			var fh := FileAccess.open(f, FileAccess.WRITE)
			fh.store_string(String(keep[f]))
			fh.close()
	get_tree().quit()


## The route bot with its shifts held back once the run's used `cap` of them (0: no limit).
class CappedBot extends RouteBot:
	var cap := 0
	func _step(pl: Player, wps: Array, st: Dictionary, every: int) -> PlayerInput:
		var i: PlayerInput = super(pl, wps, st, every)
		if cap > 0 and level.stats.manual_shifts >= cap:
			i.shift = 0
		return i
