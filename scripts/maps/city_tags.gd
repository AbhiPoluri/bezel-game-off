class_name CityTags
extends RefCounted
## Each city's personality tags (owner 2026-11-23: "can we add the personality tags to the current
## maps"): data/city_tags.json, measured from the bot's checked line through each city by
## tools/city_tags.py (Vertical, Long jumps, Climbing, Wall-runs, Slides, Shifting, Fast, Quick, Long;
## at most 3, strongest first). Shown on the city's row in Solo and on the Daily screen; Solo's City
## row can pick a random city of one style.

static var _tags := {}
static var _about := {}
static var _loaded := false
const ORDER := ["Vertical", "Long jumps", "Climbing", "Wall-runs", "Slides", "Shifting", "Fast", "Quick", "Long"]


static func _load() -> void:
	if _loaded:
		return
	_loaded = true
	var f := "res://data/city_tags.json"
	if FileAccess.file_exists(f):
		var d = JSON.parse_string(FileAccess.get_file_as_string(f))
		if d is Dictionary:
			_tags = d.get("tags", {})
			_about = d.get("about", {})


## A city path's tags ([] for a level, or a city without any).
static func of(path: String) -> Array:
	_load()
	var id := CityNumbers.id_of(path)
	return _tags.get(str(id), []) if id >= 0 else []


static func about(tag: String) -> String:
	_load()
	return String(_about.get(tag, ""))


static func has(path: String, tag: String) -> bool:
	return tag == "" or of(path).has(tag)
