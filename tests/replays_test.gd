extends Node
## Saved replays (scripts/net/replays.gd) without a server: a finish is kept as the newest run; Save
## keeps it here (signed out: no link yet); the results' row and the Replays screens draw; racing a
## saved run in its own city puts it in the #1's place; deleting it takes it off; the cap holds.
##   godot --headless --path . res://tests/test_main.tscn -- --test=replays

var t := T.new("replays")


func _frames(n: int) -> void:
	for i in n:
		await get_tree().process_frame


func _ready() -> void:
	Boards.api = ""
	var keep: Array = Replays.saved.duplicate()
	Replays.saved = []
	var lv: Level = load("res://levels/demo_level.tscn").instantiate()
	add_child(lv)
	await _frames(5)
	var g := GhostCodec.make()
	g["pos"] = PackedVector3Array([Vector3.ZERO, Vector3(0, 0, -1), Vector3(0, 0, -2)])
	g["yaw"] = PackedFloat32Array([0.0, 0.0, 0.0])
	g["state"] = PackedByteArray([0, 0, 0])
	g["ticks"] = 1200
	var text := GhostCodec.encode(g)
	Replays.finished(lv.route_path(), 1200, text)
	t.check("a finish is the newest run", int(Replays.last.get("ticks", 0)) == 1200 and Replays.last.get("level") == lv.route_path(), str(Replays.last.get("level")))
	var box := {"err": "?"}
	Replays.save_last(func(e: String): box["err"] = e)
	t.check("saved here; signed out, no link yet (and it says so)", Replays.saved.size() == 1 and String(Replays.saved[0].get("id", "")) == ""
		and String(box["err"]).contains("Sign in"), str(box["err"]))
	t.check("saved once, however many times you press it", (func():
		Replays.save_last()
		return Replays.saved.size() == 1).call(), "")
	t.check("it's on disk", FileAccess.get_file_as_string(Replays.FILE).contains(text), "")
	var m: Menu = lv.menu
	if m == null:
		# (headless: the level makes no menu; one like the level's own)
		m = Menu.new()
		m.level = lv
		lv.add_child(m)
		lv.menu = m
		await _frames(2)
	m.open_results({"stats": RunStats.new(), "rank": 0, "prev_splits": {}, "par": lv.par(), "ticks": 1200, "prev_best": -1,
		"secrets": 0, "secrets_total": 0, "closing": ""})
	await _frames(2)
	var labels := m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("results: the replay row says it's saved", labels.has("Replay saved") or labels.has("Copy replay link"), str(labels.filter(func(x): return String(x).contains("eplay"))))
	m.call("open_replays")
	await _frames(2)
	labels = m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("the Replays list shows it, marked as on this computer", labels.any(func(x): return String(x).contains(RunStats.fmt(1200))) and labels.any(func(x): return String(x).ends_with("on this computer")), "")
	m.set("_rp_cur", Replays.saved[0])
	m.call("open_replays")
	await _frames(2)
	labels = m.find_children("*", "Label", true, false).map(func(l): return (l as Label).text)
	t.check("its page: watch, race, copy link, delete, back", ["Watch", "Race this run", "Copy link", "Delete", "Back"].all(func(x): return labels.has(x)), str(labels))
	m.call("_race_replay", Replays.saved[0])
	await _frames(3)
	var gr: GhostRun = lv.find_children("*", "GhostRun", true, false)[0] if not lv.find_children("*", "GhostRun", true, false).is_empty() else null
	t.check("race this run: it's the ghost to beat here", String(Replays.rival.get("level", "")) == lv.route_path() and int(Replays.rival.get("ticks", 0)) == 1200
		and (gr == null or int((gr.get("_world") as Dictionary).get("ticks", 0)) == 1200), str(Replays.rival.get("ticks")))
	Replays.remove(Replays.saved[0])
	t.check("deleted: off the list", Replays.saved.is_empty(), "")
	for i in Replays.MAX:
		Replays.finished(lv.route_path(), 1300 + i, text)
		Replays.last["at"] = 1000 + i
		Replays.save_last()
	var full := {"err": ""}
	Replays.finished(lv.route_path(), 1999, text)
	Replays.last["at"] = 99999
	Replays.save_last(func(e: String): full["err"] = e)
	t.check("the cap holds (%d), and says why" % Replays.MAX, Replays.saved.size() == Replays.MAX and String(full["err"]).contains("Delete one"), str(full["err"]))
	Replays.saved = keep
	Replays.call("_store")
	Replays.rival = {}
	t.finish(get_tree())
