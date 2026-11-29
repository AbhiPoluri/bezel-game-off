class_name Level
extends Node3D
## Level root. Owns restart, triggers, the run timer, the per-dimension environment and
## in-game recording (F9 restarts and records; F9 again saves a replay to user://recordings).

signal finished(ticks: int)

@export var kill_y := -45.0
## "day" (the original painted look) or "city" (night, fog, neon: owner wants a dystopian,
## almost cyberpunk city, atmosphere over detail).
@export var look := "day"
## Watch lines for this route (data/story/*.json): keys are trigger names, plus first_drift.
@export_file("*.json") var story := ""

var player: Player
var hud: Hud
var viewmodel: Viewmodel
var triggers: Array[Trigger] = []
var run_ticks := 0
var running := true
var has_key := false
var secrets := 0
var recording := false
var rec_ticks: Array = []
var rec_hashes := {}
var _env: Environment
var _sun: DirectionalLight3D
var _sky_mat: ShaderMaterial
var _env_from := {}
var _env_to := {}
var _env_t := 1.0
var _ink_mat: ShaderMaterial
var _band_col := Color("#7ee8dc")
## A map's own atmosphere (its "atmos" in the map file; the generated districts set it): fog
## ("fog" x density, "fog_floor" y the haze pools under, "fog_floor_density", "scatter" glow
## toward the moon, "aerial"), light ("ambient", "moon", "moon_dir" [pitch, yaw], "shadow_dist") and the grade ("ramp_hi", "ramp_gamma",
## "dark_grey"). Missing keys keep the city look as it was.
var atmos := {}
var weather := "clear"  ## this level's weather (Weather.pick: cities only)
var cover := {}  ## CoverMap.build: the highest top over each spot (map-built levels; {} otherwise)
var _weather_fx: Node3D  ## its rain or snow (Weather.emitters), stopped by the roofs in the shader
const SNOW_START := 0.45  ## how much snow lies when you arrive in a snowy city...
const SNOW_FULL := 1.0  ## ...and after SNOW_BUILD_S there
const SNOW_BUILD_S := 240.0
var _snow_t := 0.0
## The night look preset (scripts/looks.gd): --look=<name>, or F7 in a run to cycle.
const Looks := preload("res://scripts/looks.gd")
const Mutators := preload("res://scripts/modes/mutators.gd")  ## twists (Low gravity, Ice...)
const Challenges := preload("res://scripts/modes/challenges.gd")  ## weekly challenges
const Toast := preload("res://scripts/ui/toast.gd")
const Escape := preload("res://scripts/modes/escape.gd")  ## Escape: a wall of glitch chases you (its own result, off the boards)
const ShaderWarm := preload("res://scripts/shader_warm.gd")
var world_look := "base"
## A map's own look (its art style's manifest, scripts/maps/art_hook.gd): wins over the saved
## look, not over --look=.
var map_look := ""
## The map file a map-built level came from (MapPlay sets it): its route key for bests and the
## menu, as a .tscn level's is its scene path. (Every map-built level had "" before, so all the
## generated cities shared one best: owner 2026-11-20, "it always says the pb is 11 seconds".)
var map_path := ""


func route_path() -> String:
	return scene_file_path if scene_file_path != "" else map_path

var _glow_base := {}
var _moon_soft := Vector4.ZERO  ## bz_moon_soft's x, y (see _moon_pass)
var _sky_horizon := Color.BLACK
## Set by tests: skip HUD/watch/env so headless sims stay lean.
var headless := false
var _story := {}
var stats := RunStats.new()
## The escape intro (route 1): the story's "intro" lines play on a clock, once per session; the run
## timer waits for the "start" trigger at the door. A retry skips the intro, door open.
static var intro_seen := false
static var pre_seen := {}  ## story paths whose "pre" card has played this session
var _intro_on := false
var _intro_t := 0.0
var _intro_i := 0
var _timing := true
## Practice from a spot (owner 2026-11-23: "practice from a spot is nice but make it invalidate the
## run"): F marks where you are (speed, gear, look and clock too), G puts you back there. A run that
## went back to a spot is practice: it finishes, but no best, board time, ghost or replay is kept.
var practice := false
var _spot := {}
var shifts_used := 0  ## your shifts this run (limited shifts: ShiftLimit)
var _limited := false  ## this run has a shift limit (picked when it started)
var _cap := 0  ## ...of this many
var _await_move := false  ## the clock starts on the runner's first input (restart())
var _await_start := false  ## ...and once they're over the start line, if there is one
var _at_title := false  ## the title is up: hold the intro (and its card) until Start
## Dispatch's onboarding tips (data/tips.json): shown once each, gone when you do the move.
const TIPS_FILE := "res://data/tips.json"
const TIPS_DONE := "user://tips.json"
var _tips := {}
var _tips_done := {}
var _tip_up := ""
var tutorial: Tutorial
var menu: Menu
var _story_seen := {}
var _water: Array = []

const ENV := [
	{"bg": Color("#16242e"), "fog": Color("#3d6470"), "amb": Color("#9fc9c8"), "fogd": 0.007},
	{"bg": Color("#2a160a"), "fog": Color("#a8622a"), "amb": Color("#ffc890"), "fogd": 0.01},
	{"bg": Color("#170a2a"), "fog": Color("#7a2fb8"), "amb": Color("#e0a8ff"), "fogd": 0.013},
	{"bg": Color("#0c0202"), "fog": Color("#c01818"), "amb": Color("#ff8a7a"), "fogd": 0.017},
]

## Night city, design system 7.2 (docs/DESIGN_SYSTEM.md): every colour derived from the band
## (bg = band->ink 0.92, fog = band->ink 0.70, amb = band->bone 0.55, sky horizon = band->ink 0.78),
## so the world is dark and nearly grey and the band shows in the haze and the darks.
const ENV_CITY := [
	{"bg": Color("#0f1717"), "fog": Color("#294946"), "amb": Color("#b7e6dd"), "sky": Color("#203735"), "fogd": 0.0065},
	{"bg": Color("#191508"), "fog": Color("#50420e"), "amb": Color("#f1dc88"), "sky": Color("#3c320c"), "fogd": 0.0072},
	{"bg": Color("#100b1a"), "fog": Color("#2e1d51"), "amb": Color("#bfa4ed"), "sky": Color("#23173d"), "fogd": 0.0080},
	{"bg": Color("#170709"), "fog": Color("#470b11"), "amb": Color("#e3898d"), "sky": Color("#350a0e"), "fogd": 0.0090},
]
const BONE := Color("#e6e4de")
const FOG_BAND := 0.07  ## how much of the band's (unit) hue the city haze carries
const SUB_AMB := 0.55  ## sublevel: no moon, so the ambient does more of the work
const SUB_FOG := 1.6  ## sublevel: tunnels close in
const FOG_GREY := 0.185  ## the haze's brightness (it lights most of this world)


## The city and the sublevel share the night grade; the sublevel is the city's look underground
## (route 2): no sky to see, a thicker low haze, no moon getting in, light from the lamps.
func _night() -> bool:
	return look == "city" or look == "sublevel"


func sun() -> DirectionalLight3D:
	return _sun


func ink_material() -> ShaderMaterial:
	return _ink_mat


func env() -> Environment:
	return _env


func fog_color() -> Color:
	return _env.fog_light_color if _env else Color.WHITE


func _env_table() -> Array:
	return ENV_CITY if _night() else ENV


static func _grey(v: float) -> Color:
	return Color(v, v, v * 1.04, 1.0)


func _env_for(d: int) -> Dictionary:
	var e: Dictionary = _env_table()[d].duplicate()
	var band := Tuning.band_color(d)
	e["band"] = band
	if _night():
		# Derived from the band, but mostly graphite: at the spec's full strength the haze turned
		# Drift's yellow into mustard over the whole frame. The band lives in the accents.
		# Neutral greys at the spec's brightness, plus only the band's hue (colour minus its luma),
		# so every band tints equally and the haze still lights the world.
		var l := band.r * 0.2126 + band.g * 0.7152 + band.b * 0.0722
		var hv := Vector3(band.r - l, band.g - l, band.b - l).normalized()  # same strength for every band
		var hue := Color(hv.x, hv.y, hv.z, 0.0)
		e["bg"] = _grey(0.07) + hue * 0.02
		e["fog"] = _grey(FOG_GREY) + hue * FOG_BAND
		e["sky"] = _grey(0.2) + hue * 0.05
		e["amb"] = BONE.lerp(band, 0.25)
		e = Looks.tint_env(e, world_look)
	return e


func _enter_tree() -> void:
	Viewmodel.world_lamps.clear()  # lamps register as the level's dressing builds
	# A map's own speed bands (MapBuilder sets the meta from "bands_override"); every other level
	# clears them, so they never leak into the next level.
	Tuning.set_band_override(get_meta("bands_override", []))


func _ready() -> void:
	Cosmetics.earned_now.connect(_on_case_earned)
	player = get_node("Player")
	player.kill_y = kill_y
	_collect_triggers(self)
	for d in find_children("*", "SearchDrone", true, false):
		(d as SearchDrone).player = player
	player.ticked.connect(_on_tick)
	player.died.connect(_on_died)
	player.tech.connect(_on_stats_tech)
	player.bonked.connect(_on_stats_bonk)
	player.landed.connect(_on_stats_landed)
	Dims.shifted.connect(_on_stats_shift)
	if FileAccess.file_exists(TIPS_FILE):
		_tips = JSON.parse_string(FileAccess.get_file_as_string(TIPS_FILE))
	if FileAccess.file_exists(TIPS_DONE):
		var dd = JSON.parse_string(FileAccess.get_file_as_string(TIPS_DONE))
		if dd is Dictionary:
			_tips_done = dd
	player.jumped.connect(_tip_did.bind("jump"))
	player.slide_started.connect(_tip_did.bind("slide"))
	player.wall_started.connect(func(side): if side != 0: _tip_did("wallrun"))
	player.mantle_started.connect(_on_tip_mantle)

	Dims.shifted.connect(_on_tip_shift)
	if story != "" and FileAccess.file_exists(story):
		_story = JSON.parse_string(FileAccess.get_file_as_string(story))
	Dims.shifted.connect(_on_story_shift)
	if not headless and DisplayServer.get_name() != "headless":
		_setup_presentation()
		if RenderMatch.active():
			# (Mobile renderer: plain lit materials lit by the moon as Compatibility did, shaders/bz_plain;
			# again for anything added under the level later: trains, a chunk of Endless)
			_plain_on = true
			RenderMatch.plain_all(self)
			get_tree().node_added.connect(_on_plain_added)
	restart()


## The finishing pass: ink lines where depth jumps (the Deadlock look's outlines, on the world),
## a gentle grade, grain and vignette. A quad that covers the screen in front of the camera.
var _ink_quad: MeshInstance3D  ## (drawn with the warm-up's copies too: its program made with theirs)


func _add_ink() -> void:
	var q := MeshInstance3D.new()
	var qm := QuadMesh.new()
	qm.size = Vector2(2, 2)
	qm.subdivide_width = 191   # (a grid: the haze is worked out at its corners, shaders/post_ink)
	qm.subdivide_depth = 107
	qm.flip_faces = false
	q.mesh = qm
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/post_ink.gdshader")
	m.render_priority = Material.RENDER_PRIORITY_MIN  # before the light shafts and glows, or it paints over them
	_ink_mat = m
	m.set_shader_parameter("band_col", _band_col)
	for k in ["ramp_hi", "ramp_gamma", "dark_grey", "ramp_lo"]:
		if atmos.has(k):
			m.set_shader_parameter(k, float(atmos[k]))
	q.material_override = m
	q.extra_cull_margin = 16384.0
	q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	player.camera.add_child(q)
	q.position = Vector3(0, 0, -0.5)
	_ink_quad = q
	RenderMatch.sync(_env, _ink_quad)


