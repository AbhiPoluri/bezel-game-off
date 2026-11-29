extends Node
## Frames of a live Knockout (scripts/net/knockout.gd) in a real city: us and two friends over
## loopback links (their runners from made-up packets), the real game deciding: round 1's count, the
## race panel, the standings card, round 2's twist, the winner. Not a test (tests/knockout_test.gd is).
##   godot --path . --resolution 1280x720 --fixed-fps 60 res://tests/capture_knockout.tscn [-- --out=<dir>]

var out := "res://qa/out/knockout"
var _ends := []


func _shot(name: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/%s.png" % [out, name])
	print("SHOT ", name)


func _pos(ms: int, p: Vector3, yaw: float) -> PackedByteArray:
	var b := PackedByteArray()
	b.resize(21)
	b.encode_u32(0, ms)
	b.encode_float(4, p.x)
	b.encode_float(8, p.y)
	b.encode_float(12, p.z)
	b.encode_float(16, yaw)
	b.encode_u8(20, GhostCodec.state_byte(0, false, 1))
	return b


## Run for `secs`, friends trotting ahead of us (so they're in view), our runner moving on.
func _live(lv: Level, secs: float, run := false) -> void:
	var until := Time.get_ticks_msec() + int(secs * 1000.0)
	var p := lv.player
	var fwd := -p.global_transform.basis.z
	while Time.get_ticks_msec() < until:
		var now := Time.get_ticks_msec()
		var k := 0
		for e in _ends:
			var at := p.global_position + fwd * (5.0 + k * 3.0) + p.global_transform.basis.x * (1.5 - k * 3.0)
			e.send(0, _pos(now, at, p.yaw))
			k += 1
		if run and not p.manual:
			var i := PlayerInput.new()
			i.move_y = PlayerInput.MOVE_Q
			p.input_source = func(): return i
		await get_tree().create_timer(0.05).timeout
	p.input_source = Callable()


func _ev(l, ev: Dictionary) -> void:
	l.send(1, JSON.stringify(ev).to_utf8_buffer())


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--out="):
			out = a.substr(6)
	DirAccess.make_dir_recursive_absolute(out)
	Boards.api = ""
	var keep_profile: Dictionary = Boards.get("_profile")
	Boards.set("_profile", {"name": "Abhi"})  # (in memory only)
	var mpath := "res://data/maps/city_8148_gear.json"
	var mtext := FileAccess.get_file_as_string(mpath) if FileAccess.file_exists(mpath) \
			else FileAccess.get_file_as_bytes(mpath + ".gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
	Menu.booted = true
	var lv := MapBuilder.build(JSON.parse_string(mtext))
	lv.map_path = mpath
	add_child(lv)
	for i in 30:
		await get_tree().process_frame
	var ko = Coop.ko
	ko.card_s = 3.0
	var a1 := CoopLink.loop_pair()
	var a2 := CoopLink.loop_pair()
	_ends = [a1[1], a2[1]]
	var me := Boards.full_name()
	Coop.use_links({"id": "K7Q2M", "level": mpath, "host": me,
		"members": [{"name": me, "at": 1}, {"name": "Kai", "at": 2}, {"name": "Sprite", "at": 3}]}, {"Kai": a1[0], "Sprite": a2[0]})
	Coop.level_ready(lv)
	for i in 10:
		await get_tree().process_frame  # (the links open)
	ko.set_cfg("knockout", true)
	ko.fixed_path = mpath  # (every round here: the capture's level doesn't change)
	ko.new_game(mpath)
	await _live(lv, 0.5)
	for e in _ends:
		_ev(e, {"t": "ko_ready", "n": 1})
	await _live(lv, 1.2)
	await _shot("1_round1_count")
	await _live(lv, 3.0)
	await _live(lv, 2.5, true)
	await _shot("2_racing")
	var rid := int(Coop.race.get("id", 0))
	_ev(_ends[0], {"t": "fin", "ticks": 4944, "race": rid})
	await _live(lv, 0.3)
	Coop.finished(5262)
	await _live(lv, 0.6)
	await _shot("3_card")
	print("STAGE ", ko.stage(), " out ", ko.st.get("result", {}).get("out"))
	await _live(lv, 3.5)
	_ev(_ends[0], {"t": "ko_ready", "n": 2})
	_ev(_ends[1], {"t": "ko_ready", "n": 2})
	await _live(lv, 1.0)
	print("ROUND ", ko.st.get("n"), " twist ", ko.twist())
	await _shot("4_round2_count")
	await _live(lv, 3.0)
	await _live(lv, 2.0, true)
	await _shot("5_round2_racing")
	_ev(_ends[0], {"t": "fin", "ticks": 5100, "race": int(Coop.race.get("id", 0))})
	await _live(lv, 1.0)
	await _shot("6_card2")
	await _live(lv, 3.5)
	await _shot("7_winner")
	print("WINNER ", ko.st.get("winner"))
	Coop.leave()
	Boards.set("_profile", keep_profile)
	get_tree().quit()
