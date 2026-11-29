extends Node
## Autoload "Replays": saved and shared runs (owner 2026-11-23: "saving and sharing replays is a good
## idea"). Every finish leaves its ghost here (ghost_run.gd); the results screen saves it, and a
## saved run can be watched again (ReplayView, the same viewer as 1v1 and the results), shared as a
## link (bezel-playtest.vercel.app/r/<id> opens the browser game straight into it) and raced (its
## ghost stands in for the board's #1). Saved runs live in user://replays.json; signed in, each is
## also kept on the server (lib/replays.js, up to 50) under an id, which is its link, and the
## account's list follows you to another browser or computer.

signal changed  ## the list moved (menus redraw)

const FILE := "user://replays.json"
const MAX := 20  ## (the server keeps this many too: lib/replays.js MAX_PER)
const COLOR := Color("#ffd21f")  ## a shared run's runner and its rival ghost: Drift yellow

var last := {}  ## the newest finish: {level, ticks, ghost (GhostCodec text), at}
var saved: Array = []  ## [{id, level, ticks, ghost, at, name}] newest first; id "" till uploaded
var rival := {}  ## "Race this run": {level, name, ticks, ghost (decoded)}; ghost_run.gd races it
var error := ""
var _watch := {}  ## the run being loaded to watch, and where to go after
var _old_scene := 0
var _loading := false


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	if FileAccess.file_exists(FILE):
		var d = JSON.parse_string(FileAccess.get_file_as_string(FILE))
		if d is Array:
			saved = d.filter(func(e): return e is Dictionary and (String(e.get("ghost", "")) != "" or String(e.get("id", "")) != ""))
	if OS.has_feature("web"):
		var q = JavaScriptBridge.eval("new URLSearchParams(window.location.search).get('replay') || ''", true)
		if q is String and q != "":
			_open_link.call_deferred(String(q))


func _store() -> void:
	var f := FileAccess.open(FILE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(saved))
		f.close()
	changed.emit()


## The newest finish (ghost_run.gd).
func finished(level: String, ticks: int, ghost: String) -> void:
	last = {"level": level, "ticks": ticks, "ghost": ghost, "at": int(Time.get_unix_time_from_system())}


func is_saved(r: Dictionary) -> bool:
	return saved.any(func(e): return int(e.get("at", 0)) == int(r.get("at", -1)) and String(e.get("level", "")) == String(r.get("level", "")))


## Save the newest finish: here at once, and on the server when signed in. done(err) ("" or why not).
func save_last(done := Callable()) -> void:
	if last.is_empty() or is_saved(last):
		if done.is_valid():
			done.call("")
		return
	if saved.size() >= MAX:
		error = "You have %d saved replays. Delete one first." % MAX
		if done.is_valid():
			done.call(error)
		return
	var e := last.duplicate()
	e["id"] = ""
	e["name"] = Boards.full_name()
	saved.push_front(e)
	_store()
	_upload(e, done)


func _can_upload() -> bool:
	return Boards.online() and bool(Boards.call("_can_sync"))


func _post(body: Dictionary, done: Callable) -> void:
	body["name"] = Boards.full_name()
	body["token"] = String(Boards.get("_profile").get("token", ""))
	Boards.call("_req", "/replay", HTTPClient.METHOD_POST, JSON.stringify(body), func(c: int, out):
		done.call(c, out if out is Dictionary else {}))


func _upload(e: Dictionary, done := Callable()) -> void:
	if String(e.get("id", "")) != "" or not _can_upload():
		if done.is_valid():
			done.call("" if String(e.get("id", "")) != "" else "Saved here. Sign in to share it.")
		return
	_post({"level": e["level"], "ticks": int(e["ticks"]), "ghost": e["ghost"]}, func(c: int, out: Dictionary):
		var err := ""
		if c == 200 and String(out.get("id", "")) != "":
			e["id"] = String(out["id"])
			_store()
		else:
			err = String(out.get("error", "Couldn't reach the server")) if c != 0 else "Couldn't reach the server"
			err = err[0].to_upper() + err.substr(1)
		if done.is_valid():
			done.call(err))


## Where the site is (the share link's start).
func site() -> String:
	if OS.has_feature("web"):
		var o = JavaScriptBridge.eval("window.location.origin", true)
		if o is String and o.begins_with("http"):
			return o
	var s := String(Client.config.get("site", ""))
	return s if s != "" else "https://bezel-playtest.vercel.app"


func link(e: Dictionary) -> String:
	return "%s/r/%s" % [site().trim_suffix("/"), String(e.get("id", ""))] if String(e.get("id", "")) != "" else ""


## Copy a saved run's link (uploading it first if it isn't yet). done(link, err).
func share(e: Dictionary, done: Callable) -> void:
	if String(e.get("id", "")) != "":
		DisplayServer.clipboard_set(link(e))
		done.call(link(e), "")
		return
	_upload(e, func(err: String):
		if err == "" and String(e.get("id", "")) != "":
			DisplayServer.clipboard_set(link(e))
		done.call(link(e), err))


func remove(e: Dictionary) -> void:
	saved.erase(e)
	_store()
	if String(e.get("id", "")) != "" and _can_upload():
		_post({"op": "del", "id": String(e["id"])}, func(_c: int, _o: Dictionary): pass)


