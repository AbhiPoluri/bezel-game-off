class_name SearchDrone
extends Node3D
## Cadence's collection crew: a hover vehicle with a searchlight that follows you along the route
## once the alarm is up (docs/STORY.md; owner: "convey you are running from something"). Pressure,
## never a fail state: it trails behind and above, lagging when you're fast and closing in, beam
## on you, when you slow down. Presentation only: it reads the player, never touches the sim.

@export var behind := 46.0   ## metres back along the route (+z) at full chase
@export var above := 32.0    ## high: hunting from the sky, not hovering at your shoulder
@export var side := 7.0      ## sways round this offset
@export var phase := 0.0

var player: Player
var _active := false
var _model: Node3D
var _spot: SpotLight3D
var _beam: MeshInstance3D
const BEAM_LEN := 62.0
var _hum: AudioStreamPlayer3D
var _t := 0.0
var _rotors: Array[Node3D] = []


func _ready() -> void:
	add_to_group("alarm")
	visible = false
	# The modelled drone (tools/blender/build_drone.py); the primitive quad is the fallback.
	var mp := "res://assets/props/drone/collection_drone.glb"
	if ResourceLoader.exists(mp):
		_model = (load(mp) as PackedScene).instantiate()
		add_child(_model)
		for n in _model.find_children("Rotor_*", "", true, false):
			_rotors.append(n as Node3D)
		for g in _model.find_children("*", "GeometryInstance3D", true, false):
			(g as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	else:
		_model = _build_quad()
		add_child(_model)
	_spot = SpotLight3D.new()
	_spot.light_color = Color(0.92, 0.95, 1.0)
	_spot.light_energy = 5.0       # from 30+ m up: a tight spot that still pools round you
	_spot.spot_range = 95.0
	_spot.spot_angle = 5.5
	_spot.spot_attenuation = 0.6
	_spot.spot_angle_attenuation = 3.5  # a soft edge to the pool, no hard disc
	_spot.shadow_enabled = false
	_spot.position = Vector3(0, -0.7, -0.35)
	add_child(_spot)
	var mount := _model.find_child("LightMount", true, false) as Node3D if _model else null
	if mount:
		_spot.position = mount.position  # the light comes out of the model's lens
	# The visible beam: the soft fake-volumetric shaft (shaders/light_shaft.gdshader): brightest at
	# the lens, fading down its length and toward its silhouette, so it reads as haze, not a cone.
	_beam = MeshInstance3D.new()
	var cone := CylinderMesh.new()
	cone.top_radius = 0.18
	cone.bottom_radius = 4.0
	cone.height = BEAM_LEN
	cone.cap_top = false
	cone.cap_bottom = false
	cone.radial_segments = 24
	_beam.mesh = cone
	var sm := ShaderMaterial.new()
	sm.shader = preload("res://shaders/light_shaft.gdshader")
	sm.set_shader_parameter("color", Color(0.85, 0.9, 1.0))
	sm.set_shader_parameter("strength", 0.22)
	_beam.material_override = sm
	_beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_beam.rotation.x = -PI * 0.5  # cylinder +Y (the narrow end) at the lens, the beam along -Z
	_beam.position.z = -BEAM_LEN * 0.5
	_spot.add_child(_beam)
	_hum = AudioStreamPlayer3D.new()
	var hp := "res://assets/audio/drone.wav"
	if ResourceLoader.exists(hp):
		var w: AudioStreamWAV = (load(hp) as AudioStreamWAV).duplicate()
		w.loop_mode = AudioStreamWAV.LOOP_FORWARD
		w.loop_begin = 0
		w.loop_end = w.data.size() / 2
		_hum.stream = w
	_hum.volume_db = -14.0
	_hum.unit_size = 10.0
	add_child(_hum)


## Cadence's collection drone (owner: a quadcopter with presence, not the hover car): a squat
## armoured body, four ducted fans on short arms with rotors spinning inside, a sensor pod and
## the searchlight slung underneath, one red status eye. Built from primitives, about 3 m across.
func _build_quad() -> Node3D:
	var root := Node3D.new()
	var shell := _mat(Color(0.09, 0.095, 0.1), 0.55, 0.45)
	var metal := _mat(Color(0.22, 0.23, 0.25), 0.8, 0.35)
	var dark := _mat(Color(0.03, 0.03, 0.035), 0.2, 0.7)
	# Body: a wide low hull with a raised spine and a chamfered nose.
	_part(root, _box(Vector3(1.3, 0.45, 1.9)), shell, Vector3.ZERO)
	_part(root, _box(Vector3(0.8, 0.25, 1.4)), shell, Vector3(0, 0.33, 0.1))
	var nose := PrismMesh.new()
	nose.size = Vector3(1.3, 0.45, 0.6)
	_part(root, nose, shell, Vector3(0, 0, -1.2), Vector3(-90, 0, 0))
	# Four ducted fans on short swept arms.
	for sx in [-1.0, 1.0]:
		for sz in [-1.0, 1.0]:
			var hub := Vector3(sx * 1.35, 0.15, sz * 1.05)
			var arm := _box(Vector3(1.1, 0.16, 0.26))
			var a := _part(root, arm, metal, Vector3(sx * 0.75, 0.1, sz * 0.75))
			a.rotation.y = -sx * sz * 0.6
			var duct := CylinderMesh.new()
			duct.top_radius = 0.62
			duct.bottom_radius = 0.56
			duct.height = 0.38
			duct.cap_top = false
			duct.cap_bottom = false
			var dm := _part(root, duct, shell, hub)
			dm.material_override = shell
			var lip := TorusMesh.new()
			lip.inner_radius = 0.56
			lip.outer_radius = 0.68
			_part(root, lip, metal, hub + Vector3(0, 0.19, 0))
			var rotor := Node3D.new()
			rotor.position = hub
			root.add_child(rotor)
			for k in 3:
				var blade := _part(rotor, _box(Vector3(1.05, 0.02, 0.12)), dark, Vector3.ZERO)
				blade.rotation.y = k * PI / 3.0
			_part(rotor, _box(Vector3(0.18, 0.12, 0.18)), metal, Vector3.ZERO)
			_rotors.append(rotor)
	# Underslung sensor pod and the searchlight housing.
	_part(root, _box(Vector3(0.5, 0.35, 0.6)), metal, Vector3(0, -0.4, -0.35))
	var lamp_ring := CylinderMesh.new()
	lamp_ring.top_radius = 0.2
	lamp_ring.bottom_radius = 0.24
	lamp_ring.height = 0.2
	_part(root, lamp_ring, dark, Vector3(0, -0.62, -0.35))
	# The red eye.
	var eye := SphereMesh.new()
	eye.radius = 0.07
	eye.height = 0.14
	var em := StandardMaterial3D.new()
	em.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	em.albedo_color = Color(2.5, 0.2, 0.15)
	_part(root, eye, em, Vector3(0, 0.05, -1.38))
	return root


static func _box(size: Vector3) -> BoxMesh:
	var b := BoxMesh.new()
	b.size = size
	return b


static func _mat(c: Color, metal: float, rough: float) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = c
	m.metallic = metal
	m.roughness = rough
	return m


static func _part(parent: Node3D, mesh: Mesh, mat: Material, pos: Vector3, rot_deg := Vector3.ZERO) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.rotation_degrees = rot_deg
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)
	return mi


