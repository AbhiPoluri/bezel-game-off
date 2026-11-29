extends Node
## The Locker's grid scrolls with the mouse (owner 2026-11-24: "let me scroll through the locker
## catalogue"): the wheel over the grid moves it a row a notch without changing the pick, it stops at
## the ends, a click picks without moving it, and the keys bring the pick back into view.
##   godot --path . --resolution 1280x720 res://tests/test_main.tscn -- --test=locker_scroll  (windowed: headless gets no GUI mouse)

var t := T.new("locker_scroll")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _shown(m: Menu) -> Array:
	return m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text) \
		.filter(func(x): return Cosmetics.ITEMS.values().any(func(it): return String(it["name"]) == x))


var _m: Menu


func _wheel(down: bool) -> void:
	# (at a grid tile's centre on screen: the menu is scaled to the window)
	var tile: Control = null
	for c in _m.find_children("*", "Control", true, false):
		if c is Control and not (c is Label) and (c as Control).size == Vector2(168, 72) and (c as Control).mouse_filter == Control.MOUSE_FILTER_STOP:
			tile = c
			break
	var at: Vector2 = tile.get_global_transform_with_canvas() * (tile.size * 0.5)
	for pressed in [true, false]:
		var e := InputEventMouseButton.new()
		e.button_index = MOUSE_BUTTON_WHEEL_DOWN if down else MOUSE_BUTTON_WHEEL_UP
		e.pressed = pressed
		e.position = at
		e.global_position = e.position
		get_viewport().push_input(e)
	await _frames(3)


func _ready() -> void:
	Boards.api = ""
	Menu.instant = true  # (screens land at once: the title flood into the Locker takes ~0.9 s)
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	var m: Menu = lv.menu
	if m == null:
		m = Menu.new()
		m.level = lv
		lv.add_child(m)
		lv.menu = m
		await _frames(2)
	_m = m
	m.set("_lk_tab", "glove")
	m.set("_lk_sel", 0)
	m.open_locker()
	await _frames(3)
	var first: Array = _shown(m)
	var gloves := Cosmetics.ITEMS.keys().filter(func(k): return String(Cosmetics.ITEMS[k]["kind"]) == "glove").size() + 1
	t.check("more gloves than fit (%d)" % gloves, gloves > 12, "")
	await _wheel(true)
	var after: Array = _shown(m)
	t.check("the wheel down scrolls a row, the pick stays", after != first and int(m.get("_lk_sel")) == 0 and int(m.get("_lk_top")) == 1, "%s top %s" % [after, m.get("_lk_top")])
	for i in 10:
		await _wheel(true)
	var rows := ceili(gloves / 3.0)
	t.check("it stops at the end", int(m.get("_lk_top")) == rows - 4, str(m.get("_lk_top")))
	for i in 10:
		await _wheel(false)
	t.check("and back to the top", int(m.get("_lk_top")) == 0 and _shown(m) == first, str(m.get("_lk_top")))
	await _wheel(true)
	await _wheel(true)
	m.call("_lk_key", KEY_D)
	await _frames(2)
	t.check("a key brings the pick back into view", int(m.get("_lk_top")) == -1 and int(m.get("_lk_sel")) == 1, "%s %s" % [m.get("_lk_top"), m.get("_lk_sel")])
	# the arrows move the pick a row (owner 2026-11-26: "i cant use up and down arrows in the locker")
	m.set("_lk_sel", 0)
	m.open_locker()
	await _frames(2)
	for kc in [KEY_DOWN, KEY_S]:
		var before := int(m.get("_lk_sel"))
		for pressed in [true, false]:
			var ke := InputEventKey.new()
			ke.keycode = kc
			ke.physical_keycode = kc
			ke.pressed = pressed
			get_viewport().push_input(ke)
		await _frames(2)
		t.check("%s moves the pick down a row" % OS.get_keycode_string(kc), int(m.get("_lk_sel")) == before + 3, "%d -> %d" % [before, int(m.get("_lk_sel"))])
	for pressed in [true, false]:
		var ku := InputEventKey.new()
		ku.keycode = KEY_UP
		ku.physical_keycode = KEY_UP
		ku.pressed = pressed
		get_viewport().push_input(ku)
	await _frames(2)
	t.check("Up moves it back a row", int(m.get("_lk_sel")) == 3, "at %d" % int(m.get("_lk_sel")))
	t.finish(get_tree())
