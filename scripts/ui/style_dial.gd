extends Control
## The style dial (owner, of the rank: first "too small and un stylised", then a loud slanted
## panel "feels out of place", then a plain one "too simple now"): the rank in a bezel, the game's
## own object. A ring in the bottom-right fills with the style meter in the current gear's colour,
## notched at each rank's edge, with the rank letter inside and its name under it. Climb a rank and
## the ring flashes and swells while the letter splits for a beat (the gear vignette's glitch);
## drop one and the letter shakes. The moves that fed it stack up to the dial's left.
## Same API as style_panel.gd: set_style(rank, meter) every frame, push(name, fresh) per move.

const R := 50.0          ## ring radius
const RING_W := 5.0
const ARC_FROM := 135.0  ## degrees, clockwise from 3 o'clock: the gap sits at the bottom
const ARC_SPAN := 270.0
const BOX := Vector2(360, 190)
const FEED_N := 4
const FEED_LIFE := 2.6

## The rank moved (prev is -1 on the first set): the level plays the rank-up / rank-down cue.
signal rank_changed(rank: int, prev: int)

var _dial: Control
var _letter: Label
var _ghost_a: Label
var _ghost_b: Label
var _word: Label
var _list: VBoxContainer
var _items: Array = []  ## [Label, age, fresh]
var _rank := -1
var _meter := 0.0
var _shown := 0.0
var _punch := 0.0
var _shake := 0.0
var _last_name := ""
var _count := 0
var _centre := Vector2.ZERO


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	anchor_left = 1.0
	anchor_right = 1.0
	anchor_top = 1.0
	anchor_bottom = 1.0
	offset_left = -BOX.x - 34.0
	offset_right = -34.0
	offset_top = -BOX.y - 22.0
	offset_bottom = -22.0
	_centre = Vector2(BOX.x - R - 10.0, BOX.y - R - 30.0)
	_dial = Control.new()
	_dial.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_dial.size = BOX
	_dial.draw.connect(_draw_dial)
	add_child(_dial)
	_ghost_a = _label(Fonts.ui(300), 50, Color(1.0, 0.25, 0.3, 0.0))
	_ghost_b = _label(Fonts.ui(300), 50, Color(0.3, 0.9, 1.0, 0.0))
	_letter = _label(Fonts.ui(300), 50, Color.WHITE)
	for l in [_ghost_a, _ghost_b, _letter]:
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		l.size = Vector2(R * 2.0, R * 2.0)
		l.position = _centre - Vector2(R, R + 3.0)
		l.pivot_offset = Vector2(R, R)
	_word = _label(Fonts.ui(600), 11, Color(0.86, 0.85, 0.82))
	_word.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_word.size = Vector2(R * 3.0, 16)
	_word.position = Vector2(_centre.x - R * 1.5, _centre.y + R + 6.0)
	_list = VBoxContainer.new()
	_list.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_list.alignment = BoxContainer.ALIGNMENT_END
	_list.add_theme_constant_override("separation", 3)
	_list.position = Vector2(0, 0)
	_list.size = Vector2(_centre.x - R - 18.0, _centre.y + R * 0.6)
	add_child(_list)


func _label(font: Font, size: int, col: Color) -> Label:
	var l := Label.new()
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", col)
	l.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.4))
	l.add_theme_constant_override("shadow_offset_y", 1)
	add_child(l)
	return l


func set_style(rank: int, meter: float) -> void:
	if rank != _rank:
		rank_changed.emit(rank, _rank)
		if _rank >= 0:
			if rank > _rank:
				_punch = 1.0
			else:
				_shake = 1.0
		_rank = rank
		var t := String(RunStats.RANKS[rank][0])
		_letter.text = t
		_ghost_a.text = t
		_ghost_b.text = t
		_word.text = String(RunStats.RANKS[rank][1]).to_upper()
	_meter = meter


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
	_items.append([l, 0.0, fresh])
	while _items.size() > FEED_N:
		(_items.pop_front()[0] as Node).queue_free()


func _gear_col() -> Color:
	return Tuning.band_color(Dims.dim())


var _last_item_dim := -1