## Dust drifting in the air around the player: the cheapest way to make haze feel like a volume.
func _add_motes() -> void:
	var wp := Weather.emitters(weather, [1.0, 0.85, 0.7, 0.55, 0.4][clampi(Quality.level(), 0, 4)])
	if wp:
		add_child(wp)  # (rain or snow in place of the dust, round the camera in use: _process)
		_weather_fx = wp
		return
	if look == "city" and Ambience.on("dust"):
		return  # (the city's ambience has its own dust in the light: scripts/world/ambience.gd)
	var pm := CPUParticles3D.new()
	pm.amount = 500
	pm.lifetime = 10.0
	pm.preprocess = 10.0
	pm.local_coords = false
	pm.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	pm.emission_box_extents = Vector3(22, 10, 22)
	pm.direction = Vector3(0.3, -1, 0.1)
	pm.spread = 40.0
	pm.initial_velocity_min = 0.1
	pm.initial_velocity_max = 0.4
	pm.gravity = Vector3(0, -0.05, 0)
	var q := QuadMesh.new()
	q.size = Vector2(0.035, 0.035)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.albedo_color = Color(0.8, 0.85, 1.0, 0.5)
	q.material = m
	pm.mesh = q
	pm.name = "Motes"
	player.add_child(pm)
	_motes = pm


static var _route_lines_cache := {}


## Every city's route lines as the game ships them (data/route_lines.json.gz).
static func _route_lines() -> Dictionary:
	if _route_lines_cache.is_empty() and FileAccess.file_exists("res://data/route_lines.json.gz"):
		var txt := FileAccess.get_file_as_bytes("res://data/route_lines.json.gz").decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
		var d = JSON.parse_string(txt)
		if d is Dictionary:
			_route_lines_cache = d
	return _route_lines_cache


## The city's ambience: dust in the light, dust kicked up, roof steam, birds, a cloud deck, a fog
## sea (scripts/world/ambience.gd; BEZEL_AMB picks the layers while they're judged).
func _add_ambience() -> void:
	var amb := Ambience.new()
	amb.level = self
	amb.player = player
	amb.atmos = atmos
	amb.sky_mat = _sky_mat
	amb.env = _env
	amb.roofs = get_meta("amb_roofs", [])
	amb.props = get_meta("amb_props", [])
	amb.quality = [1.0, 0.85, 0.7, 0.55, 0.4][clampi(Quality.level(), 0, 4)]
	amb.seed_ = hash(route_path()) & 0x7fffffff
	amb.look = Looks.current(map_look)
	var mf := map_path
	for ua in OS.get_cmdline_user_args():
		if mf == "" and ua.begins_with("--map="):
			mf = ua.substr(6)
	if mf != "" and not FileAccess.file_exists("res://tests/%s_routes.json" % mf.get_file().get_basename()):
		# the shipped game: the route lines packed for it (tools/procgen/route_lines.py)
		var rl: Dictionary = _route_lines().get(mf.get_file().get_basename(), {})
		for k in ["m", "s"]:
			var flat: Array = rl.get(k, [])
			for q in range(0, flat.size() - 2, 3):
				var v3 := Vector3(float(flat[q]), float(flat[q + 1]), float(flat[q + 2]))
				amb.route_pts.append(v3)
				if k == "m":
					amb.route_main.append(v3)
	elif mf != "":
		var rp := "res://tests/%s_routes.json" % mf.get_file().get_basename()
		if FileAccess.file_exists(rp):
			var rj = JSON.parse_string(FileAccess.get_file_as_string(rp))
			if rj is Dictionary:
				if rj.get("r1") is Array:
					for wpt in rj["r1"]:
						if wpt is Array and wpt.size() >= 3:
							amb.route_main.append(Vector3(float(wpt[0]), float(wpt[1]), float(wpt[2])))
				for k in rj:
					if rj[k] is Array:
						for wpt in rj[k]:
							if wpt is Array and wpt.size() >= 3:
								var v3 := Vector3(float(wpt[0]), float(wpt[1]), float(wpt[2]))
								if amb.route_pts.is_empty() or amb.route_pts[amb.route_pts.size() - 1].distance_to(v3) > 3.0:
									amb.route_pts.append(v3)
	add_child(amb)
	if not headless and DisplayServer.get_name() != "headless":
		var gfx := GtaFx.new()  # (the gta-lamp-haze branch's three to judge: scripts/world/gta_fx.gd)
		gfx.level = self
		add_child(gfx)


## The night atmosphere's numbers on the environment, the sky and the moon (from atmos: the map's,
## with the weather's nudges). Again when the weather changes under you (_reweather).
func _night_atmos() -> void:
	_sky_mat.set_shader_parameter("city_glow", float(atmos.get("city_glow", 0.35)))
	if atmos.get("city_col") is Array:
		var cc: Array = atmos["city_col"]
		_sky_mat.set_shader_parameter("city_col", Color(float(cc[0]), float(cc[1]), float(cc[2]), 1.0))
	_env.fog_sky_affect = float(atmos.get("sky_fog", 1.0))
	# The streets below are drowned in haze: fog thickens under the rooftops.
	_env.fog_height = float(atmos.get("fog_floor", -6.0))
	_env.fog_height_density = float(atmos.get("fog_floor_density", 0.012))
	_env.fog_sun_scatter = float(atmos.get("scatter", 0.0))
	_env.fog_aerial_perspective = float(atmos.get("aerial", 0.0))
	_sun.light_energy = float(atmos.get("moon", 0.9))
	if atmos.get("moon_dir") is Array:  # [pitch, yaw] in degrees: a map's own moon
		var md: Array = atmos["moon_dir"]
		_sun.rotation_degrees = Vector3(float(md[0]), float(md[1]), 0)
	_sun.directional_shadow_max_distance = float(atmos.get("shadow_dist", 70.0))


var _atmos_base := {}  ## the map's own atmosphere, before the weather's nudges
var _motes: Node3D  ## the dust motes (when there's no rain or snow)


func _on_setting(key: String) -> void:
	if key == "video/weather":
		_reweather()


## Settings > Graphics on this level (owner 2026-11-30: "make the video settings more modular"): the
## moon's shadows, the glow, the ink pass, the city's life. (Anti-aliasing and Retina pixels:
## Quality; the lamp haze: Ambience; the floor glow, glare, adaptation and fps: GtaFx.)
func _apply_gfx() -> void:
	if headless:
		return
	var g := func(k: String): return Settings.get_value(k)
	if _sun:
		var sh := String(g.call("video/shadows"))
		_sun.shadow_enabled = sh != "off"
		_sun.directional_shadow_max_distance = 35.0 if sh == "low" else 70.0  # (high: as it always was)
		_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL if sh == "low" else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
		_moon_pass()
	if _env:
		_env.glow_enabled = bool(g.call("video/glow"))
	if _ink_quad:
		_ink_quad.visible = bool(g.call("video/post"))
		RenderMatch.sync(_env, _ink_quad)
	for a in find_children("*", "Ambience", true, false):
		var on := bool(g.call("video/ambience"))
		(a as Node3D).visible = on


func _on_gfx_setting(key: String) -> void:
	if key.begins_with("video/"):
		_apply_gfx()


## Settings > Weather switched mid-run (owner 2026-11-24: "if u turn weather off it doesnt turn fog
## off"): this city's weather goes (or comes back) now, not only from the next city.
func _reweather() -> void:
	if not (_night() and look == "city") or _env == null or _atmos_base.is_empty():
		return
	var w := Weather.pick(route_path())
	if w == weather:
		return
	weather = w
	atmos = Weather.adjust(_atmos_base, weather)
	RenderingServer.global_shader_parameter_set("bz_wet", Vector4(0.85, 0.6, 0, 0) if weather == "rain" else Vector4.ZERO)
	CoverMap.apply(cover if weather in ["rain", "snow"] else {})
	_snow_t = 0.0
	RenderingServer.global_shader_parameter_set("bz_snow", Vector4(SNOW_START, 0, 0, 0) if weather == "snow" else Vector4.ZERO)
	_night_atmos()
	_glow_base["moon"] = _sun.light_energy
	_glow_base["sky_glow"] = float(atmos.get("city_glow", 0.35))
	for n in [_weather_fx, _motes]:
		if is_instance_valid(n):
			n.queue_free()
	_weather_fx = null
	_motes = null
	_add_motes()
	_apply_look()
	_apply_env(_env_for(Dims.dim()))


func _collect_triggers(n: Node) -> void:
	for c in n.get_children():
		if c is Trigger:
			triggers.append(c)
		_collect_triggers(c)


