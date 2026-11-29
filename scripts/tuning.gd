class_name Tuning
extends RefCounted
## Loads data/tuning.json once. Everything that needs band numbers reads them from here,
## so the watch dial, the Blender script and the rules can't drift apart.

static var _data: Dictionary = {}
## A map's own speed bands (map JSON "bands_override": [{"min", "max"} per gear]), set by the Level
## as it enters the tree; empty = data/tuning.json's. Names and colours always come from tuning.json.
static var _band_override: Array = []


static func data() -> Dictionary:
	if _data.is_empty():
		var f := FileAccess.open("res://data/tuning.json", FileAccess.READ)
		assert(f != null, "missing res://data/tuning.json")
		_data = JSON.parse_string(f.get_as_text())
	return _data


static func bands() -> Array:
	if not _band_override.is_empty():
		return _band_override
	return data()["bands"]


## Apply a map's band ranges (or clear them with []). Each entry overrides only min / max.
static func set_band_override(ranges: Array) -> void:
	_band_override = []
	if ranges.is_empty():
		return
	var base: Array = data()["bands"]
	for i in base.size():
		var b: Dictionary = (base[i] as Dictionary).duplicate()
		if i < ranges.size() and ranges[i] is Dictionary:
			for k in ["min", "max"]:
				if ranges[i].has(k):
					b[k] = float(ranges[i][k])
		_band_override.append(b)


static func band_min(dim: int) -> float:
	return float(bands()[dim]["min"])


static func band_max(dim: int) -> float:
	return float(bands()[dim]["max"])


static var _colors: Array[Color] = []


static func band_color(dim: int) -> Color:
	if _colors.is_empty():
		var bs := data()["bands"] as Array
		_colors.resize(bs.size())
		for i in bs.size():
			_colors[i] = Color(String(bs[i]["color"]))
	return _colors[dim]


static func dim_count() -> int:
	return bands().size()


static func num(key: String) -> float:
	return float(data()[key])


static func flag(key: String, default := false) -> bool:
	return bool(data().get(key, default))