func alarm_on() -> void:
	if _active or player == null:
		return
	_active = true
	visible = true
	global_position = player.global_position + Vector3(side, above + 10.0, behind + 40.0)
	if _hum.stream and DisplayServer.get_name() != "headless":  # a sound still playing at exit leaks
		_hum.play()


func alarm_off() -> void:
	_active = false
	visible = false
	_hum.stop()


func _process(dt: float) -> void:
	if not _active or player == null:
		return
	_t += dt
	var speed := player.hspeed
	# Fast: it falls back. Slow or stopped: it closes in overhead.
	var k := clampf(speed / 12.0, 0.0, 1.0)
	var back := lerpf(15.0, behind, k)
	var sway := Vector3(sin(_t * 0.6 + phase) * side, sin(_t * 0.9 + phase) * 1.5, 0)
	var target := player.global_position + Vector3(0, above, back) + sway
	global_position = global_position.lerp(target, 1.0 - exp(-1.1 * dt))
	# The beam hunts just behind you, sweeping.
	var aim := player.global_position + Vector3(sin(_t * 1.3 + phase) * 3.0, 0.0, 3.0 + cos(_t * 0.8 + phase) * 2.0)
	var dist := global_position.distance_to(aim)
	if dist > 0.5:
		_spot.look_at(aim, Vector3.UP)
		# The shaft ends where it meets the ground, faded out: cut off mid-beam it left a bright
		# hard-edged disc on the floor.
		var reach := dist * 0.92
		_beam.scale = Vector3(1.0, reach / BEAM_LEN, 1.0)
		_beam.position.z = -reach * 0.5
	for r in _rotors:
		r.rotate_y(38.0 * dt)
	if _model:
		var vel := (target - global_position)
		_model.rotation = Vector3(clampf(-vel.z * 0.02, -0.3, 0.3), 0.0, clampf(vel.x * 0.03, -0.3, 0.3))
