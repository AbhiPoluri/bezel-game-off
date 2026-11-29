class_name SettingsScreen
extends RefCounted
## The settings screen: four pages (Controls, Sound, Video, World), built from Menu's blocks (_lab,
## _rule, _footer) on its root. A flood screen (owner 2026-11-26, the Levels family): a field in
## Settings' colour with the rows in ink, a notch per page on the ink ring, the ring's glass onto the
## live world behind (the title's city or the frozen run), so a look or a filter shows as it changes.
## Opened from the title's bezel and from pause; the menu's mode stays TITLE or PAUSE, so the
## music cue doesn't change under it. Everything applies live and saves as it changes
## (scripts/ui/settings.gd).
##
## Keys: W/S browse, A/D adjust, Q/E page, Enter toggle / rebind, Esc back. Mouse: hover, click,
## drag a slider's rail.

const Looks := preload("res://scripts/looks.gd")
const PAGES := ["Controls", "Sound", "Video", "Graphics", "World"]  ## (World: what you see in the cities, off Video so it fits; owner 2026-11-23 UI pass)
## (concept 3, owner's pick 2026-11-26: a bone field; a strip of Settings' colour down the left with the
## pages as big words; the rows in the middle; the world in a tall framed window at the right, live)
const L := 267.0
const VX := 687.0  ## right edge of the value column (pages 1 to 3)
const RAIL_W := 88.0
const RX := 580.0  ## the keys' column (Controls)
const RW := 286.0
const LW := 290.0  ## Controls' left column
const MusicSets := preload("res://scripts/audio/music.gd")
const FAR_NAMES := {"normal": "Normal", "full": "Full"}
const FPS_CAP_NAMES := {"off": "Off", "30": "30", "60": "60", "120": "120", "144": "144", "165": "165", "240": "240"}
const FPS_NAMES := {"off": "Off", "fps": "FPS", "ms": "Frame time", "full": "Detailed"}
const AA_NAMES := {"preset": "From quality", "off": "Off", "fxaa": "FXAA", "msaa2": "MSAA 2x", "msaa4": "MSAA 4x"}
const RETINA_NAMES := {"auto": "Auto", "full": "Full", "half": "Half"}
const SHADOW_NAMES := {"high": "High", "low": "Low", "off": "Off"}
const HAZE_NAMES := {"high": "High", "medium": "Medium", "low": "Low", "off": "Off"}
const QUALITY_NAMES := {"auto": "Auto", "high": "High", "medium": "Medium", "low": "Low", "lower": "Lower", "lowest": "Lowest"}
const FILTER_NAMES := {"none": "None", "ps2": "PS2", "ps1": "PS1", "vhs": "VHS", "crt": "CRT", "pocket": "Pocket"}
const LOOK_NAMES := {"base": "Original", "sodium": "Sodium", "neon_rain": "Neon rain", "smoke_red": "Smoke red", "midnight": "Midnight"}
const LOOK_LINES := {
	"base": "The grade as it first shipped: clean, the least tinted.",
	"sodium": "Streetlamp amber on the buildings, teal-navy shadows.",
	"neon_rain": "Blue-black shadows, magenta mids, cyan highlights, wet bloom.",
	"smoke_red": "Hard blacks and cream light in a smoky crimson haze.",
	"midnight": "Deep navy dark, a dim moon, warm light only where it's lit.",
}

## The Soundtrack row's choices: Auto, Mix (once more than one set is in its rotation), then each
## set this build has (music.gd SETS "name"; the web build ships without the noir jazz).
static func soundtrack_names() -> Dictionary:
	var o := {"auto": "Auto"}
	if MusicSets.mix_sets().size() > 1:
		o["mix"] = "Mix"
	for sname: String in MusicSets.SETS:
		var spec: Dictionary = MusicSets.SETS[sname]
		if ResourceLoader.exists(spec["menu"]):
			o[sname] = String(spec.get("name", sname.capitalize()))
	return o


static func soundtrack_desc() -> String:
	var noir := ResourceLoader.exists(String(MusicSets.SETS["noir"]["menu"]))
	var auto := "Auto plays Liquid, and the noir jazz in the noir quarter." if noir else "Auto plays Liquid."
	if MusicSets.mix_sets().size() > 1:
		return "Mix gives each city its own soundtrack, the same one every time. " + auto + " Or pick one for everywhere."
	if noir:
		return "Auto plays Liquid (drum & bass), and the noir jazz in the noir quarter. Or pick one for everywhere."
	return "Auto plays Liquid, drum & bass."


