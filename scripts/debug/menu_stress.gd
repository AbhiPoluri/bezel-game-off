extends Node
## (Shipped in the game: `BezelGame -- --menu-stress=N [--stress-same] [--stress-offline]
## [--stress-noweather] [--stress-noscreens]` starts it from Client, so the Windows crash can be
## chased on the owner's PC, one suspect switched off at a time.)
## Main menu and back, over and over (owner 2026-11-23: "game crashes on going to main menu
## sometimes"): windowed, so the whole presentation runs (weather, the title, the menus). Each
## round starts a city from Solo (rainy, snowy, clear ones and the seed box's way), runs it a moment,
## pauses or finishes, goes to the main menu, waits on the title, opens Daily, Account and Replays,
## and goes on. Prints STRESS lines; a crash shows as the process dying mid-round.
##   godot --path . --resolution 1280x720 res://scenes/main.tscn -- --stress=20   (via tests/menu_stress.tscn)

var rounds := 12
var runner := true


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var args := OS.get_cmdline_user_args()
	for a in args:
		if a.begins_with("--stress=") or a.begins_with("--menu-stress="):
			rounds = int(a.get_slice("=", 1))
	if "--stress-offline" in args or not "--menu-stress=" in " ".join(args):
		Boards.api = ""
	if "--stress-noweather" in args:
		Settings.set_value("video/weather", false)
	print("STRESS options %s" % " ".join(args))
	await get_tree().create_timer(3.0).timeout
	var cities := ["res://data/maps/city_10308_gear.json", "res://data/maps/city_8148_gear.json", "res://data/maps/city_9255_gear.json"]
	if "--same" in OS.get_cmdline_user_args() or "--stress-same" in OS.get_cmdline_user_args():
		cities = ["res://data/maps/city_9842_gear.json"]  # (owner's crash: the same city again from the title)
	for r in rounds:
		var path: String = cities[r % cities.size()]
		var m := _menu()
		print("STRESS %d start %s (%s)" % [r, path.get_file(), Weather.pick(path)])
		if "--saved" in OS.get_cmdline_user_args():
			# (owner's crash: "open a saved city then go to main menu": saved, then picked from Solo's list)
			var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
			f.store_string(JSON.stringify(cities))
			f.close()
			m.call("_make_route_list")
			var idx := int(m.call("_route_of", path))
			print("STRESS %d saved row %d" % [r, idx])
			m.call("_start_route", idx)
		else:
			m.call("_go", path, "Stress %d" % r)
		await _wait_level(path)
		var lv := _level()
		lv.player.manual = false
		for i in 60 + (r * 37) % 90:
			await get_tree().process_frame
		m = _menu()
		match r % 3:
			0:
				m.call("open_pause")
				await get_tree().process_frame
				print("STRESS %d pause -> main menu" % r)
				m.call("to_title")
			1:
				print("STRESS %d straight to main menu" % r)
				m.call("to_title")
			2:
				m.call("open_results", {"stats": lv.stats, "rank": 0, "prev_splits": {}, "par": lv.par(), "ticks": 1200, "prev_best": -1,
					"secrets": 0, "secrets_total": 0, "closing": ""})
				for i in 20:
					await get_tree().process_frame
				print("STRESS %d results -> main menu" % r)
				m.call("to_title")
		for i in 40:
			await get_tree().process_frame
		for screen in ([] if "--stress-noscreens" in OS.get_cmdline_user_args() else ["open_daily", "open_account", "open_replays"]) + ["open_title"]:
			if is_instance_valid(m):
				m.call(screen)
			for i in 15:
				await get_tree().process_frame
		for i in 150:  # (a few seconds on the title, as the owner was when it went)
			await get_tree().process_frame
		print("STRESS %d on the title, fine" % r)
	if "--saved" in OS.get_cmdline_user_args():
		var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
		f.store_string("[]")
		f.close()
	print("STRESS DONE %d rounds" % rounds)
	get_tree().quit()


func _level() -> Level:
	var cur := get_tree().current_scene
	if cur is Level:
		return cur
	for n in (cur.find_children("*", "Node3D", true, false) if cur else []):
		if n is Level:
			return n
	return null


func _menu() -> Menu:
	var lv := _level()
	return lv.menu if lv else null


func _wait_level(path: String) -> void:
	for i in 1200:
		await get_tree().process_frame
		var lv := _level()
		var ld := get_node_or_null(^"/root/Loading")
		if lv and lv.route_path() == path and lv.is_node_ready() and lv.menu and not (ld and bool(ld.call("is_up"))):
			return
	print("STRESS timed out loading %s" % path)
