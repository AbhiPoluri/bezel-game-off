class_name LightTunePanel
extends CanvasLayer
## F9 in a night city (dev builds): sliders for the lamps' gear colours, their strength and reach,
## the grade's colour and the moon (scripts/world/light_tune.gd). Changes show at once; Save keeps
## them (user://light_tune.json) and prints them to the log for baking in.

var level: Node
var _box: VBoxContainer
var _swatch := {}
var _vals := {}
const GEARS := ["Still", "Drift", "Rush", "Redline"]


func _ready() -> void:
	layer = 90
	var panel := PanelContainer.new()
	panel.anchor_left = 1.0
	panel.anchor_right = 1.0
	panel.anchor_bottom = 1.0
	panel.offset_left = -380
	panel.offset_top = 12
	panel.offset_right = -12
	panel.offset_bottom = -12
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.03, 0.035, 0.05, 0.88)
	sb.set_content_margin_all(12)
	panel.add_theme_stylebox_override("panel", sb)
	add_child(panel)
	var scroll := ScrollContainer.new()
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	panel.add_child(scroll)
	_box = VBoxContainer.new()
	_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_box.add_theme_constant_override("separation", 4)
	scroll.add_child(_box)
	_title("Light tuning  (F9 closes)")
	var bands: Array = Tuning.bands()
	for d in 4:
		var band: Color = Color(String(bands[d].get("color", "#ffffff"))) if d < bands.size() else Color.WHITE
		var hsb: Array = LightTune.gear_hsb(d, band)
		var row := HBoxContainer.new()
		var lab := Label.new()
		lab.text = GEARS[d] + " lamps"
		lab.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		row.add_child(lab)
		var sw := ColorRect.new()
		sw.custom_minimum_size = Vector2(46, 18)
		row.add_child(sw)
		_swatch[d] = sw
		_box.add_child(row)
		_vals["gear%d" % d] = hsb.duplicate()
		_slider("  hue", 0.0, 1.0, float(hsb[0]), func(x): _gear(d, 0, x))
		_slider("  saturation", 0.0, 1.0, float(hsb[1]), func(x): _gear(d, 1, x))
		_slider("  brightness", 0.2, 3.0, float(hsb[2]), func(x): _gear(d, 2, x))
		_paint(d)
	_title("Lamps")
	_slider("strength", 0.0, 3.0, LightTune.f("lamp_strength", 1.0), func(x): _put("lamp_strength", x))
	_slider("reach", 0.4, 2.0, LightTune.f("lamp_reach", 1.0), func(x): _put("lamp_reach", x))
	_slider("flood", 0.0, 2.0, LightTune.f("flood", 0.0), func(x): _put("flood", x))
	_slider("flood reach", 1.0, 5.0, LightTune.f("flood_reach", 2.4), func(x): _put("flood_reach", x))
	_title("Night")
	_slider("colour kept by the grade", 0.0, 1.0, LightTune.f("chroma", 0.55), func(x): _put("chroma", x))
	_slider("moon", 0.0, 1.5, LightTune.f("moon", 0.52), func(x): _put("moon", x))
	_slider("moon gear colour", 0.0, 1.0, LightTune.f("moon_gear", 0.6), func(x): _put("moon_gear", x))
	_slider("fill light", 0.2, 2.0, LightTune.f("ambient", 0.92), func(x): _put("ambient", x))
	_slider("moon wrap", 0.0, 1.0, LightTune.f("wrap", 0.45), func(x): _put("wrap", x))
	_slider("shadow lift", 0.0, 1.0, LightTune.f("shadow_lift", 0.35), func(x): _put("shadow_lift", x))
	var btns := HBoxContainer.new()
	for b in [["Save", _save], ["Reset", _reset]]:
		var bt := Button.new()
		bt.text = b[0]
		bt.pressed.connect(b[1])
		btns.add_child(bt)
	_box.add_child(btns)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _exit_tree() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _title(t: String) -> void:
	var l := Label.new()
	l.text = t
	l.add_theme_font_size_override("font_size", 17)
	_box.add_child(l)


func _slider(name: String, lo: float, hi: float, val: float, on_change: Callable) -> void:
	var row := HBoxContainer.new()
	var lab := Label.new()
	lab.text = name
	lab.custom_minimum_size = Vector2(150, 0)
	row.add_child(lab)
	var s := HSlider.new()
	s.min_value = lo
	s.max_value = hi
	s.step = 0.005
	s.value = val
	s.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.focus_mode = Control.FOCUS_NONE
	row.add_child(s)
	var num := Label.new()
	num.text = "%.2f" % val
	num.custom_minimum_size = Vector2(40, 0)
	row.add_child(num)
	s.value_changed.connect(func(x):
		num.text = "%.2f" % x
		on_change.call(x))
	_box.add_child(row)


func _gear(d: int, i: int, x: float) -> void:
	var a: Array = _vals["gear%d" % d]
	a[i] = x
	LightTune.v["gear%d" % d] = a.duplicate()
	_paint(d)
	_apply()


func _paint(d: int) -> void:
	var a: Array = _vals["gear%d" % d]
	(_swatch[d] as ColorRect).color = Color.from_hsv(float(a[0]), float(a[1]), 1.0)


func _put(k: String, x: float) -> void:
	LightTune.v[k] = x
	_apply()


func _apply() -> void:
	if level and level.has_method("retune"):
		level.retune()


func _save() -> void:
	print("LIGHT_TUNE ", LightTune.save().replace("\n", " "))


func _reset() -> void:
	LightTune.reset()
	_apply()
	queue_free()
