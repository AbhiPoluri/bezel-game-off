extends Node
## Autoload "Pad": controller support (owner 2026-11-21: "we need controller support") and the
## device-aware key names the prompts use ("correspond to the current bind").
##
## - Bindings: every gameplay action gets its controller input next to its keys (Xbox layout):
##     left stick move, right stick look, A jump, B slide, RB / LB shift up / down,
##     Back restart, Start pause. X is "use" (the Gauntlet's kiosks).
## - Menus read keys (menu.gd, settings_screen.gd), so in a menu a button or a stick flick becomes
##   the key it stands for: d-pad / left stick = arrows, A = Enter, B = Esc, LB / RB = Q / E
##   (the title watch turns), Start = Esc. In a run, Start opens pause.
## - using_pad: the last thing touched was a controller; prompts name buttons then, keys otherwise.

signal device_changed(pad: bool)

const DEADZONE := 0.2
const FLICK := 0.6          ## a stick past this is one arrow press in a menu
const PAD_NAMES := {
	JOY_BUTTON_A: "A", JOY_BUTTON_B: "B", JOY_BUTTON_X: "X", JOY_BUTTON_Y: "Y",
	JOY_BUTTON_LEFT_SHOULDER: "LB", JOY_BUTTON_RIGHT_SHOULDER: "RB",
	JOY_BUTTON_BACK: "Back", JOY_BUTTON_START: "Start", JOY_BUTTON_LEFT_STICK: "LS", JOY_BUTTON_RIGHT_STICK: "RS",
	JOY_BUTTON_DPAD_UP: "D-pad up", JOY_BUTTON_DPAD_DOWN: "D-pad down", JOY_BUTTON_DPAD_LEFT: "D-pad left", JOY_BUTTON_DPAD_RIGHT: "D-pad right",
}

var using_pad := false
var _flick := {}            ## axis -> -1 / 0 / 1 (the arrow it's holding in a menu)
var _synth := 0             ## key events we made ourselves (they don't count as the keyboard)
var capture := Callable()   ## Settings' rebind: the next button press goes here (Start cancels)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_bind.call_deferred()   # (after Dims adds the keyboard actions)


func _bind() -> void:
	var axes := {
		"move_left": [JOY_AXIS_LEFT_X, -1.0], "move_right": [JOY_AXIS_LEFT_X, 1.0],
		"move_forward": [JOY_AXIS_LEFT_Y, -1.0], "move_back": [JOY_AXIS_LEFT_Y, 1.0],
		"look_left": [JOY_AXIS_RIGHT_X, -1.0], "look_right": [JOY_AXIS_RIGHT_X, 1.0],
		"look_up": [JOY_AXIS_RIGHT_Y, -1.0], "look_down": [JOY_AXIS_RIGHT_Y, 1.0],
	}
	Settings.apply_pad()   # (the buttons: Settings.PAD_ACTIONS, rebindable in Settings -> Controls)
	if not InputMap.action_get_events("use").any(func(e): return e is InputEventKey):
		var k := InputEventKey.new()
		k.physical_keycode = KEY_F
		InputMap.action_add_event("use", k)
	for a in axes:
		if not InputMap.has_action(a):
			InputMap.add_action(a)
		var e := InputEventJoypadMotion.new()
		e.axis = axes[a][0]
		e.axis_value = axes[a][1]
		InputMap.action_add_event(a, e)
		InputMap.action_set_deadzone(a, DEADZONE)
	# (move actions keep their keys; a looser deadzone so the stick walks)
	for a in ["move_left", "move_right", "move_forward", "move_back"]:
		InputMap.action_set_deadzone(a, DEADZONE)


