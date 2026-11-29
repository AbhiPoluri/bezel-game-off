extends Node
## Knockout (scripts/net/knockout.gd) for three players over loopback links (CoopLink.loop_pair): this
## game is one player, Kai's and Sprite's ends are driven from here.
##   A · we host: the lobby's choice reaches the others, round 1 waits for everyone to load, a race,
##       the last one in (Sprite) is out, the card, round 2 with a twist on the run, Kai leaves
##       mid-round (out: we win at once), the winner screen, Play again, Back to free run.
##   B · Kai hosts: only Kai's word counts (Sprite's fake snapshot is ignored), we say ready to Kai,
##       we finish last and are out, next round we watch only the ones still in (and the out runner
##       is off the course), Kai leaves and the game carries on with us running it (next in join
##       order), and Sprite, the last one standing, wins.
##   godot --headless --path . res://tests/test_main.tscn -- --test=knockout

var t := T.new("knockout")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _secs(s: float) -> void:
	await get_tree().create_timer(s).timeout


func _ev(l, ev: Dictionary) -> void:
	l.send(1, JSON.stringify(ev).to_utf8_buffer())


## Events on a friend's end of the link (channel 1), as dictionaries; `t` only those of that type.
func _got(l, ty := "") -> Array:
	var out := []
	for pk in l.recv():
		if int(pk[0]) != 1:
			continue
		var d = JSON.parse_string((pk[1] as PackedByteArray).get_string_from_utf8())
		if d is Dictionary and (ty == "" or String(d.get("t", "")) == ty):
			out.append(d)
	return out


func _pos(ms: int, p: Vector3) -> PackedByteArray:
	var b := PackedByteArray()
	b.resize(21)
	b.encode_u32(0, ms)
	b.encode_float(4, p.x)
	b.encode_float(8, p.y)
	b.encode_float(12, p.z)
	b.encode_float(16, 0.0)
	b.encode_u8(20, 0)
	return b


## Keep friends' runners alive (positions), so watching them works and silence doesn't drop them.
func _beat(links: Array) -> void:
	for i in links.size():
		links[i].send(0, _pos(Time.get_ticks_msec(), Vector3(2.0 + i, 1.0, -3.0 - i)))


func _wait_go(links: Array) -> void:
	var until := Time.get_ticks_msec() + int(Coop.RACE_COUNT_MS) + 400
	while Time.get_ticks_msec() < until:
		_beat(links)
		await _secs(0.1)