func _setup_presentation() -> void:
	print("TRACE level presentation %s" % route_path())
	if _night() and look == "city":
		# (owner 2026-11-23: weather per city; scripts/world/weather.gd nudges this map's atmosphere)
		_atmos_base = atmos
		weather = Weather.pick(route_path())
		atmos = Weather.adjust(atmos, weather)
		if not Settings.changed.is_connected(_on_setting):
			Settings.changed.connect(_on_setting)
	# (wet roofs in the rain: shaders/world_surface.gdshaderinc reads it; every other level's dry)
	RenderingServer.global_shader_parameter_set("bz_wet", Vector4(0.85, 0.6, 0, 0) if weather == "rain" else Vector4.ZERO)
	CoverMap.apply(cover if weather in ["rain", "snow"] else {})  # (roofs stop drops; only open tops wet or snowed on)
	_snow_t = 0.0
	RenderingServer.global_shader_parameter_set("bz_snow", Vector4(SNOW_START, 0, 0, 0) if weather == "snow" else Vector4.ZERO)
	_env = Environment.new()
	_env.background_mode = Environment.BG_SKY
	_sky_mat = ShaderMaterial.new()
	_sky_mat.shader = preload("res://shaders/sky_npr.gdshader")
	_env.sky = Sky.new()
	_env.sky.sky_material = _sky_mat
	_env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	# No reflections of the sky (2026-11-30 speed work): the painted sky's TIME made its reflection
	# cubemap re-render every frame, 2.3 ms of an 8.3 ms frame (city 24, 1600x900), for reflections the
	# ink-and-paint materials barely show; captures with and without match but for the animated bits.
	_env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	_env.ambient_light_energy = 0.22
	_env.fog_enabled = true
	_env.fog_sky_affect = 0.2  # let the painted sky through
	_env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	_env.glow_enabled = true
	_env.glow_intensity = 0.35
	_env.glow_hdr_threshold = 1.2
	RenderMatch.sync(_env, _ink_quad)  # (Mobile renderer: the look Compatibility had)
	var we := WorldEnvironment.new()
	we.environment = _env
	add_child(we)
	_sun = DirectionalLight3D.new()
	_sun.rotation_degrees = Vector3(-52, 35, 0)
	_sun.shadow_enabled = true
	_sun.light_energy = 1.35
	_sun.directional_shadow_max_distance = 70.0  # performance: 120 drew far more casters than you can see
	# 2 splits over 70-90 m cuts shadow passes in half (each split also gets 2x the atlas area vs 4 splits).
	_sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	_sun.directional_shadow_split_1 = 0.28
	add_child(_sun)
	if _night():
		_sun.rotation_degrees = Vector3(-38, -40, 0)
		_sun.light_energy = 0.9  # bone key light: the grade needs surfaces in the mids to have greys at all
		_env.glow_intensity = 0.35  # only lamps and decals bloom (design system 7.2)
		_env.glow_hdr_threshold = 1.2
		_env.glow_bloom = 0.0
		_env.fog_sky_affect = 0.55  # let the sky's glow gradient through the haze
		_env.ambient_light_energy = 0.2
		_sky_mat.set_shader_parameter("clouds", 0.0)
		_night_atmos()
		if not bool(atmos.get("shadows", true)):
			_sun.shadow_enabled = false  # (an indoor, evenly lit map: the Gauntlet's white hall)
		if look == "sublevel":
			_sun.light_energy = 0.0  # under the street: the lamps light it
			_sun.shadow_enabled = false
			_env.fog_height = 40.0  # the haze isn't only low: it fills the tunnels
			_env.fog_height_density = 0.0
		_add_motes()
		_add_ink()
		if look == "city" and OS.get_environment("BEZEL_AMB") != "none":
			_add_ambience()
		world_look = Looks.current(map_look)
		_glow_base = {"intensity": _env.glow_intensity, "bloom": _env.glow_bloom, "threshold": _env.glow_hdr_threshold,
			"exposure": _env.tonemap_exposure, "moon": _sun.light_energy, "sky_glow": float(atmos.get("city_glow", 0.35)),
			"moon_rot": _sun.rotation_degrees}
		_apply_look()
		for n in find_children("*", "DimLayer", true, false):
			(n as DimLayer).city_palette()
	_apply_env(_env_for(0))
	hud = Hud.new()
	hud.player = player
	hud.stats = stats
	add_child(hud)
	for t in find_children("*", "Trigger", true, false):
		if (t as Trigger).kind == "goal":
			hud.goal = t as Node3D  # the waypoint: where the run ends
	menu = Menu.new()
	menu.level = self
	add_child(menu)
	if route_path() != "":
		# Your best's ghost and the world's best, and the run's own recording (scripts/ghost).
		var ghosts := GhostRun.new()
		ghosts.level = self
		add_child(ghosts)
	tutorial = Tutorial.new()
	tutorial.player = player
	add_child(tutorial)
	tutorial.done.connect(_tip_did)
	if get_tree().current_scene == self and not Menu.booted:
		menu.open_title.call_deferred()
		_warm_route.call_deferred()
		_at_title = true
	Menu.booted = true
	if BackToBack.active() and not BackToBack.on(route_path()):
		BackToBack.stop()  # (you left the set for another level)
	viewmodel = Viewmodel.new()
	viewmodel.player = player
	add_child(viewmodel)
	_mask_for_warm()
	_warm_shaders.call_deferred()
	if not Settings.changed.is_connected(_on_gfx_setting):
		Settings.changed.connect(_on_gfx_setting)
	_apply_gfx.call_deferred()
	var fx := FeelFx.new()
	fx.player = player
	add_child(fx)
	if BodyRig.available():
		var body := BodyRig.new()
		body.name = "Body"
		body.player = player
		player.add_child(body)
	# (methods, not lambdas: a lambda on an autoload's signal outlives its level, and the next shift
	# called into the freed one; the Windows client crashed on its first shift, owner 2026-11-22)
	Dims.shifted.connect(_on_dims_shifted)
	Dims.reset_to.connect(_on_dims_reset)
	_shift_sfx = AudioStreamPlayer.new()
	if ResourceLoader.exists("res://assets/audio/shift.wav"):
		_shift_sfx.stream = load("res://assets/audio/shift.wav")
	_shift_sfx.volume_db = -14.0  # level-matched now (owner once: "the shift sound effect is soo loud")
	add_child(_shift_sfx)
	style_sfx = StyleSfx.new()
	add_child(style_sfx)
	if hud:
		hud.style_rank_changed.connect(_on_style_rank)


var _shift_sfx: AudioStreamPlayer


func _on_dims_shifted(d: int, _p: int, _e: int) -> void:
	_blend_env_to(d)
	if _shift_sfx:
		_shift_sfx.play()


func _on_dims_reset(d: int) -> void:
	_apply_env(_env_for(d))


## Route 2: you robbed the relay. Cadence slams the alarm shutters behind you.
func _alarm() -> void:
	get_tree().call_group("alarm_shutter", "close")
	get_tree().call_group("alarm", "alarm_on")


func restart() -> void:
	_water = get_tree().get_nodes_in_group("water").filter(func(w): return is_ancestor_of(w))
	for n in get_tree().get_nodes_in_group("alarm_shutter"):
		if is_ancestor_of(n):
			n.open_now()
	var spawn: Node3D = get_node_or_null("Spawn")
	var pos := spawn.global_position if spawn else Vector3.ZERO
	var y := spawn.rotation.y if spawn else 0.0
	player.reset_full(pos, y)
	for t in triggers:
		t.reset()
	run_ticks = 0
	running = true
	practice = false  # (a fresh run counts again; the spot stays for the next practice)
	shifts_used = 0
	_cap = ShiftLimit.cap_for(self)
	Mutators.apply(self)  # (a twist on this run, or none: scripts/modes/mutators.gd)
	Escape.apply(self)  # (Escape on this run, or none: the chaser starts over; scripts/modes/escape.gd)
	_limited = _cap > 0
	player.shift_block = false
	_story_seen.clear()
	_update_split()
	# A level without a key has an open goal.
	_has_key_trigger = triggers.any(func(t): return t.kind == "key")
	has_key = not _has_key_trigger
	secrets = 0
	stats.reset()
	par()
	stats.style_par = _style_par
	_timing = false
	# (owner: "make the timer only start when u start moving"): the clock waits for the first
	# move, jump, crouch or shift, and for the start line if the level has one (a gear city
	# spawns you inside it, so both are needed).
	_await_move = true
	_await_start = triggers.any(func(t): return t.kind == "start")
	_intro_on = _story.has("intro") and not intro_seen and not headless and DisplayServer.get_name() != "headless" and not _at_title
	_intro_t = 0.0
	_intro_i = 0
	if _intro_on and menu and _story.has("pre"):
		_intro_on = false
		menu.open_card.call_deferred(_story["pre"], func(): _intro_on = true)
	elif not _story.has("intro") and _story.has("pre") and menu and not pre_seen.has(story) \
			and not headless and DisplayServer.get_name() != "headless" and not _at_title:
		# A route without an escape intro (route 2 on): its card plays once per session, before
		# the run; a retry goes straight in.
		pre_seen[story] = true
		menu.open_card.call_deferred(_story["pre"], func(): pass)
	for n in get_tree().get_nodes_in_group("intro_door"):
		if _intro_on:
			n.close_now()
		else:
			n.open_now()
	# Quiet behind the title (owner: the siren played on the main menu); Start runs the intro.
	get_tree().call_group("alarm", "alarm_off" if _intro_on or _at_title else "alarm_on")
	restarted.emit()


func _on_tick(p: Player) -> void:
	if recording:
		rec_ticks.append(p.last_input.to_array())
		if p.tick_count % 60 == 0:
			rec_hashes[str(p.tick_count)] = p.hash_parts()
	if not running:
		return
	if _await_move:
		var i := p.last_input
		if i and (i.move_x != 0 or i.move_y != 0 or i.jump or i.crouch or i.shift != 0):
			_await_move = false
			if not _await_start:
				_timing = true
				run_ticks = 0
				stats.reset()
	if _timing:
		run_ticks += 1
		stats.tick(p)
	if not has_meta("no_flings"):
		_watch_flings()
	var at := p.global_position
	var wading := false
	for w in _water:
		if (w as WaterZone).contains(at):
			WaterZone.drag(p, 1.0 / float(Engine.physics_ticks_per_second))
			wading = true
			break
	p.speed_limit = WaterZone.WADE_SPEED if wading else INF
	for t in triggers:
		if t.done or not t.active_for(Dims.dim()) or not t.contains(at):
			continue
		match t.kind:
			"start":
				t.mark_done()
				_await_start = false
				if not _timing and not _await_move:
					_timing = true
					run_ticks = 0
					stats.reset()
			"checkpoint":
				t.mark_done()
				if String(t.name).begins_with("alarm"):
					_alarm()
				# No respawn point (owner: no checkpoints): a death restarts the run. Except in a
				# station course (the gauntlet tutorial): a fall puts you back at the station.
				if has_meta("stations"):
					p.checkpoint = {"pos": t.global_position + Vector3(0, 0.05, 0),  # (a trigger's pos is its bottom)
						"yaw": p.yaw, "dim": Dims.dim()}
			"key":
				t.mark_done()
				has_key = true
				_msg("key found — the gate is open", Tuning.band_color(maxi(t.dim, 0)))
			"secret":
				t.mark_done()
				secrets += 1
				_msg("secret!", Tuning.band_color(maxi(t.dim, 0)))
			"hint":
				t.mark_done()
				if String(t.name).begins_with("done_") and has_meta("stations"):
					_wing_done(String(t.name).substr(5), p)
				if String(t.name).begins_with("tip_"):
					_tip_show(String(t.name).substr(4), t.aim)
				if t.message != "":  # route 1's hints carry no text: they only cue watch lines
					_msg(t.message, Color(0.85, 0.95, 1.0), 3.5)
			"goal":
				if has_key:
					running = false
					finished.emit(run_ticks)
					_on_finished()
					if recording:
						_save_recording()
				else:
					_msg("locked — find the key", Color(1, 0.6, 0.5), 0.5)
		_story_say(String(t.name))
		trigger_crossed.emit(String(t.name))


func _on_stats_shift(d: int, p: int, e: int) -> void:
	if not running or not _timing:
		return
	if e == DimState.Event.MANUAL_UP or e == DimState.Event.MANUAL_DOWN:
		stats.on_manual_shift(not player.is_on_floor())
		_style("shift")
		if _limited:
			shifts_used += 1
			if shifts_used >= _cap:
				player.shift_block = true
				_msg("Out of shifts", Color(1, 0.6, 0.5), 1.6)
	elif e == DimState.Event.COLLAPSE:
		stats.on_collapse()
	if d == 3 and p < 3 and (e == DimState.Event.MANUAL_UP or e == DimState.Event.FORCED_UP):
		_style("redline")


## The live rank moved: its cue, only mid-run (a retry drops the dial to D; the menus don't count).
var style_sfx: StyleSfx
func _on_style_rank(rank: int, prev: int) -> void:
	if style_sfx and running and _timing and stats.ticks > 60 and not (menu and menu.is_open()):
		style_sfx.rank_changed(rank, prev)


## A style event that isn't one of the runner's own moves (those come in on the tech signal):
## scored, and shown in the move feed.
func _style(n: String) -> void:
	var fresh := stats.freshness(n)
	stats.add_style(n)
	if style_sfx:
		style_sfx.move(n)  # fling whoosh, gear-landing hit
	if hud and n != "shift":
		hud.style_push(n, fresh)


## The par for the time half of the grade: the route bot's fastest line, from the map ("par") or
## its routes.json entry; 0 when there's none (the grade is style alone).
signal trigger_crossed(name: String)  ## every trigger the runner enters (the Gauntlet's lesson steps)
signal restarted  ## after restart() (the final Gauntlet sends a retry back to its start line)

static var _routes_cache: Array = []
static var _routes_loaded := false

