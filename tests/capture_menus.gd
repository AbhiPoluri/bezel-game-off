extends Node
## Screenshots of the menus (not a test): godot --path . res://tests/capture_menus.tscn
var level: Level

func _shot(n: String) -> void:
	for i in 12:
		await get_tree().process_frame
	get_viewport().get_texture().get_image().save_png("res://qa/out/menus/%s.png" % n)

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute("res://qa/out/menus")
	level = load("res://levels/demo_level.tscn").instantiate()
	add_child(level)
	level.player.manual = true
	await get_tree().create_timer(0.5).timeout
	level.player.reset_full(Vector3(0, 0.05, -8), 0.0, 0)
	level.player.pitch = deg_to_rad(4)
	for i in 20:
		await get_tree().process_frame
	await _shot("0_hud")
	var m := level.menu
	m.open_title()
	await _shot("1_title")
	m.open_versus()
	await get_tree().create_timer(1.0).timeout
	await _shot("1v_versus")
	m.open_account()
	await get_tree().create_timer(0.5).timeout
	await _shot("1w_account")
	m.open_title()
	m._turn(1)
	await get_tree().create_timer(0.4).timeout
	await _shot("1b_title_routes")
	m._turn(1)
	await get_tree().create_timer(0.4).timeout
	await _shot("1c_title_controls")
	m._turn(1)
	m._turn(1)
	await get_tree().create_timer(0.06).timeout
	await _shot("1d_title_wrapping")
	await get_tree().create_timer(0.4).timeout
	await _shot("1e_title_back_to_start")
	m.resume()
	level.run_ticks = 7343
	m.open_pause()
	await _shot("2_pause")
	m._open_routes(Menu.Mode.PAUSE)
	await _shot("3_routes")
	var st := level.stats
	st.ticks = 9412
	st.band_ticks = [2100, 3600, 2900, 812]
	st.peak_speed = 21.4
	st.peak_flow = 1.0
	st.moves = 23
	st.bonks = 1
	st.move_names = {"Wall run": 7, "Phase pop": 3, "Vault": 5}
	st.cp_ticks = [1500, 3700, 5800, 7900]
	st.bonk_ticks = [4300]
	var v := 6.0
	for i in st.ticks / RunStats.SAMPLE:
		v = clampf(v + sin(i * 0.11) * 0.5 + sin(i * 0.03) * 0.3 + 0.05 - (5.0 if i == 286 else 0.0), 3.0, 21.4)
		st.trace.append(v)
		st.trace_dim.append(0 if v < 9.5 else 1 if v < 13.5 else 2 if v < 17.5 else 3)
	m.resume()
	m.open_results({"stats": st, "rank": 4, "ticks": 9412, "prev_best": 10170, "prev_splits": [1550, 3900, 6100, 7800], "secrets": 1,
		"secrets_total": 1, "closing": "Pacers still moving: 1"})
	await _shot("4_results")
	m.open_settings()
	await _shot("5_results_settings")
	for down in [true, false]:
		var k := InputEventKey.new()
		k.physical_keycode = KEY_ESCAPE
		k.keycode = KEY_ESCAPE
		k.pressed = down
		Input.parse_input_event(k)
	await _shot("6_settings_back")
	print("MODE AFTER BACK ", m.mode, " results=", m.Mode.RESULTS)
	Pad.using_pad = true
	Pad.device_changed.emit(true)
	await _shot("7_results_pad")
	m.open_settings()
	await _shot("8_settings_pad")
	Pad.using_pad = false
	Pad.device_changed.emit(false)
	get_tree().quit()
