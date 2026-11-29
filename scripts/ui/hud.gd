class_name Hud
extends CanvasLayer
## The HUD, design system v2 baseline (docs/DESIGN_SYSTEM.md §3, §7.8): Inter, white, quiet.
## Timer and checkpoint top-left; speed, band rail and band bottom-left; the watch column
## (Dispatch, Wren, system lines) stacked above the speed; the move feed centre-right. Band
## colour only on the swatch, the rail and the notches. Nothing big in the centre of the frame.
## Sizes are at the 1280x720 base (x1.5 at 1080).

const BONE := Color("#e6e4de")
const CONCRETE := Color("#8a8d91")
const INK := Color("#050506")
const WREN := Color("#f2e7c9")
const M := 40.0  ## margin
const FEED_N := 3
const WATCH_N := 2
const WATCH_GAP := 2.8  ## seconds a line gets to itself before the next one appears (owner: lines overlapped)
const WATCH_SECS := 6.0

var player: Player
var stats: RunStats
var _rank: Label
var _rank_word: Label
var _bleed_rect: ColorRect
var _warm_frames := 12
const RAIL_TAIL := 4.0  ## m/s of the top gear shown past the gear below's top
const NEAR_TOP := 1.5  ## m/s under a gear's top where the glitch starts building
const NEAR_MAX := 0.6  ## its strength at the top (the bleed past it goes to 1)
var _mat: ShaderMaterial
var _pulse := 0.0
var _debug: Label
var _timer: Label
var _split: Label
var _hint: Label
var _model: Label
var _speed: Label
var _unit: Label
var _band: Label
var _flow: Label
## The bleed prompt names a key; the gear demos turn it off (owner: no hint text naming keys).
var key_prompts := true
## What the watch says when you drop a gear; the risk demo names the mistake instead.
var collapse_line := "Too slow: dropped a gear"
var _prompt: Label
var _rail: Control
var _feed: VBoxContainer
var _portrait: Portrait
var _scrim: ColorRect  ## the feed's soft backing: only there while the feed has lines
var _feed_items: Array = []  # [label, age]
var _watch: VBoxContainer
var _watch_items: Array = []  # [node, age]
var _shown_speed := 0.0
signal death_done
## The style dial's rank moved (StyleSfx plays the cue; the level gates it to a live run).
signal style_rank_changed(rank: int, prev: int)
var _death: Control
var _death_t := -1.0
var goal: Node3D  ## the run's end (the level sets it): a waypoint shows the way there
var _wp: Control
var _wp_dist: Label
var _feed_last := ""
var _feed_count := 1


