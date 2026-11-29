extends Node
## Screenshots of co-op (not a test): the title list, the Co-op screen, and a level with two friends
## (loopback links, made-up positions just ahead of you) and the panel.
##   godot --path . --resolution 1280x720 res://tests/capture_coop.tscn
const OUT := "res://qa/out/coop"


func _shot(n: String) -> void:
	for i in 14:
		await get_tree().process_frame
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [OUT, n])
	print("SHOT ", n)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	DirAccess.make_dir_recursive_absolute(OUT)
	Boards.api = "http://127.0.0.1:9"
	Boards.profile_path = "user://capture_coop_profile.json"
	Boards.set("_profile", {"name": "Abhi", "token": "x".repeat(48), "claimed": true})
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	lv.player.manual = true
	await get_tree().create_timer(0.8).timeout
	var m: Menu = lv.menu
	m.open_title()
	await get_tree().create_timer(0.5).timeout
	await _shot("1_title")
	m.open_coop()
	await _shot("2_coop")
	m.call("_close")
	get_tree().paused = false
	var p1 := CoopLink.loop_pair()
	var p2 := CoopLink.loop_pair()
	Coop.use_links({"id": "K7Q2M", "level": lv.route_path()}, {"Kai": p1[0], "Sprite": p2[0]})
	Coop.level_ready(lv)
	Coop.my_best = 7718
	Coop.my_last = 8102
	(Coop.peers["kai"] as Object).set("best", 7532)
	(Coop.peers["kai"] as Object).set("last", 7532)
	(Coop.peers["sprite"] as Object).set("last", 9010)
	(Coop.peers["sprite"] as Object).set("best", 8890)
	var cam := get_viewport().get_camera_3d()
	var fwd := -cam.global_transform.basis.z
	fwd.y = 0
	fwd = fwd.normalized()
	var right := fwd.cross(Vector3.UP)
	var base := lv.player.global_position
	for i in 40:
		var ms := Time.get_ticks_msec()
		var a := base + fwd * (6.0 + i * 0.05) + right * 1.5
		var b := base + fwd * (9.0 + i * 0.05) - right * 1.8
		p1[1].send(0, _pk(ms, a, lv.player.yaw))
		p2[1].send(0, _pk(ms, b, lv.player.yaw))
		await get_tree().create_timer(0.05).timeout
	await _shot("3_level_with_friends")
	Coop.leave()
	get_tree().quit()


func _pk(ms: int, p: Vector3, yaw: float) -> PackedByteArray:
	var b := PackedByteArray()
	b.resize(21)
	b.encode_u32(0, ms)
	b.encode_float(4, p.x)
	b.encode_float(8, p.y)
	b.encode_float(12, p.z)
	b.encode_float(16, yaw)
	b.encode_u8(20, 1)
	return b
