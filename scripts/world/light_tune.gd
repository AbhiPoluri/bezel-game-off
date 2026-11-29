class_name LightTune
extends RefCounted
## Live light tuning (owner 2026-11-29: "let me manually adjust"): values the F9 panel sets
## (scripts/ui/light_tune_panel.gd), saved to user://light_tune.json and read back on start, over
## the look's own numbers. Empty: the look as designed.
##   gear0..gear3  [hue, saturation, brightness] of each gear's lamp colour
##   lamp_strength, lamp_reach  multipliers on every lamp
##   chroma, moon, ambient, wrap, shadow_lift  the night grade and the moon

const PATH := "user://light_tune.json"
static var v := {}
static var _loaded := false


static func load_once() -> void:
	if _loaded:
		return
	_loaded = true
	if not Level.dev_keys():
		return   # (players get the look as designed: the panel and its file are dev-only)
	if FileAccess.file_exists(PATH):
		var d = JSON.parse_string(FileAccess.get_file_as_string(PATH))
		if d is Dictionary:
			v = d


static func f(key: String, fallback: float) -> float:
	load_once()
	return float(v[key]) if v.has(key) else fallback


static func save() -> String:
	var txt := JSON.stringify(v, "\t", true)
	var fa := FileAccess.open(PATH, FileAccess.WRITE)
	if fa:
		fa.store_string(txt)
	return txt


static func reset() -> void:
	v = {}
	if FileAccess.file_exists(PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(PATH))


## A gear's lamp colour: the tuned one, or the designed one (the band's hue, full saturation,
## lifted more for the warm gears: Ambience._gear_lamp).
static func gear_color(d: int, band: Color) -> Color:
	load_once()
	var k := "gear%d" % d
	if v.get(k) is Array:
		var a: Array = v[k]
		return Color.from_hsv(float(a[0]), float(a[1]), 1.0) * float(a[2])
	return Ambience._gear_lamp(band)


## [hue, saturation, brightness] a gear's lamp is at now (for the sliders).
static func gear_hsb(d: int, band: Color) -> Array:
	load_once()
	var k := "gear%d" % d
	if v.get(k) is Array:
		return v[k]
	var c := Ambience._gear_lamp(band)
	var m := maxf(c.r, maxf(c.g, c.b))
	var n := Color(c.r / m, c.g / m, c.b / m)
	return [n.h, n.s, m]
