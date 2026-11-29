class_name MapEditorUI
extends CanvasLayer
## The map editor's panels: a top bar (maps, save, play, grid, the gear new blocks go in), the
## palette on the left (the stuff we make for each level; click one, click the world), the
## inspector on the right (every field of the selected piece, or the map's own settings), a
## status line, and the help (H).

const INK := Color(0.045, 0.047, 0.055, 0.94)
const LINE := Color(1, 1, 1, 0.08)
const BONE := Color("#e6e4de")
const SOFT := Color(0.62, 0.64, 0.68)
const ACCENT := Color("#ffd21f")

var editor: MapEditor
var _root: Control
var _title: Label
var _status: Label
var _status_t := 0.0
var _maps: OptionButton
var _band: OptionButton
var _grid: Label
var _items: ItemList
var _cat := "Blocks"
var _insp: VBoxContainer
var _help: PanelContainer
var _play_note: Label
var _theme: Theme
var _palette := {}


func _ready() -> void:
	layer = 20
	process_mode = Node.PROCESS_MODE_ALWAYS
	_palette = _make_palette()
	_theme = _make_theme()
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.theme = _theme
	add_child(_root)
	_build_top()
	_build_palette()
	_build_inspector()
	_status = Label.new()
	_status.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	_status.offset_top = -30
	_status.offset_left = 250
	_status.offset_right = -310
	_status.add_theme_color_override("font_color", BONE)
	_status.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_status)
	_build_help()
	_play_note = Label.new()
	_play_note.text = "PLAYTEST  ·  F5 back to the editor  ·  R restart"
	_play_note.position = Vector2(16, 120)
	_play_note.add_theme_color_override("font_color", Color(1, 1, 1, 0.7))
	_play_note.visible = false
	add_child(_play_note)


func _process(dt: float) -> void:
	if _status_t > 0.0:
		_status_t -= dt
		if _status_t <= 0.0:
			_status.text = ""


func status(text: String, secs := 3.5) -> void:
	if _status:
		_status.text = text
		_status_t = secs


func typing() -> bool:
	var f := _root.get_viewport().gui_get_focus_owner()
	return f is LineEdit or f is TextEdit


func set_playing(on: bool) -> void:
	_root.visible = not on
	_play_note.visible = on


func toggle_help() -> void:
	_help.visible = not _help.visible


# ================================================================================================
# Panels
# ================================================================================================

func _panel(rect_left: float, rect_top: float, w: float, h: float, anchors := Control.PRESET_TOP_LEFT) -> PanelContainer:
	var p := PanelContainer.new()
	p.set_anchors_preset(anchors)
	if anchors == Control.PRESET_TOP_LEFT:
		p.position = Vector2(rect_left, rect_top)
		p.size = Vector2(w, h)
	p.mouse_filter = Control.MOUSE_FILTER_STOP
	_root.add_child(p)
	return p


func _build_top() -> void:
	var bar := _panel(0, 0, 10, 40, Control.PRESET_TOP_WIDE)
	bar.offset_top = 0
	bar.offset_bottom = 40
	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 8)
	bar.add_child(h)
	_title = Label.new()
	_title.custom_minimum_size.x = 170
	_title.add_theme_font_override("font", Fonts.ui(800))
	h.add_child(_title)
	_maps = OptionButton.new()
	_maps.custom_minimum_size.x = 150
	_maps.item_selected.connect(func(i):
		var nm := _maps.get_item_text(i)
		if nm != editor.map_name:
			editor.open_map(nm))
	h.add_child(_maps)
	_button(h, "New", _new_map)
	_button(h, "Save", func(): editor.save())
	_sep(h)
	_button(h, "▶ Play here  F5", func(): editor.play(true))
	_button(h, "Play from spawn", func(): editor.play(false))
	_sep(h)
	var bl := Label.new()
	bl.text = "New blocks in"
	bl.add_theme_color_override("font_color", SOFT)
	h.add_child(bl)
	_band = OptionButton.new()
	for b in MapData.BANDS:
		_band.add_item(b)
	_band.item_selected.connect(func(i): editor.place_band = i - 1)
	h.add_child(_band)
	_grid = Label.new()
	_grid.add_theme_color_override("font_color", SOFT)
	h.add_child(_grid)
	_sep(h)
	_button(h, "Undo", func(): editor.undo())
	_button(h, "Redo", func(): editor.redo())
	_button(h, "Help  H", toggle_help)


