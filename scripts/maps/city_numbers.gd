class_name CityNumbers
extends RefCounted
## The cities' public numbers (data/city_numbers.json, tools/city_numbers.py; owner 2026-11-22:
## "renumber the maps so seeds make more sense"): City 1 ... City N, shown and typed. Paths, boards,
## ghosts and saves keep the internal id (city_8148_gear.json is City 7).

static var _ids: Array = []
static var _num_of := {}  ## internal id -> public number


static func _load() -> void:
	if not _ids.is_empty():
		return
	var f := "res://data/city_numbers.json"
	if FileAccess.file_exists(f):
		var d = JSON.parse_string(FileAccess.get_file_as_string(f))
		if d is Dictionary:
			_ids = d.get("ids", [])
	for i in _ids.size():
		_num_of[int(_ids[i])] = i + 1


## A city path's internal id (city_8148_gear.json -> 8148), or -1.
static func id_of(path: String) -> int:
	var f := path.get_file()
	if not f.begins_with("city_"):
		return -1
	var num := f.substr(5).get_slice("_", 0).get_slice(".", 0)
	return int(num) if num.is_valid_int() else -1


## Its public number (city_8131... -> 1), or -1.
static func of(path: String) -> int:
	_load()
	return int(_num_of.get(id_of(path), -1))


## The internal id for a public number, or -1.
static func id_for(n: int) -> int:
	_load()
	return int(_ids[n - 1]) if n >= 1 and n <= _ids.size() else -1


static func count() -> int:
	_load()
	return _ids.size()


## "City 7" (or the old id when a city isn't numbered yet).
static func title(path: String) -> String:
	var n := of(path)
	if n > 0:
		return "City %d" % n
	var i := id_of(path)
	return ("City %d" % i) if i >= 0 else path.get_file().get_basename().capitalize()
