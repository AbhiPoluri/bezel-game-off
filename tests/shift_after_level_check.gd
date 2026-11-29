extends Node
## Windowed check (owner 2026-11-22: the Windows client "crashed on first shift", "always crashes on
## shift"; its log: "Lambda capture at index 0 was freed"): a level, freed (the title's, gone when
## a run's level loads), a second level, then a shift. Nothing of the first may answer it.
##   godot --path . res://tests/shift_after_level_check.tscn
func _ready() -> void:
	Menu.booted = true
	var a: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(a)
	await get_tree().create_timer(1.0).timeout
	a.queue_free()
	await get_tree().process_frame
	await get_tree().process_frame
	var b: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(b)
	await get_tree().create_timer(1.0).timeout
	print("SHIFTCHK shifting")
	Dims.shifted.emit(1, 0, 0)
	await get_tree().create_timer(0.5).timeout
	Dims.reset_to.emit(0)
	await get_tree().create_timer(0.5).timeout
	print("SHIFTCHK survived")
	get_tree().quit()