func _build_palette() -> void:
	var p := _panel(0, 40, 240, 10, Control.PRESET_LEFT_WIDE)
	p.offset_top = 40
	p.offset_right = 240
	p.offset_bottom = -32
	var v := VBoxContainer.new()
	p.add_child(v)
	var head := Label.new()
	head.text = "STUFF"
	head.add_theme_font_override("font", Fonts.ui(800))
	head.add_theme_color_override("font_color", SOFT)
	v.add_child(head)
	var flow := HFlowContainer.new()
	v.add_child(flow)
	for cat in _palette:
		var b := Button.new()
		b.text = cat
		b.toggle_mode = true
		b.button_pressed = cat == _cat
		b.pressed.connect(func(): _show_cat(cat))
		flow.add_child(b)
	_items = ItemList.new()
	_items.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_items.item_clicked.connect(func(i, _at, _btn):
		var preset: Dictionary = _palette[_cat][i]
		editor.start_placing(preset))
	v.add_child(_items)
	var tip := Label.new()
	tip.text = "Click one, then click the world.\nShift: keep placing."
	tip.add_theme_color_override("font_color", SOFT)
	tip.add_theme_font_size_override("font_size", 11)
	v.add_child(tip)
	_show_cat(_cat)


func _show_cat(cat: String) -> void:
	_cat = cat
	_items.clear()
	for preset in _palette[cat]:
		_items.add_item(String(preset["label"]))
	var flow := _items.get_parent().get_child(1)
	for b in flow.get_children():
		(b as Button).button_pressed = (b as Button).text == cat


func _build_inspector() -> void:
	var p := _panel(0, 40, 300, 10, Control.PRESET_RIGHT_WIDE)
	p.offset_left = -300
	p.offset_top = 40
	p.offset_bottom = -32
	var sc := ScrollContainer.new()
	sc.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	p.add_child(sc)
	_insp = VBoxContainer.new()
	_insp.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_insp.add_theme_constant_override("separation", 6)
	sc.add_child(_insp)


func _build_help() -> void:
	_help = PanelContainer.new()
	_help.set_anchors_preset(Control.PRESET_CENTER)
	_help.offset_left = -330
	_help.offset_top = -250
	_help.offset_right = 330
	_help.offset_bottom = 250
	_help.visible = false
	_root.add_child(_help)
	var l := Label.new()
	l.text = """MAP EDITOR

Look: hold right mouse.  Fly: WASD, Q/E down/up, Shift faster, wheel: fly speed.
Place: click something under STUFF, then click the world (Shift keeps placing).
Select: click a piece.  Drag the arrows to move it, the yellow cubes to resize it,
white dots to move track and pipe points (Shift: up/down).
Del: delete.  Ctrl+D: duplicate.  R / Shift+R: turn 90 / 15 degrees.  F: go to it.
Arrows, PgUp/PgDn: nudge by the grid.  G: grid size.  [ ]: work height (the grid).
1-4: look at one gear (others faint).  0: all gears.
Ctrl+Z / Ctrl+Y: undo / redo.  Ctrl+S: save.
F5: play from where you're looking.  Shift+F5: from the spawn.  F5 again: back.

Carves cut rooms and tunnels out of solid rock: a map with any carve is sealed rock.
Blocks: Common is solid in every gear; a gear's blocks only in that gear.
Trains: a line runs from its first point; it only hits you in its licence gear
(Any = every gear). Branches + switch map = a gear-set switch.
Triggers: a story line is a hint named after its line in the story file; a
tutorial card is a hint named tip_<id> (data/tips.json).

Maps are data/maps/<name>.json. Claude edits the same file; the editor reloads it."""
	l.add_theme_color_override("font_color", BONE)
	_help.add_child(l)


