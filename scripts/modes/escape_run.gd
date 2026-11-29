extends Node
## An Escape run in a level (scripts/modes/escape.gd puts it there at each restart): steps the chaser
## (escape_chase.gd) on the player's own tick, one 1/120 s step a tick, so a bot sweep and the game agree;
## counts your shifts (manual up or down, while the clock runs: a collapse isn't yours); places the wall
## (escape_wall.gd) on your trail; drives the HUD (escape_hud.gd); and ends the run: caught (the wall goes
## over you, then the result) or escaped (you crossed the line first). Practice from a spot stands it down.

const Chase := preload("res://scripts/modes/escape_chase.gd")
const Wall := preload("res://scripts/modes/escape_wall.gd")
const EHud := preload("res://scripts/modes/escape_hud.gd")
const Sound := preload("res://scripts/modes/escape_sound.gd")
const Menus := preload("res://scripts/modes/escape_menu.gd")
const ShaderWarm := preload("res://scripts/shader_warm.gd")
const BEST_FILE := "user://escape_bests.json"
const SAMPLE := 30  ## ticks between the result's gap samples (0.25 s)

var level: Level
var chase := Chase.new()
var wall: Node3D
var hud: Control
var ended := false
var trace: Array = []  ## [[t, gap, gear], ...] for the result's picture
var shift_ts: Array = []  ## clock times of your shifts
var _notch: AudioStreamPlayer
var _bang: AudioStreamPlayer
var _was_rolling := false
var _k := 0


func _ready() -> void:
	level.player.ticked.connect(_on_tick)
	level.finished.connect(_on_finished)
	Dims.shifted.connect(_on_shift)
	wall = Wall.new()
	wall.name = "EscapeWall"
	level.add_child(wall)
	if not level.headless and level.player.camera:
		# (its shaders drawn once now, as specks in front of the camera: the Compatibility renderer compiles
		# on first draw, so the wall would skip frames, or hitch, the first time you see it)
		ShaderWarm.warm(wall, level.player.camera, true)
	if level.hud and not level.headless:
		hud = EHud.new()
		hud.set("run", self)
		level.hud.add_child(hud)
	_notch = AudioStreamPlayer.new()
	_notch.stream = Sound.notch()
	_notch.bus = &"SFX"
	_notch.volume_db = -9.0
	add_child(_notch)
	_bang = AudioStreamPlayer.new()
	_bang.stream = Sound.caught()
	_bang.bus = &"SFX"
	_bang.volume_db = -4.0
	add_child(_bang)
	restart()


func _exit_tree() -> void:
	if Dims.shifted.is_connected(_on_shift):
		Dims.shifted.disconnect(_on_shift)
	if is_instance_valid(wall):
		wall.queue_free()
	if is_instance_valid(hud):
		hud.queue_free()


## A fresh run (Level.restart, through Escape.apply): the wall back behind the start, gathering.
func restart() -> void:
	if not is_inside_tree() or wall == null:
		return  # (_ready calls it once it's in)
	var p := level.player
	var back := -(Basis(Vector3.UP, p.yaw) * Vector3.FORWARD)
	chase.reset(p.global_position, back)
	ended = false
	trace.clear()
	shift_ts.clear()
	_k = 0
	_was_rolling = false
	p.set_physics_process(true)
	wall.visible = true
	wall.set("form", 0.55)
	wall.set("heat", 0.0)
	wall.set("faster", 0)
	wall.call("snap", chase.at(0.0), -back)
	wall.call("sound", false)
	if hud:
		hud.call("reset")


func timing() -> bool:
	return bool(level._timing) and level.running


func _on_tick(p: Player) -> void:
	if ended:
		return
	if level.practice:
		wall.visible = false  # (back to a spot: practice, the chase stands down)
		return
	chase.step(p.global_position, timing())
	_k += 1
	if chase.state == Chase.S.ROLLING and _k % SAMPLE == 0:
		trace.append([snappedf(chase.t, 0.01), snappedf(chase.gap(), 0.1), Dims.dim()])
	if chase.state == Chase.S.CAUGHT:
		_caught()


func _on_shift(_d: int, _prev: int, e: int) -> void:
	if ended or level.practice or not timing():
		return
	if e != DimState.Event.MANUAL_UP and e != DimState.Event.MANUAL_DOWN:
		return
	chase.on_shift()
	shift_ts.append(snappedf(chase.t, 0.01))
	wall.set("heat", 1.0)
	wall.set("faster", chase.shifts)
	if hud:
		hud.call("bump", chase.speed(), Dims.dim())
	if not level.headless:
		_notch.play()