func _ready() -> void:
	layer = 4  # (over the retro filter, layer 3, so the HUD stays sharp; was 1)
	_bleed_rect = ColorRect.new()
	_bleed_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_bleed_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mat = ShaderMaterial.new()
	_mat.shader = preload("res://shaders/bleed_screen.gdshader")
	_bleed_rect.material = _mat
	add_child(_bleed_rect)

	var dot := ColorRect.new()
	dot.color = Color(1, 1, 1, 0.9)
	dot.size = Vector2(3, 3)
	dot.set_anchors_preset(Control.PRESET_CENTER)
	dot.position -= Vector2(1.5, 1.5)
	dot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(dot)

	# The waypoint: a small diamond and the distance to the end of the run, pinned to the screen
	# edge when it's off-screen (owner: "put a marker at the end of the mission").
	_wp = Control.new()
	_wp.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_wp.size = Vector2(1, 1)
	_wp.draw.connect(func():
		var r := 7.0
		var pts := PackedVector2Array([Vector2(0, -r), Vector2(r, 0), Vector2(0, r), Vector2(-r, 0), Vector2(0, -r)])
		_wp.draw_polyline(pts, Color(INK, 0.5), 4.0, true)
		_wp.draw_polyline(pts, WREN, 2.0, true)
		_wp.draw_circle(Vector2.ZERO, 2.0, WREN))
	add_child(_wp)
	_wp_dist = _text(Fonts.ui(500), 12, WREN, Vector2.ZERO)
	_wp_dist.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_wp.visible = false
	_wp_dist.visible = false
	# Top-left: run timer, the split line under it.
	_timer = _text(Fonts.ui(300), 32, Color.WHITE, Vector2(M, 22))
	_split = _text(Fonts.ui(500), 12, BONE, Vector2(M, 64))
	# Bottom-left: speed, rail, band row.
	_speed = _text(Fonts.ui(400), 40, Color.WHITE, Vector2(M, -108), 0.0, 1.0)
	_unit = _text(Fonts.ui(400), 10, BONE, Vector2(M + 80, -76), 0.0, 1.0)
	_rail = Control.new()
	_rail.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_rail.anchor_top = 1.0
	_rail.anchor_bottom = 1.0
	_rail.position = Vector2(M, -50)
	_rail.size = Vector2(280, 8)
	_rail.draw.connect(_draw_rail)
	add_child(_rail)
	_band = _text(Fonts.ui(600), 12, Color.WHITE, Vector2(M + 16, -38), 0.0, 1.0)
	_flow = _text(Fonts.ui(500), 10, BONE, Vector2(M + 214, -37), 0.0, 1.0)
	_prompt = _text(Fonts.ui(600), 14, Color.WHITE, Vector2(M, -142), 0.0, 1.0)
	# The watch column: messages stack upward from just above the speed.
	_watch = VBoxContainer.new()
	_watch.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_watch.anchor_top = 1.0
	_watch.anchor_bottom = 1.0
	_watch.offset_left = M
	_watch.offset_right = M + 460
	_watch.offset_bottom = -150
	_watch.offset_top = -420
	_watch.alignment = BoxContainer.ALIGNMENT_END
	_watch.add_theme_constant_override("separation", 14)
	add_child(_watch)
	# Centre-right: the move feed, newest on top, on a soft dark backing so it reads on bright
	# walls (the v2 mockup's fix).
	_scrim = ColorRect.new()
	var scrim := _scrim
	scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	scrim.set_anchors_preset(Control.PRESET_CENTER)
	scrim.position = Vector2(-20, -46)
	scrim.size = Vector2(300, 128)
	var sm := ShaderMaterial.new()
	sm.shader = preload("res://shaders/scrim.gdshader")
	scrim.material = sm
	add_child(scrim)
	_feed = VBoxContainer.new()
	_feed.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_feed.set_anchors_preset(Control.PRESET_CENTER)
	_feed.position = Vector2(26, -14)
	_feed.size = Vector2(300, 80)
	_feed.add_theme_constant_override("separation", 4)
	add_child(_feed)
	# Small chrome: controls hint (only while the mouse is free), model / level keys, debug.
	_hint = _text(Fonts.ui(500), 10, BONE, Vector2(0, 26), 0.5)
	_hint_text()
	Pad.device_changed.connect(_on_device_changed)  # (methods on autoload signals: lambdas outlived the level)
	_model = _text(Fonts.ui(500), 10, CONCRETE, Vector2(-M, 24), 1.0)
	# (the dev keys' hint, hidden unless BEZEL_DEBUG_HUD is set: owner 2026-11-20, "hide the debug
	# function keys in the top right")
	_model.visible = OS.has_environment("BEZEL_DEBUG_HUD")
	_debug = _text(Fonts.mono(400), 11, Color.WHITE, Vector2(M, 100))
	# Top-right: the speaker's portrait while they're talking (Wren in ASCII, Dispatch the Cadence C).
	_portrait = Portrait.new()
	_portrait.anchor_left = 1.0
	_portrait.anchor_right = 1.0
	_portrait.offset_left = -M - 132.0
	_portrait.offset_right = -M
	_portrait.offset_top = 44.0
	_portrait.offset_bottom = 44.0 + 150.0
	add_child(_portrait)
	# Bottom-right: the live flow rank, small (v2 Ranks: it only gets big on the results screen).
	_rank = _text(Fonts.ui(400), 32, Color.WHITE, Vector2(-M, -90), 1.0, 1.0)
	_rank_word = _text(Fonts.ui(500), 10, BONE, Vector2(-M, -44), 1.0, 1.0)
	# The style meter under it (RunStats.style): a hairline track and its fill, the rank edges ticked.
	_style_bar = Control.new()
	_style_bar.anchor_left = 1.0
	_style_bar.anchor_right = 1.0
	_style_bar.anchor_top = 1.0
	_style_bar.anchor_bottom = 1.0
	_style_bar.offset_left = -M - STYLE_W
	_style_bar.offset_right = -M
	_style_bar.offset_top = -24.0
	_style_bar.offset_bottom = -20.0
	_style_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_style_bar.draw.connect(_draw_style_bar)
	add_child(_style_bar)
	# (owner: the small corner rank was "too small and un stylised": the style panel replaces it,
	# and the move feed lives in it)
	var sp_kind := OS.get_environment("BEZEL_STYLE_PANEL") if OS.has_environment("BEZEL_STYLE_PANEL") else "dial"
	_style_panel = (preload("res://scripts/ui/style_dial.gd") if sp_kind == "dial" else preload("res://scripts/ui/style_panel.gd")).new()
	add_child(_style_panel)
	if _style_panel.has_signal("rank_changed"):
		_style_panel.rank_changed.connect(func(r, pr): style_rank_changed.emit(r, pr))
	_rank.visible = false
	_rank_word.visible = false
	_style_bar.visible = false
	_feed.visible = false
	_debug.visible = false

	Dims.shifted.connect(_on_shift)
	if player:
		player.tech.connect(_feed_push)
	Dims.refused.connect(_on_dims_refused)