# ================================================================================================
# Refresh
# ================================================================================================

func refresh_title() -> void:
	if _title:
		_title.text = editor.map_name + (" •" if editor.dirty else "")
		_grid.text = "Grid %s m  ·  height %.1f" % [str(editor.grid()), editor.work_y]


func refresh() -> void:
	refresh_title()
	_refresh_maps()
	for c in _insp.get_children():
		c.queue_free()
	var p := editor.selected_piece()
	if p.is_empty():
		_map_settings()
	else:
		_piece_fields(p)


func _refresh_maps() -> void:
	var names := await editor.io.list_maps()
	if not names.has(editor.map_name):
		names.append(editor.map_name)
	_maps.clear()
	for i in names.size():
		_maps.add_item(names[i])
		if names[i] == editor.map_name:
			_maps.select(i)


func _new_map() -> void:
	var dlg := AcceptDialog.new()
	dlg.title = "New map"
	var le := LineEdit.new()
	le.placeholder_text = "name (letters, digits, - and _)"
	dlg.add_child(le)
	dlg.confirmed.connect(func():
		var nm := le.text.strip_edges().to_lower().replace(" ", "_")
		if nm != "":
			editor.open_map(nm)
		dlg.queue_free())
	_root.add_child(dlg)
	dlg.popup_centered(Vector2i(360, 120))
	le.grab_focus()


func _map_settings() -> void:
	var m := editor.map
	_head("MAP")
	_text_field("name", String(m.get("name", "")), func(v):
		var nm := String(v).strip_edges().to_lower().replace(" ", "_")
		if nm != "" and nm != editor.map_name:
			editor.map_name = nm
			editor.map["name"] = nm
			editor.dirty = true
			refresh_title())
	_enum_field("look", MapData.LOOKS, MapData.LOOKS.find(String(m.get("look", "sublevel"))), func(i):
		m["look"] = MapData.LOOKS[i]
		editor.dirty = true)
	_text_field("story", String(m.get("story", "")), func(v):
		m["story"] = String(v)
		editor.dirty = true)
	var auto_kill := not m.has("kill_y") or m["kill_y"] == null
	_bool_field("fall death: auto", auto_kill, func(on):
		if on:
			m.erase("kill_y")
		else:
			m["kill_y"] = MapData.lowest(m) - 18.0
		editor.dirty = true
		refresh())
	if not auto_kill:
		_float_field("fall death y", float(m["kill_y"]), func(v):
			m["kill_y"] = v
			editor.dirty = true)
	_head("SPAWN")
	var sp: Dictionary = m.get("spawn", {})
	_vec_field("pos", MapData.v3(sp.get("pos", [0, 0, 0])), func(v):
		sp["pos"] = MapData.arr(v)
		m["spawn"] = sp
		editor.dirty = true)
	_float_field("facing", float(sp.get("yaw", 0.0)), func(v):
		sp["yaw"] = v
		m["spawn"] = sp
		editor.dirty = true)
	_button(_insp, "Spawn where I'm looking from", func(): editor.set_spawn_here())
	_head("PIECES")
	var counts := {}
	for p in m.get("pieces", []):
		counts[String(p.get("kind", ""))] = counts.get(String(p.get("kind", "")), 0) + 1
	var l := Label.new()
	l.text = ", ".join(counts.keys().map(func(k): return "%d %s" % [counts[k], k])) if not counts.is_empty() else "none yet"
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.add_theme_color_override("font_color", SOFT)
	_insp.add_child(l)


