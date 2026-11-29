class_name Tutorial
extends CanvasLayer
## Dispatch's onboarding, blocking (owner: "in your face with arrows and stuff, and pause the
## game"). The first time you reach each move the game freezes: the frame dims, a card names the
## move with its key as a keycap and a line from Cadence's manual, pulsing brackets and an arrow
## mark the obstacle in the world. Pressing the key resumes, and the press counts (holding Space
## at a wall climbs it; E at the bleed turns the bezel). Pausing doesn't count toward the run time
## (the sim is paused). The level decides when (data/tips.json, the tip_* triggers).

signal done(id: String)

const INK := Color("#050506")
const BONE := Color("#e6e4de")

var player: Player
var _id := ""
var _tip := {}
var _aim := Vector3.INF
var _t := 0.0
var _root: Control
var _armed := 0.0  ## ignore keys for a moment, so a held key from before doesn't skip the card


var _open_sfx: AudioStreamPlayer
var _ok_sfx: AudioStreamPlayer


func _sfx(name: String, db: float) -> AudioStreamPlayer:
	var a := AudioStreamPlayer.new()
	var p := "res://assets/audio/" + name
	if ResourceLoader.exists(p):
		a.stream = load(p)
	a.volume_db = db
	add_child(a)
	return a


func _ready() -> void:
	layer = 9
	_open_sfx = _sfx("ui_open.wav", -8.0)
	_ok_sfx = _sfx("ui_confirm.wav", -10.0)
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.draw.connect(_draw_overlay)
	add_child(_root)
	_root.visible = false


func is_showing() -> bool:
	return _id != ""


func show_tip(id: String, tip: Dictionary, aim: Vector3) -> void:
	_id = id
	_tip = tip
	_aim = aim
	_t = 0.0
	_armed = 0.25
	_root.visible = true
	get_tree().paused = true
	_open_sfx.play()


func _finish() -> void:
	var id := _id
	var action := String(_tip.get("action", ""))
	_id = ""
	_root.visible = false
	get_tree().paused = false
	_ok_sfx.play()
	# The press that dismissed the card counts. Polled actions (move, jump, crouch) just keep
	# working while held; the bezel is event-driven, so pass the turn on.
	if player:
		if action == "shift_up":
			player._shift_pending = 1
		elif action == "shift_down":
			player._shift_pending = -1
	done.emit(id)


func _input(e: InputEvent) -> void:
	if _id == "" or _armed > 0.0:
		return
	var action := String(_tip.get("action", ""))
	var hit := action != "" and e.is_action_pressed(action)
	if e is InputEventMouseButton and e.pressed:
		if action == "shift_up" and e.button_index == MOUSE_BUTTON_WHEEL_UP:
			hit = true
		elif action == "shift_down" and e.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			hit = true
	if hit:
		get_viewport().set_input_as_handled()
		_finish()


func _process(dt: float) -> void:
	if _id == "":
		return
	_t += dt
	_armed = maxf(_armed - dt, 0.0)
	_root.queue_redraw()


## Where the obstacle is on screen (720-base units), or (-1, -1) if there's none or it's behind you.
func _target_screen(sz: Vector2) -> Vector2:
	if _aim == Vector3.INF or player == null or player.camera == null or player.camera.is_position_behind(_aim):
		return Vector2(-1, -1)
	var vp := player.camera.get_viewport().get_visible_rect().size
	return player.camera.unproject_position(_aim) * (sz / vp)