## A label at `pos` from the anchor point (ax, ay) of the screen; grows away from that corner.
const STYLE_W := 72.0
var _style_panel: Control
var _style_bar: Control
var _style_shown := 0.0


func _draw_style_bar() -> void:
	var w := STYLE_W
	_style_bar.draw_rect(Rect2(0, 1, w, 2), Color(1, 1, 1, 0.16))
	_style_bar.draw_rect(Rect2(w * (1.0 - _style_shown), 1, w * _style_shown, 2), Color(1, 1, 1, 0.9))
	for e in RunStats.LIVE_EDGES:
		_style_bar.draw_rect(Rect2(w * (1.0 - float(e)) - 0.5, 0, 1, 4), Color(1, 1, 1, 0.35))


func _text(font: Font, size: int, color: Color, pos: Vector2, ax := 0.0, ay := 0.0) -> Label:
	var l := Label.new()
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	_shadow(l)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	l.anchor_left = ax
	l.anchor_right = ax
	l.anchor_top = ay
	l.anchor_bottom = ay
	l.position = pos
	if ax == 0.5:
		l.grow_horizontal = Control.GROW_DIRECTION_BOTH
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	elif ax == 1.0:
		l.grow_horizontal = Control.GROW_DIRECTION_BEGIN
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	add_child(l)
	return l


## No outlines (design system 7.8): a soft ink shadow keeps white readable on the graded world.
static func _shadow(l: Label) -> void:
	l.add_theme_constant_override("outline_size", 0)
	l.add_theme_color_override("font_shadow_color", Color(INK, 0.55))
	l.add_theme_constant_override("shadow_offset_x", 0)
	l.add_theme_constant_override("shadow_offset_y", 1)
	l.add_theme_constant_override("shadow_outline_size", 3)


func _on_shift(_dim: int, _prev: int, event: int) -> void:
	_pulse = 1.0
	if event == DimState.Event.COLLAPSE:
		system_line(collapse_line)


# ---- The watch column -----------------------------------------------------------------------------

## A watch message. voice: "dispatch" (Cadence, white, tag plate), "wren" (mono, lowercase,
## warm paper), or "system" (the watch itself: small, bone).
var _watch_queue: Array = []
var _watch_wait := 0.0


## Lines queue: each gets WATCH_GAP seconds to itself, so two never land on top of each other.
func watch(voice: String, text: String) -> void:
	_watch_queue.append([voice, text])


func _show_watch(voice: String, text: String) -> void:
	if _portrait:
		_portrait.speak(voice)
	var box := VBoxContainer.new()
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.add_theme_constant_override("separation", 4)
	match voice:
		"dispatch":
			var tag := PanelContainer.new()
			var sb := StyleBoxFlat.new()
			sb.bg_color = Color.WHITE
			sb.content_margin_left = 5
			sb.content_margin_right = 5
			sb.content_margin_top = 1
			sb.content_margin_bottom = 1
			tag.add_theme_stylebox_override("panel", sb)
			tag.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
			var tl := Label.new()
			tl.text = "DISPATCH"
			tl.add_theme_font_override("font", Fonts.ui(700))
			tl.add_theme_font_size_override("font_size", 9)
			tl.add_theme_color_override("font_color", INK)
			tag.add_child(tl)
			box.add_child(tag)
			box.add_child(_body(text, Fonts.ui(400), 16, Color.WHITE))
		"wren":
			var who := _body("— wren", Fonts.mono(400), 10, Color(WREN, 0.7))
			box.add_child(who)
			box.add_child(_body(text.to_lower(), Fonts.mono(400), 15, WREN))
		_:
			box.add_child(_body(text, Fonts.ui(500), 12, BONE))
	_watch.add_child(box)
	_watch_items.append([box, 0.0])
	while _watch_items.size() > WATCH_N:
		(_watch_items.pop_front()[0] as Node).queue_free()


## A flash on the bleed overlay (the shift pulse), for story cues like the limiter cut.
func pulse() -> void:
	_pulse = 1.0


## Dispatch's onboarding tip: a Dispatch line with the key on a plate. It stays up (doesn't age)
## until clear_tip(), when you've done the move.
var _tip_box: Control