static func routes_list() -> Array:
	if not _routes_loaded:
		_routes_loaded = true
		if FileAccess.file_exists("res://data/routes.json"):
			var all = JSON.parse_string(FileAccess.get_file_as_string("res://data/routes.json"))
			if all is Array:
				_routes_cache = all
	return _routes_cache


var _par := -1.0
var _style_par := 0.0
func par() -> float:
	if _par >= 0.0:
		return _par
	_par = float(get_meta("par", 0.0))
	var rp := route_path()
	for r in routes_list():
		if r is Dictionary and String(r.get("path", "")) == rp:
			if _par <= 0.0:
				_par = float(r.get("par", 0.0))
			_style_par = float(r.get("style_par", 0.0))  # the style half's par (RunStats.style_par)
			break
	return _par


## The Gauntlet's hub (owner: "hub with wings"): the end of a wing marks it done (saved), puts you
## back in the hub and re-arms the wing's triggers so it can be run again.
const WINGS_FILE := "user://gauntlet.json"

static func wings_done() -> Dictionary:
	if not FileAccess.file_exists(WINGS_FILE):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(WINGS_FILE))
	return d if d is Dictionary else {}


func _wing_done(wing: String, p: Player) -> void:
	var d := wings_done()
	d[wing] = true
	var f := FileAccess.open(WINGS_FILE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(d))
		f.close()
	var bd := get_node_or_null(^"/root/Boards")
	if bd:
		bd.call("push_save")  # (the account keeps lessons done: owner "save based on account")
	_story_say("done_" + wing)
	var spawn: Node3D = get_node_or_null("Spawn")
	p.checkpoint = {"pos": spawn.global_position if spawn else Vector3.ZERO, "yaw": spawn.rotation.y if spawn else 0.0, "dim": 0}
	p.respawn()
	Dims.reset(0)
	for t in triggers:
		t.reset()
	_story_seen.clear()


func _on_stats_landed(_impact: float) -> void:
	if running and _timing and stats.air_shift_landed():
		_style("gear landing")


var _gear_rules: Node
var _flings_seen := 0


## Flings: a morph threw you (gear_rules counts them).
func _watch_flings() -> void:
	if _gear_rules == null:
		var gs := find_children("*", "", true, false).filter(func(n): return n.get("flings") != null)
		if gs.is_empty():
			set_meta("no_flings", true)
			return
		_gear_rules = gs[0]
		_flings_seen = int(_gear_rules.get("flings"))
	var f := int(_gear_rules.get("flings"))
	if f > _flings_seen:
		_flings_seen = f
		if _timing:
			_style("fling")


## Checkpoints reached and total, for the split line and the pause menu.
func checkpoint_progress() -> Vector2i:
	var cps := triggers.filter(func(t): return t.kind == "checkpoint")
	return Vector2i(cps.filter(func(t): return t.done).size(), cps.size())


func _on_finished() -> void:
	if BackToBack.on(route_path()) and not practice:
		_b2b_finished()  # (before the no-menu return: a 1v1's set runs without the menu too)
		return
	if Escape.on() and not practice:
		return  # (Escape's own result, nothing kept on the boards or your bests: scripts/modes/escape_run.gd)
	if menu == null:  # headless sims and tests: no results screen, and no saved bests
		_msg("finished  %s" % _fmt(run_ticks), Color(1, 0.95, 0.8), 6.0)
		print("STYLE mean %.3f  style rank %s  grade %s  top %s" % [stats.mean_style(),
			RunStats.RANKS[stats.style_rank()][0],
			RunStats.RANKS[stats.run_rank(run_ticks, par(), Tuning.dim_count())][0],
			", ".join(stats.top_style(4))])
		return
	var rank := stats.run_rank(run_ticks, par(), Tuning.dim_count())
	var prev_splits := RunStats.best_splits_for(route_path())
	if practice:
		# (a practice run: the results show it, nothing's kept)
		var pinfo := {"stats": stats, "rank": rank, "prev_splits": prev_splits, "par": par(), "ticks": run_ticks,
			"prev_best": RunStats.best_for(route_path()), "practice": true,
			"secrets": secrets, "secrets_total": triggers.filter(func(t): return t.kind == "secret").size(), "closing": ""}
		get_tree().create_timer(0.7).timeout.connect(_show_results.bind(pinfo))
		return
	if Mutators.on() and not Mutators.is_egg():  # (an easter-egg city's twist counts as a plain run)
		# (a twist: the results say so; nothing on the boards or your bests, only your best with this twist)
		var tprev := Mutators.submit(route_path(), Mutators.current, run_ticks)
		Challenges.note("twist", {"path": route_path(), "twist": Mutators.current})  # (weekly challenges)
		var tinfo := {"stats": stats, "rank": rank, "prev_splits": [], "par": par(), "ticks": run_ticks,
			"prev_best": tprev, "twist": Mutators.current,
			"secrets": secrets, "secrets_total": triggers.filter(func(t): return t.kind == "secret").size(), "closing": ""}
		get_tree().create_timer(0.7).timeout.connect(_show_results.bind(tinfo))
		return
	var lim := {}
	if _limited:
		lim = {"shift_cap": _cap, "shifts_used": shifts_used, "shift_prev": ShiftLimit.submit(route_path(), _cap, run_ticks)}
	var prev := RunStats.submit(route_path(), run_ticks, rank, stats.cp_ticks, {
		"peak": stats.peak_speed, "flow": stats.peak_flow, "secrets": secrets,
		"secrets_total": triggers.filter(func(t): return t.kind == "secret").size()})
	# (cases: the first finish each day, every 3rd new city; Cosmetics)
	var n_cities := RunStats.load_bests().keys().filter(func(k): return String(k).contains("/city_")).size()
	Cosmetics.on_finish(route_path(), prev <= 0, n_cities)
	Challenges.note("finish", {"path": route_path(), "shifts": stats.manual_shifts, "cap": _cap if _limited else 0,
		"new": prev <= 0, "faster": prev > 0 and run_ticks < prev})  # (weekly challenges)
	var end_card = _story.get("end_card", [])
	var info := {
		"stats": stats, "rank": rank, "prev_splits": prev_splits, "par": par(), "ticks": run_ticks, "prev_best": prev,
		"secrets": secrets, "secrets_total": triggers.filter(func(t): return t.kind == "secret").size(),
		"closing": String(end_card[1]) if end_card is Array and end_card.size() > 1 else "",
	}
	info.merge(lim)
	# A beat to see yourself cross the line, then the results.
	get_tree().create_timer(0.7).timeout.connect(_show_results.bind(info))


## A city of a back-to-back set finished: it counts as usual; the next city loads, or the set's
## results (or, in a friend's back-to-back 1v1, the set's time is the run).
func _b2b_finished() -> void:
	var rank := stats.run_rank(run_ticks, par(), Tuning.dim_count())
	# (back to back: the city's run counts as usual; the next city loads, or the set's results)
	RunStats.submit(route_path(), run_ticks, rank, stats.cp_ticks, {"peak": stats.peak_speed, "flow": stats.peak_flow,
		"secrets": secrets, "secrets_total": triggers.filter(func(t): return t.kind == "secret").size()})
	var path := route_path()
	var last := BackToBack.done_leg(run_ticks)
	var vs := get_node_or_null(^"/root/Versus")
	if last and vs and bool(vs.call("in_round")):
		# (a friend's back-to-back 1v1: the whole set's time is the run; the set starts over)
		var t_all := BackToBack.base()
		BackToBack.stop()
		vs.call("finished_set", t_all)
		return
	if last:
		Cosmetics.on_set(BackToBack.cities)  # (a case for a whole set)
		var total := BackToBack.base()
		var info := {"b2b": true, "cities": BackToBack.cities.duplicate(), "legs": BackToBack.legs.duplicate(), "total": total,
			"style": BackToBack.style, "prev_best": BackToBack.submit_set(BackToBack.cities, BackToBack.style, total),
			"stats": stats, "rank": rank, "ticks": run_ticks, "par": par(), "prev_splits": [], "secrets": 0, "secrets_total": 0, "closing": ""}
		BackToBack.stop()
		get_tree().create_timer(0.7).timeout.connect(_show_results.bind(info))
	else:
		_msg("City %d of %d · %s" % [BackToBack.leg + 1, BackToBack.cities.size(), RunStats.fmt(BackToBack.base())], Color(1, 0.95, 0.8), 1.2)
		get_tree().create_timer(0.9).timeout.connect(func():
			if route_path() != path:
				return
			if vs and bool(vs.call("in_round")):
				vs.call("next_leg")  # (a friend's back-to-back 1v1: the round's clock goes on)
			elif is_instance_valid(menu):
				menu.call("_b2b_next"))
	return


func _show_results(info: Dictionary) -> void:
	if running:
		return
	var vs := get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("in_round")):
		return  # (a 1v1 round: Versus takes the finish and puts you back on the line)
	var co := get_node_or_null(^"/root/Coop")
	if co and bool(co.call("playing")):
		return  # (co-op: the run goes on; Coop puts you back on the line)
	if _story.has("post"):
		menu.open_card(_story["post"], func(): menu.open_results(info))
	else:
		menu.open_results(info)


func _on_stats_tech(_n: String) -> void:
	if running:
		var fresh := stats.freshness(_n.split(" + ")[0])
		stats.on_move(_n)
		if hud:
			hud.style_push(_n, fresh)


func _on_stats_bonk() -> void:
	if running:
		stats.on_bonk()


var attempts := 1
var _dead := false


## A death ends the run (owner: "no checkpoints anymore", "we need a death screen"): a short
## death screen, then the run starts over from the top, so the clock (and every train) starts
## from zero again and each attempt plays out the same way. Tests (headless) keep the old
## instant respawn so a bot run can count its deaths.
func _on_died(reason: String) -> void:
	if has_meta("endless"):
		return  # (Endless ends the run itself: its results, not the death screen; scripts/modes/endless.gd)
	if headless or hud == null or DisplayServer.get_name() == "headless":
		return
	if has_meta("stations"):
		return  # (the player is already back at the station's checkpoint: no death screen, no restart)
	if _dead:
		return
	_dead = true
	attempts += 1
	player.set_physics_process(false)
	hud.show_death(reason, float(run_ticks) / float(Engine.physics_ticks_per_second), attempts - 1)
	await hud.death_done
	restart()
	hud.hide_death()
	player.set_physics_process(true)
	_dead = false


func _on_story_shift(d: int, _p: int, _e: int) -> void:
	if d == 1:
		_story_say("first_drift")


## The route's watch lines for `key`, once per run.
func _story_say(key: String) -> void:
	if hud == null or not _story.has(key) or _story_seen.has(key) or key.ends_with("_card"):
		return
	_story_seen[key] = true
	for line in _story[key]:
		hud.watch(String(line[0]).to_lower(), String(line[1]))


func _update_split() -> void:
	if hud == null:
		return
	hud.set_split_text("PRACTICE · this run won't count" if practice else "")  # (no checkpoints, owner: nothing else to count)


## A case earned (scripts/cosmetics): said on the HUD; opened in the Locker.
func _on_case_earned(n: int, why: String) -> void:
	# (the toast, top right: in the run, over the menus the results open on, over a 1v1 or Knockout win)
	Toast.say("+%d case%s · %s" % [n, "" if n == 1 else "s", why])