## Word-wrapped text (draw_string clips; we want the whole line).
func _wrap(c: Control, at: Vector2, text: String, width: float, fs: int, col: Color) -> void:
	var f := Fonts.ui(400)
	var line := ""
	var y := at.y
	for w in text.split(" "):
		var t := (line + " " + w).strip_edges()
		if f.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x > width and line != "":
			c.draw_string(f, Vector2(at.x, y), line, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
			y += fs * 1.35
			line = w
		else:
			line = t
	c.draw_string(f, Vector2(at.x, y), line, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)


## The gears: the four bands along 0..26 m/s with the speed each needs, your band lit,
## and a needle at your speed (the rule the shift cards teach).
func _draw_bands(c: Control, r: Rect2, fade: float) -> void:
	var vmax := 26.0
	var cur := Dims.dim()
	var f := Fonts.ui(600)
	var fm := Fonts.mono(500)
	for d in Tuning.dim_count():
		var lo := Tuning.band_min(d)
		var hi := Tuning.band_max(d) if d < Tuning.dim_count() - 1 else vmax
		var x0 := r.position.x + r.size.x * (lo / vmax)
		var x1 := r.position.x + r.size.x * (minf(hi, vmax) / vmax)
		var col := Tuning.band_color(d)
		var lit := d == cur
		c.draw_rect(Rect2(Vector2(x0, r.position.y + 16), Vector2(x1 - x0 - 2, 10 if lit else 6)), Color(col, (1.0 if lit or d == cur + 1 else 0.4) * fade))
		var name := String(Tuning.bands()[d]["name"])
		c.draw_string(f, Vector2(x0, r.position.y + 10), name, HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(1, 1, 1, (1.0 if lit or d == cur + 1 else 0.55) * fade))
		var need := "%s+ m/s" % String.num(lo, 1).trim_suffix(".0") if d > 0 else "any"
		c.draw_string(fm, Vector2(x0, r.position.y + 42), need, HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(BONE, 0.8 * fade))
	if player:
		var x := r.position.x + r.size.x * clampf(player.hspeed / vmax, 0.0, 1.0)
		c.draw_rect(Rect2(Vector2(x - 1.5, r.position.y + 10), Vector2(3, 22)), Color(1, 1, 1, fade))
		c.draw_string(fm, Vector2(x + 5, r.position.y + 32), "you %.1f" % player.hspeed, HORIZONTAL_ALIGNMENT_LEFT, -1, 9, Color(1, 1, 1, fade))


# ======================================================================================
# Drawing (720 base units; the canvas stretches)
# ======================================================================================

func _draw_overlay() -> void:
	var sz := _root.size
	var c := _root
	var fade := clampf(_t / 0.15, 0.0, 1.0)
	c.draw_rect(Rect2(Vector2.ZERO, sz), Color(0, 0, 0, 0.45 * fade))
	var pulse := 0.5 + 0.5 * sin(_t * 6.0)

	# The card: centre, a little below the middle.
	var card_w := 520.0
	var bands := String(_tip.get("graphic", "")) == "bands"
	var card_h := 262.0 if bands else 160.0
	# Keep the card off what it points at: below the target if that's high on screen, above it if low.
	var card_y := sz.y * 0.56
	var target := _target_screen(sz)
	if target.x >= 0.0:
		if target.y < sz.y * 0.55:
			card_y = clampf(target.y + 90.0, sz.y * 0.5, sz.y - card_h - 20.0)
		else:
			card_y = clampf(target.y - 90.0 - card_h, 20.0, sz.y * 0.4)
	else:
		card_y = sz.y * 0.5 - card_h * 0.5
	var card := Rect2(Vector2((sz.x - card_w) * 0.5, card_y), Vector2(card_w, card_h))
	c.draw_rect(card, Color(INK, 0.92 * fade))
	c.draw_rect(Rect2(card.position, Vector2(card.size.x, 3)), Color(1, 1, 1, fade))  # a white top rule
	var tag := "DISPATCH · ONBOARDING"
	var f_tag := Fonts.ui(700)
	var tw := f_tag.get_string_size(tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10).x
	c.draw_rect(Rect2(card.position + Vector2(20, 18), Vector2(tw + 12, 16)), Color(1, 1, 1, fade))
	c.draw_string(f_tag, card.position + Vector2(26, 30), tag, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Color(INK, fade))
	c.draw_string(Fonts.ui(800), card.position + Vector2(20, 76), String(_tip.get("title", "")), HORIZONTAL_ALIGNMENT_LEFT, -1, 34, Color(1, 1, 1, fade))
	_wrap(c, card.position + Vector2(20, 104), String(_tip.get("text", "")), card_w - 40, 14, Color(BONE, fade))
	if bands:
		_draw_bands(c, Rect2(card.position + Vector2(20, 178), Vector2(card_w - 40, 46)), fade)

	# Keycaps, right-aligned on the card, the first one pulsing.
	var keys: Array = _tip.get("keys", [])
	var kx := card.end.x - 20.0
	var f_key := Fonts.ui(700)
	for i in range(keys.size() - 1, -1, -1):
		var k := String(keys[i])
		var kw := maxf(f_key.get_string_size(k, HORIZONTAL_ALIGNMENT_LEFT, -1, 20).x + 28.0, 52.0)
		var r := Rect2(Vector2(kx - kw, card.position.y + 44), Vector2(kw, 46))
		var lit := i == 0
		c.draw_rect(r, Color(1, 1, 1, (0.12 + 0.18 * pulse) * fade if lit else 0.0))
		c.draw_rect(r, Color(1, 1, 1, fade), false, 2.0)
		c.draw_rect(Rect2(r.position + Vector2(0, r.size.y - 6), Vector2(r.size.x, 6)), Color(1, 1, 1, 0.25 * fade))  # the keycap's skirt
		var lw := f_key.get_string_size(k, HORIZONTAL_ALIGNMENT_LEFT, -1, 20).x
		c.draw_string(f_key, Vector2(r.position.x + (r.size.x - lw) * 0.5, r.position.y + 30), k, HORIZONTAL_ALIGNMENT_LEFT, -1, 20, Color(1, 1, 1, fade))
		kx -= kw + 10.0
		if i > 0:
			c.draw_string(Fonts.ui(500), Vector2(kx + 2, card.position.y + 72), "or", HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color(BONE, 0.8 * fade))
			kx -= 20.0
	var prompt := ("Hold " if _tip.get("hold", false) else "Press ") + String(keys[0] if keys.size() > 0 else "")
	c.draw_string(Fonts.ui(600), Vector2(card.position.x + 20, card.end.y - 14), prompt + " to continue", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color(1, 1, 1, (0.55 + 0.45 * pulse) * fade))

	# The obstacle: pulsing brackets round it and an arrow from the card to it.
	if _aim != Vector3.INF and player and player.camera:
		var cam := player.camera
		if not cam.is_position_behind(_aim):
			var vp := cam.get_viewport().get_visible_rect().size
			var p := cam.unproject_position(_aim) * (sz / vp)
			var b := 34.0 + 10.0 * (1.0 - pulse)
			var L := 14.0
			for sx in [-1.0, 1.0]:
				for sy in [-1.0, 1.0]:
					var o := p + Vector2(sx * b, sy * b)
					c.draw_line(o, o + Vector2(-sx * L, 0), Color(1, 1, 1, fade), 3.0)
					c.draw_line(o, o + Vector2(0, -sy * L), Color(1, 1, 1, fade), 3.0)
			var from := Vector2(card.get_center().x, card.position.y - 6 if p.y < card.position.y else card.end.y + 6)
			var to := p + (from - p).normalized() * (b + 10.0)
			if from.distance_to(to) > 40.0:
				c.draw_line(from, to, Color(1, 1, 1, 0.85 * fade), 3.0, true)
				var dir := (to - from).normalized()
				var n := Vector2(-dir.y, dir.x)
				c.draw_colored_polygon(PackedVector2Array([to, to - dir * 18.0 + n * 9.0, to - dir * 18.0 - n * 9.0]), Color(1, 1, 1, fade))