## The account's saved runs from the server, added to the list (their ghosts come when watched).
func sync(done := Callable()) -> void:
	if not _can_upload():
		if done.is_valid():
			done.call()
		return
	_post({"op": "mine"}, func(c: int, out: Dictionary):
		if c == 200:
			var have := {}
			for e in saved:
				have[String(e.get("id", ""))] = true
			for r in out.get("replays", []):
				if r is Dictionary and not have.has(String(r.get("id", ""))):
					saved.append({"id": String(r["id"]), "level": String(r.get("level", "")), "ticks": int(r.get("ticks", 0)),
						"ghost": "", "at": int(float(r.get("at", 0)) / 1000.0), "name": Boards.full_name()})
			saved.sort_custom(func(a, b): return int(a.get("at", 0)) > int(b.get("at", 0)))
			_store()
		if done.is_valid():
			done.call())


## A run's ghost, from here or from its link. done(e with ghost, err).
func fetch(e: Dictionary, done: Callable) -> void:
	if String(e.get("ghost", "")) != "":
		done.call(e, "")
		return
	Boards.call("_req", "/replay?id=%s" % String(e.get("id", "")), HTTPClient.METHOD_GET, "", func(c: int, out):
		if c == 200 and out is Dictionary and out.get("replay") is Dictionary:
			var r: Dictionary = out["replay"]
			for k in ["level", "ticks", "ghost", "name"]:
				e[k] = r.get(k, e.get(k))
			e["at"] = int(e.get("at", int(float(r.get("at", 0)) / 1000.0)))
			done.call(e, "")
		else:
			done.call(e, "That replay's gone." if c == 404 else "Couldn't reach the server."))


func city_label(level: String) -> String:
	if level.contains("/city_"):
		return Versus.city_name(level)
	for r in Level.routes_list():
		if String((r as Dictionary).get("path", "")) == level:
			return String(r.get("name", level.get_file().get_basename()))
	return level.get_file().get_basename().capitalize()


## Watch a run: load its city, play it in the replay viewer, then `after` ("account", "link", "results").
func watch(e: Dictionary, after: String) -> void:
	fetch(e, func(r: Dictionary, err: String):
		if err != "":
			error = err
			changed.emit()
			return
		if not _level_ok(String(r.get("level", ""))):
			error = "That replay's city isn't in this version of the game."
			changed.emit()
			return
		error = ""
		_watch = {"run": r, "after": after}
		_load(String(r["level"]), "Replay · %s" % city_label(String(r["level"]))))


## Race a run: load its city with it as the ghost to beat.
func race(e: Dictionary) -> void:
	fetch(e, func(r: Dictionary, err: String):
		if err != "" or not _level_ok(String(r.get("level", ""))):
			error = err if err != "" else "That replay's city isn't in this version of the game."
			changed.emit()
			return
		var g := GhostCodec.decode(String(r.get("ghost", "")))
		if g.is_empty():
			return
		rival = {"level": String(r["level"]), "name": String(r.get("name", "")).get_slice("#", 0), "ticks": int(r.get("ticks", 0)), "ghost": g}
		_watch = {}
		_load(String(r["level"]), city_label(String(r["level"]))))


func _level_ok(path: String) -> bool:
	return Coop.call("_level_ok", path)


func _load(path: String, title: String) -> void:
	_old_scene = get_tree().current_scene.get_instance_id() if get_tree().current_scene else 0
	_loading = true
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		await ld.begin(title)
	get_tree().paused = false
	if path.ends_with(".json"):
		MapPlay.pending = path
		get_tree().change_scene_to_file.call_deferred("res://scenes/map_play.tscn")
	else:
		get_tree().change_scene_to_file.call_deferred(path)


func _process(_dt: float) -> void:
	if not _loading:
		return
	var cur := get_tree().current_scene
	if cur == null or cur.get_instance_id() == _old_scene:
		return
	var ld := get_node_or_null(^"/root/Loading")
	if ld and bool(ld.call("is_up")) and DisplayServer.get_name() != "headless":
		return
	var lv: Level = cur as Level
	if lv == null:
		for n in cur.find_children("*", "Node3D", true, false):
			if n is Level:
				lv = n
				break
	if lv == null or lv.player == null or not lv.is_node_ready():
		return
	_loading = false
	if lv.menu:
		lv.menu.set("_at_title", false)
	if _watch.is_empty():
		return  # (a race: the level runs as usual, ghost_run.gd picks up the rival)
	_play(lv)


func _play(lv: Level) -> void:
	var r: Dictionary = _watch["run"]
	var after := String(_watch["after"])
	var g := GhostCodec.decode(String(r.get("ghost", "")))
	if g.is_empty():
		return
	lv.player.manual = true
	var who := String(r.get("name", "")).get_slice("#", 0)
	print("REPLAY watching %s · %s · %d ticks" % [String(r.get("id", "")), String(r.get("level", "")), int(r.get("ticks", 0))])
	var rv := ReplayView.new()
	rv.level = lv
	rv.runners = [{"name": "You" if who.to_lower() == Boards.display_name().to_lower() else who, "ghost": g, "color": COLOR}]
	rv.closed.connect(func():
		_watch = {}
		if is_instance_valid(lv) and lv.menu:
			lv.menu.call("open_replay_done", r, after))
	lv.add_child(rv)


## The run that's been shared to us by link (?replay=<id>): watch it once the game's up.
func _open_link(id: String) -> void:
	if not RegEx.create_from_string("^[A-Za-z2-9]{8}$").search(id):
		return
	# (till the game's up, however long the first load takes: a fixed 600 frames ran out on an uncached
	# load, and the link did nothing; owner 2026-11-23)
	var t0 := Time.get_ticks_msec()
	while not (Menu.booted and get_tree().current_scene != null):
		await get_tree().process_frame
		if Time.get_ticks_msec() - t0 > 180000:
			return
	for i in 10:  # (a beat for the title to settle)
		await get_tree().process_frame
	watch({"id": id.to_upper(), "ghost": ""}, "link")
