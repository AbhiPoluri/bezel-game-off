extends Node
## Limited shifts (scripts/modes/shift_limit.gd; owner 2026-11-23 "shift limited sure"): with a
## limit, each shift of yours uses one (the game's own downshifts don't), out of shifts yours don't
## go through, a restart gives them back, the finish keeps the best with that limit, and with it off
## nothing's counted. The Levels screen's picker steps it.
##   godot --headless --path . res://tests/test_main.tscn -- --test=shift_limit

var t := T.new("shift_limit")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ready() -> void:
	Boards.api = ""
	if FileAccess.file_exists(ShiftLimit.BEST_FILE):
		DirAccess.remove_absolute(ShiftLimit.BEST_FILE)
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	if lv.menu == null:
		var mm := Menu.new()
		mm.level = lv
		lv.add_child(mm)
		lv.menu = mm
		await _frames(2)
	var p := lv.player
	ShiftLimit.cap = 2
	lv.restart()
	lv.set("_timing", true)
	t.check("a limit's on for this run", bool(lv.get("_limited")), "")
	lv.call("_on_stats_shift", 1, 0, DimState.Event.MANUAL_UP)
	t.check("one shift used, one left", lv.shifts_used == 1 and not p.shift_block, str(lv.shifts_used))
	lv.call("_on_stats_shift", 0, 1, DimState.Event.COLLAPSE)
	t.check("the game's own downshift doesn't count", lv.shifts_used == 1, str(lv.shifts_used))
	lv.call("_on_stats_shift", 2, 1, DimState.Event.MANUAL_UP)
	t.check("out of shifts: yours are blocked", lv.shifts_used == 2 and p.shift_block, "")
	p.set("_shift_pending", 1)
	var i: PlayerInput = p.call("_live_input")
	t.check("a shift pressed now doesn't go through", i.shift == 0, str(i.shift))
	lv.run_ticks = 900
	lv.running = false
	lv.call("_on_finished")
	t.check("the finish keeps the best with 2 shifts", ShiftLimit.best(lv.route_path(), 2) == 900, str(ShiftLimit.best(lv.route_path(), 2)))
	lv.restart()
	t.check("a restart gives the shifts back", lv.shifts_used == 0 and not p.shift_block, "")
	ShiftLimit.cap = 0
	lv.restart()
	lv.set("_timing", true)
	for k in 5:
		lv.call("_on_stats_shift", 1, 0, DimState.Event.MANUAL_UP)
	t.check("off: nothing's counted or blocked", lv.shifts_used == 0 and not p.shift_block, "")
	var m: Menu = lv.menu
	m.call("_open_routes", Menu.Mode.TITLE)
	await _frames(2)
	m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
	m.call("_step_limit", 1)
	var labels := m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("the Levels screen's picker: 6 shifts, and Run says so", ShiftLimit.cap == 6 and labels.any(func(x): return String(x).begins_with("‹") and String(x).contains("6 shifts")) and labels.any(func(x): return String(x).ends_with("· 6 shifts")), str(ShiftLimit.cap))
	ShiftLimit.cap = 0
	t.finish(get_tree())