func _piece_fields(p: Dictionary) -> void:
	var kind := String(p.get("kind", ""))
	_head("%s  %s" % [kind.to_upper(), String(p.get("id", ""))])
	var row := HBoxContainer.new()
	_insp.add_child(row)
	_button(row, "Duplicate", func(): editor.duplicate_selected())
	_button(row, "Delete", func(): editor.delete_selected())
	_vec_field("position", MapData.v3(p.get("pos")), func(v): _put(p, "pos", MapData.arr(v)))
	match kind:
		"block":
			_vec_field("size", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v.max(Vector3.ONE * 0.05))))
			_vec_field("turn", MapData.v3(MapData.get_v(p, "rot")), func(v): _put(p, "rot", MapData.arr(v)))
			_enum_field("gear", MapData.BANDS, int(MapData.get_v(p, "band", -1)) + 1, func(i): _put(p, "band", i - 1))
			_enum_field("surface", MapData.SURFACES, MapData.SURFACES.find(String(MapData.get_v(p, "surface", "concrete"))), func(i): _put(p, "surface", MapData.SURFACES[i]))
		"carve":
			_vec_field("size", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v.max(Vector3.ONE * 0.5))))
			_vec_field("turn", MapData.v3(MapData.get_v(p, "rot")), func(v): _put(p, "rot", MapData.arr(v)))
			_note("A room cut out of solid rock. Turn x for a sloped tunnel.")
		"prop":
			var names := MapData.prop_names()
			_enum_field("prop", Array(names), names.find(String(MapData.get_v(p, "prop", "container"))), func(i): _put(p, "prop", names[i]))
			_vec_field("turn", MapData.v3(MapData.get_v(p, "rot")), func(v): _put(p, "rot", MapData.arr(v)))
			_float_field("scale", float(MapData.get_v(p, "scale", 1.0)), func(v): _put(p, "scale", maxf(v, 0.05)))
			_bool_field("solid", bool(MapData.get_v(p, "collide", false)), func(on): _put(p, "collide", on))
		"lamp":
			_vec_field("size", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v)))
			_color_field("colour", MapData.color(MapData.get_v(p, "color")), func(c): _put(p, "color", [c.r, c.g, c.b]))
			_float_field("light (0 = none)", float(MapData.get_v(p, "light", 0.0)), func(v): _put(p, "light", maxf(v, 0.0)))
		"hazard":
			_vec_field("size", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v)))
		"pipe":
			_float_field("radius", float(MapData.get_v(p, "r", 0.15)), func(v): _put(p, "r", maxf(v, 0.02)))
			_color_field("colour", MapData.color(MapData.get_v(p, "color")), func(c): _put(p, "color", [c.r, c.g, c.b]))
			_point_buttons(p, "pts")
		"trigger":
			_enum_field("type", MapData.TRIGGERS, MapData.TRIGGERS.find(String(MapData.get_v(p, "trigger", "checkpoint"))), func(i): _put(p, "trigger", MapData.TRIGGERS[i]))
			_text_field("name / story line", String(MapData.get_v(p, "name", "")), func(v): _put(p, "name", String(v).strip_edges()))
			var tips := _tip_ids()
			if not tips.is_empty():
				var opts := ["(pick a tutorial card)"] + tips
				_enum_field("tutorial card", opts, 0, func(i):
					if i > 0:
						_put(p, "trigger", "hint")
						_put(p, "name", "tip_" + String(opts[i]))
						refresh())
			_vec_field("size", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v)))
			_enum_field("only in gear", MapData.BANDS, int(MapData.get_v(p, "band", -1)) + 1, func(i): _put(p, "band", i - 1))
			var aim = MapData.get_v(p, "aim", null)
			if aim is Array:
				_vec_field("arrow points at", MapData.v3(aim), func(v): _put(p, "aim", MapData.arr(v)))
				_button(_insp, "No arrow", func():
					_put(p, "aim", null)
					refresh())
			else:
				_button(_insp, "Add an arrow (drag its dot)", func():
					_put(p, "aim", MapData.arr(MapData.v3(p.get("pos")) + Vector3(0, 1, -8)))
					refresh())
		"train":
			_enum_field("licence (gear it kills in)", ["Any gear"] + MapData.BANDS.slice(1), int(MapData.get_v(p, "band", -1)) + 1, func(i): _put(p, "band", i - 1))
			_float_field("speed m/s", float(MapData.get_v(p, "speed", 15.0)), func(v): _put(p, "speed", clampf(v, 2.0, 40.0)))
			_float_field("seconds between trains", float(MapData.get_v(p, "period", 10.0)), func(v): _put(p, "period", maxf(v, 2.0)))
			_float_field("timing offset s", float(MapData.get_v(p, "offset", 0.0)), func(v): _put(p, "offset", v))
			_int_field("cars", int(MapData.get_v(p, "cars", 2)), func(v): _put(p, "cars", clampi(v, 1, 8)))
			_float_field("width", float(MapData.get_v(p, "bore", 3.2)), func(v): _put(p, "bore", clampf(v, 2.0, 6.0)))
			_point_buttons(p, "path")
			var brs: Array = p.get("branches", [])
			_head("SWITCH")
			if brs.is_empty():
				_note("No branches: every train runs the line to its end.")
			else:
				var sm: Array = MapData.get_v(p, "switch_map", [0, 0, 1, 1])
				var opts := []
				for b in brs.size():
					opts.append("branch %d" % (b + 1))
				for g in 4:
					var gi := g
					_enum_field("in %s, trains take" % MapData.BANDS[g + 1], opts, clampi(int(sm[gi]) if gi < sm.size() else 0, 0, brs.size() - 1), func(i):
						var m2: Array = MapData.get_v(p, "switch_map", [0, 0, 1, 1]).duplicate()
						while m2.size() < 4:
							m2.append(0)
						m2[gi] = i
						_put(p, "switch_map", m2))
			var row2 := HBoxContainer.new()
			_insp.add_child(row2)
			_button(row2, "Add branch", func():
				var path: Array = p.get("path", [])
				var end := MapData.v3(path[path.size() - 1]) if not path.is_empty() else Vector3.ZERO
				var prev := MapData.v3(path[path.size() - 2]) if path.size() > 1 else end + Vector3(0, 0, 10)
				var dir := (end - prev).normalized()
				var side := dir.cross(Vector3.UP) * (6.0 if brs.size() % 2 == 0 else -6.0)
				var nb: Array = p.get("branches", []).duplicate(true)
				nb.append([MapData.arr(end), MapData.arr(end + dir * 20.0 + side), MapData.arr(end + dir * 60.0 + side)])
				_put(p, "branches", nb)
				refresh())
			if not brs.is_empty():
				_button(row2, "Remove last branch", func():
					var nb: Array = p.get("branches", []).duplicate(true)
					nb.pop_back()
					_put(p, "branches", nb)
					refresh())
			_head("SIGNAL LAMPS")
			var row3 := HBoxContainer.new()
			_insp.add_child(row3)
			_button(row3, "Lamps every 30 m", func():
				_put(p, "signals", _signals_along(p, 30.0))
				refresh())
			_button(row3, "No lamps", func():
				_put(p, "signals", [])
				refresh())
		"water":
			_vec_field("size (y = depth)", MapData.v3(MapData.get_v(p, "size")), func(v): _put(p, "size", MapData.arr(v)))
			_note("Wading slows you to a walk.")
		"shutter":
			_vec_field("turn", MapData.v3(MapData.get_v(p, "rot")), func(v): _put(p, "rot", MapData.arr(v)))
			_float_field("width", float(MapData.get_v(p, "width", 6.0)), func(v): _put(p, "width", maxf(v, 1.0)))
			_float_field("height", float(MapData.get_v(p, "height", 4.5)), func(v): _put(p, "height", maxf(v, 1.0)))
			_note("Alarm shutters are open, and slam shut when you reach a checkpoint named alarm...")
		"depot":
			_vec_field("turn", MapData.v3(MapData.get_v(p, "rot")), func(v): _put(p, "rot", MapData.arr(v)))
			_vec_field("inside", MapData.v3(MapData.get_v(p, "inside")), func(v): _put(p, "inside", MapData.arr(v)))
			_int_field("number", int(MapData.get_v(p, "number", 12)), func(v): _put(p, "number", v))
			_bool_field("barred", bool(MapData.get_v(p, "barred", true)), func(on): _put(p, "barred", on))
			_int_field("rows", int(MapData.get_v(p, "rows", 3)), func(v): _put(p, "rows", clampi(v, 0, 12)))
			_int_field("columns", int(MapData.get_v(p, "cols", 4)), func(v): _put(p, "cols", clampi(v, 0, 12)))