## Practice spots work in your own runs: not in a 1v1 at all (owner 2026-11-30: "turn off practice spots
## in the 1v1 gamemode": not between its rounds either), nor a co-op race, nor before a level's up.
func _can_practice() -> bool:
	if menu == null or _at_title or _dead or BackToBack.on(route_path()):
		return false
	var vs := get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("active")):
		_spot = {}
		return false
	var co := get_node_or_null(^"/root/Coop")
	if co and co.has_method("racing") and bool(co.call("racing")):
		return false
	return true


## Mark the practice spot where you are now.
func set_spot() -> void:
	if not _can_practice():
		return
	_spot = {"pos": player.global_position, "vel": player.velocity, "yaw": player.yaw, "pitch": player.pitch,
		"dim": Dims.dim(), "ticks": run_ticks}
	_msg("Spot set · %s to go back (practice: the run won't count)" % Settings.key_name(Settings.key_for("spot_go")), Color(0.75, 0.95, 1.0), 2.2)


## Back to the practice spot, as you were (speed and all); the run's practice from here on.
func go_spot() -> void:
	if not _can_practice():
		return
	if _spot.is_empty():
		_msg("No spot yet · %s marks one" % Settings.key_name(Settings.key_for("spot_set")), Color(0.75, 0.95, 1.0), 1.8)
		return
	practice = true
	var home: Dictionary = player.checkpoint
	player.set_checkpoint(_spot["pos"], _spot["yaw"], int(_spot["dim"]))
	player.respawn()
	player.checkpoint = home  # (a fall still restarts the run from the top)
	player.velocity = _spot["vel"]
	player.yaw = _spot["yaw"]
	player.pitch = _spot["pitch"]
	run_ticks = int(_spot["ticks"])
	running = true
	_await_move = false
	_await_start = false
	_timing = true
	for t in triggers:
		if t.kind == "goal" and t.done:
			t.reset()
	_update_split()


func _msg(text: String, c: Color, secs := 1.4) -> void:
	if hud:
		hud.flash_message(text, c, secs)


func _fmt(ticks: int) -> String:
	var s := ticks / 120.0
	return "%d:%05.2f" % [int(s) / 60, fmod(s, 60.0)]


## The dev keys (F1 editor, F2 movement model, F3/F4 test levels, F6 turn model, F7 looks, F9
## recording, the F3 overlay): debug builds only, so a player can't fall out of a run (owner
## 2026-11-20: hide the debug keys, "all"). BEZEL_DEV=1 turns them on in a release build.
static func dev_keys() -> bool:
	return OS.is_debug_build() or OS.has_environment("BEZEL_DEV")


## The F9 light-tuning panel's changes, applied now (scripts/ui/light_tune_panel.gd).
func retune() -> void:
	if not _night():
		return
	_apply_look()
	_apply_env(_env_for(Dims.dim()))


var _tune_panel: Node


func _unhandled_input(event: InputEvent) -> void:
	var dev := dev_keys()
	if dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F9 and _night() and look == "city":
		if is_instance_valid(_tune_panel):
			_tune_panel.queue_free()
			_tune_panel = null
		else:
			var tp := LightTunePanel.new()
			tp.level = self
			add_child(tp)
			_tune_panel = tp
		get_viewport().set_input_as_handled()
		return
	if dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F1 and not (get_parent() is MapEditor):
		# The map editor (scripts/maps/map_editor.gd).
		get_tree().paused = false
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		get_tree().change_scene_to_file.call_deferred("res://scenes/map_editor.tscn")
		return
	if dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F3:
		# Flip between the demo level and the night-city look sample.
		var other := "res://levels/demo_level.tscn" if look == "city" else "res://levels/city_sample.tscn"
		get_tree().change_scene_to_file.call_deferred(other)
		return
	if dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F4:
		# Overpass (the rule A route, docs/SHIFT_REVIEW.md), and back to the demo.
		var gym := "res://levels/overpass.tscn"
		get_tree().change_scene_to_file.call_deferred("res://levels/demo_level.tscn" if scene_file_path == gym else gym)
		return
	if dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F7 and _night() and _ink_mat:
		# Cycle the night looks (scripts/looks.gd); the pick is saved for the next launch.
		world_look = Looks.next(world_look)
		Looks.save(world_look)
		_apply_look()
		_apply_env(_env_for(Dims.dim()))
		_msg("look: " + world_look.replace("_", " ").to_upper(), Color(0.95, 0.9, 0.8), 2.0)
		return
	if event.is_action_pressed("restart"):
		restart()
	elif event.is_action_pressed("spot_set"):
		set_spot()
	elif event.is_action_pressed("spot_go"):
		go_spot()
	elif dev and event.is_action_pressed("model_toggle"):
		# A/B the movement models. Restarts so a run (and a recording) is all one model.
		player.model = "rules" if player.model == "physics" else "physics"
		restart()
		_msg("movement: " + player.model.to_upper(), Color(0.7, 0.95, 1.0), 2.0)
	elif dev and event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F6 and not (get_parent() is MapEditor):
		# A/B the turn models (player.gd turn_model): snap -> carve tight/medium/loose -> snap.
		# Sticks for the session (later levels too) and restarts, so a run is all one model.
		var order := ["snap", "carve:tight", "carve:medium", "carve:loose"]
		var cur := player.turn_model if player.turn_model == "snap" else "carve:" + player.carve_preset
		var nxt: String = order[(order.find(cur) + 1) % order.size()]
		var parts := nxt.split(":")
		player.turn_model = parts[0]
		Player.default_turn = parts[0]
		if parts.size() > 1:
			player.apply_carve_preset(parts[1])
			Player.default_carve_preset = parts[1]
		restart()
		_msg("turning: " + nxt.to_upper(), Color(0.7, 0.95, 1.0), 2.0)
	elif dev and event.is_action_pressed("record_toggle"):
		if recording:
			_save_recording()
		else:
			restart()
			recording = true
			rec_ticks = []
			rec_hashes = {}
			_msg("recording", Color(1, 0.3, 0.3))


func _save_recording() -> String:
	recording = false
	DirAccess.make_dir_recursive_absolute("user://recordings")
	var path := "user://recordings/%s_%s.json" % [name, Time.get_datetime_string_from_system().replace(":", "-")]
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify({
		"level": route_path(), "ticks": rec_ticks, "hashes": rec_hashes,
		"finished": not running, "run_ticks": run_ticks, "model": player.model,
		"turn": player.turn_model if player.turn_model == "snap" else "carve:" + player.carve_preset,
	}))
	_msg("saved " + ProjectSettings.globalize_path(path).get_file(), Color(1, 0.8, 0.8), 3.0)
	print("RECORDING SAVED ", ProjectSettings.globalize_path(path))
	return ProjectSettings.globalize_path(path)


var _has_key_trigger := false
var _framelog := OS.has_environment("BEZEL_FRAMELOG")  ## dev: print frames over 25 ms with what was going on
var _fl_last := 0


func _process(delta: float) -> void:
	if _plain_on:
		RenderMatch.plain_tick()
		RenderMatch.ambient(_env)
	if _sun and (_moon_z != (1.0 if _sun.shadow_enabled and _sun.visible else 0.0) or (_env and _env.tonemap_exposure != _moon_w)):
		_moon_pass()  # (whoever turned the moon's shadow or the moon itself on or off: Settings, the editor, a probe)
	if weather == "snow" and _snow_t < SNOW_BUILD_S:
		# (it settles while you're here: owner, "make the snow pile up")
		_snow_t += delta
		RenderingServer.global_shader_parameter_set("bz_snow", Vector4(lerpf(SNOW_START, SNOW_FULL, _snow_t / SNOW_BUILD_S), 0, 0, 0))
	if _weather_fx:
		# (round whichever camera's showing the world: yours, a replay's, watching a friend)
		var wcam := get_viewport().get_camera_3d()
		if wcam:
			for e in _weather_fx.get_children():
				(e as Node3D).global_position = wcam.global_position + Vector3.UP * float(e.get_meta("lift", 0.0))
	if _framelog and player:
		var now := Time.get_ticks_usec()
		var ms := (now - _fl_last) / 1000.0
		_fl_last = now
		if ms > 25.0 and run_ticks > 60:
			print("FRAME %.1f ms  t %.2f s  rank %d  gear %d  speed %.1f  state %d  process %.1f ms  physics %.1f ms  draws %d  objs %d" % [ms, run_ticks / 120.0, stats.live_rank(), Dims.dim(),
				player.hspeed, player.move_state, Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0,
				Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS) * 1000.0,
				Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME), Performance.get_monitor(Performance.OBJECT_COUNT)])
	if _intro_on:
		_tick_intro(delta)
	if running and _timing and player:
		if Dims.bleed() > 0.3:
			_tip_show("shift_up")

	if hud:
		var b2b := BackToBack.on(route_path())
		hud.set_timer_text(_fmt(run_ticks + (BackToBack.base() if b2b else 0)) + ("   %d / %d" % [BackToBack.leg + 1, BackToBack.cities.size()] if b2b else "")
			+ ("   %d SHIFT%s LEFT" % [maxi(_cap - shifts_used, 0), "" if _cap - shifts_used == 1 else "S"] if _limited else "") + ("   KEY" if has_key and _has_key_trigger else "") + ("   ●REC" if recording else ""))
	if _env and _env_t < 1.0:
		_env_t = minf(_env_t + delta * 5.0, 1.0)
		var k := _env_t
		_apply_env({
			"bg": _env_from["bg"].lerp(_env_to["bg"], k), "fog": _env_from["fog"].lerp(_env_to["fog"], k),
			"amb": _env_from["amb"].lerp(_env_to["amb"], k), "fogd": lerpf(_env_from["fogd"], _env_to["fogd"], k),
			"sky": (_env_from["sky"] as Color).lerp(_env_to.get("sky", _env_to["fog"]), k),
			"band": (_env_from["band"] as Color).lerp(_env_to["band"], k),
		})


## The intro's lines and cues on a clock: [seconds, voice, text]; voice "!limiter" cuts the
## limiter (the watch cracks and clicks), "!open" rolls up the shutter and starts the alarm.
func _tick_intro(delta: float) -> void:
	_intro_t += delta
	var seq: Array = _story["intro"]
	while _intro_i < seq.size() and float(seq[_intro_i][0]) <= _intro_t:
		var e: Array = seq[_intro_i]
		_intro_i += 1
		match String(e[1]):
			"!limiter":
				if viewmodel:
					viewmodel.limiter_cut()
				if hud:
					hud.pulse()
			"!open":
				_tip_show("move", Vector3(0, 1.8, 8.0))
				get_tree().call_group("intro_door", "open")
				get_tree().call_group("alarm", "alarm_on")
				intro_seen = true
				_intro_on = false
			_:
				if hud:
					hud.watch(String(e[1]).to_lower(), String(e[2]))


## Performance: the Compatibility renderer compiles each material the first time it's drawn,
## which hitched the first sight of each new area. While the title is up (it covers the world),
## look from every checkpoint, the start and the goal for two frames each, then put the camera back.
func _warm_route() -> void:
	if player == null or player.camera == null:
		return
	var cam := player.camera
	var back := cam.global_transform
	if menu:
		menu.cover(true)  # the hops would show through the title's blur
	var points: Array[Vector3] = []
	for t in triggers:
		if t.kind in ["checkpoint", "goal", "start", "secret"]:
			points.append(t.global_position)
	for p in points:
		for yaw in [0.0, PI * 0.5, -PI * 0.5]:
			cam.global_transform = Transform3D(Basis(Vector3.UP, yaw) * Basis(Vector3.RIGHT, -0.15), p + Vector3(0, 1.6, 0))
			await get_tree().process_frame
	cam.global_transform = back
	if menu:
		menu.cover(false)