func tip(text: String, key: String) -> void:
	clear_tip()
	if _portrait:
		_portrait.speak("dispatch")
	var box := VBoxContainer.new()
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.add_theme_constant_override("separation", 4)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 6)
	var tag := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color.WHITE
	sb.content_margin_left = 5
	sb.content_margin_right = 5
	sb.content_margin_top = 1
	sb.content_margin_bottom = 1
	tag.add_theme_stylebox_override("panel", sb)
	var tl := Label.new()
	tl.text = "DISPATCH · ONBOARDING"
	tl.add_theme_font_override("font", Fonts.ui(700))
	tl.add_theme_font_size_override("font_size", 9)
	tl.add_theme_color_override("font_color", INK)
	tag.add_child(tl)
	row.add_child(tag)
	box.add_child(row)
	var body := HBoxContainer.new()
	body.add_theme_constant_override("separation", 8)
	var kp := PanelContainer.new()
	var ks := StyleBoxFlat.new()
	ks.bg_color = Color(0, 0, 0, 0)
	ks.border_color = Color.WHITE
	ks.set_border_width_all(1)
	ks.content_margin_left = 6
	ks.content_margin_right = 6
	ks.content_margin_top = 1
	ks.content_margin_bottom = 1
	kp.add_theme_stylebox_override("panel", ks)
	kp.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	var kl := Label.new()
	kl.text = key
	kl.add_theme_font_override("font", Fonts.mono(600))
	kl.add_theme_font_size_override("font_size", 11)
	kl.add_theme_color_override("font_color", Color.WHITE)
	kp.add_child(kl)
	body.add_child(kp)
	var t := _body(text, Fonts.ui(400), 15, Color.WHITE)
	t.custom_minimum_size.x = 360
	body.add_child(t)
	box.add_child(body)
	_watch.add_child(box)
	_tip_box = box


func clear_tip() -> void:
	if _tip_box and is_instance_valid(_tip_box):
		# Hand it to the watch column to fade out like any other line.
		_watch_items.append([_tip_box, WATCH_SECS - 0.8])
	_tip_box = null


func system_line(text: String) -> void:
	watch("system", text)


