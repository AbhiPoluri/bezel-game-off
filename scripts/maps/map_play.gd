class_name MapPlay
extends Node
## Plays a map as a route (data/routes.json "path": "res://data/maps/<name>.json"): loads the
## latest copy (from the dev server in the browser) and builds the level.

static var pending := ""


func _ready() -> void:
	var io := MapIO.new()
	add_child(io)
	var name := pending.get_file().get_basename()
	var m := await io.load_map(name)
	if m.is_empty():
		push_warning("map not found: " + pending)
		return
	# (a frame between building the city and starting it, owner 2026-11-29 "choppy when loading a
	# random city": two ~150 ms stalls instead of one ~300 ms one, so the dive's bezel keeps turning)
	await get_tree().process_frame
	var lv := MapBuilder.build(m)
	lv.map_path = pending
	await get_tree().process_frame
	add_child(lv)
	lv.restart()
