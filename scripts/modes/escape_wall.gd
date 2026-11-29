extends Node3D
## Escape's chaser in the world (scripts/modes/escape.gd places it on the trail each frame): a rolling wall
## of corrupted city. A sheet of glitching windows in the four gear colours with a ragged skyline that
## churns, torn rows that slip sideways, cells breaking off its face and tumbling forward, a flickering
## light on the city around it, and its own sound (a low roll, crackle, and digital chirps) that you hear
## from behind. Original: drawn from Bezel's own city (window grids, the band colours, the bleed's tearing).

const W := 30.0  ## m wide
const H := 30.0  ## m tall (from 12 m under the trail to 18 m over it)
const DOWN := 12.0
const BITS := 72  ## cells breaking off its face
const EscapeSound := preload("res://scripts/modes/escape_sound.gd")

var form := 0.0  ## 0..1: gathering at the start (the head start), then whole
var heat := 0.0  ## 0..1: a shift's flare, fading
var faster := 0  ## shifts so far (it glows harder with each)
var _sheet: MeshInstance3D
var _back: MeshInstance3D
var _bits: MultiMeshInstance3D
var _bit_t := PackedFloat32Array()
var _bit_o := PackedVector3Array()  ## where each started, local
var _bit_v := PackedVector3Array()
var _light: OmniLight3D
var _snd: AudioStreamPlayer3D
var _mat: ShaderMaterial
var _rng := RandomNumberGenerator.new()

const SHEET := """
shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never, fog_disabled, shadows_disabled;
uniform vec4 c0 : source_color;
uniform vec4 c1 : source_color;
uniform vec4 c2 : source_color;
uniform vec4 c3 : source_color;
uniform float form = 1.0;
uniform float heat = 0.0;
uniform float dim = 1.0;
uniform float seed = 0.0;
uniform vec2 size = vec2(30.0, 30.0);

float h(vec2 p) { return fract(sin(dot(p + seed, vec2(127.1, 311.7))) * 43758.5453); }

void vertex() {
	// columns roll forward and back: the wave
	float col = floor((VERTEX.x + size.x * 0.5) / 3.3);
	VERTEX.z += sin(TIME * 2.6 + col * 1.9) * 0.9 * UV.y * (1.0 - UV.y) * 4.0 * 0.5;
}

void fragment() {
	vec2 m = vec2(UV.x * size.x, (1.0 - UV.y) * size.y);
	float t = TIME;
	float tick = floor(t * 12.0);
	// torn rows slip sideways
	float row = floor(m.y / 0.6);
	float tear = h(vec2(row, tick)) > 0.84 ? (h(vec2(row, tick + 3.0)) - 0.5) * 5.0 : 0.0;
	vec2 q = m + vec2(tear, 0.0);
	// a ragged skyline of towers that churns
	float colx = floor(q.x / 3.3);
	float top = size.y * (0.52 + 0.4 * h(vec2(colx, floor(t * 2.5 + h(vec2(colx, 1.0)) * 4.0))));
	float body = step(m.y, top);
	// windows: 1.1 x 0.7 m cells, lit and colour re-rolled at their own beat
	vec2 cs = vec2(1.1, 0.7);
	vec2 cell = floor(q / cs);
	vec2 f = fract(q / cs);
	float beat = floor(t * 7.0 + h(cell) * 7.0);
	float rnd = h(cell + beat * vec2(0.37, 1.13));
	float k = h(cell * 1.7 + 9.0 + floor(t * 1.5));
	vec3 col = k < 0.25 ? c0.rgb : (k < 0.5 ? c1.rgb : (k < 0.75 ? c2.rgb : c3.rgb));
	float lit = step(0.6 - heat * 0.25, rnd);
	float frame = step(0.1, f.x) * step(f.x, 0.9) * step(0.12, f.y) * step(f.y, 0.88);
	vec3 dark = vec3(0.015, 0.016, 0.022);
	vec3 c = mix(dark, col * (1.25 + heat * 1.2), lit * frame);
	// scanlines rolling down it
	c *= 0.7 + 0.3 * step(0.5, fract(m.y * 3.0 - t * 5.0));
	// the edges: sides fade, the top crumbles cell by cell
	float side = smoothstep(0.0, 0.2, UV.x) * smoothstep(1.0, 0.8, UV.x);
	float crumble = step(h(cell + tick * 0.13), smoothstep(top, top - 4.0, m.y) + 0.15);
	float a = body * side * mix(0.62, 0.95, lit * frame) * crumble * form * dim;
	ALBEDO = c;
	ALPHA = clamp(a, 0.0, 1.0);
}
"""

const BIT := """
shader_type spatial;
render_mode unshaded, cull_disabled, fog_disabled, shadows_disabled;
void fragment() { ALBEDO = COLOR.rgb * 1.6; }
"""