var m: Menu
var page := 0
var sel := 0
var back: Callable
var _rows: Array = []  ## [{kind, key, label, ...}]
var _binding := ""  ## action waiting for a key
var _note := ""
var _drag := -1
var _back_x := {}  ## row -> (from, to) x in the menu root: a click there steps a choice back


func _init(menu: Menu, on_back: Callable, start_page := 0) -> void:
	m = menu
	back = on_back
	page = start_page


func open() -> void:
	sel = 0
	build()


func _defs() -> Array:
	var web := OS.has_feature("web")
	match page:
		0:
			var r := [
				{"kind": "slider", "key": "controls/sensitivity", "label": "Look sensitivity", "min": 0.2, "max": 3.0, "step": 0.05,
					"fmt": func(v): return "%.2f×" % v, "desc": "How far the view turns per inch of mouse, and how fast the right stick turns. 1.00× is the tuned default."},
				{"kind": "toggle", "key": "controls/invert_y", "label": "Invert look Y", "desc": "Mouse forward (or the right stick up) looks down."},
			]
			# (owner 2026-11-21: "need a controller bind map": on a controller the list is its buttons)
			if Pad.using_pad:
				for a in Settings.PAD_ACTIONS:
					r.append({"kind": "pad", "key": a[0], "label": a[1], "desc": "A, then press the new button. A button another action uses swaps over."})
				r.append({"kind": "action", "key": "reset_pad", "label": "Reset buttons", "desc": "Every button back to its default."})
			else:
				for a in Settings.ACTIONS:
					r.append({"kind": "key", "key": a[0], "label": a[1], "desc": "Enter, then press the new key. A key another action uses swaps over."})
				r.append({"kind": "action", "key": "reset", "label": "Reset keys", "desc": "Every key back to its default."})
			return r
		1:
			var snd := [
				{"kind": "slider", "key": "sound/master", "label": "Master", "min": 0.0, "max": 1.0, "step": 0.05,
					"fmt": func(v): return "%d%%" % roundi(v * 100.0), "desc": "The whole mix: music, effects and the city."},
				{"kind": "slider", "key": "sound/music", "label": "Music", "min": 0.0, "max": 1.0, "step": 0.05,
					"fmt": func(v): return "%d%%" % roundi(v * 100.0), "desc": "A theme on the menus; in a run, the cue adds a layer per gear."},
				{"kind": "choice", "key": "sound/soundtrack", "label": "Soundtrack", "options": soundtrack_names(),
					"desc": soundtrack_desc()},
				{"kind": "slider", "key": "sound/sfx", "label": "Effects", "min": 0.0, "max": 1.0, "step": 0.05,
					"fmt": func(v): return "%d%%" % roundi(v * 100.0), "desc": "Steps, shifts, wind, the city, the menu's detent."},
				{"kind": "toggle", "key": "sound/mute", "label": "Mute", "desc": "Silence everything; the levels above are kept."},
			]
			# (the web build ships without the noir jazz, owner: "drop the jazz track": no Noir choice,
			# soundtrack_names() lists only the sets this build has)
			return snd
		2:
			var r := []
			if not web:
				r.append({"kind": "toggle", "key": "video/fullscreen", "label": "Fullscreen", "desc": "Fullscreen or a window."})
				r.append({"kind": "toggle", "key": "video/vsync", "label": "Vertical sync", "desc": "Lock frames to the display. Off (the default) runs as fast as your PC can; it may tear."})
				r.append({"kind": "choice", "key": "video/fps_cap", "label": "Frame cap", "options": FPS_CAP_NAMES,
					"desc": "The most frames a second in a run, to keep a PC cooler or quieter. Off: no limit."})
				r.append({"kind": "choice", "key": "video/menu_fps_cap", "label": "Menu frame cap", "options": FPS_CAP_NAMES,
					"desc": "The most frames a second while a menu's open. Menus don't need many; this keeps the GPU from working flat out on them."})
			r.append({"kind": "slider", "key": "video/fov", "label": "Field of view", "min": 70.0, "max": 110.0, "step": 1.0,
				"fmt": func(v): return "%d°" % roundi(v), "desc": "Standing field of view. It still opens with speed, up to 22° wider flat out."})
			r.append({"kind": "choice", "key": "video/quality", "label": "Quality", "options": QUALITY_NAMES,
				"desc": "Auto gives up anti-aliasing, then pixels, if frames run slow. High is the full look; Low and below trade sharp edges for speed."})
			r.append({"kind": "slider", "key": "video/render_scale", "label": "Render scale", "min": 0.5, "max": 1.0, "step": 0.05,
				"fmt": func(v): return "%d%%" % roundi(v * 100.0), "desc": "Draws the world at fewer pixels for speed; the type stays sharp."})
			r.append({"kind": "choice", "key": "video/filter", "label": "Filter", "options": FILTER_NAMES,
				"desc": "An old screen over the game: PS2, PS1, VHS, CRT or Pocket. F8 cycles them in a run."})
			r.append({"kind": "choice", "key": "video/fps", "label": "FPS counter", "options": FPS_NAMES,
				"desc": "Top right in a run. Frame time adds the ms a frame; Detailed adds the 1% low, the quality, the 3D scale and the draw calls. F3 steps through them."})
			return r
		3:
			# (owner 2026-11-30: "make the video settings more modular": each look and its cost on its own)
			var g := []
			g.append({"kind": "choice", "key": "video/aa", "label": "Anti-aliasing", "options": AA_NAMES,
				"desc": "Smooth edges. MSAA 4x is the sharpest and the dearest; From quality follows the Quality setting."})
			g.append({"kind": "choice", "key": "video/far_detail", "label": "Distance detail", "options": FAR_NAMES,
				"desc": "Full keeps far textures sharp and far shapes at their full detail, for a little speed."})
			if not web:
				g.append({"kind": "choice", "key": "video/retina", "label": "Retina pixels", "options": RETINA_NAMES,
					"desc": "On a Retina screen: Full draws every pixel, Half draws the world at a quarter of them (much faster, softer). Auto: full on High."})
			g.append({"kind": "choice", "key": "video/shadows", "label": "Shadows", "options": SHADOW_NAMES,
				"desc": "The moon's shadows. Low keeps them near you."})
			g.append({"kind": "choice", "key": "video/haze", "label": "Lamp haze", "options": HAZE_NAMES,
				"desc": "Every lamp's light in the night air, near and far. The dearest effect on a big screen: Low lights it with 16 lamps."})
			g.append({"kind": "toggle", "key": "video/glow", "label": "Glow", "desc": "The bloom round bright lights."})
			g.append({"kind": "toggle", "key": "video/post", "label": "Outlines and grade", "desc": "The ink lines on edges and the colour grade. Off: the raw render."})
			g.append({"kind": "toggle", "key": "video/ambience", "label": "City life", "desc": "Dust, birds, steam and cables round the city."})
			return g
		_:
			var r := []
			r.append({"kind": "toggle", "key": "video/ghost_mine", "label": "Your best ghost", "desc": "Race the silhouette of your best run on this level. It never touches you."})
			r.append({"kind": "toggle", "key": "video/ghosts", "label": "World record ghost", "desc": "Race the silhouette of the level's #1. It never touches you."})
			r.append({"kind": "toggle", "key": "video/weather", "label": "Weather", "desc": "Rain, snow and fog in the cities. Off: every city is clear."})
			r.append({"kind": "toggle", "key": "video/fx_pools", "label": "Gear floor glow", "desc": "See-through gear floors throw their colour on what's under them."})
			r.append({"kind": "toggle", "key": "video/fx_glare", "label": "Lamp glare", "desc": "A lens star and streak on lamps you look at."})
			r.append({"kind": "toggle", "key": "video/fx_adapt", "label": "Eye adaptation", "desc": "Brightness eases to where you are: up in dark alleys, down under lamps."})
			r.append({"kind": "look", "key": "video/look", "label": "World look", "desc": ""})
			return r


