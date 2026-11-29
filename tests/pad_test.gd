extends Node
## Controller binds (scripts/ui/settings.gd PAD_ACTIONS, scripts/ui/pad.gd): defaults land in the
## input map; a rebind moves the button and swaps the one it took; rebinding a key keeps the
## controller's buttons (it used to wipe them); prompts read buttons on a controller, keys off it.
## Uses its own settings file, so nothing real is touched.
##   godot --headless --path . res://tests/test_main.tscn -- --test=pad

var t := T.new("pad")


func _has_button(action: String, b: int) -> bool:
	return InputMap.action_get_events(action).any(func(e): return e is InputEventJoypadButton and e.button_index == b)


func _ready() -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	Settings.path = "user://pad_test_settings.cfg"
	Settings.reset_pad()
	t.check("A jumps by default", _has_button("jump", JOY_BUTTON_A))
	t.check("X uses a kiosk", _has_button("use", JOY_BUTTON_X))
	t.check("the left stick moves", InputMap.action_get_events("move_forward").any(func(e): return e is InputEventJoypadMotion))
	Settings.bind_pad("jump", JOY_BUTTON_Y)
	t.check("jump moves to Y", _has_button("jump", JOY_BUTTON_Y) and not _has_button("jump", JOY_BUTTON_A))
	Settings.bind_pad("crouch", JOY_BUTTON_Y)
	t.check("slide takes Y, jump swaps to B", _has_button("crouch", JOY_BUTTON_Y) and _has_button("jump", JOY_BUTTON_B))
	Settings.bind_pad("jump", JOY_BUTTON_START)
	t.check("Start can't be taken", _has_button("jump", JOY_BUTTON_B))
	Settings.bind("jump", KEY_J)
	t.check("a key rebind keeps the buttons", _has_button("jump", JOY_BUTTON_B) and _has_button("crouch", JOY_BUTTON_Y))
	t.check("and the stick", InputMap.action_get_events("move_forward").any(func(e): return e is InputEventJoypadMotion))
	Settings.reset_keys()
	Settings.reset_pad()
	t.check("reset puts A back on jump", _has_button("jump", JOY_BUTTON_A))
	Pad.using_pad = false
	t.check("keyboard footer untouched", Pad.prompt("Enter · Select      Esc · Back") == "Enter · Select      Esc · Back")
	Pad.using_pad = true
	var f := Pad.prompt("W / S · Browse      A / D · Adjust      Q / E · Page      Enter · Select      Esc · Back")
	t.check("controller footer", f == "D-pad · Browse      Left / Right · Adjust      LB / RB · Page      A · Select      B · Back", f)
	t.check("results footer names the restart button", Pad.prompt("A / D · Browse      Enter · Select      R · Retry").ends_with("Back · Retry"))
	t.check("jump prompt is A", Pad.names("jump") == ["A"], str(Pad.names("jump")))
	Pad.using_pad = false
	DirAccess.remove_absolute(ProjectSettings.globalize_path("user://pad_test_settings.cfg"))
	t.finish(get_tree())
