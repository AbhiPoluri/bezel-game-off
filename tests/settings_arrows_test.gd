extends Node
## Settings choice rows by mouse (owner 2026-11-22: "settings arrows dont change based on
## direction"): a click on the left arrow steps back, on the right arrow forward.
##   godot --headless --path . res://tests/test_main.tscn -- --test=settings_arrows --settings-file=<scratch>

var t := T.new("settings_arrows")


func _click(s: SettingsScreen, i: int, px: float) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.pressed = true
	e.position = Vector2(px, 10)
	s._row_hit(e, i, 0.0, 0.0)
	await get_tree().process_frame
	await get_tree().process_frame


func _ready() -> void:
	await get_tree().process_frame
	var keep = Settings.get_value("sound/soundtrack")
	var m := Menu.new()
	add_child(m)
	await get_tree().process_frame
	m.open_settings(1)
	var s: SettingsScreen = m._settings
	var i := -1
	for k in s._rows.size():
		if s._rows[k]["key"] == "sound/soundtrack":
			i = k
	s.sel = i
	s.build()
	t.check("the soundtrack row has a back zone", s._back_x.has(i), str(s._back_x))
	var opts: Array = (s._rows[i]["options"] as Dictionary).keys()
	var b: Vector2 = s._back_x[i]
	var start := opts.find(String(Settings.get_value("sound/soundtrack")))
	await _click(s, i, b.x + 4.0)
	t.check("the left arrow steps back", String(Settings.get_value("sound/soundtrack")) == opts[wrapi(start - 1, 0, opts.size())], str(Settings.get_value("sound/soundtrack")))
	await _click(s, i, b.y + 30.0)
	await _click(s, i, b.y + 30.0)
	t.check("the right arrow steps forward", String(Settings.get_value("sound/soundtrack")) == opts[wrapi(start + 1, 0, opts.size())], str(Settings.get_value("sound/soundtrack")))
	Settings.set_value("sound/soundtrack", keep)
	t.finish(get_tree())
