extends Node
## A real mouse click on a menu row acts once, on that row only (owner 2026-11-23: "closes itself":
## clicking the pause menu's Main menu also landed on the title it opened, on Quit, and the game
## closed). Clicks Main menu with real input events; the title must be up and the game still running.
##   godot --path . --resolution 1280x720 res://tests/test_main.tscn -- --test=click_through  (windowed: headless gets no GUI clicks)

var t := T.new("click_through")
var quit_called := false


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _click(at: Vector2) -> void:
	for pressed in [true, false]:
		var e := InputEventMouseButton.new()
		e.button_index = MOUSE_BUTTON_LEFT
		e.pressed = pressed
		e.position = at
		e.global_position = at
		get_viewport().push_input(e)
		await _frames(2)


func _ready() -> void:
	get_tree().auto_accept_quit = false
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
	m.open_pause()
	await _frames(3)
	var row: Label = null
	for l in m.find_children("*", "Label", true, false):
		if (l as Label).text == "Main menu":
			row = l
	t.check("the pause menu has Main menu", row != null, "")
	if row == null:
		t.finish(get_tree())
		return
	var at := row.get_global_rect().get_center()
	# (what sits there on the title: if it's Quit, a click falling through would close the game)
	m.open_title()
	await _frames(2)
	var dial: TitleRing = m.get("_dial")
	var under := dial.pick(dial.get_global_transform().affine_inverse() * at)
	var under_id := String(dial.options[under]["id"]) if under >= 0 else str(under)
	m.open_pause()
	await _frames(3)
	for l in m.find_children("*", "Label", true, false):
		if (l as Label).text == "Main menu":
			row = l
	at = row.get_global_rect().get_center()
	# (Client.quit_clean is what Quit calls: watch for it)
	await _click(at)
	await _frames(5)
	t.check("one click on Main menu: the title's up (under the click on the title: %s)" % under_id, int(m.get("mode")) == Menu.Mode.TITLE, str(m.get("mode")))
	t.check("and the game's still running (the click didn't go on to the title's %s)" % under_id, not bool(Client.get("_quitting")), "")
	# a click soon after the title opens is ignored; a later one works
	await get_tree().create_timer(0.4).timeout
	# the Levels screen's Random city: clicking a style chip picks it, and the screen stays up
	Menu._city_style = ""
	m.call("_open_routes", Menu.Mode.TITLE)
	await _frames(2)
	m.set("_route_sel", int(m.call("_route_of", Menu.RANDOM_CITY)))
	m.call("_build_routes")
	await _frames(2)
	# (one ‹ value › row since the ui review, 2026-11-24: a click on its right half steps it on)
	var vchip: Label = null
	for l in m.find_children("*", "Label", true, false):
		if (l as Label).text.begins_with("‹") and (l as Label).text.contains("Any style"):
			vchip = l
	t.check("the Random city panel shows the style picker", vchip != null, "")
	if vchip:
		var r := vchip.get_global_rect()
		await _click(Vector2(r.position.x + vchip.get_minimum_size().x - 8.0, r.get_center().y))
		await _frames(3)
	t.check("a click on its › picks the next style, Vertical (%s)" % Menu._city_style, Menu._city_style == "Vertical", Menu._city_style)
	t.check("and still on Levels (the click didn't start a run)", int(m.get("mode")) == Menu.Mode.ROUTES, str(m.get("mode")))
	var styles: Array = [""] + CityTags.ORDER
	# the results' Next city: its style changes with › there, and the screen stays up (owner 2026-11-23)
	Menu._city_style = ""
	m.open_results({"stats": lv.stats, "rank": 2, "prev_splits": [], "par": lv.par(), "ticks": 7400, "prev_best": 0,
		"secrets": 0, "secrets_total": 0, "closing": ""})
	await _frames(3)
	var nxt: Label = null
	for l in m.find_children("*", "Label", true, false):
		if (l as Label).text == "›":
			nxt = l
	if not bool(m.call("_in_city")):
		t.check("(results: not a city here, no style arrows to click)", nxt == null, "")
	else:
		await _click(nxt.get_global_rect().get_center() + Vector2(2, 2))
		await _frames(3)
		t.check("results: › by mouse moves Next city's style on (%s)" % Menu._city_style, Menu._city_style == String(styles[1]), "")
		t.check("and the results stay up", int(m.get("mode")) == Menu.Mode.RESULTS, str(m.get("mode")))
	t.finish(get_tree())
