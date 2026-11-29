extends RefCounted
## Twists (owner 2026-11-24, approved: "twists that drop onto any city: low gravity, double speed, no
## wall-runs, ice, tiny runner, pitch-black with only the gear colours lit"). A run carries one twist
## id; the player's physics and the look apply it. Picked in Solo on the Levels screen (one ‹ Twist ›
## row) for the place you run from there; a co-op Knockout round can roll one (scripts/net/knockout.gd).
##
## Every twist is a set of the player's own tuning numbers (or the clock, or the light), put on from
## the player's numbers as they were, at each restart: nothing compounds, and off is exactly off.
##   Low gravity   the air pulls at under half: higher, longer jumps (slopes and slides as usual,
##                 since gravity_u sets their speeds).
##   Double speed  the whole run twice as fast (the sim at 240 ticks a second): every line the city
##                 has still works, there's half the time to see it. The clock is the run's own.
##   No wall-runs  walls won't carry you; climbs, kicks and two wall jumps a jump do. Only on
##                 places whose known line has no wall-run (CityTags "Wall-runs" means any at all).
##   Ice           a third of the grip: wide turns, long glides, slow to build speed.
##   Tiny runner   half the size (eye, body, collider); the same reach, jump and step: the city looms.
##   Blackout      no moon, no haze, no ambient: the gear-coloured pieces glow and your own light
##                 is your gear's colour.
## Twist runs are never on the boards (no board key per twist: the server takes only level paths, a
## new key needs a server deploy, and a twist time isn't comparable with a plain one); no best, ghost,
## replay or "cleared" either. Each place keeps your best with each twist here, as the shift limit does.

const IDS := ["", "low_grav", "double", "no_wallrun", "ice", "tiny", "blackout"]
const NAMES := {"": "Off", "low_grav": "Low gravity", "double": "Double speed", "no_wallrun": "No wall-runs",
	"ice": "Ice", "tiny": "Tiny runner", "blackout": "Blackout"}
const SPEED := 2.0  ## Double speed: the clock's multiple
const BASE_HZ := 120
const BEST_FILE := "user://twist_bests.json"
const PATH := "res://scripts/modes/mutators.gd"  ## (preloaded where it's used: `const Mutators := preload(...)`)

## Each twist: the player's numbers it multiplies ("*") and sets ("=").
const TUNE := {
	"low_grav": {"*": {"air_gravity_scale": 0.72, "fall_gravity_mult": 0.78, "wallrun_gravity": 0.6, "climb_gravity": 0.7}},
	"no_wallrun": {"=": {"wallrun_min_speed": 1.0e6, "air_walljump_limit": 2}},
	# (eased 2026-11-24 for the easter-egg cities: at 0.3 grip the route bot finished 1 city of 30)
	"ice": {"*": {"shoe_grip": 0.55, "coast_friction": 0.45, "slide_mu": 0.6, "carve_lat": 0.6, "carve_high_accel": 0.7,
		"friction": 0.4, "ground_accel": 0.55}},
	"tiny": {"*": {"radius": 0.8, "stand_height": 0.5, "crouch_height": 0.5, "stand_eye": 0.5, "crouch_eye": 0.5}},
}

static var pick := ""  ## (tests) a twist for the place armed below; no screen picks one now
static var force := ""  ## (tests and sweeps) this twist on whatever runs next
static var armed := ""  ## the place it's for: the one last started from the Levels screen
static var current := ""  ## the twist on the level that's running now ("" none)
## Set by Knockout (scripts/net/knockout.gd): Callable() -> String, the round's twist in co-op.
static var coop_twist := Callable()


## Easter eggs (owner 2026-11-24: "twists are kinda lame ... just hide tiny runner blackout and ice as
## easter egg cities, remove the twist option for now"): a few cities always run with one of them,
## unannounced. data/twist_cities.json lists them ({twist: [paths]}), picked by tests/egg_sweep_test.gd:
## each one's recorded line finished by the route bot with its twist on. Everyone gets the same twist
## there, so those runs count as usual (boards, bests, ghosts, replays).
const EGG_FILE := "res://data/twist_cities.json"
static var _eggs := {}  ## path -> twist id


static func egg(path: String) -> String:
	if _eggs.is_empty() and FileAccess.file_exists(EGG_FILE):
		var d = JSON.parse_string(FileAccess.get_file_as_string(EGG_FILE))
		if d is Dictionary:
			for id in d:
				for p in d[id]:
					_eggs[String(p)] = String(id)
		if _eggs.is_empty():
			_eggs["_"] = ""
	return String(_eggs.get(path, ""))


## The run on now has a city's own twist (counts as a plain run).
static func is_egg() -> bool:
	return current != "" and egg_on


static var egg_on := false