func _process(dt: float) -> void:
	if ended or wall == null:
		return
	if level.practice:
		wall.call("sound", false)  # (practice: it stands down, quiet too)
		return
	var rolling := chase.state == Chase.S.ROLLING
	if chase.state == Chase.S.WAITING:
		# (the head start: it gathers behind the start, visible, quiet)
		var f := 0.55 + 0.45 * clampf(chase.t / Chase.WAKE, 0.0, 1.0)
		wall.set("form", f)
	else:
		wall.set("form", minf(float(wall.get("form")) + dt * 2.0, 1.0))
		wall.call("place", chase.wall_pos(), chase.heading(chase.wall_d), dt)
	var m = level.menu
	var quiet := get_tree().paused or (m != null and is_instance_valid(m) and bool(m.call("is_open")))
	wall.call("sound", rolling and not quiet and not level.headless)
	_was_rolling = rolling


## The wall reached you: it goes over you, then the result.
func _caught() -> void:
	ended = true
	level.running = false
	var p := level.player
	p.set_physics_process(false)
	p.velocity = Vector3.ZERO
	wall.call("sound", false)
	var left := _to_end(p.global_position)
	var secs := chase.t
	print("ESCAPE caught %.1f s  %.0f m from the end  shifts %d  pace %.1f" % [secs, left, chase.shifts, chase.speed()])
	if hud:
		hud.call("caught")
	if not level.headless:
		_bang.play()
	_result(false, left, secs, 1.1)


## You crossed the line first (Level.finished).
func _on_finished(_ticks: int) -> void:
	if ended or level.practice:
		return
	chase.finish()
	ended = true
	wall.call("sound", false)
	print("ESCAPE escaped %.1f s  %.1f m ahead  closest %.1f m  shifts %d" % [chase.t, chase.gap_end, chase.closest, chase.shifts])
	if hud:
		hud.call("escaped")
	_result(true, 0.0, float(level.run_ticks) / 120.0, 0.7)


func _result(escaped: bool, left: float, secs: float, delay: float) -> void:
	var path := level.route_path()
	if level.menu == null or level.headless:
		return  # (tests and sweeps: nothing kept, no result page)
	var rec := {"escaped": escaped, "gap": snappedf(chase.gap_end, 0.1), "left": snappedf(left, 1.0), "secs": snappedf(secs, 0.01)}
	var prev := submit(path, rec)
	var info := {"escape": true, "escaped": escaped, "gap": chase.gap_end, "left": left, "secs": secs,
		"closest": chase.closest if chase.closest < INF else 0.0, "shifts": chase.shifts, "pace": chase.speed(),
		"trace": trace.duplicate(), "shift_ts": shift_ts.duplicate(), "prev": prev, "path": path,
		"new_best": better(rec, prev)}
	get_tree().create_timer(delay).timeout.connect(func():
		if ended and is_instance_valid(level) and is_instance_valid(level.menu) and level.route_path() == path:
			Menus.results(level.menu, info))


## Straight-line metres to the run's end (the goal), as the HUD's waypoint counts them.
func _to_end(pos: Vector3) -> float:
	for t in level.triggers:
		if t.kind == "goal":
			return pos.distance_to((t as Node3D).global_position)
	return 0.0


# ---- your record on each city (local only) ------------------------------------------------------

static func _all() -> Dictionary:
	if not FileAccess.file_exists(BEST_FILE):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(BEST_FILE))
	return d if d is Dictionary else {}


static func best(path: String) -> Dictionary:
	var b = _all().get(path, {})
	return b if b is Dictionary else {}


## Is `a` a better Escape than `b`? Getting away beats being caught; then the faster escape (the gap at the
## line is capped by the leash, so a strong run always ends LEASH m ahead), or caught nearer the end.
static func better(a: Dictionary, b: Dictionary) -> bool:
	if b.is_empty():
		return true
	if bool(a.get("escaped", false)) != bool(b.get("escaped", false)):
		return bool(a.get("escaped", false))
	if bool(a.get("escaped", false)):
		return float(a.get("secs", 0.0)) < float(b.get("secs", 0.0)) - 0.005
	return float(a.get("left", 0.0)) < float(b.get("left", 0.0)) - 0.5


## Keep `rec` if it's your best Escape on `path`; returns the record before ({} none).
static func submit(path: String, rec: Dictionary) -> Dictionary:
	var all := _all()
	var prev: Dictionary = all.get(path, {}) if all.get(path) is Dictionary else {}
	if better(rec, prev):
		all[path] = rec
		var f := FileAccess.open(BEST_FILE, FileAccess.WRITE)
		if f:
			f.store_string(JSON.stringify(all))
			f.close()
	return prev


## How many cities you've got away from (the Levels panel's line).
static func escaped_count() -> int:
	return _all().values().filter(func(v): return v is Dictionary and bool(v.get("escaped", false))).size()