# ======================================================================================
# Drawing
# ======================================================================================

func build() -> void:
	m._clear_root()
	m._fl_settings(page)
	_rows = _defs()
	_back_x.clear()
	sel = clampi(sel, 0, _rows.size() - 1)
	# the head, and the pages as big words down the strip
	var back_to := "Esc back to pause" if m.mode == Menu.Mode.PAUSE else ("Esc back to the results" if m.mode == Menu.Mode.RESULTS else "Esc back")
	m._fl_head("Settings", back_to, [], "", func(_id): pass)
	for i in PAGES.size():
		var on := i == page
		var t := m._lab(PAGES[i], Fonts.ui(700), 30, Menu.INK if on else m._inkc(0.4), Vector2(41, 110 + i * 50))
		t.mouse_filter = Control.MOUSE_FILTER_STOP
		t.mouse_default_cursor_shape = Control.CURSOR_POINTING_HAND
		t.gui_input.connect(_tab_hit.bind(i))
	m._lab(Pad.prompt("Q / E") + "  page", Fonts.mono(500), 9, m._inkc(0.6), Vector2(43, 110 + PAGES.size() * 50 + 8))
	var y := 104.0
	if page == 0:
		var pad := Pad.using_pad
		_head("Look" if pad else "Mouse", L, y, LW)
		y += 28.0
		for i in 2:
			y = _row(i, L, y, LW)
		y += 26.0
		_head("Also", L, y, LW)
		y += 28.0
		var also := [["Move", "Left stick"], ["Look", "Right stick"], ["Pause", "Start"], ["Menus", "D-pad, A, B"], ["Turn the menu", "LB / RB"]] if pad \
			else [["Pause", "Esc"], ["Shift gear", "Mouse wheel"], ["Turn the menu", "Q / E"]] + ([["Cycle the look", "F7"]] if Level.dev_keys() else [])
		for k in also:
			m._lab(k[0], Fonts.ui(500), 12, Menu.SOFT, Vector2(L, y + 9))
			m._lab(k[1], Fonts.ui(500), 13, Menu.BONE, Vector2(L + LW, y + 8), 1.0)
			m._rule(L, y + 32, LW)
			y += 32.0
		var ky := 104.0
		_head("Controller" if pad else "Keys", RX, ky, RW)
		ky += 28.0
		for i in range(2, _rows.size()):
			ky = _row(i, RX, ky, RW, 33.0)
		_desc(L, y + 22.0, LW)
	else:
		_head("Levels" if page == 1 else "Display" if page == 2 else "Speed and look" if page == 3 else "In the cities", L, y, VX - L)
		y += 28.0
		for i in _rows.size():
			y = _row(i, L, y, VX - L)
		_desc(L, y + 22.0, VX - L)
	m._footer("W / S · Browse      A / D · Adjust      Q / E · Page      Enter · Select      Esc · Back")
	m._retone_tree()  # (its rails and boxes in ink now, not a frame later)