func _input(e: InputEvent) -> void:
	var pad := e is InputEventJoypadButton or (e is InputEventJoypadMotion and absf((e as InputEventJoypadMotion).axis_value) > 0.35)
	if e is InputEventKey and _synth > 0:
		_synth -= 1
		return
	var keys := e is InputEventKey or e is InputEventMouseButton or (e is InputEventMouseMotion and (e as InputEventMouseMotion).relative.length() > 2.0)
	if pad and not using_pad:
		using_pad = true
		device_changed.emit(true)
	elif keys and using_pad:
		using_pad = false
		device_changed.emit(false)
	if not (e is InputEventJoypadButton or e is InputEventJoypadMotion):
		return
	if capture.is_valid() and e is InputEventJoypadButton and (e as InputEventJoypadButton).pressed:
		var c := capture
		capture = Callable()
		c.call((e as InputEventJoypadButton).button_index)
		get_viewport().set_input_as_handled()
		return
	var menu := _menu()
	if menu == null:
		return
	var in_menu: bool = int(menu.get("mode")) != 0
	if e is InputEventJoypadButton:
		var b := e as InputEventJoypadButton
		if not b.pressed:
			return
		if not in_menu:
			if b.button_index == JOY_BUTTON_START and menu.level and menu.level.running and ReplayView.showing == 0:
				menu.open_pause()
				get_viewport().set_input_as_handled()
			return
		var key := -1
		match b.button_index:
			JOY_BUTTON_DPAD_UP: key = KEY_UP
			JOY_BUTTON_DPAD_DOWN: key = KEY_DOWN
			JOY_BUTTON_DPAD_LEFT: key = KEY_LEFT
			JOY_BUTTON_DPAD_RIGHT: key = KEY_RIGHT
			JOY_BUTTON_A: key = KEY_ENTER
			JOY_BUTTON_B, JOY_BUTTON_START: key = KEY_ESCAPE
			JOY_BUTTON_LEFT_SHOULDER: key = KEY_Q
			JOY_BUTTON_RIGHT_SHOULDER: key = KEY_E
			JOY_BUTTON_X: key = KEY_X
			JOY_BUTTON_BACK: key = KEY_R
		if key >= 0:
			_press(key)
			get_viewport().set_input_as_handled()
	elif in_menu:
		var m := e as InputEventJoypadMotion
		if m.axis != JOY_AXIS_LEFT_X and m.axis != JOY_AXIS_LEFT_Y:
			return
		var dir := 0
		if m.axis_value > FLICK:
			dir = 1
		elif m.axis_value < -FLICK:
			dir = -1
		if dir != int(_flick.get(m.axis, 0)) and dir != 0:
			if m.axis == JOY_AXIS_LEFT_X:
				_press(KEY_RIGHT if dir > 0 else KEY_LEFT)
			else:
				_press(KEY_DOWN if dir > 0 else KEY_UP)
		if absf(m.axis_value) < FLICK * 0.5 or dir != 0:
			_flick[m.axis] = dir


## A key press (and release) the menus see as if typed.
func _press(key: int) -> void:
	for down in [true, false]:
		var k := InputEventKey.new()
		k.physical_keycode = key
		k.keycode = key
		k.pressed = down
		_synth += 1
		Input.parse_input_event(k)


func _menu() -> Node:
	var cur := get_tree().current_scene
	if cur == null:
		return null
	var lv: Node = cur if cur is Level else cur.find_child("*", false, false)
	for n in cur.find_children("*", "Level", true, false):
		lv = n
		break
	if lv == null or not (lv is Level):
		return null
	return (lv as Level).menu


## What to press for an action, on the device in use: ["W"], ["Space"], ["RB"], ...
## (the current bindings: Settings' rebinds change the keys, so the prompts follow)
func names(action: String) -> Array:
	var out := []
	if not InputMap.has_action(action):
		return [action]
	for e in InputMap.action_get_events(action):
		if using_pad:
			if e is InputEventJoypadButton:
				out.append(PAD_NAMES.get((e as InputEventJoypadButton).button_index, "Button"))
			elif e is InputEventJoypadMotion:
				var m := e as InputEventJoypadMotion
				out.append(("L-stick" if m.axis in [JOY_AXIS_LEFT_X, JOY_AXIS_LEFT_Y] else "R-stick")
					+ (" up" if m.axis_value < 0 and m.axis in [JOY_AXIS_LEFT_Y, JOY_AXIS_RIGHT_Y] else ""))
		elif e is InputEventKey:
			var k := e as InputEventKey
			# (the key as labelled on this keyboard's layout; headless has no layout, so the physical name)
			var code := k.keycode if k.keycode != KEY_NONE else (k.physical_keycode if DisplayServer.get_name() == "headless"
				else DisplayServer.keyboard_get_keycode_from_physical(k.physical_keycode))
			out.append(OS.get_keycode_string(code))
	if not using_pad and action in ["shift_up", "shift_down"]:
		out.append("Scroll " + ("up" if action == "shift_up" else "down"))
	return out if not out.is_empty() else [action]


## A button's name ("A", "RB", ...).
static func button_name(b: int) -> String:
	return String(PAD_NAMES.get(b, "Button %d" % b))


## A keyboard prompt as the device in use reads it (owner: "show the input buttons dependent on
## input"): on a controller, "Enter · Select" is "A · Select", "Q / E · Page" is "LB / RB · Page".
## The menus' footers and the title's hints pass through here; they redraw on device_changed.
func prompt(text: String) -> String:
	if not using_pad:
		return text
	var rs := button_name(Settings.pad_for("restart"))
	var swaps := [
		["      Seed · type it in the box", ""],
		["W / S · Browse", "D-pad · Browse"], ["A / D · Browse", "D-pad · Browse"],
		["A / D · Adjust", "Left / Right · Adjust"], ["W / S browse", "D-pad browse"],
		["Q / E", "LB / RB"], ["Space · continue", "A · continue"],
		["R · Retry", rs + " · Retry"], ["R · Restart", rs + " · Restart"],
		["Enter", "A"], ["Esc", "B"], ["W / S", "D-pad"],
	]
	for s in swaps:
		text = text.replace(s[0], s[1])
	return text
