extends Node
## Starts the game with the shipped stress driver (scripts/debug/menu_stress.gd) running from the root.
##   godot --path . --resolution 1280x720 res://tests/menu_stress.tscn -- --stress=6 [--same] [--saved]


func _ready() -> void:
	var r: Node = load("res://scripts/debug/menu_stress.gd").new()
	get_tree().root.add_child.call_deferred(r)
	get_tree().change_scene_to_file.call_deferred(String(ProjectSettings.get_setting("application/run/main_scene")))