func _head(t: String, x: float, y: float, w: float) -> void:
	m._lab(t, Fonts.ui(600), 10, Menu.SOFT, Vector2(x, y))
	m._rule(x, y + 24, w)


## One row: label left, value right, a hairline under it. Returns the next row's y.
func _row(i: int, x: float, y: float, w: float, h := 44.0) -> float:
	var r: Dictionary = _rows[i]
	var on := i == sel
	var ly := y + (h - 22.0) * 0.5
	if on:
		var dash := ColorRect.new()
		dash.color = Color.WHITE
		dash.position = Vector2(x, ly + 11)
		dash.size = Vector2(16, 1)
		dash.mouse_filter = Control.MOUSE_FILTER_IGNORE
		m._root.add_child(dash)
	var lab := m._lab(r["label"], Fonts.ui(600 if on else 500), 15, Color.WHITE if on else Menu.SOFT, Vector2(x + 26, ly + 2))
	if on:
		m._slide_in(lab)
	var vx := x + w
	match String(r["kind"]):
		"slider":
			var v := float(Settings.get_value(r["key"]))
			var f := inverse_lerp(float(r["min"]), float(r["max"]), v)
			var rx := vx - 52.0 - RAIL_W
			var rail := ColorRect.new()
			rail.color = Color(1, 1, 1, 0.18)
			rail.position = Vector2(rx, ly + 11)
			rail.size = Vector2(RAIL_W, 1)
			rail.mouse_filter = Control.MOUSE_FILTER_IGNORE
			m._root.add_child(rail)
			var fill := ColorRect.new()
			fill.color = Color.WHITE if on else Menu.SOFT
			fill.position = Vector2(rx, ly + 10)
			fill.size = Vector2(RAIL_W * f, 3 if on else 2)
			fill.mouse_filter = Control.MOUSE_FILTER_IGNORE
			m._root.add_child(fill)
			var needle := ColorRect.new()
			needle.color = Color.WHITE
			needle.position = Vector2(rx + RAIL_W * f - 1, ly + 4)
			needle.size = Vector2(2, 15)
			needle.mouse_filter = Control.MOUSE_FILTER_IGNORE
			m._root.add_child(needle)
			# A tick at the default.
			var dv := float(Settings.DEFAULTS.get(r["key"], v))
			var df := inverse_lerp(float(r["min"]), float(r["max"]), dv)
			var tick := ColorRect.new()
			tick.color = Color(1, 1, 1, 0.35)
			tick.position = Vector2(rx + RAIL_W * df, ly + 14)
			tick.size = Vector2(1, 4)
			tick.mouse_filter = Control.MOUSE_FILTER_IGNORE
			m._root.add_child(tick)
			m._lab((r["fmt"] as Callable).call(v), Fonts.ui(500), 14, Color.WHITE if on else Menu.SOFT, Vector2(vx, ly + 2), 1.0)
		"toggle":
			var v := bool(Settings.get_value(r["key"]))
			var t := m._lab("On" if v else "Off", Fonts.ui(500), 14, Color.WHITE if on or v else Menu.SOFT, Vector2(vx, ly + 2), 1.0)
			var box := ColorRect.new() if v else null
			var bx := vx - t.get_minimum_size().x - 18.0
			if v:
				box.color = Color.WHITE
				box.position = Vector2(bx, ly + 6)
				box.size = Vector2(9, 9)
				box.mouse_filter = Control.MOUSE_FILTER_IGNORE
				m._root.add_child(box)
			else:
				var rr := ReferenceRect.new()
				rr.editor_only = false
				rr.border_color = Menu.CONCRETE
				rr.border_width = 1.0
				rr.position = Vector2(bx, ly + 6)
				rr.size = Vector2(9, 9)
				rr.mouse_filter = Control.MOUSE_FILTER_IGNORE
				m._root.add_child(rr)
		"choice":
			var cv := String(Settings.get_value(r["key"]))
			var ct := m._lab(String(r["options"].get(cv, cv)), Fonts.ui(500), 14, Color.WHITE if on else Menu.SOFT, Vector2(vx - 16, ly + 2), 1.0)
			m._lab("‹", Fonts.ui(400), 14, Menu.SOFT if on else Menu.DIM, Vector2(vx - 30 - ct.get_minimum_size().x, ly + 2), 1.0)
			_back_x[i] = Vector2(vx - 44 - ct.get_minimum_size().x, vx - 16 - ct.get_minimum_size().x * 0.5)
			m._lab("›", Fonts.ui(400), 14, Menu.SOFT if on else Menu.DIM, Vector2(vx, ly + 2), 1.0)
		"look":
			var n := Settings.look()
			var t := m._lab(LOOK_NAMES.get(n, n), Fonts.ui(500), 14, Color.WHITE if on else Menu.SOFT, Vector2(vx - 16, ly + 2), 1.0)
			m._lab("‹", Fonts.ui(400), 14, Menu.SOFT if on else Menu.DIM, Vector2(vx - 30 - t.get_minimum_size().x, ly + 2), 1.0)
			_back_x[i] = Vector2(vx - 44 - t.get_minimum_size().x, vx - 16 - t.get_minimum_size().x * 0.5)
			m._lab("›", Fonts.ui(400), 14, Menu.SOFT if on else Menu.DIM, Vector2(vx, ly + 2), 1.0)
		"key", "pad":
			var waiting: bool = _binding == String(r["key"])
			var txt: String
			if r["kind"] == "pad":
				txt = "Press a button" if waiting else Pad.button_name(Settings.pad_for(r["key"]))
			else:
				txt = "Press a key" if waiting else Settings.keys_text(r["key"])
			var k := m._lab(txt, Fonts.ui(500), 13, Color.WHITE, Vector2(vx - 5, ly + 3), 1.0)
			var box := ReferenceRect.new()
			box.editor_only = false
			box.border_color = Color.WHITE if (on or waiting) else Color(1, 1, 1, 0.3)
			box.border_width = 1.0
			box.position = Vector2(vx - k.get_minimum_size().x - 10, ly + 1)
			box.size = Vector2(k.get_minimum_size().x + 10, k.get_minimum_size().y + 3)
			box.mouse_filter = Control.MOUSE_FILTER_IGNORE
			m._root.add_child(box)
			if waiting:
				var acc := ColorRect.new()
				acc.color = Tuning.band_color(1)
				acc.position = Vector2(vx - k.get_minimum_size().x - 10, ly + k.get_minimum_size().y + 6)
				acc.size = Vector2(k.get_minimum_size().x + 10, 2)
				acc.mouse_filter = Control.MOUSE_FILTER_IGNORE
				m._root.add_child(acc)
		"action":
			m._lab(Pad.prompt("Enter"), Fonts.mono(500), 10, Menu.SOFT if on else Menu.DIM, Vector2(vx, ly + 5), 1.0)
	m._rule(x, y + h, w)
	var hit := Control.new()
	hit.position = Vector2(x, y)
	hit.size = Vector2(w, h)
	hit.mouse_filter = Control.MOUSE_FILTER_STOP
	hit.gui_input.connect(_row_hit.bind(i, x, x + w - 52.0 - RAIL_W))
	m._root.add_child(hit)
	return y + h