func _body(text: String, font: Font, size: int, color: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 440
	l.add_theme_font_override("font", font)
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", color)
	_shadow(l)
	return l


## Old API (level messages): everything now goes to the watch column as a system line.
func flash_message(text: String, _color := Color.WHITE, _secs := 1.1) -> void:
	system_line(text)


## Out of the way while something's over it (a menu, Knockout's card and winner): the HUD fades out,
## and back in when the last one lets go. A CanvasModulate on the HUD's own layer, so the run's own
## show / hide (photo mode, replays, the title) is left alone.
var _holds := {}
var _veil: CanvasModulate
var _veil_tw: Tween
func hold(who: String, on: bool) -> void:
	if on:
		_holds[who] = true
	else:
		_holds.erase(who)
	if _veil == null:
		_veil = CanvasModulate.new()
		add_child(_veil)
	var to := Color(1, 1, 1, 0.0 if not _holds.is_empty() else 1.0)
	if _veil_tw:
		_veil_tw.kill()
	if not is_inside_tree():
		_veil.color = to
		return
	_veil_tw = create_tween().set_pause_mode(Tween.TWEEN_PAUSE_PROCESS)
	_veil_tw.tween_property(_veil, "color", to, 0.12 if on else 0.2)


func held() -> bool:
	return not _holds.is_empty()


# ---- The move feed --------------------------------------------------------------------------------

func _feed_push(n: String) -> void:
	if _style_panel:
		return  # (the level pushes moves into the style panel with their freshness: style_push)
	var name := n.substr(0, 1).to_upper() + n.substr(1)
	if name == _feed_last and not _feed_items.is_empty():
		_feed_count += 1
		(_feed_items[-1][0] as Label).text = "%s ×%d" % [name, _feed_count]
		_feed_items[-1][1] = 0.0
		return
	_feed_last = name
	_feed_count = 1
	var l := Label.new()
	l.text = name
	l.add_theme_font_override("font", Fonts.ui(500))
	l.add_theme_font_size_override("font_size", 14)
	l.add_theme_color_override("font_color", Color.WHITE)
	_shadow(l)
	_feed.add_child(l)
	_feed.move_child(l, 0)
	_feed_items.append([l, 0.0])
	while _feed_items.size() > FEED_N:
		(_feed_items.pop_front()[0] as Node).queue_free()


## A style event from the level (fling, gear landing, Redline) in the move feed; a stale one
## (landed again too soon) is dimmer, so you can see it's worth less.
func style_push(n: String, fresh: float) -> void:
	if _style_panel:
		_style_panel.push(n, fresh)
		return
	_feed_push(n)
	if not _feed_items.is_empty():
		(_feed_items[-1][0] as Label).modulate.a = lerpf(0.45, 1.0, fresh)


# ---- Per frame --------------------------------------------------------------------------------------

var _last_timer := ""
var _last_speed := ""
var _last_band := ""
var _last_flow := ""
var _last_wp_dist := -1


func set_timer_text(t: String) -> void:
	if t != _last_timer:
		_last_timer = t
		_timer.text = t


func set_split_text(t: String) -> void:
	_split.text = t


func _unhandled_input(event: InputEvent) -> void:
	if Level.dev_keys() and event.is_action_pressed("debug_overlay"):
		_debug.visible = not _debug.visible


func _process(delta: float) -> void:
	_waypoint()
	_death_tick(delta)
	_pulse = maxf(_pulse - delta * 3.5, 0.0)
	var b := Dims.bleed()
	# Near the top of your gear the glitch builds in, a hint to shift up (owner 2026-11-20, "re add
	# the glitch vignette": the gear cities' bands put run speed under Rush's top, so the over-the-
	# band bleed alone never showed). NEAR_TOP m/s under the band's max it starts; it reaches
	# NEAR_MAX at the max, and the real bleed past it takes it the rest of the way.
	var d0 := Dims.dim()
	if player and d0 < Tuning.dim_count() - 1:
		var top := Tuning.band_max(d0)
		b = maxf(b, smoothstep(top - NEAR_TOP, top, player.hspeed) * NEAR_MAX)
	# (drawn for its first frames whatever the bleed, so its shader compiles behind the loading
	# screen: the first time it showed, at the top of a gear, stalled a frame for ~150 ms)
	_warm_frames = maxi(_warm_frames - 1, 0)
	_bleed_rect.visible = b > 0.001 or _pulse > 0.001 or _warm_frames > 0
	_mat.set_shader_parameter("bleed", b)
	_mat.set_shader_parameter("pulse", _pulse)
	var d := Dims.dim()
	var nxt := mini(d + (1 if b > 0.0 else 0), Tuning.dim_count() - 1)
	_mat.set_shader_parameter("tint", Tuning.band_color(nxt))
	# (a controller never captures the mouse: its hint shows until the first run tick)
	_hint.visible = (Input.mouse_mode != Input.MOUSE_MODE_CAPTURED) if not Pad.using_pad \
		else _pad_hint_on()
	# Feed and watch fade with age: newest full, older at .7 / .4, then gone.
	for i in _feed_items.size():
		var it: Array = _feed_items[i]
		it[1] += delta
		var rank := _feed_items.size() - 1 - i
		(it[0] as Label).modulate.a = [1.0, 0.7, 0.4][mini(rank, 2)] * clampf((2.6 - it[1]) * 2.0, 0.0, 1.0)
	var feed_a := 0.0
	for it in _feed_items:
		feed_a = maxf(feed_a, (it[0] as Label).modulate.a)
	_scrim.modulate.a = feed_a
	_scrim.visible = feed_a > 0.01 and _feed.visible
	_watch_wait = maxf(_watch_wait - delta, 0.0)
	if _watch_wait <= 0.0 and not _watch_queue.is_empty():
		var q: Array = _watch_queue.pop_front()
		_show_watch(String(q[0]), String(q[1]))
		_watch_wait = WATCH_GAP
	for it in _watch_items:
		it[1] += delta
		(it[0] as Control).modulate.a = clampf((WATCH_SECS - it[1]) * 1.5, 0.0, 1.0)
	if player:
		if _model.visible:
			var phys := player.model == "physics"
			_model.text = ("Physics" if phys else "Rules") + "  ·  F2 switch  ·  F3 city  ·  F4 overpass"
		_shown_speed = lerpf(_shown_speed, player.hspeed, 1.0 - exp(-20.0 * delta))
		var spd_s := "%.1f" % _shown_speed
		if spd_s != _last_speed:
			_last_speed = spd_s
			_speed.text = spd_s
		if _unit.text != "m/s":
			_unit.text = "m/s"
		_unit.position.x = M + _speed.size.x + 5
		var band_s := String(Tuning.bands()[d]["name"])
		if band_s != _last_band:
			_last_band = band_s
			_band.text = band_s
		var flow_on := player.flow > 0.02
		_flow.visible = flow_on
		if flow_on:
			var flow_s := "Flow %d%%" % roundi(player.flow * 100.0)
			if flow_s != _last_flow:
				_last_flow = flow_s
				_flow.text = flow_s
		if stats:
			var lrk := stats.live_rank(player.flow)
			if _rank.visible or _rank_word.visible:
				var rk: Array = RunStats.RANKS[lrk]
				_rank.text = rk[0]
				_rank_word.text = rk[1]
			_style_panel.set_style(lrk, stats.style)
			if _style_bar.visible:
				_style_shown = lerpf(_style_shown, stats.style, 1.0 - exp(-10.0 * delta))
				_style_bar.queue_redraw()
		# Rule A: nothing shifts you up; the bleed is the prompt.
		if key_prompts and b > 0.3 and d < Tuning.dim_count() - 1:
			_prompt.text = "Shift up to %s  [E]" % String(Tuning.bands()[d + 1]["name"])
			_prompt.add_theme_color_override("font_color", Color.WHITE)
			_prompt.visible = true
		else:
			_prompt.visible = false
		_rail.queue_redraw()
	if _debug.visible and player:
		var s := Dims.state
		_debug.text = "speed %.2f m/s  (%.0f u/s)\ndim %d %s  band %.1f-%.1f\nbleed %.2f  force %.2f  collapse %.2f\nstate %s  floor %s  crouch %s\nfps %d  deaths %d" % [
			player.hspeed, player.hspeed / Player.UNIT, s.dim, Tuning.bands()[s.dim]["name"],
			Tuning.band_min(s.dim), Tuning.band_max(s.dim), s.bleed, s.force_timer, s.collapse_timer,
			Player.Move.keys()[player.move_state], player.on_floor, player.crouched,
			Engine.get_frames_per_second(), player.deaths]


## The band rail: a speed scale with each gear over its real range (overlaps on two lines), the
## current one bolder with its edges ticked, a white needle at your speed; the band swatch and its
## notches on the row below.
## The death screen (owner: "needs to be non invasive so like skippable but its kinda
## necessary"): the world stays in view under a soft edge vignette, and a low strip says what got
## you, the time and the attempt, with a thin red bar draining to the retry. Any key or click
## retries at once. Quiet v2 type, no outlines.
const DEATH_WAIT := 1.2
const DEATH_SKIP_AFTER := 0.1  ## s: a press this soon after dying is still the move that killed you
const DEATH_Y := 0.70  ## the strip's centre, as a fraction of the screen's height

func show_death(reason: String, secs: float, attempt: int) -> void:
	if _death == null:
		var top := CanvasLayer.new()
		top.layer = 50  # over everything, the hands included
		add_child(top)
		_death = Control.new()
		_death.set_anchors_preset(Control.PRESET_FULL_RECT)
		_death.mouse_filter = Control.MOUSE_FILTER_IGNORE
		# The edges darken; the middle (where you were looking) stays clear.
		var g := Gradient.new()
		g.set_color(0, Color(INK, 0.0))
		g.set_color(1, Color(INK, 0.62))
		g.set_offset(0, 0.45)
		var gt := GradientTexture2D.new()
		gt.gradient = g
		gt.fill = GradientTexture2D.FILL_RADIAL
		gt.fill_from = Vector2(0.5, 0.5)
		gt.fill_to = Vector2(1.05, 1.05)
		gt.width = 256
		gt.height = 256
		var vig := TextureRect.new()
		vig.texture = gt
		vig.set_anchors_preset(Control.PRESET_FULL_RECT)
		vig.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		vig.stretch_mode = TextureRect.STRETCH_SCALE
		vig.mouse_filter = Control.MOUSE_FILTER_IGNORE
		_death.add_child(vig)
		# A soft pool of ink behind the words (no hard band): an ellipse that fades to nothing.
		var pg := Gradient.new()
		pg.offsets = PackedFloat32Array([0.0, 0.55, 1.0])
		pg.colors = PackedColorArray([Color(INK, 0.66), Color(INK, 0.4), Color(INK, 0.0)])
		var pt := GradientTexture2D.new()
		pt.gradient = pg
		pt.fill = GradientTexture2D.FILL_RADIAL
		pt.fill_from = Vector2(0.5, 0.5)
		pt.fill_to = Vector2(1.0, 0.5)
		pt.width = 256
		pt.height = 128
		var pool := TextureRect.new()
		pool.texture = pt
		pool.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		pool.stretch_mode = TextureRect.STRETCH_SCALE
		pool.mouse_filter = Control.MOUSE_FILTER_IGNORE
		pool.anchor_left = 0.5
		pool.anchor_right = 0.5
		pool.anchor_top = DEATH_Y
		pool.anchor_bottom = DEATH_Y
		pool.offset_left = -340.0
		pool.offset_right = 340.0
		pool.offset_top = -110.0
		pool.offset_bottom = 110.0
		_death.add_child(pool)
		var bar := ColorRect.new()
		bar.name = "Bar"
		bar.color = Color(0.86, 0.2, 0.16)
		bar.anchor_left = 0.5
		bar.anchor_right = 0.5
		bar.anchor_top = DEATH_Y
		bar.anchor_bottom = DEATH_Y
		bar.offset_left = -70.0
		bar.offset_right = 70.0
		bar.offset_top = 22.0
		bar.offset_bottom = 24.0
		_death.add_child(bar)
		for spec in [["Title", Fonts.ui(300), 38, BONE, -38.0], ["Sub", Fonts.mono(400), 11, Color(CONCRETE, 0.9), 34.0], ["Skip", Fonts.ui(500), 10, Color(BONE, 0.38), 56.0]]:
			var l := Label.new()
			l.name = spec[0]
			l.add_theme_font_override("font", spec[1])
			l.add_theme_font_size_override("font_size", spec[2])
			l.add_theme_color_override("font_color", spec[3])
			_shadow(l)
			l.mouse_filter = Control.MOUSE_FILTER_IGNORE
			l.anchor_left = 0.0
			l.anchor_right = 1.0
			l.anchor_top = DEATH_Y
			l.anchor_bottom = DEATH_Y
			l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			l.offset_top = spec[4]
			_death.add_child(l)
		top.add_child(_death)
	var words := {"train": "Hit by a train", "fell": "You fell", "crushed": "Crushed between gears"}
	(_death.get_node("Title") as Label).text = String(words.get(reason, "You died"))
	var m := int(secs / 60.0)
	(_death.get_node("Sub") as Label).text = "%d:%05.2f     ATTEMPT %d" % [m, secs - m * 60.0, attempt]
	(_death.get_node("Skip") as Label).text = "any key to retry"
	_death.visible = true
	_death.modulate.a = 0.0
	_death_t = 0.0


func hide_death() -> void:
	if _death:
		_death.visible = false
	_death_t = -1.0


func _death_tick(delta: float) -> void:
	if _death_t < 0.0:
		return
	_death_t += delta
	_death.modulate.a = clampf(_death_t / 0.12, 0.0, 1.0)
	var bar := _death.get_node("Bar") as ColorRect
	var k := clampf(_death_t / DEATH_WAIT, 0.0, 1.0)
	bar.offset_left = -70.0 * (1.0 - k)  # drains toward the middle as the retry comes
	bar.offset_right = 70.0 * (1.0 - k)
	if _death_t >= DEATH_WAIT:
		_death_t = -1.0
		death_done.emit()


func _input(event: InputEvent) -> void:
	if _death_t > DEATH_SKIP_AFTER and ((event is InputEventKey and event.pressed and not event.echo) or (event is InputEventMouseButton and event.pressed)):
		_death_t = DEATH_WAIT  # skip the wait
		get_viewport().set_input_as_handled()


func _waypoint() -> void:
	var cam := get_viewport().get_camera_3d()
	var on := goal != null and is_instance_valid(goal) and cam != null and player != null
	if on:
		var at := goal.global_position + Vector3.UP * 2.0
		var dist := player.global_position.distance_to(at)
		on = dist > 5.0  # at the door: the goal ring takes over
		if on:
			var vp := get_viewport().get_visible_rect().size
			var behind := cam.is_position_behind(at)
			var sp := cam.unproject_position(at)
			if behind:
				sp = vp - sp  # mirrored: points the way to turn
			var lo := Vector2(M, M + 70.0)
			var hi := vp - Vector2(M, M + 120.0)
			var pinned := behind or sp.x < lo.x or sp.y < lo.y or sp.x > hi.x or sp.y > hi.y
			if pinned:
				var c := vp * 0.5
				var d := sp - c
				if behind and d.length() < 1.0:
					d = Vector2(0, 1)
				var k := minf(absf((hi.x - c.x) / d.x) if absf(d.x) > 0.01 else INF, absf((hi.y - c.y) / d.y) if absf(d.y) > 0.01 else INF)
				if behind:
					d.y = maxf(d.y, absf(d.x) * 0.25)  # behind you: along the bottom edge, toward the side to turn
				sp = c + d * (k if behind else minf(k, 1.0))
				sp = sp.clamp(lo, hi)
			_wp.position = sp
			_wp.modulate.a = 0.7 if pinned else 1.0
			var dist_i := int(dist)
			if dist_i != _last_wp_dist:
				_last_wp_dist = dist_i
				_wp_dist.text = "%d m" % dist_i
			_wp_dist.position = sp + Vector2(-_wp_dist.size.x * 0.5, 11.0)
			_wp_dist.modulate.a = _wp.modulate.a
	_wp.visible = on
	_wp_dist.visible = on


func _draw_rail() -> void:
	# One line on a true speed scale (owner 2026-11-20: overlaps weren't shown; then the two-line
	# version "looks weird"): each gear over its real range, an overlap a short blend from one
	# colour into the next, the current gear taller and full colour, the needle at your speed.
	# The top gear's tail is cut RAIL_TAIL m/s past the gear below's top.
	var n := Tuning.dim_count()
	var w := _rail.size.x
	var vmax := Tuning.band_max(n - 1)
	if n >= 2:
		vmax = minf(vmax, Tuning.band_max(n - 2) + RAIL_TAIL)
	var to_x := func(v: float) -> float: return clampf(v / maxf(vmax, 0.01), 0.0, 1.0) * w
	var d := Dims.dim()
	for i in n:
		var c := Tuning.band_color(i)
		var a := 1.0 if i == d else 0.38
		var h := 4.0 if i == d else 2.0
		var y := 0.0 if i == d else 1.0
		# its own stretch: from where the gear below ends to where the gear above starts
		var lo := Tuning.band_min(i) if i == 0 else maxf(Tuning.band_min(i), Tuning.band_max(i - 1))
		var hi := Tuning.band_max(i) if i == n - 1 else minf(Tuning.band_max(i), Tuning.band_min(i + 1))
		var x0: float = to_x.call(lo)
		var x1: float = to_x.call(hi)
		if x1 > x0:
			_rail.draw_rect(Rect2(x0, y, x1 - x0, h), Color(c, a))
		# the overlap with the gear above: a single gradient quad instead of 1px strips
		if i < n - 1 and Tuning.band_min(i + 1) < Tuning.band_max(i):
			var o0: float = to_x.call(Tuning.band_min(i + 1))
			var o1: float = to_x.call(Tuning.band_max(i))
			if o1 > o0:
				var c2 := Tuning.band_color(i + 1)
				var a2 := 1.0 if i + 1 == d else 0.38
				var oh := maxf(h, 4.0 if i + 1 == d else 2.0)
				var oy := 0.0 if (i == d or i + 1 == d) else 1.0
				var ca := Color(c, a)
				var cb := Color(c2, a2)
				_rail.draw_polygon(
					PackedVector2Array([Vector2(o0, oy), Vector2(o1, oy), Vector2(o1, oy + oh), Vector2(o0, oy + oh)]),
					PackedColorArray([ca, cb, cb, ca]))
	var nx: float = to_x.call(_shown_speed)
	_rail.draw_rect(Rect2(nx - 1, -5, 2, 13), Color.WHITE)
	# Band row: swatch, then (after the name, which is a label) the notches.
	_rail.draw_rect(Rect2(0, 16, 9, 9), Tuning.band_color(d))
	var nx0 := 16.0 + _band.size.x + 6.0
	for j in d + 1:
		_rail.draw_rect(Rect2(nx0 + j * 4, 16, 2, 9), Color.WHITE)


## The how-to-play line under the timer, on the device in use (owner: "show the input buttons
## dependent on input"); keys and buttons from the current bindings.
func _hint_text() -> void:
	var n := func(a: String) -> String: return " / ".join(Pad.names(a).slice(0, 2))
	if Pad.using_pad:
		_hint.text = "L-stick move  ·  R-stick look  ·  %s jump  ·  %s slide  ·  %s / %s shift gear  ·  %s restart" % [
			n.call("jump"), n.call("crouch"), n.call("shift_up"), n.call("shift_down"), n.call("restart")]
	elif Versus.active():
		# (a 1v1: no practice spots there)
		_hint.text = "Click to play  ·  WASD move  ·  %s jump  ·  %s slide  ·  %s / %s or scroll shifts gear  ·  %s restart" % [
			Settings.key_name(Settings.key_for("jump")), Settings.keys_text("crouch"), Settings.key_name(Settings.key_for("shift_down")),
			Settings.key_name(Settings.key_for("shift_up")), Settings.key_name(Settings.key_for("restart"))]
	else:
		_hint.text = "Click to play  ·  WASD move  ·  %s jump  ·  %s slide  ·  %s / %s or scroll shifts gear  ·  %s restart  ·  %s / %s practice spot" % [
			Settings.key_name(Settings.key_for("jump")), Settings.keys_text("crouch"), Settings.key_name(Settings.key_for("shift_down")),
			Settings.key_name(Settings.key_for("shift_up")), Settings.key_name(Settings.key_for("restart")),
			Settings.key_name(Settings.key_for("spot_set")), Settings.key_name(Settings.key_for("spot_go"))]


func _pad_hint_on() -> bool:
	var n: Node = player
	while n and not (n is Level):
		n = n.get_parent()
	return n != null and (n as Level).run_ticks == 0


func _on_device_changed(_p) -> void:
	_hint_text()


func _on_dims_refused(_d: int) -> void:
	system_line("Bezel jammed: something's in the way")
