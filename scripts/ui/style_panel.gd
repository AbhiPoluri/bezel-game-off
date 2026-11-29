extends Control
## The style panel: the live rank, the style meter and the moves that fed it (RunStats.style).
## Owner: the first small corner rank was "too small and un stylised"; the loud slanted panel that
## replaced it "feels out of place". So it speaks the HUD's own language (upright Inter, white,
## gear colour as the only accent, motion for the drama): VARIANTS below, picked by `variant`
## (BEZEL_STYLE_PANEL overrides it for side-by-side captures).
## HUD drives it: set_style(rank, meter) every frame, push(name, fresh) per move.

const VARIANTS := {
	# Bottom-right, mirroring the speed block: a big light letter, its name, a rail like the speed
	# rail, the moves stacked above.
	"counterpart": {"corner": true, "letter": 72, "weight": 300, "tint": false},
	# The same, the letter and meter in the current gear's colour.
	"gear": {"corner": true, "letter": 72, "weight": 300, "tint": true},
	# Right edge above the middle, large and light.
	"edge": {"corner": false, "letter": 120, "weight": 200, "tint": false},
}
const W := 220.0
const FEED_N := 4
const FEED_LIFE := 2.6

var variant := "counterpart"
var _v: Dictionary
var _letter: Label
var _word: Label
var _bar: Control
var _list: VBoxContainer
var _items: Array = []  ## [Label, age, fresh]
var _rank := -1
var _meter := 0.0
var _shown := 0.0
var _punch := 0.0      ## 1 at a rank-up, decays
var _shake := 0.0      ## 1 at a rank-down, decays
var _last_name := ""
var _count := 0
var _letter_y := 0.0


func _ready() -> void:
	if OS.has_environment("BEZEL_STYLE_PANEL"):
		variant = OS.get_environment("BEZEL_STYLE_PANEL")
	_v = VARIANTS.get(variant, VARIANTS["counterpart"])
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	anchor_left = 1.0
	anchor_right = 1.0
	var size_l := int(_v["letter"])
	var lh := size_l * 1.2
	if bool(_v["corner"]):
		# Bottom-right, its baseline level with the speed readout's (hud.gd M = 40).
		anchor_top = 1.0
		anchor_bottom = 1.0
		offset_left = -W - 40.0
		offset_right = -40.0
		offset_top = -lh - 200.0
		offset_bottom = -20.0
	else:
		anchor_top = 0.22
		anchor_bottom = 0.22
		offset_left = -W - 40.0
		offset_right = -40.0
		offset_top = 0.0
		offset_bottom = lh + 200.0
	var h := offset_bottom - offset_top
	# Laid out bottom-up in the corner (moves on top), top-down on the edge (moves below).
	var y_letter := h - 58.0 - lh * 0.86 if bool(_v["corner"]) else -lh * 0.16
	var y_word := y_letter + lh * 0.86
	var y_bar := y_word + 22.0
	_letter = _label(Fonts.ui(int(_v["weight"])), size_l, Color.WHITE)
	_letter_y = y_letter
	_letter.position = Vector2(0, y_letter)
	_letter.size = Vector2(W, lh)
	_letter.pivot_offset = Vector2(W - size_l * 0.35, lh * 0.55)
	_word = _label(Fonts.ui(600), 12, Color.WHITE)
	_word.position = Vector2(0, y_word)
	_word.size = Vector2(W, 16)
	_bar = Control.new()
	_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_bar.position = Vector2(W - 120.0, y_bar)
	_bar.size = Vector2(120.0, 6)
	_bar.draw.connect(_draw_bar)
	add_child(_bar)
	_list = VBoxContainer.new()
	_list.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_list.add_theme_constant_override("separation", 3)
	if bool(_v["corner"]):
		_list.alignment = BoxContainer.ALIGNMENT_END
		_list.position = Vector2(0, 0)
		_list.size = Vector2(W, y_letter + lh * 0.12)
	else:
		_list.position = Vector2(0, y_bar + 20.0)
		_list.size = Vector2(W, 120)
	add_child(_list)


func _label(font: Font, size: int, col: Color) -> Label:
	var l := Label.new()
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.35))
	l.add_theme_constant_override("shadow_offset_x", 0)
	l.add_theme_constant_override("shadow_offset_y", 1)
	add_child(l)
	return l


## Every frame: the live rank (RunStats.RANKS index) and the meter 0..1.
func set_style(rank: int, meter: float) -> void:
	if rank != _rank:
		if _rank >= 0:
			if rank > _rank:
				_punch = 1.0
			else:
				_shake = 1.0
		_rank = rank
		_letter.text = RunStats.RANKS[rank][0]
		_word.text = String(RunStats.RANKS[rank][1])
	_meter = meter


## A move that fed the meter; repeats of the same one count up ("Wall jump ×3").
func push(n: String, fresh := 1.0) -> void:
	var name := n.substr(0, 1).to_upper() + n.substr(1)
	if name == _last_name and not _items.is_empty():
		_count += 1
		(_items[-1][0] as Label).text = "%s ×%d" % [name, _count]
		_items[-1][1] = 0.0
		_items[-1][2] = fresh
		return
	_last_name = name
	_count = 1
	var l := _label(Fonts.ui(500), 14, Color.WHITE)
	remove_child(l)
	l.text = name
	_list.add_child(l)
	if not bool(_v["corner"]):
		_list.move_child(l, 0)
	_items.append([l, 0.0, fresh])
	while _items.size() > FEED_N:
		(_items.pop_front()[0] as Node).queue_free()


func _accent() -> Color:
	return Tuning.band_color(Dims.dim()) if bool(_v["tint"]) else Color.WHITE


func _process(delta: float) -> void:
	_shown = lerpf(_shown, _meter, 1.0 - exp(-12.0 * delta))
	_punch = maxf(_punch - delta * 4.0, 0.0)
	_shake = maxf(_shake - delta * 3.0, 0.0)
	var k := _punch * _punch
	_letter.scale = Vector2.ONE * (1.0 + 0.3 * k)
	var acc := _accent()
	_letter.add_theme_color_override("font_color", acc.lerp(Color.WHITE, k))
	_letter.position = Vector2(sin(Time.get_ticks_msec() * 0.09) * 6.0 * _shake, _letter_y)
	_letter.modulate.a = 1.0 - 0.4 * _shake
	_word.add_theme_color_override("font_color", Color(0.86, 0.85, 0.82))
	_bar.queue_redraw()
	for i in _items.size():
		var it: Array = _items[i]
		it[1] += delta
		var age: float = it[1]
		var newest := _items.size() - 1 - i
		(it[0] as Label).modulate.a = lerpf(0.45, 1.0, float(it[2])) * [1.0, 0.7, 0.45, 0.3][mini(newest, 3)] \
				* clampf((FEED_LIFE - age) * 2.0, 0.0, 1.0)
	while not _items.is_empty() and float(_items[0][1]) > FEED_LIFE:
		(_items.pop_front()[0] as Node).queue_free()


## The meter, drawn like the speed rail: a faint 2 px track, the fill 4 px, the rank edges ticked.
func _draw_bar() -> void:
	var w := _bar.size.x
	var acc := _accent()
	_bar.draw_rect(Rect2(0, 1, w, 2), Color(1, 1, 1, 0.2))
	var fw := w * clampf(_shown, 0.0, 1.0)
	_bar.draw_rect(Rect2(w - fw, 0, fw, 4), acc)
	for e in RunStats.LIVE_EDGES:
		_bar.draw_rect(Rect2(w * (1.0 - float(e)) - 0.5, -2, 1, 8), Color(1, 1, 1, 0.45))