func _tip_show(id: String, aim := Vector3.INF) -> void:
	if tutorial == null or not _tips.has(id) or _tips_done.has(id) or tutorial.is_showing():
		return
	if menu and menu.is_open():
		return
	# Fill in the gear names and speeds for the moment ({cur}, {next}, {prev}, {next_speed}).
	var tip: Dictionary = (_tips[id] as Dictionary).duplicate()
	var d := Dims.dim()
	var names := Tuning.bands()
	var fill := {
		"cur": String(names[d]["name"]).to_upper(),
		"next": String(names[mini(d + 1, names.size() - 1)]["name"]).to_upper(),
		"prev": String(names[maxi(d - 1, 0)]["name"]).to_upper(),
		"next_speed": String.num(Tuning.band_min(mini(d + 1, names.size() - 1)), 1).trim_suffix(".0"),
	}
	for k in ["title", "text"]:
		tip[k] = String(tip[k]).format(fill)
	tutorial.show_tip(id, tip, aim)


func _tip_did(id: String) -> void:
	if _tips_done.has(id) or hud == null:
		return
	_tips_done[id] = true
	var f := FileAccess.open(TIPS_DONE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(_tips_done))


func _on_tip_mantle(vault: bool, _h: float) -> void:
	_tip_did("vault" if vault else "climb")


func _on_tip_shift(_d: int, _p: int, e: int) -> void:
	if e == DimState.Event.MANUAL_UP:
		_tip_did("shift_up")
	elif e == DimState.Event.MANUAL_DOWN:
		_tip_did("shift_down")


func _blend_env_to(d: int) -> void:
	_env_from = {"bg": _env.background_color, "fog": _env.fog_light_color, "amb": _env.ambient_light_color,
		"fogd": _env.fog_density, "sky": _sky_horizon, "band": _band_col}
	_env_to = _env_for(d)
	_env_t = 0.0


func _apply_env(e: Dictionary) -> void:
	if _env == null:
		return
	if _night() and atmos.get("fog_tint") is Array:
		# (the weather's colour on the haze and the sky's horizon: grey fog, cold rain; Weather)
		var ft: Array = atmos["fog_tint"]
		var tc := Color(float(ft[0]), float(ft[1]), float(ft[2]))
		e = e.duplicate()
		var fc: Color = e["fog"]
		e["fog"] = fc.lerp(tc * maxf(fc.get_luminance(), 0.05) / maxf(tc.get_luminance(), 0.05), float(ft[3]))
		var sc: Color = e.get("sky", fc)
		e["sky"] = sc.lerp(tc * maxf(sc.get_luminance(), 0.05) / maxf(tc.get_luminance(), 0.05), float(ft[3]))
	if _night() and atmos.has("fog_bright"):
		e = e.duplicate()
		var hb := float(atmos["fog_bright"])
		e["fog"] = (e["fog"] as Color) * hb
		e["sky"] = (e.get("sky", e["fog"]) as Color) * lerpf(1.0, hb, 0.6)
	if _night() and atmos.has("sky_in_haze"):
		# (thick weather: the sky fades into the haze, so the city melts into one glow, not cut-outs on a dark sky)
		e = e.duplicate()
		var sh := float(atmos["sky_in_haze"])
		# (the world fades to the haze x 1.75, haze_gain in the surface shaders; the sky takes its colour bare)
		var lit: Color = (e["fog"] as Color) * 1.75
		e["sky"] = (e.get("sky", e["fog"]) as Color).lerp(lit, sh)
		e["bg"] = (e["bg"] as Color).lerp(lit * 0.8, sh * 0.85)
	_env.background_color = e["bg"]
	_sky_horizon = e.get("sky", e["fog"])
	if e.has("band"):
		_band_col = e["band"]
	if _ink_mat:
		_ink_mat.set_shader_parameter("band_col", _band_col)
	if _sky_mat:
		_sky_mat.set_shader_parameter("zenith", e["bg"])
		_sky_mat.set_shader_parameter("horizon", _sky_horizon)
		_sky_mat.set_shader_parameter("glow", (e["amb"] as Color).lerp(Color.WHITE, 0.3))
	_env.fog_light_color = e["fog"]
	_env.ambient_light_color = e["amb"]
	# The Deadlock shaders do their own ambient (engine ambient is off for them).
	var amb: Color = e["amb"]
	if _night():
		amb = amb.lerp(Color(0.62, 0.64, 0.7), 0.6)  # near light less saturated: the haze carries the band colour
	# (a look can thicken the haze and lift the fill light: "fog_mul", "amb_mul" in scripts/looks.gd)
	var lp: Dictionary = Looks.PRESETS.get(world_look, {}) if _night() else {}
	RenderingServer.global_shader_parameter_set("dl_ambient", amb * (SUB_AMB if look == "sublevel" else float(atmos.get("ambient", 0.2)) if _night() else 0.32) * (LightTune.f("ambient", float(lp.get("amb_mul", 1.0))) if world_look == "midnight" else float(lp.get("amb_mul", 1.0))))
	_env.fog_density = e["fogd"] * (SUB_FOG if look == "sublevel" else 1.0) * float(atmos.get("fog", 1.0)) * float(lp.get("fog_mul", 1.0))
	# The haze for shaders that do their own fog (the city's abyss): colour and density.
	var fl: Color = e["fog"]
	RenderingServer.global_shader_parameter_set("dl_fog", Color(fl.r, fl.g, fl.b, _env.fog_density))
	if _sun:
		if _night():
			_sun.light_color = BONE.lerp(_band_col, 0.15)  # bone key, a touch of the band (7.2)
			if world_look == "midnight":
				# the moon in your gear's colour too (owner 2026-11-29: "I meant the moonlight too"):
				# its lamp colour (LightTune, the F9 panel), normalised, by "moon_gear"
				var gc := LightTune.gear_color(Dims.dim(), _band_col)
				var gm := maxf(gc.r, maxf(gc.g, gc.b))
				if gm > 0.01:
					gc = Color(gc.r / gm, gc.g / gm, gc.b / gm)
				_sun.light_color = BONE.lerp(gc, LightTune.f("moon_gear", 0.6))
			var lm: Dictionary = Looks.PRESETS.get(world_look, {})
			if lm.has("moon"):
				_sun.light_color = _sun.light_color.lerp(lm["moon"][0], float(lm["moon"][1]))
		else:
			_sun.light_color = (e["amb"] as Color).lerp(Color(1.0, 0.95, 0.85), 0.72)  # warm key, tinted by the band
	Mutators.grade(self)  # (a twist's light over it: Blackout)


## The look preset's grade (post_ink uniforms; null puts a uniform back to the shader's default)
## and glow. Its haze, sky and moon tints go on in _env_for / _apply_env.
const SKY_SHADER := preload("res://shaders/sky_npr.gdshader")
const INK_SHADER := preload("res://shaders/post_ink.gdshader")
const _LOOK_KEYS := ["tint_shadow", "tint_shadow_amt", "tint_mid", "tint_mid_amt", "tint_high", "tint_high_amt",
	"chroma", "loud_sat", "black_crush", "vignette", "grain", "contrast",
	# (the concrete polish options: lip lines, route accents, posterise, line weight, ink, ramp)
	"line_px", "edge_light", "edge_light_col", "route_edge", "route_band", "route_pool", "route_pool_col", "route_pool_band",
	"poster", "poster_amt", "ink_strength", "max_dist", "ramp_mid", "grade_mix", "dark_grey", "ramp_hi", "ramp_gamma"]
const RouteMask := preload("res://scripts/route_mask.gd")
var _route_mask := []  ## [texture, rect] once built (only for a look that draws route accents)
static var _route_tex_alive: Texture2D  ## the texture bz_route_tex points at, kept till the next one


## A look's "world" values (shaders' global bz_look: clean concrete, roof lift, lit windows, band
## fill; scripts/looks.gd) and, if it wants them, the route mask for its route accents.
func _apply_world_look(p: Dictionary) -> void:
	var w: Dictionary = p.get("world", {})
	RenderingServer.global_shader_parameter_set("bz_look", Vector4(float(w.get("clean", 0.0)), float(w.get("roof_lift", 0.0)),
		float(w.get("win_lit", -1.0)), float(w.get("band_fill", 0.0))))
	var rect := Vector4.ZERO
	if bool(p.get("route", false)):
		if _route_mask.is_empty():
			var mf := map_path
			for a in OS.get_cmdline_user_args():
				if mf == "" and a.begins_with("--map="):
					mf = a.substr(6)
			_route_mask = RouteMask.build(get_meta("map_dict", {}), mf)
			if _route_mask.is_empty():
				_route_mask = [null, Vector4.ZERO]
			elif _route_mask[0]:
				RenderingServer.global_shader_parameter_set("bz_route_tex", _route_mask[0])
				_route_tex_alive = _route_mask[0]  # (static: outlives this level, so the global never points at a freed texture)
		rect = _route_mask[1]
	RenderingServer.global_shader_parameter_set("bz_route_rect", rect)
	# Painted light (shaders/world_surface.gdshaderinc bz_paint / bz_bounce): a look's "paint" =
	# [strength, dark height, light height, contact] and "bounce" = [Color, strength]; the night
	# city's defaults are set by the look, nothing for the rest.
	var pt: Array = p.get("paint", [0.0, 0.0, 1.0, 0.0])
	var ff := float(atmos.get("fog_floor", -6.0))
	RenderingServer.global_shader_parameter_set("bz_paint", Vector4(float(pt[0]), ff + float(pt[1]), ff + float(pt[2]), float(pt[3])))
	# a softer moon: "moon_soft" [wrap, shadow lift], "shadow_blur" (scripts/looks.gd)
	var ms: Array = p.get("moon_soft", [0.0, 0.0])
	var mid := world_look == "midnight"
	_moon_soft = Vector4(LightTune.f("wrap", float(ms[0])) if mid else float(ms[0]),
		LightTune.f("shadow_lift", float(ms[1])) if mid else float(ms[1]), 0, 0)
	_moon_pass()
	if _sun:
		_sun.shadow_blur = float(p.get("shadow_blur", 1.0))
	var bo: Array = p.get("bounce", [Color.BLACK, 0.0])
	var bc: Color = bo[0]
	RenderingServer.global_shader_parameter_set("bz_bounce", Vector4(bc.r, bc.g, bc.b, float(bo[1])))


