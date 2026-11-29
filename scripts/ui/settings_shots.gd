extends Node
## Screenshots of the title and the settings pages, for review: run windowed with
##   godot --audio-driver Dummy --path . --resolution 1600x900 -- --menu-shots=<dir> --settings-file=<dir>/settings.cfg
## (Settings adds this node when --menu-shots is given.) It never saves a look or touches the
## window mode, and --settings-file keeps the owner's own settings out of it.

var out_dir := ""


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute(out_dir)
	_run.call_deferred()


func _wait(s: float) -> void:
	await get_tree().create_timer(s, true, false, true).timeout


func _shot(name: String) -> void:
	await RenderingServer.frame_post_draw
	var img := get_viewport().get_texture().get_image()
	img.save_png(out_dir.path_join(name + ".png"))
	print("shot ", name)


func _menu() -> Menu:
	var cur := get_tree().current_scene
	if cur is Level:
		return (cur as Level).menu
	return null


func _run() -> void:
	var t := 0.0
	while (_menu() == null or _menu().mode != Menu.Mode.TITLE or _menu()._covered) and t < 40.0:
		await _wait(0.25)
		t += 0.25
	var m := _menu()
	if m == null:
		push_error("menu shots: no title")
		get_tree().quit(1)
		return
	await _wait(2.5)
	if OS.get_cmdline_user_args().has("--shots-flow"):
		await _flow(m)
		return
	await _shot("title_start")
	if OS.get_cmdline_user_args().has("--shots-face"):
		m._dial._face_vp.get_texture().get_image().save_png(out_dir.path_join("face.png"))
	if OS.get_cmdline_user_args().has("--shots-quick"):
		get_tree().quit()
		return
	for n in ["routes", "settings", "quit"]:
		if m._dial.options.size() <= ["routes", "settings", "quit"].find(n) + 1:
			break
		m._turn(1)
		await _wait(0.9)
		await _shot("title_" + n)
	m._turn(-1)
	await _wait(0.5)
	m.open_settings(0)
	await _wait(0.4)
	await _shot("settings_controls")
	m._settings.sel = 5
	m._settings._activate()
	await _wait(0.2)
	await _shot("settings_controls_rebind")
	m._settings._binding = ""
	m._settings._note = ""
	m._settings.set_page(1)
	m._settings.sel = 1
	m._settings.build()
	await _wait(0.3)
	await _shot("settings_sound")
	m._settings.set_page(2)
	m._settings.sel = 4 if not OS.has_feature("web") else 2
	m._settings.build()
	await _wait(0.3)
	await _shot("settings_video")
	m.open_pause()
	await _wait(0.4)
	await _shot("pause")
	m.open_settings(1)
	await _wait(0.3)
	await _shot("pause_settings")
	m.resume()
	await _wait(2.0)
	var cam := get_viewport().get_camera_3d()
	print("run fov (player's own, between frames) ", cam.fov if cam else -1.0, " setting ", Settings.get_value("video/fov"))
	await _shot("run")
	get_tree().quit()


# ======================================================================================
# --shots-flow: drive the menus with real key events (through _unhandled_input) and check
# ======================================================================================

var _fails := 0


func _key(code: Key) -> void:
	for down in [true, false]:
		var e := InputEventKey.new()
		e.physical_keycode = code
		e.keycode = code
		e.pressed = down
		Input.parse_input_event(e)
		await get_tree().process_frame
	await get_tree().process_frame


func _check(ok: bool, what: String) -> void:
	print(("ok   " if ok else "FAIL ") + what)
	if not ok:
		_fails += 1