static func label(id: String) -> String:
	return String(NAMES.get(id, "Off"))


static func valid(id: String) -> bool:
	return IDS.has(id)


## Step the Levels row's twist (skipping ones this place can't take).
static func step(d: int, path := "") -> void:
	var i := IDS.find(pick)
	for _n in IDS.size():
		i = wrapi(i + d, 0, IDS.size())
		if allowed(IDS[i], path):
			break
	pick = IDS[i]


## Can `id` go on `path`? No wall-runs only where the known line has none (cities untagged).
static func allowed(id: String, path: String) -> bool:
	if not valid(id):
		return false
	if id == "":
		return true
	if path.contains("gauntlet"):
		return false  # (lessons are lessons)
	if id != "no_wallrun" or path == "" or path == "random:city":
		return true  # (a random city: one without wall-runs is picked for it)
	return path.contains("/city_") and not CityTags.has(path, "Wall-runs")


## The Levels screen's Run: the pick is for this place (and Retry, and Next city, which come back here).
static func arm(path: String) -> void:
	armed = path


## The twist for a run in `lv` now: a 1v1 never; co-op only a Knockout round's; Back to back and the
## Daily and Endless never; otherwise the Levels pick, for the place it was picked for.
static func for_level(lv: Node) -> String:
	if lv == null or not lv.has_method("route_path"):
		return ""
	var path := String(lv.call("route_path"))
	if force != "":
		return force
	if egg(path) != "":
		return egg(path)  # (a city's own twist: everywhere it's played, solo, Daily, 1v1, co-op)
	var vs := lv.get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("in_round")):
		return ""
	var co := lv.get_node_or_null(^"/root/Coop")
	if co and bool(co.call("playing")):
		var t := String(coop_twist.call()) if coop_twist.is_valid() else ""
		return t if valid(t) and allowed(t, path) else ""
	if BackToBack.on(path) or path.begins_with("endless://"):
		return ""  # (Back to back's sets and Endless's distances are their own: no twist)
	var bd := lv.get_node_or_null(^"/root/Boards")
	if bd and bool(bd.call("is_daily", path)):
		return ""
	if pick == "" or armed != path or not allowed(pick, path):
		return ""
	return pick


static func on() -> bool:
	return current != ""


# ---- putting it on ------------------------------------------------------------------------------

## At each restart (Level.restart): the player's numbers back to as they were, then the twist's.
static func apply(lv: Node) -> void:
	var id := for_level(lv)
	var was := current
	current = id
	egg_on = id != "" and force == "" and lv.has_method("route_path") and egg(String(lv.call("route_path"))) == id
	var p = lv.get("player")
	if p is Player:
		_tune(p, id)
	var fx: Node = lv.get_node_or_null(^"Twist")
	if fx == null:
		fx = Fx.new()
		fx.name = "Twist"
		(fx as Fx).mut = load(PATH)
		lv.add_child(fx)
	(fx as Fx).id = id
	(fx as Fx).level = lv
	if was == "blackout" or id == "blackout":
		regrade(lv)


static func _tune(p: Player, id: String) -> void:
	var base: Dictionary = p.get_meta("twist_base", {})
	if base.is_empty():
		for k in _keys():
			base[k] = p.get(k)
		p.set_meta("twist_base", base)
	for k in base:
		p.set(k, base[k])
	var t: Dictionary = TUNE.get(id, {})
	for k in t.get("*", {}):
		p.set(k, float(base[k]) * float(t["*"][k]))
	for k in t.get("=", {}):
		p.set(k, t["="][k])
	# the body's size (Tiny runner, or back): the collider, the probes, the eye, the world body
	var sh = p.get("_shape")
	if sh is CylinderShape3D:
		(sh as CylinderShape3D).radius = p.radius
		(sh as CylinderShape3D).height = p.crouch_height if p.crouched else p.stand_height
		var col = p.get("_col")
		if col is Node3D:
			(col as Node3D).position.y = (sh as CylinderShape3D).height * 0.5
		var pr = p.get("_probe_shape")
		if pr is CylinderShape3D:
			(pr as CylinderShape3D).radius = p.radius - 0.04 * (p.radius / float(base["radius"]))
		p.set("_eye", p.crouch_eye if p.crouched else p.stand_eye)
	var body := p.get_node_or_null(^"Body") as Node3D
	if body:
		var s := p.stand_height / float(base["stand_height"])
		body.scale = Vector3.ONE * s


static func _keys() -> Array:
	var ks := []
	for id in TUNE:
		for op in TUNE[id]:
			for k in TUNE[id][op]:
				if not ks.has(k):
					ks.append(k)
	return ks


