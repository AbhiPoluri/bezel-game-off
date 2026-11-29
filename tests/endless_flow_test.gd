extends Node
## Endless the way a player gets to it (not the bot's shortcut): real key presses through the real
## menus and scenes. Levels -> the Endless row -> Enter -> the run loads (the loading screen lifts) ->
## W runs (the player ticks itself) -> Esc pauses (named Endless) -> R restarts the course -> off the
## roof's side -> the results -> Esc to Settings and back -> Levels and back -> R retries -> off again
## -> New city (a fresh seed) -> Esc, Main menu -> Daily -> E to the Endless tab -> Enter -> the day's
## seed. Bests go to scratch files. Windowed (menus need real frames):
##   godot --path . --resolution 1280x720 res://tests/test_main.tscn -- --test=endless_flow

const Store := preload("res://scripts/modes/endless_store.gd")
const EMenu := preload("res://scripts/modes/endless_menu.gd")


func _ready() -> void:
	# (scenes change under the test: it runs from a node on the root)
	var d := Driver.new()
	d.name = "EndlessFlow"
	get_tree().root.add_child.call_deferred(d)


class Driver:
	extends Node
	var t := T.new("endless_flow")

	func _frames(n: int) -> void:
		for i in n:
			await get_tree().process_frame

	func _secs(s: float) -> void:
		await get_tree().create_timer(s, true, false, true).timeout

	func _key(code: Key, down: bool) -> void:
		var e := InputEventKey.new()
		e.keycode = code
		e.physical_keycode = code
		e.pressed = down
		Input.parse_input_event(e)

	func _tap(code: Key) -> void:
		_key(code, true)
		await _frames(2)
		_key(code, false)
		await _frames(4)

	func _menu() -> Menu:
		var lv := _level()
		return lv.menu if lv else null

	func _level() -> Level:
		var cs := get_tree().current_scene
		if cs is Level:
			return cs
		if cs:
			for c in cs.get_children():
				if c is Level:
					return c
		return null

	func _endless() -> Node:
		var cs := get_tree().current_scene
		return cs if cs and cs.has_method("new_course") else null

	## until the loading screen's down and an Endless level is up (or s seconds)
	func _await_endless(s := 25.0) -> bool:
		var t0 := Time.get_ticks_msec()
		while Time.get_ticks_msec() - t0 < s * 1000.0:
			await _frames(5)
			var e := _endless()
			var ld := get_node_or_null(^"/root/Loading")
			if e and e.get("level") and (ld == null or not bool(ld.call("is_up"))):
				await _secs(0.5)
				return true
		return false

	## run off the side of the start roof (W and D held) until the results are up
	func _fall_off() -> bool:
		_key(KEY_W, true)
		_key(KEY_D, true)
		var t0 := Time.get_ticks_msec()
		var up := false
		while Time.get_ticks_msec() - t0 < 9000:
			await _frames(5)
			var m := _menu()
			if m and m.mode == Menu.Mode.RESULTS:
				up = true
				break
		_key(KEY_W, false)
		_key(KEY_D, false)
		await _frames(4)
		return up

	func _labels(m: Menu) -> String:
		return " | ".join((m.get("_root") as Node).find_children("*", "Label", true, false).map(func(l): return (l as Label).text))

	func _ready() -> void:
		Boards.api = ""
		Store.file = "user://test_endless_flow_%d.json" % OS.get_process_id()
		Store.streak_file = "user://test_endless_flow_streak_%d.json" % OS.get_process_id()
		Menu.booted = true
		get_tree().change_scene_to_file("res://levels/demo_level.tscn")
		await _secs(2.0)
		var m := _menu()
		t.check("a level with its menu", m != null, "")
		if m == null:
			return _done()
		# Levels -> Endless (W / S through the rows, Enter)
		m.call("_open_routes", Menu.Mode.TITLE)
		await _frames(3)
		var target := int(m.call("_route_of", EMenu.ROW))
		for i in 12:
			if int(m.get("_route_sel")) == target:
				break
			await _tap(KEY_S)
		t.check("S reaches the Endless row", int(m.get("_route_sel")) == target, str(m.get("_route_sel")))
		t.check("its panel: Run Endless", _labels(m).contains("Run Endless"), "")
		await _tap(KEY_ENTER)
		var ok := await _await_endless()
		t.check("Enter loads Endless and the loading screen lifts", ok, "")
		if not ok:
			return _done()
		var e := _endless()
		var lv: Level = e.get("level")
		t.check("the player plays itself (not a bot)", not lv.player.manual, "")
		_key(KEY_W, true)
		await _secs(3.0)
		_key(KEY_W, false)
		var d1 := float(e.get("best_d"))
		t.check("W runs: distance counts", d1 > 10.0, "%.1f m" % d1)
		await _tap(KEY_ESCAPE)
		m = _menu()
		t.check("Esc pauses, named Endless", m.mode == Menu.Mode.PAUSE and _labels(m).begins_with("Endless"), _labels(m).left(60))
		t.check("no Last checkpoint in its pause (it put you on the start roof with the distance kept)", not _labels(m).contains("Last checkpoint"), _labels(m).left(120))
		await _tap(KEY_R)
		await _frames(5)
		t.check("R restarts: distance 0, running again", float(e.get("best_d")) == 0.0 and m.mode == Menu.Mode.NONE and not get_tree().paused, "")
		var up := await _fall_off()
		t.check("off the roof's side: the results", up and bool((m.get("_results") as Dictionary).get("endless", false)) and String(e.get("end_reason")) == "fell", String(e.get("end_reason")))
		t.check("they show the distance in metres", _labels(m).contains(" m |") or _labels(m).contains(" m"), _labels(m).left(80))
		await _tap(KEY_ESCAPE)
		t.check("Esc: Settings", m.get("_settings") != null, str(m.mode))
		await _tap(KEY_ESCAPE)
		await _frames(4)
		t.check("and Esc back: the Endless results again", m.mode == Menu.Mode.RESULTS and _labels(m).contains("Endless ·"), _labels(m).left(60))
		# Levels and back (D to the Levels link: New city, Retry, Levels, Menu)
		for i in 2:
			await _tap(KEY_D)
		await _tap(KEY_ENTER)
		t.check("Levels from the results", m.mode == Menu.Mode.ROUTES, str(m.mode))
		await _tap(KEY_ESCAPE)
		await _frames(4)
		t.check("and back: the Endless results", m.mode == Menu.Mode.RESULTS and _labels(m).contains("Endless ·"), _labels(m).left(60))
		await _tap(KEY_R)
		await _frames(5)
		t.check("R retries the same course", not bool(e.get("ended")) and m.mode == Menu.Mode.NONE, "")
		var seed0 := int(e.get("run_seed"))
		up = await _fall_off()
		t.check("off again: the results", up, "")
		m.call("_select", 0)
		await _tap(KEY_ENTER)
		ok = await _await_endless()
		var e2 := _endless()
		t.check("New city: a fresh course", ok and e2 != e and int(e2.get("run_seed")) != seed0, "%d -> %d" % [seed0, int(e2.get("run_seed")) if e2 else -1])
		# the Daily screen's Endless tab
		m = _menu()
		await _tap(KEY_ESCAPE)
		m.open_daily()
		await _frames(3)
		await _tap(KEY_E)
		t.check("Daily: E shows the Endless tab", EMenu.daily_tab == "endless" and _labels(m).contains("Run today's Endless"), _labels(m).left(80))
		await _tap(KEY_ENTER)
		ok = await _await_endless()
		var e3 := _endless()
		var date := Store.pacific_date()
		t.check("Enter runs today's: the day's seed, as Daily Endless", ok and bool(e3.get("daily")) and int(e3.get("run_seed")) == Store.daily_seed(date)
			and (e3.get("level") as Level).route_path() == "endless://daily/" + date, (e3.get("level") as Level).route_path() if e3 else "")
		up = await _fall_off()
		t.check("a Daily run counts for the days in a row", up and Store.streak_days(date) == 1, str(Store.streak()))
		EMenu.daily_tab = "city"
		_done()

	func _done() -> void:
		for f in [Store.file, Store.streak_file]:
			if FileAccess.file_exists(f):
				DirAccess.remove_absolute(f)
		get_tree().paused = false
		t.finish(get_tree())