## The note on the selected row, with a sample of the look on the look row.
func _desc(x: float, y: float, w: float) -> void:
	if _rows.is_empty():
		return
	var r: Dictionary = _rows[sel]
	var text: String = r.get("desc", "")
	if r["kind"] == "look":
		text = LOOK_LINES.get(Settings.look(), "")
		var bx := x
		# The four bands as they read over this look: the only loud colour in a frame.
		for k in 4:
			var bar := ColorRect.new()
			bar.color = Tuning.band_color(k)
			bar.position = Vector2(bx, y + 44)
			bar.size = Vector2(24, 2)
			m._root.add_child(bar)
			bx += 30.0
		if m.level and m.mode == Menu.Mode.TITLE:
			text += " The city behind the menu shows it."
		elif m.level:
			text += " The frozen frame behind shows it."
	if _note != "":
		text = _note
	var l := m._lab(text, Fonts.ui(400), 12, Menu.SOFT, Vector2(x, y))
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = w
	l.size.x = w


# ======================================================================================
# Input
# ======================================================================================

func _tick() -> void:
	if m._click.stream:
		m._click.play()


func input(e: InputEvent) -> void:
	if _binding != "" and Pad.capture.is_valid():
		# (waiting on a controller button: Esc on the keyboard cancels too)
		if e is InputEventKey and e.pressed and (e as InputEventKey).physical_keycode == KEY_ESCAPE:
			Pad.capture = Callable()
			_binding = ""
			_note = ""
			build()
		return
	if _binding != "":
		if e is InputEventKey and e.pressed and not e.echo:
			var code := Settings._code(e as InputEventKey)
			if code == KEY_ESCAPE:
				_note = ""
			elif Settings.reserved(code):
				_note = "%s belongs to the menus. Pick another key." % Settings.key_name(code)
				build()
				return
			else:
				Settings.bind(_binding, code)
				_note = ""
			_binding = ""
			_tick()
			build()
		return
	if e is InputEventMouseButton and not e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		_drag = -1
		return
	if not (e is InputEventKey and e.pressed):
		return
	var k := (e as InputEventKey).physical_keycode
	if e.echo and not k in [KEY_A, KEY_D, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_S, KEY_UP, KEY_DOWN]:
		return
	_note = ""
	if k in [KEY_W, KEY_UP]:
		sel = wrapi(sel - 1, 0, _rows.size())
		build()
	elif k in [KEY_S, KEY_DOWN]:
		sel = wrapi(sel + 1, 0, _rows.size())
		build()
	elif k in [KEY_A, KEY_LEFT]:
		_adjust(-1)
	elif k in [KEY_D, KEY_RIGHT]:
		_adjust(1)
	elif k in [KEY_Q, KEY_E, KEY_TAB]:
		set_page(wrapi(page + (-1 if k == KEY_Q else 1), 0, PAGES.size()))
	elif k in [KEY_ENTER, KEY_KP_ENTER, KEY_SPACE]:
		_activate()
	elif k == KEY_ESCAPE:
		back.call()