func _put(p: Dictionary, key: String, v) -> void:
	p[key] = v
	editor.piece_changed(p)


func _point_buttons(p: Dictionary, key: String) -> void:
	var row := HBoxContainer.new()
	_insp.add_child(row)
	_button(row, "Add point", func():
		var pts: Array = p.get(key, []).duplicate(true)
		var end := MapData.v3(pts[pts.size() - 1]) if not pts.is_empty() else Vector3.ZERO
		var prev := MapData.v3(pts[pts.size() - 2]) if pts.size() > 1 else end + Vector3(0, 0, 10)
		pts.append(MapData.arr(end + (end - prev).normalized() * 20.0))
		_put(p, key, pts)
		refresh())
	_button(row, "Remove last", func():
		var pts: Array = p.get(key, []).duplicate(true)
		if pts.size() > 2:
			pts.pop_back()
			_put(p, key, pts)
			refresh())
	_note("Drag the white dots to move points (Shift: up/down).")


func _signals_along(p: Dictionary, step: float) -> Array:
	var path: Array = p.get("path", [])
	var out := []
	var bore := float(MapData.get_v(p, "bore", 3.2))
	var acc := step * 0.5
	for i in range(1, path.size()):
		var a := MapData.v3(path[i - 1])
		var b := MapData.v3(path[i])
		var seg := a.distance_to(b)
		var dir := (b - a).normalized()
		var side := dir.cross(Vector3.UP).normalized() * (bore * 0.5 + 0.1)
		while acc < seg:
			out.append(MapData.arr(a + dir * acc + side + Vector3(0, 2.6, 0)))
			acc += step
		acc -= seg
	return out


