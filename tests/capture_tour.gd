extends Node
## Capture mode (not a test): plays the scripted tour in the real game with full presentation.
## godot --path . --write-movie qa/out/cap/f.png --fixed-fps 30 res://tests/capture_tour.tscn
## Needs a window (Movie Maker renders frames). Quits after the tour.

var level: Level
var k := 0


func _ready() -> void:
	level = load("res://levels/test_level.tscn").instantiate()
	add_child(level)
	level.player.input_source = func(): k += 1; return Tour.input(level.player, k - 1)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _process(_d: float) -> void:
	if k >= int(OS.get_environment("CAP_TICKS") if OS.has_environment("CAP_TICKS") else "1900"):
		get_tree().quit()
