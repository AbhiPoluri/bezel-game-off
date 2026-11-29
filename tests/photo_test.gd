extends Node
## Photo mode (scripts/modes/photo_mode.gd; owner 2026-11-23 "photo mode sure"): from the pause menu;
## the run stays frozen; W flies the camera forward; Enter takes a picture into user://photos; Esc
## goes back to the pause menu with the run's own camera. Windowed (it reads the screen):
##   godot --path . --resolution 1280x720 res://tests/test_main.tscn -- --test=photo

var t := T.new("photo")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _key(k: Key, pressed := true) -> void:
	var e := InputEventKey.new()
	e.physical_keycode = k
	e.keycode = k
	e.pressed = pressed
	get_viewport().push_input(e)
	await _frames(2)


func _ready() -> void:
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
	lv.set("_at_title", false)
	lv.restart()
	await _frames(5)  # (a route's story card can open on a restart: past it first)
	m.open_pause()
	await _frames(2)
	var labels := m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("the pause menu has Photo mode", labels.has("Photo mode"), str(labels.slice(0, 12)) + " mode %d" % m.mode)
	var before: Vector3 = lv.player.global_position
	var ticks := lv.run_ticks
	m.open_photo()
	await _frames(3)
	t.check("photo mode is up, the menu's closed", PhotoMode.showing and m.mode == Menu.Mode.NONE, "")
	t.check("your whole runner shows (not only the legs)", _upper_seen(lv), "")
	var cam := get_viewport().get_camera_3d()
	t.check("its own camera", cam != null and cam != lv.player.camera, str(cam))
	var c0 := cam.global_position
	Input.action_press("move_forward")  # (the held key it reads is the physical W)
	var e := InputEventKey.new()
	e.physical_keycode = KEY_W
	e.pressed = true
	Input.parse_input_event(e)
	await get_tree().create_timer(0.5).timeout
	e = InputEventKey.new()
	e.physical_keycode = KEY_W
	e.pressed = false
	Input.parse_input_event(e)
	await _frames(2)
	t.check("W flies the camera", cam.global_position.distance_to(c0) > 0.5, "%.2f m" % cam.global_position.distance_to(c0))
	t.check("the run stays frozen", lv.player.global_position == before and lv.run_ticks == ticks, "")
	var n0 := DirAccess.get_files_at("user://photos").size() if DirAccess.dir_exists_absolute("user://photos") else 0
	await _key(KEY_ENTER)
	await get_tree().create_timer(0.5).timeout
	var n1 := DirAccess.get_files_at("user://photos").size() if DirAccess.dir_exists_absolute("user://photos") else 0
	t.check("Enter: a picture in user://photos", n1 == n0 + 1, "%d -> %d" % [n0, n1])
	await _key(KEY_ESCAPE)
	await _frames(3)
	t.check("Esc: back to the pause menu", not PhotoMode.showing and m.mode == Menu.Mode.PAUSE, str(m.mode))
	t.check("with the run's own camera", get_viewport().get_camera_3d() == lv.player.camera, "")
	t.check("from the eye again: only the legs", not _upper_seen(lv), "")
	t.finish(get_tree())


func _upper_seen(lv) -> bool:
	var body = lv.player.get_node_or_null("Body")
	if body == null:
		return false
	var head := body.find_child("head", true, false) as MeshInstance3D
	return head != null and head.is_visible_in_tree() and head.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
