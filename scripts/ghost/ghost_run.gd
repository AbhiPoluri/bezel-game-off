class_name GhostRun
extends Node
## Ghosts in a run (owner: race the best runner's ghost and your own best). The level adds one
## (only when it has a HUD: never in headless sims or tests). It records the run on the run clock
## (level.run_ticks, which starts on the first input: level.gd _await_move/_timing), one sample
## every GhostCodec.STEP ticks, hands a finished run to Boards (your best is kept with its
## ghost, and uploaded), and plays two ghosts in step with the clock: your best (bone) and the
## world's best (the first band's teal). It only reads the player; nothing here touches the sim.

const Mutators := preload("res://scripts/modes/mutators.gd")
const Escape := preload("res://scripts/modes/escape.gd")
const MINE := Color("#e6e4de")
const WORLD := Color("#7ee8dc")

var level: Level
var _pos := PackedVector3Array()
var _yaw := PackedFloat32Array()
var _st := PackedByteArray()
var _recording := false
var _mine := {}  ## decoded
var _world := {}  ## {name, ticks, ghost}
var _g_mine: GhostRunner
var _g_world: GhostRunner
var _after := -1.0  ## run ticks past the finish (the ghosts run on behind the results)


func _ready() -> void:
	level.player.ticked.connect(_on_tick)  # after the level's own handler: run_ticks is this tick's
	level.finished.connect(_on_finished)
	Boards.world_ghost_changed.connect(_on_world)
	_load_mine()
	_on_world(level.route_path())
	Boards.world_ghost(level.route_path())  # (asked once a session per level)


func _route() -> String:
	return level.route_path()


func _load_mine() -> void:
	var b := Boards.local_best(_route())
	_mine = GhostCodec.decode(String(b.get("ghost", ""))) if not b.is_empty() else {}
	if _mine.is_empty():
		if _g_mine:
			_g_mine.queue_free()
			_g_mine = null
		return
	if _g_mine == null:
		_g_mine = _runner(MINE)
	_g_mine.set_tag("your best · %s" % RunStats.fmt(int(b["ticks"])))


func _on_world(lv: String) -> void:
	if lv != _route():
		return
	if String(Replays.rival.get("level", "")) == lv:
		# ("Race this run": a saved or shared run is the one to beat, in the #1's place)
		_world = Replays.rival
		if _g_world == null:
			_g_world = _runner(Replays.COLOR, 1)
		_g_world.set_tag("%s · %s" % [String(_world["name"]), RunStats.fmt(int(_world["ticks"]))])
		return
	if Coop.playing() and not Coop.best_ghost().is_empty():
		return  # (co-op: the session's best stands in for the world's)
	_world = Boards.world_ghost(lv)
	if _world.is_empty():
		return
	if _g_world == null:
		_g_world = _runner(WORLD, 1)  # (its tag a line above your best's when the two run together)
	_g_world.set_tag("#1 %s · %s" % [String(_world["name"]).get_slice("#", 0), RunStats.fmt(int(_world["ticks"]))])


func _runner(c: Color, line := 0) -> GhostRunner:
	var g := GhostRunner.new()
	g.tint = c
	g.tag_line = line
	level.add_child(g)
	return g


func _on_tick(p: Player) -> void:
	if not level._timing or not level.running:
		if level.run_ticks == 0:
			_after = -1.0  # restarted: the ghosts wait at the start again
		return
	var t := level.run_ticks
	if t == 1:
		# (packed arrays are values: kept as members while recording, put together at the finish)
		_pos = PackedVector3Array()
		_yaw = PackedFloat32Array()
		_st = PackedByteArray()
		_recording = true
		_after = -1.0
	if not _recording or (t != 1 and t % GhostCodec.STEP != 0):
		return
	# (sample i is the runner at run tick i * STEP; tick 1 stands in for 0)
	var want := int(t / float(GhostCodec.STEP))
	while _pos.size() <= want:
		_add(p)


func _add(p: Player) -> void:
	_pos.append(p.global_position)
	_yaw.append(p.yaw)
	_st.append(GhostCodec.state_byte(p.move_state, p.crouched, Dims.dim()))


func _on_finished(ticks: int) -> void:
	if not _recording:
		return
	_recording = false
	_after = float(ticks)
	_add(level.player)
	var rec := GhostCodec.make()
	rec["pos"] = _pos
	rec["yaw"] = _yaw
	rec["state"] = _st
	rec["ticks"] = ticks
	var text := GhostCodec.encode(rec)
	if level.practice:
		return  # (a practice run, back to a spot: no replay, best, board time or ghost from it)
	var twist := (Mutators.on() and not Mutators.is_egg()) or Escape.on()  # (a twist or Escape run: no replay, best, board time or ghost from it; co-op still hears of it)
	if not twist:
		Replays.finished(_route(), ticks, text)
	if Versus.in_round():
		Versus.finished_run(ticks, text)
	if Coop.playing():
		Coop.finished(ticks, "" if twist else text)
	if not twist and Boards.finished_run(_route(), ticks, text):
		_mine_next = true  # the new best races you from the next run (not this one's finish)


var _mine_next := false


var _coop_rev := -1


## Co-op: the session's best run (a friend's, when they hold it) takes the world ghost's place.
func _coop_ghost() -> void:
	if not Coop.playing() or Coop.ghost_rev == _coop_rev:
		return
	_coop_rev = Coop.ghost_rev
	var bg := Coop.best_ghost()
	if bg.is_empty():
		_on_world(_route())
		if _g_world and Boards.world_ghost(_route()).is_empty():
			_g_world.queue_free()
			_g_world = null
		return
	_world = bg
	if _g_world == null:
		_g_world = _runner(Coop.COLORS[0], 1)
	_g_world.set_tag("best here · %s · %s" % [String(bg["name"]), RunStats.fmt(int(bg["ticks"]))])


func _process(dt: float) -> void:
	_coop_ghost()
	# (two toggles, owner 2026-11-21: "add a setting toggle for the silhouette, like your pb ghost")
	var on_world := bool(Settings.get_value("video/ghosts"))
	var on_mine := bool(Settings.get_value("video/ghost_mine"))
	var t := 0.0
	if level._timing and level.running:
		t = float(level.run_ticks) + Engine.get_physics_interpolation_fraction()
		if _mine_next:
			_mine_next = false
			_load_mine()
	elif _after >= 0.0:
		_after += dt * 120.0
		t = _after
	elif _mine_next and level.run_ticks == 0:
		_mine_next = false
		_load_mine()
	var cam := level.player.camera
	for pair in [[_g_mine, _mine], [_g_world, _world.get("ghost", {})]]:
		var g: GhostRunner = pair[0]
		if g == null or not is_instance_valid(g):
			continue
		var gd: Dictionary = pair[1]
		g.want_visible = (on_mine if g == _g_mine else on_world) and not gd.is_empty()
		if g == _g_world and String(_world.get("name", "")) == Boards.full_name():
			g.want_visible = false  # you're #1: your own ghost is the one to beat
		g.show_at(GhostCodec.sample(gd, t) if not gd.is_empty() else {}, cam, dt)