## Blackout's light, laid over the level's own grade (Level._apply_env and _apply_look call this last).
static func grade(lv: Node) -> void:
	if current != "blackout" or lv == null:
		return
	var env = lv.get("_env")
	if env is Environment:
		var e := env as Environment
		e.background_color = Color(0.004, 0.004, 0.006)
		e.fog_light_color = Color(0.008, 0.008, 0.011)
		e.ambient_light_color = Color(0.02, 0.02, 0.025)
		e.fog_density = maxf(e.fog_density, 0.012)  # (the far city goes to black)
	RenderingServer.global_shader_parameter_set("dl_ambient", Color(0.03, 0.03, 0.036))  # (form just readable up close)
	RenderingServer.global_shader_parameter_set("dl_fog", Color(0.006, 0.006, 0.008, 0.012))
	var sun = lv.get("_sun")
	if sun is DirectionalLight3D:
		(sun as DirectionalLight3D).light_energy = 0.08
	var sky = lv.get("_sky_mat")
	if sky is ShaderMaterial:
		for k in ["zenith", "horizon", "glow"]:
			(sky as ShaderMaterial).set_shader_parameter(k, Color(0.003, 0.003, 0.005))
		(sky as ShaderMaterial).set_shader_parameter("city_glow", 0.0)
	var ink = lv.get("_ink_mat")
	if ink is ShaderMaterial:
		# (roof lips drawn in the gear's colour: the edge of where you can run)
		(ink as ShaderMaterial).set_shader_parameter("edge_light", 0.85)
		(ink as ShaderMaterial).set_shader_parameter("edge_light_col", Tuning.band_color(Dims.dim()))


## Put the level's own light back on (and Blackout's over it, if it's on).
static func regrade(lv: Node) -> void:
	if lv.get("_env") == null:
		return
	if lv.has_method("_apply_look"):
		lv.call("_apply_look")
	if lv.has_method("_apply_env") and lv.has_method("_env_for"):
		lv.call("_apply_env", lv.call("_env_for", Dims.dim()))


# ---- bests with each twist (local only) --------------------------------------------------------

static func _bests() -> Dictionary:
	if not FileAccess.file_exists(BEST_FILE):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(BEST_FILE))
	return d if d is Dictionary else {}


static func best(path: String, id: String) -> int:
	return int(_bests().get("%s|%s" % [path, id], 0))


## Keep a time as the best for this place and twist if it is; the best before (0: none).
static func submit(path: String, id: String, ticks: int) -> int:
	var b := _bests()
	var k := "%s|%s" % [path, id]
	var prev := int(b.get(k, 0))
	if prev <= 0 or ticks < prev:
		b[k] = ticks
		var f := FileAccess.open(BEST_FILE, FileAccess.WRITE)
		if f:
			f.store_string(JSON.stringify(b))
			f.close()
	return prev


# ---- the twist's running parts: the clock, Blackout's light --------------------------------------

## A node in the level: Double speed's clock (normal under menus and pause, and when the level goes),
## Blackout's light on the runner in the gear's colour.
class Fx:
	extends Node
	var id := ""
	var level: Node
	var mut: Script  ## this script (its statics: the clock)
	var _light: OmniLight3D

	func _ready() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS

	func _process(_dt: float) -> void:
		var m = level.get("menu") if is_instance_valid(level) else null
		var fast := id == "double" and not get_tree().paused and is_instance_valid(level) and bool(level.get("running")) \
				and not bool(level.get("_at_title")) and not (m != null and is_instance_valid(m) and bool(m.call("is_open")))
		mut.call("set_clock", 2.0 if fast else 1.0)
		var p = level.get("player") if is_instance_valid(level) else null
		if id == "blackout" and p is Node3D:
			if _light == null:
				_light = OmniLight3D.new()
				_light.omni_range = 26.0
				_light.light_energy = 5.0
				_light.omni_attenuation = 0.7
				_light.shadow_enabled = false
				(p as Node3D).add_child(_light)
				_light.position = Vector3(0, 1.7, 0)
			var c := Tuning.band_color(Dims.dim())
			_light.light_color = c
			_light.position.y = float((p as Player).stand_eye) + 0.1
			var ink = level.get("_ink_mat")
			if ink is ShaderMaterial:
				(ink as ShaderMaterial).set_shader_parameter("edge_light_col", c)
		elif _light:
			_light.queue_free()
			_light = null

	func _exit_tree() -> void:
		mut.call("set_clock", 1.0)
		if _light and is_instance_valid(_light):
			_light.queue_free()
		_light = null


## The game clock: 1 normal, 2 Double speed (the sim keeps its 1/120 s step: twice the ticks).
static func set_clock(k: float) -> void:
	if is_equal_approx(Engine.time_scale, k):
		return
	Engine.time_scale = k
	Engine.physics_ticks_per_second = int(BASE_HZ * k)
	Engine.max_physics_steps_per_frame = 8 if k <= 1.0 else 16