func _tip_ids() -> Array:
	if not FileAccess.file_exists("res://data/tips.json"):
		return []
	var t = JSON.parse_string(FileAccess.get_file_as_string("res://data/tips.json"))
	if not (t is Dictionary):
		return []
	return t.keys().filter(func(k): return not String(k).begins_with("_"))


# ================================================================================================
# Field widgets
# ================================================================================================

func _head(text: String) -> void:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override("font", Fonts.ui(800))
	l.add_theme_color_override("font_color", ACCENT)
	_insp.add_child(l)


func _note(text: String) -> void:
	var l := Label.new()
	l.text = text
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.add_theme_font_size_override("font_size", 11)
	l.add_theme_color_override("font_color", SOFT)
	_insp.add_child(l)


func _label(text: String) -> void:
	var l := Label.new()
	l.text = text
	l.add_theme_color_override("font_color", SOFT)
	l.add_theme_font_size_override("font_size", 11)
	_insp.add_child(l)


func _spin(v: float, step := 0.05) -> SpinBox:
	var s := SpinBox.new()
	s.min_value = -100000
	s.max_value = 100000
	s.step = step
	s.value = v
	s.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	s.select_all_on_focus = true
	return s


func _vec_field(label: String, v: Vector3, on_change: Callable) -> void:
	_label(label)
	var h := HBoxContainer.new()
	_insp.add_child(h)
	var spins := []
	for i in 3:
		var s := _spin(v[i])
		s.prefix = ["x", "y", "z"][i]
		h.add_child(s)
		spins.append(s)
	for s in spins:
		(s as SpinBox).value_changed.connect(func(_x):
			on_change.call(Vector3(spins[0].value, spins[1].value, spins[2].value)))


func _float_field(label: String, v: float, on_change: Callable) -> void:
	_label(label)
	var s := _spin(v)
	s.value_changed.connect(func(x): on_change.call(x))
	_insp.add_child(s)


func _int_field(label: String, v: int, on_change: Callable) -> void:
	_label(label)
	var s := _spin(v, 1.0)
	s.value_changed.connect(func(x): on_change.call(int(x)))
	_insp.add_child(s)


func _text_field(label: String, v: String, on_change: Callable) -> void:
	_label(label)
	var le := LineEdit.new()
	le.text = v
	le.text_submitted.connect(func(t):
		on_change.call(t)
		le.release_focus())
	le.focus_exited.connect(func(): on_change.call(le.text))
	_insp.add_child(le)