func set_page(p: int) -> void:
	if p == page:
		return
	page = p
	sel = 0
	_tick()
	build()


func _adjust(dir: int) -> void:
	var r: Dictionary = _rows[sel]
	match String(r["kind"]):
		"slider":
			Settings.set_value(r["key"], float(Settings.get_value(r["key"])) + float(r["step"]) * dir)
		"toggle":
			Settings.set_value(r["key"], not bool(Settings.get_value(r["key"])))
		"choice":
			var opts: Array = r["options"].keys()
			var ci := opts.find(String(Settings.get_value(r["key"])))
			Settings.set_value(r["key"], opts[wrapi(ci + dir, 0, opts.size())])
		"look":
			var i := Looks.ORDER.find(Settings.look())
			Settings.set_look(Looks.ORDER[wrapi(i + dir, 0, Looks.ORDER.size())], m.level)
		_:
			return
	_tick()
	build()


func _activate() -> void:
	var r: Dictionary = _rows[sel]
	match String(r["kind"]):
		"toggle", "look", "choice":
			_adjust(1)
		"key":
			_binding = r["key"]
			_note = "Press the new key for %s. Esc cancels." % String(r["label"]).to_lower()
			_tick()
			build()
		"pad":
			_binding = r["key"]
			_note = "Press the new button for %s. Start cancels." % String(r["label"]).to_lower()
			Pad.capture = _pad_pressed
			_tick()
			build()
		"action":
			if r["key"] == "reset_pad":
				Settings.reset_pad()
				_note = "Buttons reset."
			else:
				Settings.reset_keys()
				_note = "Keys reset."
			_tick()
			build()