func _apply_look() -> void:
	var p: Dictionary = Looks.PRESETS.get(world_look, {})
	var sh: Dictionary = p.get("shader", {})
	_apply_world_look(p)
	if _ink_mat:
		# A look can bring its own screen pass ("post_shader": noir, synthwave; "post": its uniforms);
		# the others share post_ink. Swapping drops the uniforms, so the band and the map's ramp go
		# back on before the look's own values.
		var post: Shader = load(String(p["post_shader"])) if p.has("post_shader") else INK_SHADER
		if _ink_mat.shader != post:
			_ink_mat.shader = post
			_ink_mat.set_shader_parameter("band_col", _band_col)
			for k in ["ramp_hi", "ramp_gamma", "dark_grey", "ramp_lo"]:
				if atmos.has(k) and post == INK_SHADER:
					_ink_mat.set_shader_parameter(k, float(atmos[k]))
		for k in _LOOK_KEYS:
			_ink_mat.set_shader_parameter(k, sh.get(k, null))
		if world_look == "midnight" and LightTune.v.has("chroma"):
			_ink_mat.set_shader_parameter("chroma", LightTune.f("chroma", 0.55))
		var pp: Dictionary = p.get("post", {})
		for k in pp:
			_ink_mat.set_shader_parameter(k, pp[k])
	var g: Dictionary = p.get("glow", _glow_base)
	if _env and not _glow_base.is_empty():
		_env.glow_intensity = float(g.get("intensity", _glow_base["intensity"]))
		_env.glow_bloom = float(g.get("bloom", _glow_base["bloom"]))
		_env.glow_hdr_threshold = float(g.get("threshold", _glow_base["threshold"]))
		# (night darkness: the whole frame's exposure, the moon's strength, the skyline's glow)
		_env.tonemap_exposure = _glow_base["exposure"] * float(p.get("exposure", 1.0))
		if _sun and look != "sublevel":
			_sun.light_energy = _glow_base["moon"] * (LightTune.f("moon", float(p.get("moon_energy", 1.0))) if world_look == "midnight" else float(p.get("moon_energy", 1.0)))
			# (a look's own moon height: a higher key lights the roofs over the walls)
			var mr: Vector3 = _glow_base.get("moon_rot", _sun.rotation_degrees)
			_sun.rotation_degrees = Vector3(float(p.get("moon_pitch", mr.x)), mr.y + float(p.get("moon_yaw", 0.0)), mr.z)
		if _sky_mat:
			_sky_mat.set_shader_parameter("city_glow", _glow_base["sky_glow"] * float(p.get("sky_glow", 1.0)))
		# A look's own sky and screen shaders (synthwave: shaders/synth/), put back to the
		# painted sky and the ink grade for every other look; and how much the haze veils the sky.
		if _sky_mat:
			var sky: Shader = load(String(p["sky_shader"])) if p.has("sky_shader") else SKY_SHADER
			if _sky_mat.shader != sky:
				_sky_mat.shader = sky
				_sky_mat.set_shader_parameter("horizon", _sky_horizon)
			var ss: Dictionary = p.get("synth_sky", {})
			for k in ss:
				_sky_mat.set_shader_parameter("synth_" + String(k), (ss[k] as Vector3).normalized() if ss[k] is Vector3 else ss[k])
		# (the screen pass's shader and its "post" values are set above, with the band)
		if _night():
			_env.fog_sky_affect = float(p.get("sky_fog", atmos.get("sky_fog", 1.0)))
			if atmos.has("sky_in_haze"):
				# (thick weather paints the sky itself in the lit haze, _apply_env: the engine's fog would
				# lay its bare, darker colour over it, and the city would stand out against a dark sky)
				_env.fog_sky_affect = 0.0
	Mutators.grade(self)  # (a twist's light over it: Blackout)



## Compile what a first shift draws for the first time, while the level loads (scripts/shader_warm.gd).
## Every gear once, behind the loading screen (owner 2026-11-21: "the game is hitching a lot" in
## the city): the first turn into each gear re-skins every gear-only piece (CSG rebuilds its mesh
## when its material changes) and draws that gear's look for the first time: 100-300 ms stalls at
## the first shift and the first Redline. Stepping through them here pays that while loading,
## then the runner is put back at the spawn in Still.
func _warm_gears() -> void:
	if headless or DisplayServer.get_name() == "headless" or Tuning.dim_count() < 2 or player == null:
		return
	var was_proc := player.is_physics_processing()
	player.set_physics_process(false)
	for d in range(1, Tuning.dim_count()) + [0]:
		Dims.reset(d)
		Dims.reset_to.emit(d)
		for i in (2 if ShaderWarm.trial("trim") else 3):
			await get_tree().process_frame
	player.set_physics_process(was_proc)
	var spawn: Node3D = get_node_or_null("Spawn")
	if spawn:
		player.reset_full(spawn.global_position, spawn.rotation.y, 0)


## The cities' shaders, once a session, under the boot loading screen (owner 2026-11-29: "performance
## is pretty choppy when loading a random city": the first city's warm-up was 3-4 s with frames up to
## 0.9 s long, as the title level shares few of a city's shaders and most of those are made when a
## city starts: its lamps, ambience, gear layers, weather, shift world). A city that ships in every
## build (ShaderWarm.SAMPLE_CITY) is started out of sight as a child of the title, runs its own
## warm-up, and is freed; every later city then warms in about the time later cities always did.
func _prewarm_city() -> void:
	if ShaderWarm.city_warmed or headless or DisplayServer.get_name() == "headless":
		return
	ShaderWarm.city_warmed = true
	var io := MapIO.new()
	var m: Dictionary = io._read(ShaderWarm.SAMPLE_CITY)
	io.free()
	if m.is_empty():
		return
	var cam_was := get_viewport().get_camera_3d()  # (the sample's runner takes the view: given back after)
	var lv := MapBuilder.build(m)
	lv.map_path = ShaderWarm.SAMPLE_CITY
	lv.set_meta("prewarm", true)
	add_child(lv)
	if lv.player:
		lv.player.manual = true
	var t0 := Time.get_ticks_msec()
	while not lv.has_meta("warm_done") and Time.get_ticks_msec() - t0 < 20000:
		await get_tree().process_frame
	lv.queue_free()
	await get_tree().process_frame
	if is_instance_valid(cam_was):
		cam_was.current = true
	elif player and player.camera:
		player.camera.current = true
	Dims.reset(0)
	Dims.reset_to.emit(0)
	if ShaderWarm.logging():
		print("WARM city prewarm done %d ms" % (Time.get_ticks_msec() - t0))


## (boot timing: the frames the title shows while a background warm-up runs)
var _mon := {}


func _mon_start() -> void:
	_mon = {"worst": 0, "over": 0, "n": 0, "last": Time.get_ticks_msec(), "list": []}
	if ShaderWarm.logging() and not get_tree().process_frame.is_connected(_mon_tick):
		get_tree().process_frame.connect(_mon_tick)


func _mon_tick() -> void:
	var now := Time.get_ticks_msec()
	var d: int = now - int(_mon["last"])
	_mon["worst"] = maxi(int(_mon["worst"]), d)
	_mon["n"] += 1
	if d > 33:
		_mon["over"] += 1
		(_mon["list"] as Array).append(d)
	_mon["last"] = now


func _mon_take() -> String:
	var r := "%d frames, worst %d ms, %d over 33 ms %s" % [_mon.get("n", 0), _mon.get("worst", 0), _mon.get("over", 0), str(_mon.get("list", []))]
	_mon_start()
	return r


## Background warm-ups keep out of your way: they only go on while you've left the menus be.
var _idle_at := 0


func _track_idle() -> void:
	_idle_at = Time.get_ticks_msec()
	if not get_tree().root.window_input.is_connected(_on_any_input):
		get_tree().root.window_input.connect(_on_any_input)


func _on_any_input(e: InputEvent) -> void:
	if not (e is InputEventMouseMotion and (e as InputEventMouseMotion).relative.length() < 2.0):
		_idle_at = Time.get_ticks_msec()


func _idle() -> bool:
	return _bg_hurry or Time.get_ticks_msec() - _idle_at > 400


var _bg_hurry := false  ## (you've started Overpass from the title: the warm-ups go flat out, under the loading screen)


## The title, shown before its shaders are made (owner 2026-11-29: "speed up boot times"): the menus
## come up over black at once, the city behind them is drawn as copies a program a frame while you
## leave the menus be, then fades in; then the sample city (_prewarm_city_bg). What the title never
## shows (the hands, the shift effects, the other gears) is made by the sample city, or under the
## loading screen if you start Overpass from here first (Menu._go: warm_title_rest).
signal bg_warm_done
var bg_warming := false
var lazy_title := false  ## (this level booted as a lazy title: its gears etc. not made yet)
var _gears_warmed := false


func _warm_title_bg() -> void:
	bg_warming = true
	lazy_title = true
	var t0 := Time.get_ticks_msec()
	if menu:
		menu.cover(true)
	var ld := get_node_or_null(^"/root/Loading")
	if ld:
		ld.finish()
	while ld and bool(ld.call("is_up")) and not _bg_hurry:
		await get_tree().process_frame
	_track_idle()
	_mon_start()
	set_meta("warm_per", ShaderWarm.PER_FRAME if _bg_hurry else 1)
	set_meta("warm_gate", _idle)
	var nw := ShaderWarm.warm(self, player.camera, true)
	for sw in find_children("*", "ShiftWorld", true, false):
		var fw: Array = (sw as ShiftWorld).flash_warm()
		nw += ShaderWarm.warm_overlays(player.camera, fw[0], fw[1])
	while ShaderWarm.is_busy():
		await get_tree().process_frame
	await _reveal_by_group()
	while not _idle():
		await get_tree().process_frame
	_unmask_after_warm()
	await get_tree().process_frame
	if ShaderWarm.logging():
		print("WARM title (bg) drawn %d ms, title frames: %s" % [Time.get_ticks_msec() - t0, _mon_take()])
	remove_meta("warm_per")
	remove_meta("warm_gate")
	await _prewarm_city_bg()
	if menu and _backdrop == null:
		menu.cover(false)  # (no city to show: Overpass, as it was)
	bg_warming = false
	bg_warm_done.emit()
	if ShaderWarm.logging():
		print("WARM title (bg) all done %d ms" % (Time.get_ticks_msec() - t0))


## The real title city into the masked view a group a frame (pieces sharing a material and mesh
## format: ShaderWarm._key), while the screen's still black: what the copies missed (the gear
## layers' pieces, the real shadows) compiles a program or so a frame instead of all in one.
func _reveal_by_group() -> void:
	var groups := {}
	for g in find_children("*", "GeometryInstance3D", true, false):
		var gi := g as GeometryInstance3D
		if gi.layers & ShaderWarm.LAYER or not gi.is_visible_in_tree():
			continue
		var k := ShaderWarm._key(gi)
		if not groups.has(k):
			groups[k] = []
		(groups[k] as Array).append(gi)
	var shown: Array = []
	for k in groups:
		while not _idle():
			await get_tree().process_frame
		for gi in groups[k]:
			if is_instance_valid(gi):
				(gi as GeometryInstance3D).layers |= ShaderWarm.LAYER
				shown.append(gi)
		await get_tree().process_frame
	for gi in shown:
		if is_instance_valid(gi):
			(gi as GeometryInstance3D).layers &= ~ShaderWarm.LAYER
	if ShaderWarm.logging():
		print("WARM title groups %d" % groups.size())


## The title's backdrop (owner 2026-11-30: "a blurred overpass in the background, not a city"; picked
## the sample city): once the sample city's warmed it stays, drawn at half size into its own viewport
## and shown under the menu's blur; Overpass isn't drawn while it's up. The title stays black until it
## is, then fades in. Gone when you start Overpass from here (_drop_backdrop).
var _backdrop: CanvasLayer
var _backdrop_mask := -1