func _process(delta: float) -> void:
	var prev_shown := _shown
	_shown = lerpf(_shown, _meter, 1.0 - exp(-12.0 * delta))
	var active_anim := _punch > 0.0 or _shake > 0.0
	_punch = maxf(_punch - delta * 3.2, 0.0)
	_shake = maxf(_shake - delta * 3.0, 0.0)
	var k := _punch * _punch
	if active_anim or _punch > 0.0 or _shake > 0.0:
		_letter.scale = Vector2.ONE * (1.0 + 0.22 * k)
		_letter.position.x = _centre.x - R + sin(Time.get_ticks_msec() * 0.09) * 5.0 * _shake
		_letter.modulate.a = 1.0 - 0.4 * _shake
	# The split: two tinted copies pulled apart, sideways, for a beat after a rank-up.
	var show_ghost := k > 0.0005
	_ghost_a.visible = show_ghost
	_ghost_b.visible = show_ghost
	if show_ghost:
		var split := 7.0 * k
		_ghost_a.position.x = _centre.x - R - split
		_ghost_b.position.x = _centre.x - R + split
		_ghost_a.scale = _letter.scale
		_ghost_b.scale = _letter.scale
		_ghost_a.add_theme_color_override("font_color", Color(1.0, 0.25, 0.3, 0.8 * k))
		_ghost_b.add_theme_color_override("font_color", Color(0.3, 0.9, 1.0, 0.8 * k))
	var d := Dims.dim()
	if absf(_shown - prev_shown) > 0.0002 or d != _last_item_dim or active_anim:
		_dial.queue_redraw()
	var dim_changed := d != _last_item_dim
	_last_item_dim = d
	var top_col := Color.WHITE.lerp(Tuning.band_color(d), 0.5)
	for i in _items.size():
		var it: Array = _items[i]
		it[1] += delta
		var age: float = it[1]
		var newest := _items.size() - 1 - i
		var lab := it[0] as Label
		lab.modulate.a = lerpf(0.45, 1.0, float(it[2])) * [1.0, 0.7, 0.45, 0.3][mini(newest, 3)] \
				* clampf((FEED_LIFE - age) * 2.0, 0.0, 1.0)
		var want_top := newest == 0
		if dim_changed or bool(lab.get_meta("_top", false)) != want_top or not lab.has_meta("_top"):
			lab.set_meta("_top", want_top)
			lab.add_theme_color_override("font_color", top_col if want_top else Color.WHITE)
	while not _items.is_empty() and float(_items[0][1]) > FEED_LIFE:
		(_items.pop_front()[0] as Node).queue_free()


func _ang(f: float) -> float:
	return deg_to_rad(ARC_FROM + ARC_SPAN * f)


func _draw_dial() -> void:
	var c := _centre
	var col := _gear_col()
	var r := R * (1.0 + 0.12 * _punch * _punch)
	# a soft dark disc so the letter reads over a lit wall
	_dial.draw_circle(c, r + 8.0, Color(0, 0, 0, 0.28))
	# the track, then the fill in the gear's colour
	_dial.draw_arc(c, r, _ang(0.0), _ang(1.0), 96, Color(1, 1, 1, 0.16), RING_W - 2.0, true)
	var f := clampf(_shown, 0.0, 1.0)
	if f > 0.005:
		_dial.draw_arc(c, r, _ang(0.0), _ang(f), 96, col.lerp(Color.WHITE, _punch * 0.8), RING_W, true)
		# the head: a bright tick where the fill ends
		var a := _ang(f)
		var dir := Vector2(cos(a), sin(a))
		_dial.draw_line(c + dir * (r - 7.0), c + dir * (r + 7.0), Color.WHITE, 2.0, true)
	# the rank edges: notches outside the ring, like a bezel's minute marks
	for e in RunStats.LIVE_EDGES:
		var a := _ang(float(e))
		var dir := Vector2(cos(a), sin(a))
		var lit := f >= float(e)
		_dial.draw_line(c + dir * (r + 5.0), c + dir * (r + 11.0), Color(1, 1, 1, 0.9 if lit else 0.35), 2.0, true)
	# fine ticks between, every tenth
	for i in 11:
		var a := _ang(i / 10.0)
		var dir := Vector2(cos(a), sin(a))
		_dial.draw_line(c + dir * (r + 5.0), c + dir * (r + 7.0), Color(1, 1, 1, 0.2), 1.0, true)
	# the ring swells out on a rank-up
	if _punch > 0.01:
		_dial.draw_arc(c, r + 16.0 * (1.0 - _punch), 0, TAU, 96, Color(col, 0.6 * _punch), 2.0, true)
