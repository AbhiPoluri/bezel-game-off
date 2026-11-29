class_name Weather
extends RefCounted
## Weather per city (owner 2026-11-23: "weather would be sick"; "just make it look nice and match the
## environment and not look cheap"). Every city's night gets one, rolled from its path so it's the
## same for everyone on that city (boards and 1v1 stay fair: weather only changes the look, never
## the physics). Each is a set of nudges to the map's own atmosphere (Level.atmos: haze, moon,
## ambient, the city glow under the clouds, a tint on the haze) plus, for rain and snow, falling
## particles round the runner in place of the dust motes. Levels other than cities keep their look.

const KINDS := {
	# name: [weight, atmosphere nudges (x multiplies, + adds, tint: haze colour and how much)]
	"clear": [30, {}],
	"crisp": [12, {"fog": ["x", 0.5], "fog_floor_density": ["x", 0.4], "moon": ["x", 1.3], "ambient": ["x", 1.1],
		"city_glow": ["x", 0.75], "haze": 0.85, "tint": [Color(0.6, 0.72, 1.0), 0.25]}],
	# (fog: owner 2026-11-28 "fog looks weird now, remove fog weather": never rolled, weight 0; kept
	# for BEZEL_WEATHER=fog)
	"fog": [0, {"fog": ["x", 8.0], "fog_floor": ["+", 10.0], "fog_floor_density": ["x", 3.0], "moon": ["x", 0.75],
		"city_glow": ["x", 1.4], "scatter": ["+", 0.15], "shadow_dist": ["x", 0.6], "haze": 1.3, "sky_in_haze": 1.0, "tint": [Color(0.72, 0.76, 0.84), 0.45]}],
	"rain": [18, {"fog": ["x", 1.6], "fog_floor_density": ["x", 1.5], "moon": ["x", 0.75], "ambient": ["x", 0.9],
		"city_glow": ["x", 1.3], "haze": 1.25, "tint": [Color(0.5, 0.64, 0.9), 0.45]}],
	# (snow toned down, owner 2026-11-30: "lighting on snow levels is absurdly bright": twice a clear
	# night's brightness; no extra ambient, a thinner haze, less white in it)
	"snow": [12, {"fog": ["x", 1.5], "fog_floor_density": ["x", 1.4], "moon": ["x", 0.95], "ambient": ["x", 1.0], "city_glow": ["x", 1.0],
		"haze": 1.1, "tint": [Color(0.8, 0.86, 0.98), 0.3]}],
}
const NAMES := {"clear": "Clear", "crisp": "Crisp", "fog": "Fog", "rain": "Rain", "snow": "Snow"}


## The weather for a level's path: a city's own, rolled from its path; an Endless course's from its
## seed (or its day: Daily Endless is one weather for everyone; its chunks are cities, so it gets a
## city's weather, 2026-11-24); anything else "clear".
static var forced := ""  ## one weather everywhere when set (tests/perf_web.gd weather=<kind>: a browser has no env)


static func pick(path: String) -> String:
	var endless := path.begins_with("endless://")
	if not path.contains("/city_") and not endless:
		return "clear"
	var force := forced if forced != "" else OS.get_environment("BEZEL_WEATHER")  # (captures, checks and perf probes: one weather everywhere)
	if KINDS.has(force):
		return force
	if not on():
		return "clear"
	var h := hash("bezel-weather:" + (path.trim_suffix("/redline") if endless else path.get_file().get_basename().get_slice("_", 1)))
	var total := 0
	for k in KINDS:
		total += int(KINDS[k][0])
	var roll := absi(h) % total
	for k in KINDS:
		roll -= int(KINDS[k][0])
		if roll < 0:
			# (Endless: no rain or snow. They keep off what's covered by the map's own pieces
			# (CoverMap), and an Endless level's map has none: the course streams in. Those rolls
			# are clear or crisp instead, from the same hash.)
			if endless and (k == "rain" or k == "snow"):
				return ["clear", "crisp"][absi(h / 7) % 2]
			return k
	return "clear"


## The map's atmosphere with the weather's nudges on it (a copy; the map's own values stay where
## the weather says nothing).
static func adjust(atmos: Dictionary, kind: String) -> Dictionary:
	var out := atmos.duplicate(true)
	var nudges: Dictionary = KINDS.get(kind, [0, {}])[1]
	const BASE := {"fog": 1.0, "fog_floor": -6.0, "fog_floor_density": 0.012, "moon": 0.9, "ambient": 0.2, "city_glow": 0.35,
		"scatter": 0.0, "shadow_dist": 70.0}
	for k in nudges:
		var n = nudges[k]
		if k == "tint":
			out["fog_tint"] = [n[0].r, n[0].g, n[0].b, float(n[1])]
		elif k == "haze":
			out["fog_bright"] = float(n)  # (the haze lit: thick weather glows with the city's light, not just darkens)
		elif k == "sky_in_haze":
			out["sky_in_haze"] = float(n)  # (the sky goes the haze's colour too: thick air, no clear sky behind it)
		elif k == "city_col":
			out["city_col"] = n
		else:
			var v := float(out.get(k, BASE.get(k, 0.0)))
			out[k] = v * float(n[1]) if n[0] == "x" else v + float(n[1])
	out["weather"] = kind
	return out