## The button pressed while a controller row waits (Pad.capture).
func _pad_pressed(b: int) -> void:
	if _binding == "":
		return
	if b == JOY_BUTTON_START:
		_note = ""
	elif Settings.pad_reserved(b):
		_note = "%s belongs to the menus. Pick another button." % Pad.button_name(b)
		Pad.capture = _pad_pressed
		build()
		return
	else:
		Settings.bind_pad(_binding, b)
		_note = ""
	_binding = ""
	_tick()
	build()


func _tab_hit(e: InputEvent, i: int) -> void:
	if e is InputEventMouseButton and e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		set_page(i)


func _row_hit(e: InputEvent, i: int, row_x: float, rail_x: float) -> void:
	if _binding != "":
		return
	if e is InputEventMouseButton and not e.pressed and e.button_index == MOUSE_BUTTON_LEFT:
		_drag = -1
	elif e is InputEventMouseMotion:
		if _drag == i:
			_slide_to(i, row_x, rail_x, e)
		elif sel != i and _drag < 0:
			sel = i
			build.call_deferred()
	elif e is InputEventMouseButton and e.pressed:
		match e.button_index:
			MOUSE_BUTTON_LEFT:
				sel = i
				var r: Dictionary = _rows[i]
				if r["kind"] == "slider":
					_drag = i
					_slide_to(i, row_x, rail_x, e)
				elif _back_x.has(i) and _in_back(i, row_x + (e as InputEventMouse).position.x):
					# (choices: the left arrow and the left half of the value step back, the rest forward)
					_adjust.call_deferred(-1)
				else:
					_activate.call_deferred()
			MOUSE_BUTTON_WHEEL_UP:
				sel = i
				_adjust.call_deferred(1)
			MOUSE_BUTTON_WHEEL_DOWN:
				sel = i
				_adjust.call_deferred(-1)


func _in_back(i: int, px: float) -> bool:
	var b: Vector2 = _back_x[i]
	return px >= b.x and px < b.y


## Set a slider from the pointer's x on its rail (`e` is in the row's hit area, left edge row_x).
func _slide_to(i: int, row_x: float, rail_x: float, e: InputEvent) -> void:
	var r: Dictionary = _rows[i]
	var f := clampf((row_x + (e as InputEventMouse).position.x - rail_x) / RAIL_W, 0.0, 1.0)
	var v := lerpf(float(r["min"]), float(r["max"]), f)
	var before := float(Settings.get_value(r["key"]))
	Settings.set_value(r["key"], v)
	if absf(float(Settings.get_value(r["key"])) - before) > 0.0001:
		build.call_deferred()