func _city_backdrop(vp: SubViewport, lv: Level) -> void:
	for c in lv.find_children("*", "CanvasLayer", true, false):
		(c as CanvasLayer).visible = false  # (its HUD, menu, hands: drawn into the city's picture otherwise)
	# its own camera, up over the start looking out across the city (the runner's sits at the origin)
	var spawn: Node3D = lv.get_node_or_null(^"Spawn")
	var at := spawn.global_position if spawn else Vector3.ZERO
	var yaw := spawn.global_rotation.y if spawn else 0.0
	var fwd := Vector3(-sin(yaw), 0.0, -cos(yaw))
	var cam := Camera3D.new()
	cam.name = "BackdropCam"
	cam.fov = 70.0
	cam.far = 4000.0
	lv.add_child(cam)
	cam.global_position = at - fwd * 40.0 + Vector3.UP * 45.0
	cam.look_at(at + fwd * 80.0 + Vector3.UP * 4.0)
	if lv.player and lv.player.camera:
		cam.cull_mask = lv.player.camera.cull_mask
	cam.current = true
	var fit := func():
		if is_instance_valid(vp):
			vp.size = Vector2i(maxi(get_viewport().get_visible_rect().size.x * 0.5, 64), maxi(get_viewport().get_visible_rect().size.y * 0.5, 36))
	fit.call()
	get_viewport().size_changed.connect(fit)
	_backdrop = CanvasLayer.new()
	_backdrop.name = "CityBackdrop"
	_backdrop.layer = 1
	var tr := TextureRect.new()
	tr.set_anchors_preset(Control.PRESET_FULL_RECT)
	tr.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	tr.stretch_mode = TextureRect.STRETCH_SCALE
	tr.mouse_filter = Control.MOUSE_FILTER_IGNORE
	tr.texture = vp.get_texture()
	_backdrop.add_child(tr)
	add_child(_backdrop)
	if player and player.camera:
		_backdrop_mask = player.camera.cull_mask
		player.camera.cull_mask = 0  # (Overpass under it, not drawn)
	await get_tree().process_frame
	await get_tree().process_frame
	if menu:
		menu.cover(false)


func _drop_backdrop() -> void:
	if _backdrop == null:
		return
	_backdrop.queue_free()
	_backdrop = null
	var vp := get_node_or_null(^"PrewarmView")
	if vp:
		vp.queue_free()
	if _backdrop_mask >= 0 and player and player.camera:
		player.camera.cull_mask = _backdrop_mask
	_backdrop_mask = -1


## Starting Overpass from the title (lazy boot): the loading screen up, the background warm-ups
## finished under it, then what the title skipped (the gears, the hands, the shift effects).
func warm_title_rest() -> void:
	_bg_hurry = true
	if bg_warming:
		await bg_warm_done
	_drop_backdrop()
	_mask_for_warm()
	if viewmodel and viewmodel.vm_rig() and viewmodel.vm_camera():
		ShaderWarm.warm(viewmodel.vm_rig(), viewmodel.vm_camera(), true)
	while ShaderWarm.is_busy():
		await get_tree().process_frame
	_unmask_after_warm()
	for fx in find_children("*", "Node3D", true, false).filter(func(n): return n is FeelFx):
		(fx as FeelFx).warm(player.camera)
	for i in 2:
		await get_tree().process_frame
	if not _gears_warmed:
		await _warm_gears()
	_gears_warmed = true


## The sample city's warm-up with the title already up (2026-11-29, the faster boot): the city in
## a small viewport of its own (its own world, its own camera: the title's view and sound untouched),
## its copies a few at a time, then freed. Compiled programs are shared, so later cities find them.
func _prewarm_city_bg() -> void:
	if ShaderWarm.city_warmed or headless or DisplayServer.get_name() == "headless":
		return
	ShaderWarm.city_warmed = true
	var t0 := Time.get_ticks_msec()
	var ld := get_node_or_null(^"/root/Loading")
	while ld and bool(ld.call("is_up")) and Time.get_ticks_msec() - t0 < 5000 and not _bg_hurry:
		await get_tree().process_frame  # (after the title's fade in)
	if _bg_hurry:
		ShaderWarm.city_warmed = false  # (not now: the next title or city will)
		return
	_mon_start()
	var io := MapIO.new()
	var m: Dictionary = io._read(ShaderWarm.SAMPLE_CITY)
	io.free()
	if m.is_empty():
		return
	_track_idle()
	var gate := _idle
	var root := get_tree().root
	while not gate.call():
		await get_tree().process_frame
	var vp := SubViewport.new()
	vp.name = "PrewarmView"
	vp.size = Vector2i(320, 180)
	vp.own_world_3d = true
	vp.msaa_3d = root.msaa_3d
	vp.screen_space_aa = root.screen_space_aa
	vp.positional_shadow_atlas_size = root.positional_shadow_atlas_size
	vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	vp.audio_listener_enable_3d = false
	add_child(vp)
	await get_tree().process_frame
	var lv := MapBuilder.build(m)
	lv.map_path = ShaderWarm.SAMPLE_CITY
	lv.set_meta("prewarm", true)
	lv.set_meta("prewarm_bg", true)
	lv.set_meta("warm_per", ShaderWarm.PER_FRAME if _bg_hurry else 1)  # (one new program a frame, and only while you leave the menus be)
	lv.set_meta("warm_gate", gate)
	await get_tree().process_frame
	while not gate.call():
		await get_tree().process_frame
	if not is_instance_valid(vp):
		return
	vp.add_child(lv)
	if lv.player:
		lv.player.manual = true
		lv._warm_mask = lv.player.camera.cull_mask  # (as under the loading screen: the copies first, then the city)
		lv.player.camera.cull_mask = ShaderWarm.LAYER
	while is_instance_valid(lv) and not lv.has_meta("warm_done") and Time.get_ticks_msec() - t0 < 30000:
		await get_tree().process_frame
	if lazy_title and _at_title and is_instance_valid(lv) and not _bg_hurry:
		_city_backdrop(vp, lv)
	elif is_instance_valid(vp):
		vp.queue_free()
	if ShaderWarm.logging():
		print("WARM city prewarm (bg) done %d ms, title frames: %s" % [Time.get_ticks_msec() - t0, _mon_take()])


## While the loading screen is up, the camera sees only the warm-up's copies (ShaderWarm.LAYER), so
## shaders compile a few a frame (ShaderWarm.PER_FRAME) and never all at once: a browser's first
## visit compiles every one from scratch, and the whole level in its first frame froze the tab for
## 10+ s (owner 2026-11-22: "the browser hung on first load"). The session's first level goes
## behind the loading screen too (it used to show at once, the title over it).
var _warm_mask := -1
var _warm_shadow := -1


func _mask_for_warm() -> void:
	if headless or player == null or player.camera == null:
		return
	var ld := get_node_or_null(^"/root/Loading")
	if ld == null:
		return
	if not bool(ld.call("is_up")):
		if get_tree().current_scene != self:
			return   # (a level inside a test or a capture: drawn as is)
		ld.call("begin", "")
	_warm_mask = player.camera.cull_mask
	player.camera.cull_mask = ShaderWarm.LAYER
	if _ink_quad:
		_ink_quad.layers |= ShaderWarm.LAYER
	if _sun and "shadow_caster_mask" in _sun:
		_warm_shadow = int(_sun.get("shadow_caster_mask"))
		_sun.set("shadow_caster_mask", ShaderWarm.LAYER)


func _unmask_after_warm() -> void:
	if _warm_mask >= 0 and player and player.camera:
		player.camera.cull_mask = _warm_mask
	if _warm_shadow >= 0 and _sun:
		_sun.set("shadow_caster_mask", _warm_shadow)
	_warm_mask = -1
	_warm_shadow = -1
	if _ink_quad:
		_ink_quad.layers &= ~ShaderWarm.LAYER


func _warm_shaders() -> void:
	await get_tree().process_frame
	if _at_title and ShaderWarm.trial("lazy") and not headless and DisplayServer.get_name() != "headless":
		_warm_title_bg()
		return
	var dbg := ShaderWarm.logging()
	var tw := Time.get_ticks_msec()
	var nw := ShaderWarm.warm(self, player.camera, true)  # (everything: owner 2026-11-20, "cache shaders at the start")
	for sw in find_children("*", "ShiftWorld", true, false):
		var fw: Array = (sw as ShiftWorld).flash_warm()
		nw += ShaderWarm.warm_overlays(player.camera, fw[0], fw[1])
	var nv := 0
	if viewmodel and viewmodel.vm_rig() and viewmodel.vm_camera():
		nv = ShaderWarm.warm(viewmodel.vm_rig(), viewmodel.vm_camera(), true)
	if OS.is_debug_build() and ShaderWarm.logging():
		print("WARM world %d viewmodel %d" % [nw, nv])
	# The loading screen lifts once the warm-up has drawn (ShaderWarm.FRAMES) and a few more.
	if nw + nv > 0:
		while ShaderWarm.is_busy():
			await get_tree().process_frame
	if dbg:
		print("WARM copies done %d ms" % (Time.get_ticks_msec() - tw))
	var gate: Callable = get_meta("warm_gate", Callable())
	while gate.is_valid() and not bool(gate.call()):
		await get_tree().process_frame
	_unmask_after_warm()
	for fx in find_children("*", "Node3D", true, false).filter(func(n): return n is FeelFx):
		(fx as FeelFx).warm(player.camera)
	for i in 2:
		await get_tree().process_frame
	if dbg:
		print("WARM unmasked + fx %d ms" % (Time.get_ticks_msec() - tw))
	if not has_meta("prewarm_bg"):
		await _warm_gears()
	if dbg:
		print("WARM gears done %d ms" % (Time.get_ticks_msec() - tw))
	if has_meta("prewarm"):
		set_meta("warm_done", true)  # (a city started only for its shaders: _prewarm_city takes it from here)
		return
	var bg := _at_title and ShaderWarm.trial("bg")
	if _at_title and not bg:
		await _prewarm_city()
	var ld := get_node_or_null("/root/Loading")
	if ld:
		ld.finish()
	if bg:
		_prewarm_city_bg.call_deferred()
	var vs := get_node_or_null(^"/root/Versus")
	if vs and bool(vs.call("active")):
		vs.call("level_ready", self)  # (a 1v1 round: ready once the city's warmed up)
	var coop := get_node_or_null(^"/root/Coop")
	if coop and bool(coop.call("active")):
		coop.call("level_ready", self)


## bz_moon_soft.z: 1 while the moon casts shadows. Compatibility draws a shadowed directional light
## in a pass of its own, added onto the screen's display-encoded colours, which lands brighter and
## more saturated than adding light in linear; the Mobile renderer adds it in linear, so the world
## shaders' light() redo Compatibility's sum when this is on (shaders/bz_color.gdshaderinc, bz_pass_add).
var _plain_on := false  ## (Mobile: RenderMatch.plain swaps under this level)


func _on_plain_added(n: Node) -> void:
	if n is GeometryInstance3D and is_ancestor_of(n):
		RenderMatch.plain_node.call_deferred(n, get_viewport())


func _exit_tree() -> void:
	if get_tree().node_added.is_connected(_on_plain_added):
		get_tree().node_added.disconnect(_on_plain_added)
	if _plain_on:
		RenderMatch.plain_clear()


var _moon_z := -1.0  ## bz_moon_soft.z as last set (_process keeps it in step with the sun)
var _moon_w := -1.0  ## bz_moon_soft.w (the exposure) as last set


func _moon_pass() -> void:
	var v := _moon_soft
	v.z = 1.0 if _sun and _sun.shadow_enabled and _sun.visible else 0.0
	v.w = _env.tonemap_exposure if _env else 1.0  # (Compatibility scales each pass by it before encoding: bz_color)
	RenderMatch.ambient(_env)
	_moon_z = v.z
	_moon_w = v.w
	RenderingServer.global_shader_parameter_set("bz_moon_soft", v)