## A soft round dot (snowflakes) or a streak fading at both ends (rain), white with alpha.
static func _soft(streak: bool) -> GradientTexture2D:
	var g := Gradient.new()
	g.set_color(0, Color(1, 1, 1, 1))
	g.set_color(1, Color(1, 1, 1, 0))
	var t := GradientTexture2D.new()
	t.gradient = g
	t.width = 8 if streak else 32
	t.height = 64 if streak else 32
	if streak:
		g.add_point(0.5, Color(1, 1, 1, 0.9))
		g.set_color(0, Color(1, 1, 1, 0))
		g.set_color(g.get_point_count() - 1, Color(1, 1, 1, 0))
		t.fill_from = Vector2(0.5, 0.0)
		t.fill_to = Vector2(0.5, 1.0)
	else:
		t.fill = GradientTexture2D.FILL_RADIAL
		t.fill_from = Vector2(0.5, 0.5)
		t.fill_to = Vector2(1.0, 0.5)
	return t


## Rain or snow round the camera (owner 2026-11-23): a near emitter, thick, and a far one, thinner,
## out to where you can see. Both always fall; a drop vanishes where it reaches a roof (the cover
## map, shaders/weather_drop.gdshaderinc), so it rains on everything open, never under cover, and
## nothing switches on as you come out from under a roof. null for weather without any.
static func emitters(kind: String, scale := 1.0) -> Node3D:
	var near := particles(kind, scale)
	if near == null:
		return null
	var box := Node3D.new()
	box.name = "Weather" + kind.capitalize()
	box.add_child(near)
	var far: CPUParticles3D = near.duplicate()
	far.name = near.name + "Far"
	far.amount = int(near.amount * 0.8)
	far.emission_box_extents = Vector3(40.0, near.emission_box_extents.y + 4.0, 40.0)
	far.set_meta("lift", float(near.get_meta("lift", 0.0)) + 4.0)
	if kind == "snow":
		far.lifetime = 4.5
		far.preprocess = 4.5
	box.add_child(far)
	return box


## Settings, Video, Weather (owner 2026-11-23: "should be an option in settings to turn off").
static func on() -> bool:
	var st = Engine.get_main_loop().root.get_node_or_null(^"Settings") if Engine.get_main_loop() is SceneTree else null
	return st == null or bool(st.call("get_value", "video/weather"))


## Rain or snow round the runner (null for the rest: the level's dust motes stay). `scale` thins it
## on slower machines (Quality).
static func particles(kind: String, scale := 1.0) -> Node3D:
	if kind == "rain":
		var p := CPUParticles3D.new()
		p.name = "WeatherRain"
		p.amount = int(2200 * scale)
		p.lifetime = 0.75
		p.preprocess = 1.0
		p.local_coords = true  # (falls with the camera: thick round you even flat out; drops are too quick to trail)
		p.extra_cull_margin = 16384.0  # (it follows the camera: never culled for where it started)
		p.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
		p.emission_box_extents = Vector3(11, 3, 11)  # (dense round the camera, where drops read)
		p.set_meta("lift", 10.0)
		p.direction = Vector3(0.12, -1, 0.05)
		p.spread = 2.0
		p.initial_velocity_min = 26.0
		p.initial_velocity_max = 32.0
		p.gravity = Vector3(0, -9.8, 0)
		p.particle_flag_align_y = true  # (each streak lies along its fall)
		var q := QuadMesh.new()
		q.size = Vector2(0.03, 1.1)
		var m := ShaderMaterial.new()  # (faces you along its fall, gone under a roof: weather_drop.gdshaderinc)
		m.shader = preload("res://shaders/weather_rain.gdshader")
		m.set_shader_parameter("tint", Color(0.78, 0.85, 1.0, 0.75))
		m.set_shader_parameter("shape", _soft(true))
		m.set_shader_parameter("near_fade", 0.8)
		q.material = m
		p.mesh = q
		return p
	if kind == "snow":
		var p := CPUParticles3D.new()
		p.name = "WeatherSnow"
		p.amount = int(2600 * scale)
		p.lifetime = 3.0  # (short, respawning round wherever you are now: thick even running)
		p.preprocess = 3.0
		p.local_coords = false
		p.extra_cull_margin = 16384.0  # (it follows the camera: never culled for where it started)
		p.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
		p.emission_box_extents = Vector3(14, 7, 14)
		p.set_meta("lift", 5.0)
		p.direction = Vector3(0.4, -1, 0.15)
		p.spread = 25.0
		p.initial_velocity_min = 0.6
		p.initial_velocity_max = 1.3
		p.gravity = Vector3(0, -0.25, 0)
		p.angular_velocity_min = -40.0
		p.angular_velocity_max = 40.0
		var q := QuadMesh.new()
		q.size = Vector2(0.15, 0.15)
		var m := ShaderMaterial.new()  # (a soft dot facing you, gone under a roof; fades in and out by color_ramp)
		m.shader = preload("res://shaders/weather_snow.gdshader")
		m.set_shader_parameter("tint", Color(0.96, 0.97, 1.0, 1.0))
		m.set_shader_parameter("shape", _soft(false))
		m.set_shader_parameter("near_fade", 0.4)
		q.material = m
		p.mesh = q
		var fade := Gradient.new()  # (in and out, so no flake pops)
		fade.set_color(0, Color(1, 1, 1, 0))
		fade.set_color(1, Color(1, 1, 1, 0))
		fade.add_point(0.2, Color(1, 1, 1, 1))
		fade.add_point(0.8, Color(1, 1, 1, 1))
		p.color_ramp = fade
		p.scale_amount_min = 0.6  # (some flakes bigger than others)
		p.scale_amount_max = 1.6
		return p
	return null
