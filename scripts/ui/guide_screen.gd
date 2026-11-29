class_name GuideScreen
extends RefCounted
## How to play (owner 2026-11-29: "a written tutorial in game as an alternative to the gauntlet"):
## a flood screen from the title, five pages read like a manual. The pages as big words down the
## left (as Settings'), the page on the field in ink: blocks of a heading and a few lines, the keys
## as ink caps with the player's own bindings (the controller's buttons when a pad's in use), the
## gears as plates in their colours. The same facts as docs/HOW_TO_PLAY.md and the Gauntlet's lessons.
##
## Keys: Q / E (or A / D, the arrows) page, Esc back to the title. Mouse: click a page's word.

const PAGES := ["Controls", "Moving", "Gears", "Tricks", "Modes"]
const X := 300.0  ## the page's left edge
const W := 900.0  ## ...and its width

static var page := 0

const MOVES := [
	["Run", "Hold forward. The longer you run, the faster you get."],
	["Vault", "Run straight at a low wall and you hop over it without slowing down."],
	["Climb", "Run at a tall wall and hold jump to climb it."],
	["Slide", "Press slide while you're running to drop under low bars."],
	["Long jump", "A gap too far to jump? Slide first, then jump while you're sliding."],
	["Wall run", "Jump at a wall at an angle and keep holding forward. You run along it, across gaps you could never jump."],
]
const GEARS := [
	[0, "Still", "Where every run starts. Some floors only hold here."],
	[1, "Drift", "Your first shift up, once you've built some speed."],
	[2, "Rush", "Fast. Keep moving to stay here."],
	[3, "Redline", "Top gear. Some floors only hold while you're this fast."],
]
const TRICKS := [
	["Shift in the air", "Jump, then shift while you're flying to land on a ledge from another gear."],
	["Phase pop", "Run into a see-through block, then shift into its gear while you're inside it. You pop out on top."],
	["Lifts", "Some floors move when you shift. Stand on a lift and shift down, or just slow down, and it carries you up."],
	["Flings", "Run onto a launch plate, then shift down. It throws you over the wall."],
	["Redline floors", "Some floors only hold while you're fast. Slow down and you drop through."],
	["Your style", "The dial in the bottom right fills as you string moves together without stopping. Every finish gets a grade, from D up to S, and X for the best runs."],
]
const MODES := [
	["Gauntlet", "Six short lessons you play through, then the full course against the clock."],
	["Solo", "Overpass, a random city, Back to back on one clock, and Endless. Save cities you like, or type a city's number."],
	["Daily", "One city for everyone each day, with its own board. A new one at midnight Pacific."],
	["Co-op", "Run a city with up to six friends, live. Open a lobby and share the code."],
	["1v1", "Race someone across three cities, best of three. Find a match, or play a friend with a code."],
	["Locker", "Gloves, hats, watches and trails. You earn cases by playing."],
]


static func build(m: Menu) -> void:
	page = wrapi(page, 0, PAGES.size())
	m._fl_head("How to play", "Esc back", [], "", func(_id): pass)
	for i in PAGES.size():
		var on := i == page
		var t := m._lab(PAGES[i], Fonts.ui(700), 30, Menu.INK if on else m._inkc(0.4), Vector2(41, 110 + i * 50))
		t.mouse_filter = Control.MOUSE_FILTER_STOP
		t.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		t.gui_input.connect(func(e):
			if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
				m.get_viewport().set_input_as_handled()
				page = i
				m.open_guide())
	m._lab(Pad.prompt("Q / E") + "  page", Fonts.mono(500), 9, m._inkc(0.6), Vector2(43, 110 + PAGES.size() * 50 + 8))
	match page:
		0: _controls(m)
		1: _blocks(m, "Moving", "Six moves, and none of them needs you to stop.", MOVES, 3)
		2: _gears(m)
		3: _blocks(m, "Tricks with gears", "Shifting is a move, not just a speed.", TRICKS, 3)
		4: _blocks(m, "Modes", "Everything on the title screen. New here? The Gauntlet teaches all of this by playing.", MODES, 3)
	m._footer("Q / E · Page      Esc · Back")


static func _title(m: Menu, t: String, lede: String) -> float:
	m._lab(t, Fonts.ui(700), 44, Menu.INK, Vector2(X - 2, 96))
	var l := m._lab(lede, Fonts.ui(500), 15, m._inkc(0.75), Vector2(X, 156))
	_wrap(l, W)
	return 204.0


static func _wrap(l: Label, w: float) -> void:
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = w
	l.size.x = w


