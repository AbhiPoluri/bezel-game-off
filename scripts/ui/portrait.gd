class_name Portrait
extends Control
## The speaker's picture in the top-right while a watch line is up (owner: "like Borderlands").
## Wren: an ASCII portrait (assets/ui/wren_ascii.txt, from tools/draw_wren.py), live: it scans in
## when she starts talking, characters shimmer, a few dots drift off the edge. Dispatch: the
## Cadence mark (the dial turned on its side so it reads as a C, the needle at rest through the
## gap), monochrome, corporate.

const WREN := Color("#f2e7c9")
const RAMP := " .:-=+*#%@"
const SHOW_SECS := 6.0

var _rows: PackedStringArray = []
var _orig: PackedStringArray = []  ## the portrait as drawn; the shimmer never strays more than one step
var _speaker := ""
var _age := 99.0
var _rng := RandomNumberGenerator.new()
var _dots: Array = []  # [pos, vel, life]


func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	var path := "res://assets/ui/wren_ascii.txt"
	if FileAccess.file_exists(path):
		_rows = FileAccess.get_file_as_string(path).split("\n")
		_orig = _rows.duplicate()


func speak(voice: String) -> void:
	if voice != "wren" and voice != "dispatch":
		return
	if voice != _speaker or _age > SHOW_SECS:
		_age = 0.0  # a new face scans in
	else:
		_age = minf(_age, 0.5)
	_speaker = voice


func _process(dt: float) -> void:
	_age += dt
	modulate.a = clampf((SHOW_SECS - _age) * 2.0, 0.0, 1.0) * clampf(_age * 6.0, 0.0, 1.0)
	visible = modulate.a > 0.01
	if visible and _speaker == "wren":
		if _rng.randf() < dt * 14.0:
			_dots.append([Vector2(size.x * _rng.randf_range(0.55, 0.85), size.y * _rng.randf_range(0.2, 0.65)),
				Vector2(_rng.randf_range(6, 22), _rng.randf_range(-4, 4)), 1.0])
		for dd in _dots:
			dd[0] += dd[1] * dt
			dd[2] -= dt * 0.8
		_dots = _dots.filter(func(dd): return dd[2] > 0.0)
	if visible:
		queue_redraw()


func _draw() -> void:
	# Corner brackets: a frame you read as a channel, not a box.
	var c := Color(1, 1, 1, 0.35)
	var L := 10.0
	for p in [Vector2.ZERO, Vector2(size.x, 0), Vector2(0, size.y), size]:
		var sx := 1.0 if p.x == 0.0 else -1.0
		var sy := 1.0 if p.y == 0.0 else -1.0
		draw_line(p, p + Vector2(L * sx, 0), c, 1.0)
		draw_line(p, p + Vector2(0, L * sy), c, 1.0)
	if _speaker == "wren":
		_draw_wren()
	elif _speaker == "dispatch":
		_draw_cadence()


func _draw_wren() -> void:
	if _rows.is_empty():
		return
	# Performance: one draw_string per row (was one draw_char per character, ~3000 a frame).
	var font := Fonts.mono(500)
	var n_rows := _rows.size()
	var n_cols := 0
	for r in _rows:
		n_cols = maxi(n_cols, r.length())
	var ch := (size.y - 22.0) / n_rows
	var fs := maxi(int(ch * 1.25), 4)
	# Fit the row width to the frame by spacing: the font's own advance at this size, scaled.
	var adv := font.get_char_size(ord("@"), fs).x
	var cw := (size.x - 8.0) / n_cols
	var shown := int(clampf(_age / 0.35, 0.0, 1.0) * n_rows)  # scan in, top to bottom
	draw_set_transform(Vector2(4.0, 0.0), 0.0, Vector2(cw / maxf(adv, 0.01), 1.0))
	for y in shown:
		draw_string(font, Vector2(0, 4.0 + (y + 1) * ch), _rows[y], HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(WREN, 0.92))
	draw_set_transform(Vector2.ZERO, 0.0, Vector2.ONE)
	# Shimmer: a few characters step along the ramp each frame (cheap: a handful of string edits).
	for i in 6:
		var y := _rng.randi_range(0, n_rows - 1)
		var row := _rows[y]
		if row.length() == 0:
			continue
		var x := _rng.randi_range(0, row.length() - 1)
		var k := RAMP.find(_orig[y][x]) if x < _orig[y].length() else -1
		if k > 0:
			k = clampi(k + (1 if _rng.randf() < 0.5 else -1), 1, RAMP.length() - 1)
			_rows[y] = row.substr(0, x) + RAMP[k] + row.substr(x + 1)
	for dd in _dots:
		draw_rect(Rect2(dd[0], Vector2(1.2, 1.2)), Color(WREN, float(dd[2]) * 0.8))
	draw_string(Fonts.mono(400), Vector2(4, size.y - 4), "— wren", HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(WREN, 0.8))


func _draw_cadence() -> void:
	var ctr := Vector2(size.x * 0.5, (size.y - 22.0) * 0.5 + 4.0)
	var r := minf(size.x, size.y - 22.0) * 0.32
	var t := r * 0.32
	var reveal := clampf(_age / 0.3, 0.0, 1.0)
	# The C: a ring with its gap to the right, then the bar (the needle at rest) through the gap.
	draw_arc(ctr, r - t * 0.5, deg_to_rad(40.0), deg_to_rad(40.0 + 280.0 * reveal), 64, Color.WHITE, t, true)
	if reveal >= 1.0:
		draw_rect(Rect2(ctr + Vector2(-r * 0.05, -t * 0.5), Vector2(r * 1.25, t)), Color.WHITE)
	var cap := "CADENCE LOGISTICS"
	var f := Fonts.ui(600)
	var w := f.get_string_size(cap, HORIZONTAL_ALIGNMENT_LEFT, -1, 8).x
	draw_string(f, Vector2((size.x - w) * 0.5, size.y - 4), cap, HORIZONTAL_ALIGNMENT_LEFT, -1, 8, Color(1, 1, 1, 0.85))
