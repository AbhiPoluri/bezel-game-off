extends Node
## Test entry scene, so autoloads (Dims) exist. Usage:
##   godot --headless --fixed-fps 120 --path . res://tests/test_main.tscn -- --test=motion
## Loads res://tests/<name>_test.gd (extends Node) and adds it as a child.

func _ready() -> void:
	var name := ""
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--test="):
			name = a.substr(7)
	var path := "res://tests/%s_test.gd" % name
	if name == "" or not ResourceLoader.exists(path):
		push_error("no such test: " + path)
		get_tree().quit(2)
		return
	var s: GDScript = load(path)
	if s == null or not s.can_instantiate():
		push_error("test failed to load: " + path)
		get_tree().quit(2)
		return
	var n: Node = s.new()
	n.name = name
	add_child(n)
