extends Node
## Co-op free run (scripts/net/coop.gd) for a group, over in-process loopback links (CoopLink.loop_pair):
## this game is one player, two friends' ends are driven from here. Each friend's runner shows where
## their packets put it; their finishes land on the panel; our finish goes to both and we're back on
## the line (no results); bad packets are ignored; one friend saying bye leaves the other connected;
## a friend going quiet is dropped.
##   godot --headless --path . res://tests/test_main.tscn -- --test=coop

var t := T.new("coop")


func _pos_packet(ms: int, p: Vector3, yaw: float, state := 0) -> PackedByteArray:
	var b := PackedByteArray()
	b.resize(21)
	b.encode_u32(0, ms)
	b.encode_float(4, p.x)
	b.encode_float(8, p.y)
	b.encode_float(12, p.z)
	b.encode_float(16, yaw)
	b.encode_u8(20, state)
	return b


func _between(n: int, lo: int, hi: int) -> bool:
	return n >= lo and n <= hi


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ev(l, ev: Dictionary) -> void:
	l.send(1, JSON.stringify(ev).to_utf8_buffer())


func _got(l, ch: int, has := "") -> Array:
	return l.recv().filter(func(pk): return int(pk[0]) == ch and (has == "" or (pk[1] as PackedByteArray).get_string_from_utf8().contains(has)))