func _ready() -> void:
	Boards.api = ""
	var keep_profile: Dictionary = Boards.get("_profile")
	Boards.set("_profile", {"name": "Tester"})  # (in memory only: never saved)
	var ko = Coop.ko
	ko.card_s = 1.0
	ko.grace_s = 0.4
	ko.ready_s = 3.0
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	var me := Boards.full_name()
	var path := lv.route_path()
	var members := [{"name": me, "at": 1.0}, {"name": "Kai", "at": 2.0}, {"name": "Sprite", "at": 3.0}]

	# ---- A: we host ----------------------------------------------------------------------------
	var a1 := CoopLink.loop_pair()
	var a2 := CoopLink.loop_pair()
	var kai = a1[1]
	var spr = a2[1]
	Coop.use_links({"id": "KOA", "level": path, "host": me, "members": members}, {"Kai": a1[0], "Sprite": a2[0]})
	Coop.level_ready(lv)
	await _frames(3)
	_got(kai)
	_got(spr)
	ko.set_cfg("knockout", true)
	await _frames(1)
	var cf := _got(kai, "ko_cfg")
	t.check("lobby: the host's choice (Knockout, twists) goes to everyone", cf.size() == 1 and String(cf[0]["mode"]) == "knockout" and bool(cf[0]["twists"]) and _got(spr, "ko_cfg").size() == 1, str(cf))
	ko.new_game(path)
	await _frames(2)
	var snap := _got(kai, "ko")
	t.check("round 1: everyone's told: round 1, this level, no twist, three in", snap.size() >= 1 and int(snap[-1]["st"]["n"]) == 1
		and String(snap[-1]["st"]["path"]) == path and String(snap[-1]["st"]["twist"]) == "" and (snap[-1]["st"]["alive"] as Array).size() == 3, str(snap))
	_got(spr)
	await _secs(0.5)
	t.check("round 1: the race waits for everyone to load", ko.stage() == "loading" and not Coop.racing(), ko.stage())
	_ev(kai, {"t": "ko_ready", "n": 1})
	_ev(spr, {"t": "ko_ready", "n": 1})
	await _frames(4)
	t.check("round 1: all in: the race starts, both told", ko.stage() == "racing" and Coop.racing() and _got(kai, "race").size() == 1 and _got(spr, "race").size() == 1, ko.stage())
	t.check("round 1: the panel says the round", ko.heading("0:00.00") == "KNOCKOUT · ROUND 1 · 3 LEFT · 0:00.00", ko.heading("0:00.00"))
	await _wait_go([kai, spr])
	var rid := int(Coop.race["id"])
	_ev(kai, {"t": "fin", "ticks": 2200, "race": rid})
	await _frames(3)
	t.check("round 1: one in, two still running: not over", ko.stage() == "racing", ko.stage())
	Coop.finished(2100)
	await _frames(4)
	t.check("round 1: two of three in: a beat for a close last finish first", ko.stage() == "racing", ko.stage())
	await _secs(1.3)  # (the 1 s grace for a close last finish, d32c8a0)
	t.check("round 1: two of three in: the last one (Sprite) is out", ko.stage() == "card" and String(ko.st["result"]["out"]) == "Sprite"
		and not ko.is_alive("Sprite") and ko.alive().size() == 2, str(ko.st.get("result")))
	var ord: Array = ko.st["result"]["order"]
	t.check("round 1: the card's places: us 2100, Kai 2200, Sprite", ord.size() == 3 and String(ord[0][0]) == me and int(ord[1][1]) == 2200 and String(ord[2][0]) == "Sprite", str(ord))
	var cs := _got(spr, "ko")
	t.check("round 1: Sprite hears they're out", not cs.is_empty() and String(cs[-1]["st"]["stage"]) == "card" and String(cs[-1]["st"]["result"]["out"]) == "Sprite", "")
	_got(kai)
	# round 2: a twist
	var until := Time.get_ticks_msec() + int(ko.card_s * 1000.0) + 800
	while ko.stage() == "card" and Time.get_ticks_msec() < until:
		_beat([kai, spr])
		await _secs(0.1)
	t.check("round 2: after the card, the next round", int(ko.st["n"]) == 2 and ko.stage() == "loading", "%s %s" % [ko.st.get("n"), ko.stage()])
	t.check("round 2: no twist rolled (twists are easter-egg cities now)", ko.twist() == "", ko.twist())
	t.check("round 2: the out runner is off the course", not ko.racing_name("sprite") and ko.racing_name("kai"), "")
	_ev(kai, {"t": "ko_ready", "n": 2})
	_ev(spr, {"t": "ko_ready", "n": 2})
	await _frames(4)
	t.check("round 2: racing", ko.stage() == "racing" and Coop.racing(), ko.stage())
	var order2: Array = Coop.call("_race_order")
	t.check("round 2: the places only count the ones still in", order2.size() == 2 and not order2.has("sprite"), str(order2))
	await _wait_go([kai, spr])
	# Kai leaves mid-round: out, and we're the last one standing
	_ev(kai, {"t": "bye"})
	await _frames(4)
	t.check("leaving: Kai left mid-round: out (left), we win at once", ko.stage() == "won" and String(ko.st["winner"]) == me
		and (ko.st["out"] as Array).any(func(o): return String(o[0]) == "Kai" and String(o[2]) == "left"), "%s %s" % [ko.stage(), ko.st.get("winner")])
	t.check("winner: Sprite's told who won", _got(spr, "ko").any(func(d): return String(d["st"]["stage"]) == "won" and String(d["st"]["winner"]) == me), "")
	t.check("winner: the host has Play again", ko._buttons.get_child_count() == 2 and (ko._buttons.get_child(0) as Button).text == "Play again", "")
	ko.play_again()
	await _frames(2)
	t.check("play again: a new game with everyone still here (us, Sprite), round 1", int(ko.st["n"]) == 1 and ko.alive().size() == 2 and ko.stage() == "loading", str(ko.st.get("alive")))
	t.check("play again: Sprite's told", _got(spr, "ko").any(func(d): return int(d["st"]["n"]) == 1 and (d["st"]["alive"] as Array).has("Sprite")), "")
	ko.fixed_path = "res://data/maps/city_8148_gear.json"
	ko.st["fixed"] = ko.fixed_path
	t.check("a city the host picked is every round's", ko.call("_round_city") == ko.fixed_path, str(ko.call("_round_city")))
	ko.end_game()
	await _frames(2)
	t.check("back to free run: the game's over for everyone", not ko.active() and _got(spr, "ko_end").size() == 1 and lv.Mutators.current == "", "")
	Coop.leave()

	# ---- B: Kai hosts ----------------------------------------------------------------------------
	var b1 := CoopLink.loop_pair()
	var b2 := CoopLink.loop_pair()
	kai = b1[1]
	spr = b2[1]
	var bm := [{"name": "Kai", "at": 1.0}, {"name": me, "at": 2.0}, {"name": "Sprite", "at": 3.0}]
	Coop.use_links({"id": "KOB", "level": path, "host": "Kai", "members": bm}, {"Kai": b1[0], "Sprite": b2[0]})
	Coop.level_ready(lv)
	await _frames(3)
	_got(kai)
	_ev(kai, {"t": "ko_cfg", "mode": "knockout", "twists": false})
	_ev(spr, {"t": "ko_cfg", "mode": "free", "twists": true})
	await _frames(3)
	t.check("guest: the lobby's choice is the host's (Sprite's is ignored)", ko.knockout_picked() and not bool(ko.cfg["twists"]), str(ko.cfg))
	var s1 := {"n": 1, "stage": "loading", "path": path, "twist": "", "alive": ["Kai", me, "Sprite"], "out": [], "order": ["Kai", me, "Sprite"],
		"host": "Sprite", "result": {}, "winner": "", "players": 3}
	_ev(spr, {"t": "ko", "st": s1})
	await _frames(3)
	t.check("guest: a snapshot from someone not running the game is ignored", not ko.active(), "")
	var bad := s1.duplicate(true)
	bad["host"] = "Kai"
	bad["path"] = "res://scenes/map_editor.tscn"
	_ev(kai, {"t": "ko", "st": bad})
	await _frames(3)
	t.check("guest: ...and one naming a scene that isn't a level", not ko.active(), "")
	s1["host"] = "Kai"
	_ev(kai, {"t": "ko", "st": s1})
	await _frames(4)
	t.check("guest: Kai's round 1: we're in it and say ready to Kai", ko.active() and ko.stage() == "loading" and _got(kai, "ko_ready").size() == 1, "%s %s %s" % [ko.active(), ko.stage(), ko.st])
	_ev(kai, {"t": "race", "id": 77})
	var s1r := s1.duplicate(true)
	s1r["stage"] = "racing"
	_ev(kai, {"t": "ko", "st": s1r})
	await _frames(3)
	t.check("guest: Kai's race starts here", Coop.racing() and int(Coop.race["id"]) == 77, "")
	t.check("guest: the 3-2-1 says the round", ko.countdown_line() == "Round 1", ko.countdown_line())
	await _wait_go([kai, spr])
	var s1c := s1.duplicate(true)
	s1c["stage"] = "card"
	s1c["alive"] = ["Kai", "Sprite"]
	s1c["out"] = [[me, 1, "last"]]
	s1c["result"] = {"order": [["Kai", 2000], ["Sprite", 2300], [me, -1]], "out": me, "why": "last"}
	_ev(kai, {"t": "ko", "st": s1c})
	await _frames(3)
	t.check("guest: we're out (the card says so)", ko.stage() == "card" and ko.me_out() and not Coop.racing(), "%s %s %s" % [ko.stage(), ko.me_out(), Coop.racing()])
	var s2 := s1c.duplicate(true)
	s2["n"] = 2
	s2["stage"] = "loading"
	s2["result"] = {}
	_ev(kai, {"t": "ko", "st": s2})
	await _frames(3)
	_ev(kai, {"t": "race", "id": 78})
	await _wait_go([kai, spr])
	await _frames(4)
	t.check("guest, out: at GO we watch someone still in", Coop.spectating() and ko.is_alive(String(Coop.get("_spec_who"))), "%s %s %s" % [Coop.get("_spec_who"), ko.stage(), Coop.race])
	Coop.finished(1500)
	await _frames(2)
	t.check("guest, out: a finish of ours isn't a place", not (Coop.race.get("fins", {}) as Dictionary).has(me.to_lower()), str(Coop.race))
	# Kai (running it) leaves: we're next in the join order and carry it on; Sprite's the last one standing
	_ev(kai, {"t": "bye"})
	await _frames(4)
	t.check("host left: we run the game now (next in join order)", ko.am_boss() and String(ko.st["host"]) == me, String(ko.st.get("host")))
	t.check("host left mid-round: out (left), Sprite's the last one standing and wins", ko.stage() == "won" and String(ko.st["winner"]) == "Sprite", "%s %s" % [ko.stage(), ko.st.get("winner")])
	t.check("host left: Sprite hears it from us", _got(spr, "ko").any(func(d): return String(d["st"]["host"]) == me and String(d["st"]["stage"]) == "won"), "")
	Coop.leave()
	t.check("leaving: idle, no game", Coop.phase == "idle" and not ko.active(), "")
	Boards.set("_profile", keep_profile)
	t.finish(get_tree())