func _flow(m: Menu) -> void:
	var dial_opt := func() -> String: return String(m._dial.options[m._dial.sel][0]) if m._dial else ""
	await _key(KEY_E)
	await _key(KEY_E)
	await _wait(0.4)
	_check(dial_opt.call() == "Settings", "E E turns the bezel to Settings (%s)" % dial_opt.call())
	await _key(KEY_ENTER)
	_check(m._settings != null and m.mode == Menu.Mode.TITLE, "Enter opens Settings over the title")
	var sens0 := float(Settings.get_value("controls/sensitivity"))
	await _key(KEY_D)
	_check(absf(float(Settings.get_value("controls/sensitivity")) - sens0 - 0.05) < 0.001, "D nudges sensitivity up")
	await _key(KEY_A)
	await _key(KEY_S)
	await _key(KEY_ENTER)
	_check(bool(Settings.get_value("controls/invert_y")), "S Enter turns invert Y on")
	await _key(KEY_ENTER)
	# Rebind Jump onto E, which Shift up holds: they swap.
	for i in 5:
		await _key(KEY_S)
	_check(String(m._settings._rows[m._settings.sel]["key"]) == "jump", "down to Jump")
	await _key(KEY_ENTER)
	_check(m._settings._binding == "jump", "Enter waits for a key")
	await _key(KEY_E)
	_check(Settings.key_for("jump") == KEY_E and Settings.key_for("shift_up") == KEY_SPACE, "E onto Jump swaps Shift up to Space")
	var ev := InputEventKey.new()
	ev.physical_keycode = KEY_SPACE
	_check(InputMap.action_has_event("shift_up", ev), "input map: Shift up answers to Space")
	await _key(KEY_ESCAPE)
	_check(m._settings == null and m.mode == Menu.Mode.TITLE and dial_opt.call() == "Settings", "Esc back to the title, Settings still under the index")
	await _key(KEY_ENTER)
	await _key(KEY_E)
	await _key(KEY_E)
	_check(m._settings and m._settings.page == 2, "E E pages to Video")
	Settings.set_look("sodium", m.level, false)
	await _wait(0.4)
	_check(String(m.level.world_look) == "sodium", "look switches live in the level (not saved)")
	await _shot("flow_look_sodium")
	Settings.set_look("midnight", m.level, false)
	await _key(KEY_ESCAPE)
	await _key(KEY_Q)
	await _key(KEY_Q)
	await _wait(0.4)
	_check(dial_opt.call() == "Start", "Q Q back to Start")
	await _key(KEY_ENTER)
	await _wait(0.5)
	_check(m.mode == Menu.Mode.CARD, "Start opens the intro card")
	await _shot("flow_intro_card")
	await _key(KEY_ESCAPE)
	await _wait(1.0)
	var c0 := get_viewport().get_camera_3d()
	print("dbg mode=%d paused=%s running=%s cam=%s pcam=%s hook=%s fov=%.2f" % [m.mode, get_tree().paused, m.level.running,
		c0.get_path() if c0 else "-", m.level.player.camera.get_path(), m.level.player.get_node_or_null("SettingsFov") != null, c0.fov if c0 else -1.0])
	_check(m.mode == Menu.Mode.NONE and not get_tree().paused and m.level.running, "Enter starts the run")
	Settings.set_value("video/fov", 110.0)
	await _wait(0.5)
	var cam := get_viewport().get_camera_3d()
	_check(cam != null and cam.fov > 105.0, "FOV 110: the camera reads %.1f in process (88 + offset 22 + speed)" % (cam.fov if cam else -1.0))
	m.open_pause()
	await _wait(0.2)
	_check(cam != null and absf(cam.fov - 110.0) < 12.0, "paused: FOV holds (%.1f)" % cam.fov)
	await _key(KEY_S)
	await _key(KEY_S)
	await _key(KEY_S)
	await _key(KEY_S)
	await _key(KEY_ENTER)
	_check(m._settings != null and m.mode == Menu.Mode.PAUSE, "pause: Settings row opens Settings")
	await _key(KEY_ESCAPE)
	_check(m._settings == null and m.mode == Menu.Mode.PAUSE, "Esc back to pause")
	await _key(KEY_ESCAPE)
	_check(m.mode == Menu.Mode.NONE and not get_tree().paused, "Esc resumes")
	print("flow done, %d failed" % _fails)
	get_tree().quit(1 if _fails > 0 else 0)