func _ready() -> void:
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	var p1 := CoopLink.loop_pair()
	var p2 := CoopLink.loop_pair()
	var kai = p1[1]
	var sprite = p2[1]
	Coop.use_links({"id": "TESTS", "level": lv.route_path()}, {"Kai": p1[0], "Sprite": p2[0]})
	Coop.level_ready(lv)
	await _frames(3)
	t.check("in a session with two friends, both connected", Coop.playing() and Coop.connected().size() == 2, "%s %d" % [Coop.phase, Coop.connected().size()])
	t.check("we say hello to each", _got(kai, 1, "\"hi\"").size() == 1 and _got(sprite, 1, "\"hi\"").size() == 1, "")
	# both friends run: Kai along x, Sprite along z, 20 packets a second
	var base := Time.get_ticks_msec()
	for i in 30:
		kai.send(0, _pos_packet(base + i * 50, Vector3(float(i), 1.0, 0.0), 0.5))
		sprite.send(0, _pos_packet(base + 7 + i * 50, Vector3(0.0, 2.0, float(i)), 1.0, GhostCodec.state_byte(0, false, 2)))
		await get_tree().create_timer(0.05).timeout
	await _frames(3)
	var rk: GhostRunner = (Coop.peers["kai"] as Object).get("runner")
	var rs: GhostRunner = (Coop.peers["sprite"] as Object).get("runner")
	var pk := rk.global_position if is_instance_valid(rk) else Vector3(-99, -99, -99)
	var ps := rs.global_position if is_instance_valid(rs) else Vector3(-99, -99, -99)
	t.check("Kai's runner follows Kai's packets (a little behind)", pk.x > 24.0 and pk.x <= 29.01 and absf(pk.y - 1.0) < 0.01, str(pk))
	t.check("Sprite's runner follows Sprite's", ps.z > 24.0 and ps.z <= 29.01 and absf(ps.y - 2.0) < 0.01, str(ps))
	t.check("their runners are in the level, each in the colour of the gear they're in", is_instance_valid(rk) and rk.get_parent() == lv
		and rk.tint.is_equal_approx(Tuning.band_color(0)) and rs.tint.is_equal_approx(Tuning.band_color(2)), "%s %s" % [rk.tint if is_instance_valid(rk) else null, rs.tint if is_instance_valid(rs) else null])
	t.check("standing still, our runner goes to both a couple of times a second", _between(_got(kai, 0).size(), 2, 6) and _between(_got(sprite, 0).size(), 2, 6), "")
	# moving: about 20 a second
	for i in 30:
		lv.player.global_position += Vector3(0.1, 0, 0)
		await get_tree().create_timer(0.05).timeout
	var nk := _got(kai, 0).size()
	t.check("running, our runner goes to both about 10 a second", _between(nk, 12, 18) and _between(_got(sprite, 0).size(), 12, 18), str(nk))
	# junk
	kai.send(0, PackedByteArray([1, 2, 3]))
	kai.send(0, _pos_packet(base + 9000, Vector3(NAN, 0, 0), 0.0))
	kai.send(1, "not json".to_utf8_buffer())
	await _frames(3)
	t.check("junk packets are ignored", Coop.connected().size() == 2 and is_finite(rk.global_position.x), str(rk.global_position))
	# finishes
	_ev(kai, {"t": "fin", "ticks": 3000})
	_ev(sprite, {"t": "fin", "ticks": 2800})
	await _frames(3)
	_ev(kai, {"t": "fin", "ticks": 3500})
	await _frames(3)
	var kp: Object = Coop.peers["kai"]
	t.check("Kai: last 3500, best stays 3000", int(kp.get("best")) == 3000 and int(kp.get("last")) == 3500 and int(kp.get("runs")) == 2, "")
	t.check("Sprite: 2800", int((Coop.peers["sprite"] as Object).get("best")) == 2800, "")
	lv.running = false
	Coop.finished(2500)
	await _frames(2)
	t.check("our finish goes to both", _got(kai, 1, "2500").size() == 1 and _got(sprite, 1, "2500").size() == 1, "")
	t.check("our best on the panel", Coop.my_best == 2500 and Coop.my_last == 2500, str(Coop.my_best))
	await get_tree().create_timer(1.4).timeout
	t.check("back on the line (the level runs again, no results)", lv.running and lv.run_ticks < 120, "%s %d" % [lv.running, lv.run_ticks])
	# Kai switches tabs: says "away", then nothing for longer than SILENT_S; still in, runner hidden
	_ev(kai, {"t": "away"})
	var quiet_until := Time.get_ticks_msec() + int((Coop.SILENT_S + 1.0) * 1000.0)
	while Time.get_ticks_msec() < quiet_until:
		sprite.send(0, _pos_packet(Time.get_ticks_msec(), Vector3(1, 2, 3), 0.0))  # (Sprite's still on)
		await get_tree().create_timer(0.25).timeout
	t.check("away: Kai's tab is hidden past the silence limit, Kai's still in", Coop.peers.has("kai") and bool((Coop.peers["kai"] as Object).get("away")), "")
	t.check("away: Kai's runner is hidden meanwhile", is_instance_valid(rk) and not rk.want_visible, "")
	_got(kai, 0)
	for i in 10:
		lv.player.global_position += Vector3(0.1, 0, 0)
		await get_tree().create_timer(0.05).timeout
	t.check("away: nothing sent to Kai's hidden tab", _got(kai, 0).is_empty() and _got(sprite, 0).size() >= 6, "")
	_ev(kai, {"t": "back"})
	kai.send(0, _pos_packet(Time.get_ticks_msec(), Vector3(5, 1, 0), 0.0))
	await _frames(4)
	t.check("back: Kai's runner shows again", not bool((Coop.peers["kai"] as Object).get("away")) and rk.want_visible, "")
	# Kai's best run arrives as a ghost: faster than ours (2500), it's the one to race
	var g := GhostCodec.make()
	g["pos"] = PackedVector3Array([Vector3.ZERO, Vector3(0, 0, -1)])
	g["yaw"] = PackedFloat32Array([0.0, 0.0])
	g["state"] = PackedByteArray([0, 0])
	g["ticks"] = 2400
	var rev: int = Coop.ghost_rev
	_ev(kai, {"t": "ghost", "ticks": 2400, "g": GhostCodec.encode(g)})
	await _frames(3)
	var bg := Coop.best_ghost()
	t.check("ghost: Kai's faster best is the run to race", Coop.ghost_rev > rev and String(bg.get("name", "")) == "Kai" and int(bg.get("ticks", 0)) == 2400, str(bg.get("name")))
	_ev(sprite, {"t": "ghost", "ticks": 2600, "g": GhostCodec.encode(g)})
	await _frames(3)
	t.check("ghost: a slower one doesn't take its place", String(Coop.best_ghost().get("name", "")) == "Kai", "")
	_ev(sprite, {"t": "ghost", "ticks": 9, "g": "x".repeat(Coop.GHOST_MAX + 10)})
	await _frames(3)
	t.check("ghost: an oversized one is ignored", String(Coop.best_ghost().get("name", "")) == "Kai", "")
	# Sprite switches the level: everyone goes, times start over
	_ev(sprite, {"t": "level", "path": "res://data/maps/city_8148_gear.json"})
	await _frames(3)
	t.check("level: Sprite switched, we load it", Coop.last_load == "res://data/maps/city_8148_gear.json" and String(Coop.session.get("level", "")) == Coop.last_load, Coop.last_load)
	t.check("level: times and ghosts start over", Coop.my_best == -1 and int((Coop.peers["kai"] as Object).get("best")) == -1 and Coop.best_ghost().is_empty(), "")
	_ev(sprite, {"t": "level", "path": "http://evil/x.json"})
	await _frames(3)
	t.check("level: a level that isn't ours is ignored", Coop.last_load == "res://data/maps/city_8148_gear.json", Coop.last_load)
	_ev(sprite, {"t": "level", "path": "res://scenes/map_editor.tscn"})
	await _frames(3)
	t.check("level: a scene that isn't a level is ignored (the map editor)", Coop.last_load == "res://data/maps/city_8148_gear.json", Coop.last_load)
	Coop.level_ready(lv)
	await _frames(2)
	# Kai leaves; Sprite stays
	_ev(kai, {"t": "bye"})
	await _frames(4)
	t.check("Kai leaves: Kai's runner goes, Sprite stays", not Coop.peers.has("kai") and not is_instance_valid(rk) and Coop.connected().size() == 1 and Coop.playing(), "")
	# Sprite goes quiet (closed the tab): dropped after SILENT_S; we're still in the session
	await get_tree().create_timer(Coop.SILENT_S + 0.6).timeout
	t.check("silence: Sprite's dropped, with a note; the session stays", Coop.connected().is_empty() and Coop.playing() and String(Coop.get("_toast")).ends_with("left"),
		"%s %s" % [Coop.phase, Coop.get("_toast")])
	Coop.leave()
	t.check("leaving: idle", Coop.phase == "idle", Coop.phase)
	# removed by the host: the member list no longer has us -> out, with a note (audit 2026-11-23)
	var p3 := CoopLink.loop_pair()
	Coop.use_links({"id": "TEST3", "level": lv.route_path(), "host": "Kai"}, {"Kai": p3[0]})
	Coop.set("_local", false)
	Coop._meet({"host": "Kai", "locked": true, "members": [{"name": "Kai", "at": 1}]})
	t.check("removed: off the member list, we're out and told so", Coop.phase == "idle" and Coop.error.contains("removed"), "%s %s" % [Coop.phase, Coop.error])
	# a friend the host removed: their runner goes for everyone else
	var p4 := CoopLink.loop_pair()
	Coop.use_links({"id": "TEST4", "level": lv.route_path(), "host": "Me"}, {"Kai": p4[0]})
	await _frames(2)
	Coop.set("_local", false)
	Coop._meet({"host": Boards.full_name(), "locked": false, "members": [{"name": Boards.full_name(), "at": 1}]})
	t.check("a removed friend is dropped for the rest", not Coop.peers.has("kai") and Coop.playing(), str(Coop.peers.keys()))
	Coop.set("_local", true)
	Coop.leave()
	# the host's word over the link: someone removed goes at once (owner 2026-11-23)
	var h1 := CoopLink.loop_pair()
	var h2 := CoopLink.loop_pair()
	Coop.use_links({"id": "TEST5", "level": lv.route_path(), "host": "Kai"}, {"Kai": h1[0], "Sprite": h2[0]})
	await _frames(2)
	_ev(h2[1], {"t": "removed", "who": "Kai"})
	await _frames(2)
	t.check("removed: a word from someone who isn't the host is ignored", Coop.peers.has("kai") and Coop.playing(), str(Coop.peers.keys()))
	_ev(h1[1], {"t": "removed", "who": "Sprite"})
	await _frames(2)
	t.check("removed: the host removes Sprite, Sprite's runner goes at once", not Coop.peers.has("sprite") and Coop.peers.has("kai"), str(Coop.peers.keys()))
	_ev(h1[1], {"t": "removed", "who": Boards.full_name()})
	await _frames(2)
	t.check("removed: the host removes us, we're out and told so", Coop.phase == "idle" and Coop.error.contains("removed"), "%s %s" % [Coop.phase, Coop.error])
	# asking the server: quick while someone's connecting, slow once everyone's in
	var q := CoopLink.loop_pair()
	Coop.use_links({"id": "TEST6", "level": lv.route_path()}, {"Kai": q[0]})
	await _frames(2)
	t.check("poll: everyone connected, every %d s" % int(Coop.POLL_IDLE), Coop.poll_wait() == Coop.POLL_IDLE and Coop.POLL_IDLE >= 10.0, str(Coop.poll_wait()))
	(Coop.peers["kai"] as Object).set("state", "connecting")
	t.check("poll: someone connecting, every %d s" % int(Coop.POLL), Coop.poll_wait() == Coop.POLL, str(Coop.poll_wait()))
	Coop.leave()
	# a race (owner 2026-11-23): the host starts it, everyone goes on 3, places, the finish order, free run again
	var r1 := CoopLink.loop_pair()
	var r2 := CoopLink.loop_pair()
	Coop.use_links({"id": "TEST7", "level": lv.route_path(), "host": Boards.full_name()}, {"Kai": r1[0], "Sprite": r2[0]})
	Coop.level_ready(lv)
	await _frames(3)
	_got(r1[1], 1)
	_got(r2[1], 1)
	_ev(r2[1], {"t": "race", "id": 5})
	await _frames(2)
	t.check("race: a friend who isn't the host can't start one", not Coop.racing(), "")
	Coop.start_race()
	await _frames(2)
	t.check("race: the host starts it, both told", Coop.racing() and _got(r1[1], 1, "\"race\"").size() == 1 and _got(r2[1], 1, "\"race\"").size() == 1, "")
	t.check("race: on the line, held for the 3-2-1", lv.player.manual and lv.run_ticks == 0, str(lv.player.manual))
	await get_tree().create_timer(Coop.RACE_COUNT_MS / 1000.0 + 0.3).timeout
	t.check("race: GO, the clock runs", not lv.player.manual and bool(Coop.race.get("went")) and bool(lv.get("_timing")), str(Coop.race.get("went")))
	var rid := int(Coop.race["id"])
	_ev(r1[1], {"t": "fin", "ticks": 2200, "race": rid})
	_ev(r2[1], {"t": "fin", "ticks": 999, "race": rid + 1})
	await _frames(3)
	t.check("race: Kai's finish is a place; one from another race isn't", (Coop.race["fins"] as Dictionary).has("kai") and not (Coop.race["fins"] as Dictionary).has("sprite"), str(Coop.race["fins"]))
	r2[1].send(0, _pos_packet(Time.get_ticks_msec(), Vector3(3, 1, 0), 0.0))
	await _frames(2)
	Coop.finished(2100)
	await _frames(2)
	t.check("race: our finish goes up with the race's id", _got(r1[1], 1, "\"race\":%d" % rid).size() >= 1, "")
	var ord: Array = Coop.call("_race_order")
	t.check("race: places by time (us 2100, Kai 2200), then the one still running", ord.size() == 3 and ord[0] == Boards.full_name().to_lower() and ord[1] == "kai" and ord[2] == "sprite", str(ord))
	await get_tree().create_timer(1.4).timeout
	t.check("race: done, we watch whoever's still running (Sprite)", Coop.spectating() and String(Coop.get("_spec_who")) == "sprite", str(Coop.get("_spec_who")))
	t.check("race: watching from our own camera, not the runner's", get_viewport().get_camera_3d() == Coop.get("_spec_cam"), "")
	_ev(r2[1], {"t": "fin", "ticks": 2500, "race": rid})
	await _frames(3)
	t.check("race: everyone's in, the finish order's up", Coop.race.has("over") and not Coop.spectating(), str(Coop.race.keys()))
	await get_tree().create_timer(Coop.RACE_SHOW_S + 0.5).timeout
	t.check("race: then free run again, back on the line", Coop.race.is_empty() and lv.running and not lv.player.manual, "")
	# watching from the pause menu in free run; Crouch stops it
	Coop.spectate("kai")
	await _frames(2)
	t.check("watch: free run, a friend picked by name", Coop.spectating() and String(Coop.get("_spec_who")) == "kai" and lv.player.manual, "")
	Coop.end_spectate()
	await _frames(2)
	t.check("watch: stopped, our own camera and controls back", not Coop.spectating() and not lv.player.manual and get_viewport().get_camera_3d() == lv.player.camera, "")
	Coop.set("_local", true)
	Coop.leave()
	# the curve: a friend running a circle (12 m round, 1 lap in 4 s) sent 10 a second, drawn between
	var circ := []
	for k in 41:
		var ang := TAU * k / 40.0
		circ.append([k * 100.0, Vector3(cos(ang), 0.0, sin(ang)) * 12.0, 0.0, 0])
	var lin_err := 0.0
	var cur_err := 0.0
	for k in 300:
		var tt := 200.0 + k * 10.0
		var truth := Vector3(cos(TAU * tt / 4000.0), 0.0, sin(TAU * tt / 4000.0)) * 12.0
		lin_err = maxf(lin_err, (Coop.sample(circ, tt, false)["pos"] as Vector3).distance_to(truth))
		cur_err = maxf(cur_err, (Coop.sample(circ, tt)["pos"] as Vector3).distance_to(truth))
	t.check("curve: closer to the real path than straight lines (cm: %.1f vs %.1f)" % [cur_err * 100.0, lin_err * 100.0], cur_err < lin_err * 0.25, "")
	var jump := [[0.0, Vector3.ZERO, 0.0, 0], [100.0, Vector3(1, 0, 0), 0.0, 0], [200.0, Vector3(200, 0, 0), 0.0, 0], [300.0, Vector3(201, 0, 0), 0.0, 0]]
	var mid := Coop.sample(jump, 150.0)["pos"] as Vector3
	t.check("curve: a jump back to the line snaps, no slide across the map", mid.x < 1.5 or mid.x > 199.0, str(mid))
	var near := Coop.sample(jump, 250.0)["pos"] as Vector3
	t.check("curve: just after a jump, no overshoot from it", near.x > 199.9 and near.x < 201.1, str(near))
	# the relay: only its address goes out, and not where it came from
	var host_c := "candidate:1 1 udp 2122260223 192.168.1.20 50000 typ host generation 0"
	var srflx := "candidate:2 1 udp 1686052607 203.0.113.7 50001 typ srflx raddr 192.168.1.20 rport 50000"
	var rel := "candidate:3 1 udp 41885439 162.159.1.1 3478 typ relay raddr 203.0.113.7 rport 50001 generation 0"
	t.check("relay: only relay candidates count", CoopLink.is_relay(rel) and not CoopLink.is_relay(host_c) and not CoopLink.is_relay(srflx), "")
	t.check("relay: the public address is scrubbed off it", not CoopLink.scrub(rel).contains("203.0.113.7") and CoopLink.scrub(rel).contains("162.159.1.1"), CoopLink.scrub(rel))
	var sdp := "v=0\r\na=candidate:%s\r\na=candidate:%s\r\na=candidate:%s\r\na=end\r\n" % [host_c.substr(10), srflx.substr(10), rel.substr(10)]
	var clean := CoopLink.only_relay_sdp(sdp)
	t.check("relay: an offer keeps only the relay's address", not clean.contains("192.168.1.20") and not clean.contains("203.0.113.7") and clean.contains("162.159.1.1") and clean.contains("a=end"), clean)
	t.finish(get_tree())