func _ready() -> void:
	_rng.seed = 2611
	_mat = ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = SHEET
	_mat.shader = sh
	_mat.set_shader_parameter("size", Vector2(W, H))
	colours()
	var q := QuadMesh.new()
	q.size = Vector2(W, H)
	q.subdivide_width = 16
	q.subdivide_depth = 4  # (a QuadMesh faces Z: depth is its height)
	_sheet = MeshInstance3D.new()
	_sheet.mesh = q
	_sheet.material_override = _mat
	_sheet.position = Vector3(0, H * 0.5 - DOWN, 0)
	_sheet.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_sheet)
	# (a second, dimmer sheet behind: depth, the wall has a body)
	var m2 := _mat.duplicate() as ShaderMaterial
	m2.set_shader_parameter("dim", 0.55)
	m2.set_shader_parameter("seed", 17.0)
	_back = MeshInstance3D.new()
	_back.mesh = q
	_back.material_override = m2
	_back.position = Vector3(0, H * 0.5 - DOWN - 2.0, 3.5)
	_back.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_back)
	# cells breaking off the face, tumbling forward
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.instance_count = BITS
	var bx := BoxMesh.new()
	bx.size = Vector3(0.7, 0.45, 0.25)
	mm.mesh = bx
	var bm := ShaderMaterial.new()
	var bsh := Shader.new()
	bsh.code = BIT
	bm.shader = bsh
	_bits = MultiMeshInstance3D.new()
	_bits.multimesh = mm
	_bits.material_override = bm
	_bits.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_bits)
	_bit_t.resize(BITS)
	_bit_o.resize(BITS)
	_bit_v.resize(BITS)
	for i in BITS:
		_spawn_bit(i)
		_bit_t[i] = _rng.randf()  # (staggered)
	_light = OmniLight3D.new()
	_light.omni_range = 24.0
	_light.light_energy = 0.0
	_light.shadow_enabled = false
	_light.position = Vector3(0, 3.0, -2.0)
	add_child(_light)
	_snd = AudioStreamPlayer3D.new()
	_snd.stream = EscapeSound.roll()
	_snd.bus = &"SFX"
	_snd.unit_size = 14.0
	_snd.max_distance = 140.0
	_snd.volume_db = -4.0
	_snd.attenuation_filter_cutoff_hz = 2400.0
	_snd.position = Vector3(0, 2.0, 0)
	add_child(_snd)


## The gear colours (Tuning.band_color: the owner's colour-blind-safer set).
func colours() -> void:
	for i in 4:
		_mat.set_shader_parameter("c%d" % i, Tuning.band_color(i))
	if _back:
		for i in 4:
			(_back.material_override as ShaderMaterial).set_shader_parameter("c%d" % i, Tuning.band_color(i))


## Its sound: on once it's rolling (and the level's not paused under a menu).
func sound(on: bool) -> void:
	if on and not _snd.playing:
		_snd.play()
	elif not on and _snd.playing:
		_snd.stop()


## A new cell: somewhere on the face (inside the skyline's lower part), off forward and up or down.
func _spawn_bit(i: int) -> void:
	_bit_t[i] = 0.0
	_bit_o[i] = Vector3(_rng.randf_range(-W * 0.4, W * 0.4), _rng.randf_range(-2.0, 13.0), -0.3)
	_bit_v[i] = Vector3(_rng.randf_range(-0.6, 0.6), _rng.randf_range(-1.5, 2.0), -_rng.randf_range(2.5, 6.0))


func _process(dt: float) -> void:
	heat = maxf(heat - dt * 1.4, 0.0)
	var hot := clampf(heat + faster * 0.04, 0.0, 1.0)
	_mat.set_shader_parameter("form", form)
	_mat.set_shader_parameter("heat", hot)
	(_back.material_override as ShaderMaterial).set_shader_parameter("form", form)
	(_back.material_override as ShaderMaterial).set_shader_parameter("heat", hot * 0.5)
	var mm := _bits.multimesh
	var life := 1.3
	for i in BITS:
		_bit_t[i] += dt / life
		if _bit_t[i] >= 1.0:
			_spawn_bit(i)
		var u := _bit_t[i]
		var p := _bit_o[i] + _bit_v[i] * u * life
		var s := (1.0 - u) * form
		var b := Basis(Vector3(0.3, 1.0, 0.2).normalized(), u * 6.0 + i).scaled(Vector3.ONE * maxf(s, 0.001))
		mm.set_instance_transform(i, Transform3D(b, p))
		var c := Tuning.band_color(i % 4)
		mm.set_instance_color(i, c * (0.7 + hot))
	# the light on the city around it, flickering in a gear colour
	var flick := 0.75 + 0.25 * sin(Time.get_ticks_msec() * 0.023) * sin(Time.get_ticks_msec() * 0.0071)
	_light.light_energy = (2.2 + hot * 3.0) * flick * form
	_light.light_color = Tuning.band_color(int(Time.get_ticks_msec() / 400) % 4).lerp(Color.WHITE, 0.2)


## Where it is and which way it's rolling (the trail's heading there). Smoothed: corners don't snap.
func place(at: Vector3, heading: Vector3, dt: float) -> void:
	global_position = at
	var want := atan2(heading.x, heading.z) + PI  # (its face, local -Z, towards the way it rolls)
	var cur := rotation.y
	rotation.y = cur + wrapf(want - cur, -PI, PI) * minf(dt * 4.0, 1.0)


func snap(at: Vector3, heading: Vector3) -> void:
	global_position = at
	rotation.y = atan2(heading.x, heading.z) + PI