func _enum_field(label: String, opts: Array, sel: int, on_change: Callable) -> void:
	_label(label)
	var o := OptionButton.new()
	for x in opts:
		o.add_item(String(x))
	if sel >= 0 and sel < opts.size():
		o.select(sel)
	o.item_selected.connect(func(i): on_change.call(i))
	_insp.add_child(o)


func _bool_field(label: String, v: bool, on_change: Callable) -> void:
	var c := CheckBox.new()
	c.text = label
	c.button_pressed = v
	c.toggled.connect(func(on): on_change.call(on))
	_insp.add_child(c)


func _color_field(label: String, v: Color, on_change: Callable) -> void:
	_label(label)
	var c := ColorPickerButton.new()
	c.color = v
	c.custom_minimum_size.y = 26
	c.color_changed.connect(func(col): on_change.call(col))
	_insp.add_child(c)


func _button(parent: Node, text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.pressed.connect(cb)
	parent.add_child(b)
	return b


func _sep(parent: Node) -> void:
	var s := VSeparator.new()
	parent.add_child(s)


func _make_theme() -> Theme:
	var t := Theme.new()
	t.default_font = Fonts.ui(500)
	t.default_font_size = 13
	var panel := StyleBoxFlat.new()
	panel.bg_color = INK
	panel.border_color = LINE
	panel.set_border_width_all(1)
	panel.set_content_margin_all(8)
	t.set_stylebox("panel", "PanelContainer", panel)
	var btn := StyleBoxFlat.new()
	btn.bg_color = Color(1, 1, 1, 0.06)
	btn.set_corner_radius_all(3)
	btn.set_content_margin_all(5)
	var hov := btn.duplicate() as StyleBoxFlat
	hov.bg_color = Color(1, 1, 1, 0.14)
	var prs := btn.duplicate() as StyleBoxFlat
	prs.bg_color = Color(ACCENT, 0.35)
	for cls in ["Button", "OptionButton"]:
		t.set_stylebox("normal", cls, btn)
		t.set_stylebox("hover", cls, hov)
		t.set_stylebox("pressed", cls, prs)
		t.set_stylebox("focus", cls, StyleBoxEmpty.new())
		t.set_color("font_color", cls, BONE)
	t.set_color("font_color", "Label", BONE)
	t.set_color("font_color", "CheckBox", BONE)
	t.set_color("font_color", "ItemList", BONE)
	return t


# ================================================================================================
# The palette: the stuff for this level (we brainstorm it, Claude makes it, it shows up here)
# ================================================================================================

func _make_palette() -> Dictionary:
	var pal := {
		"Blocks": [
			_pre("Floor 10 × 10", {"kind": "block", "size": [10, 1, 10]}),
			_pre("Runway 6 × 30", {"kind": "block", "size": [6, 1, 30]}),
			_pre("Wall 10 × 6", {"kind": "block", "size": [10, 6, 1]}),
			_pre("Climb wall (3 m)", {"kind": "block", "size": [8, 3, 1]}),
			_pre("Wall-run wall (long)", {"kind": "block", "size": [1, 8, 26]}),
			_pre("Pillar", {"kind": "block", "size": [1, 8, 1]}),
			_pre("Vault box", {"kind": "block", "size": [4, 0.8, 0.6]}),
			_pre("Step (1.2 m)", {"kind": "block", "size": [4, 1.2, 4]}),
			_pre("Thin plate", {"kind": "block", "size": [4.4, 0.3, 8]}),
			_pre("Slide ramp 12° (into Drift)", {"kind": "block", "size": [6, 1, 35.8], "rot": [-12, 0, 0]}),
			_pre("Hill 17° (into Rush)", {"kind": "block", "size": [12, 1, 57.5], "rot": [-17, 0, 0]}),
			_pre("Ramp up 15°", {"kind": "block", "size": [4, 1, 12], "rot": [15, 0, 0]}),
			_pre("Bench", {"kind": "block", "size": [0.6, 0.5, 2.2]}),
			_pre("Kiosk", {"kind": "block", "size": [4, 2.4, 5]}),
		],
		"Rooms": [
			_pre("Room 16 × 30", {"kind": "carve", "size": [16, 7, 30]}),
			_pre("Hall 32 × 60", {"kind": "carve", "size": [32, 12, 60]}),
			_pre("Tunnel 6 wide", {"kind": "carve", "size": [6, 6, 40]}),
			_pre("Train bore", {"kind": "carve", "size": [4.4, 5.5, 60]}),
			_pre("Track trench (1.2 m down)", {"kind": "carve", "size": [4.4, 2.0, 60]}, -1.2),
			_pre("Pit (2 m down)", {"kind": "carve", "size": [4.4, 2.5, 8]}, -2.0),
			_pre("Alcove", {"kind": "carve", "size": [3, 3.2, 5]}),
			_pre("Doorway", {"kind": "carve", "size": [3, 4, 4]}),
			_pre("Slide tunnel 12°", {"kind": "carve", "size": [10, 8, 36], "rot": [-12, 0, 0]}),
		],
		"Trains": [
			_pre("Line: any gear", {"kind": "train", "band": -1}),
			_pre("Line: Still licence", {"kind": "train", "band": 0}),
			_pre("Line: Drift licence", {"kind": "train", "band": 1}),
			_pre("Line: Rush licence", {"kind": "train", "band": 2}),
			_pre("Switched line (2 ways)", {"kind": "train", "band": -1, "path": [[0, 0, 0], [0, 0, -40]],
				"branches": [[[0, 0, -40], [-6, 0, -60], [-6, 0, -140]], [[0, 0, -40], [6, 0, -60], [6, 0, -140]]], "switch_map": [0, 1, 1, 1]}),
		],
		"Props": [],
		"Lights": [
			_pre("Ceiling lamp", {"kind": "lamp", "size": [2.4, 0.08, 0.5], "color": [0.75, 0.85, 1.0], "light": 1.8}),
			_pre("Warm lamp", {"kind": "lamp", "size": [2.4, 0.08, 0.5], "color": [1.0, 0.74, 0.46], "light": 1.8}),
			_pre("Red lamp", {"kind": "lamp", "size": [0.5, 0.12, 0.3], "color": [1.0, 0.15, 0.15], "light": 1.4}),
			_pre("Glow strip (no light)", {"kind": "lamp", "size": [4.0, 0.06, 0.2], "color": [0.75, 0.85, 1.0], "light": 0.0}),
		],
		"Triggers": [
			_pre("Checkpoint", {"kind": "trigger", "trigger": "checkpoint", "size": [8, 3, 3]}),
			_pre("Goal", {"kind": "trigger", "trigger": "goal", "size": [10, 6, 2]}),
			_pre("Story line", {"kind": "trigger", "trigger": "hint", "name": "line_1", "size": [10, 4, 2]}),
			_pre("Tutorial card", {"kind": "trigger", "trigger": "hint", "name": "tip_jump", "size": [8, 4, 1.2]}),
			_pre("Secret (Redline)", {"kind": "trigger", "trigger": "secret", "size": [3, 3, 3]}),
			_pre("Start line (timer)", {"kind": "trigger", "trigger": "start", "size": [6, 5, 1]}),
		],
		"Dressing": [
			_pre("Hazard stripe", {"kind": "hazard", "size": [6, 0.06, 0.4]}),
			_pre("Pipe run", {"kind": "pipe"}),
			_pre("Depot (still Pacers)", {"kind": "depot"}),
			_pre("Water (slows you)", {"kind": "water", "size": [6, 0.6, 20]}),
			_pre("Alarm shutter", {"kind": "shutter", "role": "alarm"}),
		],
	}
	for n in MapData.prop_names():
		pal["Props"].append(_pre(n.replace("_", " ").capitalize(), {"kind": "prop", "prop": n, "collide": n in ["container", "hvac_unit", "generator", "workbench", "relay_cabinet", "turnstile", "barrier", "subway_car"]}))
	return pal


func _pre(label: String, piece: Dictionary, drop := 0.0) -> Dictionary:
	return {"label": label, "piece": piece, "drop": drop}