## A heading and a few lines, in `cols` columns.
static func _blocks(m: Menu, title: String, lede: String, items: Array, cols: int, y0 := -1.0) -> void:
	var y := _title(m, title, lede) if y0 < 0.0 else y0
	var gap := 32.0
	var cw := (W - gap * (cols - 1)) / cols
	for i in items.size():
		var cx := X + (i % cols) * (cw + gap)
		var cy := y + (i / cols) * 150.0
		m._ink_plate(Vector2(cx, cy), Vector2(28, 4), Menu.INK, 1)
		m._lab(String(items[i][0]), Fonts.ui(700), 20, Menu.INK, Vector2(cx, cy + 14))
		var b := m._lab(String(items[i][1]), Fonts.ui(500), 14, m._inkc(0.78), Vector2(cx, cy + 46))
		_wrap(b, cw)


## A key cap: the name in white on an ink plate. Returns its width.
static func _cap(m: Menu, text: String, at: Vector2) -> float:
	var l := m._lab_raw(text, Fonts.ui(600), 13, Color.WHITE, at + Vector2(9, 5))
	var w := l.get_minimum_size().x + 18.0
	var p := m._ink_plate(at, Vector2(w, 28), Menu.INK, 4)
	m._root.move_child(p, l.get_index())
	return w


static func _controls(m: Menu) -> void:
	var pad := Pad.using_pad
	var y := _title(m, "Controls", "Your own keys, as set in Settings, Controls." if not pad else "Your controller's buttons, as set in Settings, Controls.")
	var rows := [
		["Move", "move_forward", "Left stick"], ["Look", "", "Right stick"],
		["Jump", "jump", ""], ["Slide", "crouch", ""],
		["Shift up a gear", "shift_up", ""], ["Shift down a gear", "shift_down", ""],
		["Restart", "restart", ""], ["Pause", "", "Start"],
		["Mark a practice spot", "spot_set", ""], ["Back to that spot", "spot_go", ""],
	]
	var cw := (W - 48.0) * 0.5
	for i in rows.size():
		var r: Array = rows[i]
		var cx := X + (i % 2) * (cw + 48.0)
		var cy := y + (i / 2) * 46.0
		m._lab(String(r[0]), Fonts.ui(600), 16, Menu.INK, Vector2(cx, cy + 4))
		var names: Array
		if String(r[0]) == "Move":
			names = ["Left stick"] if pad else [Pad.names("move_forward")[0], Pad.names("move_left")[0], Pad.names("move_back")[0], Pad.names("move_right")[0]]
		elif String(r[0]) == "Look":
			names = ["Right stick" if pad else "Mouse"]
		elif String(r[0]) == "Pause":
			names = ["Start" if pad else "Esc"]
		else:
			names = Pad.names(String(r[1]))
			if pad and names.size() > 1:
				names = names.slice(0, 1)
		# the caps from the right edge of the column, leftwards
		var kx := cx + cw
		for j in range(names.size() - 1, -1, -1):
			var probe := m._lab_raw(String(names[j]), Fonts.ui(600), 13, Color(0, 0, 0, 0), Vector2.ZERO)
			var w := probe.get_minimum_size().x + 18.0
			probe.queue_free()
			kx -= w
			_cap(m, String(names[j]), Vector2(kx, cy))
			kx -= 6.0
		m._ink_plate(Vector2(cx, cy + 38), Vector2(cw, 1), m._inkc(0.18), 0)
	var tip := m._lab("Fall, and the run starts again. Practising a hard bit? Mark a spot, then jump back to it as often as you like.", Fonts.ui(500), 14, m._inkc(0.75), Vector2(X, y + 5 * 46.0 + 18))
	_wrap(tip, W)


static func _gears(m: Menu) -> void:
	var y := _title(m, "Gears", "The city changes with your gear. Your gear shows in the bottom left, and the city's lights take its colour.")
	var gap := 12.0
	var pw := (W - gap * 3) / 4.0
	for i in GEARS.size():
		var g: Array = GEARS[i]
		var px := X + i * (pw + gap)
		var col := Tuning.band_color(int(g[0]))
		m._ink_plate(Vector2(px, y), Vector2(pw, 140), col, 4)
		var dark := col.get_luminance() < 0.5
		var tc := Color.WHITE if dark else Menu.INK
		m._lab_raw("Gear %d" % (i + 1), Fonts.ui(600), 12, Color(tc, 0.7), Vector2(px + 14, y + 12))
		m._lab_raw(String(g[1]), Fonts.ui(800), 28, tc, Vector2(px + 13, y + 28))
		var b := m._lab_raw(String(g[2]), Fonts.ui(500), 12, Color(tc, 0.85), Vector2(px + 14, y + 68))
		_wrap(b, pw - 28.0)
	_blocks(m, "", "", [
		["Floors belong to gears", "In any other gear a floor is see-through, and you fall straight through it. Change into its gear and it turns solid."],
		["Shifting up needs speed", "When you're fast enough for the next gear, the edges of your screen light up. Shift right as they light for a burst of speed."],
		["Shifting down", "Takes you back a gear, onto that gear's floors. Sometimes the way forward is to slow down."],
	], 3, y + 172.0)
