extends Node
## Windowed check (owner 2026-11-22: "it shows the pause menu over a replay and i cant close it"):
## a replay frees the mouse mid-run and the menu must not take that for a pause; without one it does.
##   godot --path . res://tests/replay_pause_check.tscn
func _ready() -> void:
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	Menu.booted = true
	add_child(lv)
	await get_tree().create_timer(1.0).timeout
	var m: Menu = lv.menu
	m.call("_close")
	get_tree().paused = false
	lv.running = true
	ReplayView.showing = 1
	m.set("_was_captured", true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	for i in 10:
		await get_tree().process_frame
	print("CHECK under a replay: ", "PASS" if m.mode == Menu.Mode.NONE else "FAIL mode %d" % m.mode)
	ReplayView.showing = 0
	m.set("_was_captured", true)
	for i in 10:
		await get_tree().process_frame
	print("CHECK no replay: ", "PASS" if m.mode == Menu.Mode.PAUSE else "FAIL mode %d" % m.mode)
	get_tree().quit()
