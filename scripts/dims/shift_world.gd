class_name ShiftWorld
extends Node3D
## Shift world (owner 2026-11-19: "if shifting changed the environment more often it would be
## cool, not only for parkour and platforms, like environmental objects and stuff"). A map opts in
## with "shift_world": true; MapBuilder then adds this node with the map's "shift_props" and
## "shift_landmarks". Every other map never has one.
##
## Every shift sends a wave out from the runner at WAVE_SPEED. Each prop has a state per gear
## ("seq": one number per gear) and eases to the new gear's state when the wave front reaches it,
## so the city changes outward from you, nearest first. Landmarks are the same, only huge and slow.
##
## Prop kinds (all scenery: no collision anywhere under this node, so nothing here can block the
## route or make a shortcut):
##   panel     a cladding panel hung from a rail on a facade; slides along it by "slide" m * state
##   shutter   a roller shutter over a black window bay; state 1 = open, 0 = shut
##   fan       a rooftop fan on its housing; state = rotor rev/s (0 = stopped)
##   vent      a steam stack on a roof; state > 0.5 = venting
##   crane     landmark: a tower crane on a roof; "seq" = jib yaw (deg), "trolley" = trolley pos per gear
##   crown     landmark: a rotor crown on a tower's core; "seq" = rotor yaw (deg), "twist" = blade turn
##   lift      landmark: a lift bridge between two pylons; "seq" = span height fraction (0..1)
##
## Presentation only. It runs off _process and never touches the player or the physics, so the
## bots' runs are what they were without it.

const WAVE_SPEED := 110.0      ## m/s: the front crosses a 480 m city in about 4 s
const WAVE_REACH := 460.0      ## m: the ring fades out by here
const WAVE_H := 70.0           ## m: the ring's height (centred a little above the runner)
const FLASH_TIME := 0.5        ## s a prop glows in the new gear's colour as the front passes it
const FLASH_STEPS := 5
const PROP_FADE := 120.0       ## m: small props' draw distance (landmarks always draw; was 170, perf 2026-11-20)
const BIT_FADE := 45.0         ## m: a prop's small bits (brackets, rails, under 0.5 m) draw this far, no shadow

var props: Array = []          ## JSON specs
var landmarks: Array = []
var player: Node3D

var _items: Array = []         ## {kind, spec, node, parts..., cur, from, to, t, dur, wave}
var _active: Array = []        ## items mid-move
var _fans: Array = []
var _waves: Array = []         ## {id, origin, t0, d, order: [[dist, item]], next, ring}
var _wave_id := 0
var _clock := 0.0
var _flashes: Array = []       ## [{meshes, d, t}]
var _flash_mats := {}          ## d -> [Material per step]
var _ring_pool: Array = []
var _mats := {}
var gear := 0

## Counters for the tests and the perf report.
var reactions := 0
var waves_sent := 0


func _ready() -> void:
	name = "ShiftWorld"
	for s in props:
		_build(s, false)
	for s in landmarks:
		_build(s, true)
	for i in 3:
		_ring_pool.append(_make_ring())
	Dims.shifted.connect(_on_shifted)
	Dims.reset_to.connect(_on_reset)
	_snap(Dims.dim())


func _exit_tree() -> void:
	if Dims.shifted.is_connected(_on_shifted):
		Dims.shifted.disconnect(_on_shifted)
	if Dims.reset_to.is_connected(_on_reset):
		Dims.reset_to.disconnect(_on_reset)


func item_count() -> int:
	return _items.size()


func item(i: int) -> Dictionary:
	return _items[i]


func waves_live() -> int:
	return _waves.size()


func landmark_count() -> int:
	return landmarks.size()


# --------------------------------------------------------------------------------------------
# The wave
# --------------------------------------------------------------------------------------------

func _on_shifted(d: int, _prev: int, _e: int) -> void:
	gear = d
	_wave_id += 1
	waves_sent += 1
	var origin := player.global_position if player != null and player.is_inside_tree() else Vector3.ZERO
	var order := []
	for it in _items:
		var at: Vector3 = it["at"]
		order.append([Vector2(at.x - origin.x, at.z - origin.z).length(), it])
	order.sort_custom(func(a, b): return a[0] < b[0])
	var ring: MeshInstance3D = _ring_pool.pop_front() if not _ring_pool.is_empty() else _make_ring()
	ring.visible = true
	var mat := ring.material_override as ShaderMaterial
	mat.set_shader_parameter("tint", Tuning.band_color(d))
	_waves.append({"id": _wave_id, "origin": origin, "t0": _clock, "d": d, "order": order, "next": 0, "ring": ring})


func _on_reset(d: int) -> void:
	for w in _waves:
		_free_ring(w["ring"])
	_waves.clear()
	_snap(d)


func _snap(d: int) -> void:
	gear = d
	_active.clear()
	for it in _items:
		var v := _state(it, d)
		it["cur"] = v
		it["from"] = v
		it["to"] = v
		it["t"] = 1.0
		it["gear"] = d
		it["wave"] = _wave_id
		if it["landmark"]:
			_sub_start(it, d, true)
		_pose(it, v, d)
	for f in _flashes:
		for mi in f["meshes"]:
			(mi as GeometryInstance3D).material_overlay = null
	_flashes.clear()


func _process(dt: float) -> void:
	_clock += dt
	# The fronts: every item the ring has reached since last frame starts its move.
	var done := []
	for w in _waves:
		var r: float = (_clock - float(w["t0"])) * WAVE_SPEED
		var order: Array = w["order"]
		while int(w["next"]) < order.size() and float(order[w["next"]][0]) <= r:
			_trigger(order[w["next"]][1], int(w["d"]), int(w["id"]))
			w["next"] = int(w["next"]) + 1
		var ring: MeshInstance3D = w["ring"]
		var o: Vector3 = w["origin"]
		ring.global_transform = Transform3D(Basis().scaled(Vector3(maxf(r, 0.5), WAVE_H, maxf(r, 0.5))),
			Vector3(o.x, o.y - WAVE_H * 0.4, o.z))
		var fade := clampf(r / 8.0, 0.0, 1.0) * pow(clampf(1.0 - r / WAVE_REACH, 0.0, 1.0), 1.3)
		(ring.material_override as ShaderMaterial).set_shader_parameter("fade", fade)
		if r > WAVE_REACH and int(w["next"]) >= order.size():
			done.append(w)
	for w in done:
		_free_ring(w["ring"])
		_waves.erase(w)
	# The moves.
	var still := []
	for it in _active:
		it["t"] = minf(float(it["t"]) + dt / float(it["dur"]), 1.0)
		var k := _ease(float(it["t"]))
		var v := lerpf(float(it["from"]), float(it["to"]), k)
		it["cur"] = v
		_pose(it, v, int(it["gear"]), k)
		if float(it["t"]) < 1.0:
			still.append(it)
	_active = still
	# Fans spin at their current rate.
	for it in _fans:
		var rps: float = it["cur"]
		if rps > 0.001:
			var rotor: Node3D = it["rotor"]
			rotor.rotation.y = fmod(rotor.rotation.y + rps * TAU * dt, TAU)
	# Flashes fade in steps (shared materials: no per-prop material).
	var keep := []
	for f in _flashes:
		f["t"] = float(f["t"]) + dt
		var k := int(float(f["t"]) / FLASH_TIME * FLASH_STEPS)
		var mat: Material = null if k >= FLASH_STEPS else _flash_mats[int(f["d"])][k]
		for mi in f["meshes"]:
			(mi as GeometryInstance3D).material_overlay = mat
		if mat != null:
			keep.append(f)
	_flashes = keep


func _trigger(it: Dictionary, d: int, wave: int) -> void:
	if wave <= int(it["wave"]):
		return
	it["wave"] = wave
	var to := _state(it, d)
	it["gear"] = d
	reactions += 1
	if it["landmark"]:
		_sub_start(it, d, false)
	if absf(to - float(it["cur"])) > 0.0001 or it["landmark"]:
		it["from"] = it["cur"]
		it["to"] = to
		it["t"] = 0.0
		if not _active.has(it):
			_active.append(it)
	_flash(it["flash"], d)
	if it.has("sfx"):
		var a: AudioStreamPlayer3D = it["sfx"]
		a.pitch_scale = 0.42 + 0.06 * d
		a.play()
	if it.has("steam"):
		(it["steam"] as CPUParticles3D).emitting = to > 0.5


## For the shader warm-up (scripts/shader_warm.gd): every gear's flash materials, made now, and
## one flash mesh of each kind they go on (the first Rush shift's flash cost 100 ms).
func flash_warm() -> Array:
	var mats := []
	for d in 4:
		_flash_list(d)
		mats.append_array(_flash_mats[d])
	var samples := {}
	for it in _items:
		for mi in it.get("flash", []):
			var g := mi as MeshInstance3D
			if g and g.mesh and not samples.has(g.mesh.get_class()):
				samples[g.mesh.get_class()] = g
	return [samples.values(), mats]


func _flash_list(d: int) -> void:
	if not _flash_mats.has(d):
		var list := []
		for k in FLASH_STEPS:
			var m := StandardMaterial3D.new()
			m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
			m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			var a := pow(1.0 - float(k) / FLASH_STEPS, 1.5) * 0.85
			m.albedo_color = Color(Tuning.band_color(d), a)
			m.disable_fog = false
			list.append(m)
		_flash_mats[d] = list


func _flash(meshes: Array, d: int) -> void:
	if meshes.is_empty():
		return
	_flash_list(d)
	for f in _flashes:
		if f["meshes"] == meshes:
			f["t"] = 0.0
			f["d"] = d
			return
	_flashes.append({"meshes": meshes, "d": d, "t": 0.0})


static func _ease(t: float) -> float:
	return t * t * (3.0 - 2.0 * t)


func _state(it: Dictionary, d: int) -> float:
	var seq: Array = it["spec"].get("seq", [0, 1])
	if seq.is_empty():
		return 0.0
	return float(seq[clampi(d, 0, seq.size() - 1)])


func _make_ring() -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = "wave_ring"
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n := 128
	for i in n:
		var a0 := TAU * i / n
		var a1 := TAU * (i + 1) / n
		var p0 := Vector3(cos(a0), 0, sin(a0))
		var p1 := Vector3(cos(a1), 0, sin(a1))
		var u0 := float(i) / n
		var u1 := float(i + 1) / n
		for v in [[p0, u0, 0.0], [p1, u1, 0.0], [p1, u1, 1.0], [p0, u0, 0.0], [p1, u1, 1.0], [p0, u0, 1.0]]:
			st.set_uv(Vector2(v[1], v[2]))
			st.add_vertex((v[0] as Vector3) + Vector3(0, v[2], 0))
	mi.mesh = st.commit()
	var mat := ShaderMaterial.new()
	mat.shader = preload("res://shaders/shift_wave.gdshader")
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.extra_cull_margin = 16384.0
	mi.visible = false
	add_child(mi)
	return mi


func _free_ring(ring: MeshInstance3D) -> void:
	ring.visible = false
	_ring_pool.append(ring)


# --------------------------------------------------------------------------------------------
# Building the props
# --------------------------------------------------------------------------------------------

func _mat(key: String) -> Material:
	if _mats.has(key):
		return _mats[key]
	var m := StandardMaterial3D.new()
	match key:
		"steel":
			m.albedo_color = Color(0.30, 0.31, 0.33)
			m.metallic = 0.6
			m.roughness = 0.45
		"dark":
			m.albedo_color = Color(0.14, 0.145, 0.155)
			m.metallic = 0.5
			m.roughness = 0.55
		"panel":
			m.albedo_color = Color(0.42, 0.41, 0.39)
			m.metallic = 0.25
			m.roughness = 0.7
		"ink":   # the owner's black windows
			m.albedo_color = Color(0.018, 0.018, 0.022)
			m.roughness = 0.35
		"yellow":   # crane steel, the one painted thing up there (no lettering)
			m.albedo_color = Color(0.55, 0.45, 0.2)
			m.metallic = 0.4
			m.roughness = 0.5
		"tip":
			m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			m.albedo_color = Color(0.9, 0.25, 0.2)
	_mats[key] = m
	return m


func _box(parent: Node3D, size: Vector3, pos: Vector3, mat: String, fade := true) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.position = pos
	mi.material_override = _mat(mat)
	if fade:
		mi.visibility_range_end = PROP_FADE
	_small_bit(mi)
	parent.add_child(mi)
	return mi


func _cyl(parent: Node3D, r: float, h: float, pos: Vector3, mat: String, fade := true, segs := 16) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = r
	cm.bottom_radius = r
	cm.height = h
	cm.radial_segments = segs
	cm.rings = 1
	mi.mesh = cm
	mi.position = pos
	mi.material_override = _mat(mat)
	if fade:
		mi.visibility_range_end = PROP_FADE
	_small_bit(mi)
	parent.add_child(mi)
	return mi


## A thin box from a to b (a cable, a tie, a hanger), in parent's frame.
func _strut(parent: Node3D, a: Vector3, b: Vector3, w: float, mat: String, fade := false) -> MeshInstance3D:
	var mi := _box(parent, Vector3(w, 1.0, w), (a + b) * 0.5, mat, fade)
	_aim_strut(mi, a, b, w)
	return mi


func _aim_strut(mi: MeshInstance3D, a: Vector3, b: Vector3, _w: float) -> void:
	var d := b - a
	var L := maxf(d.length(), 0.01)
	var y := d / L
	var x := y.cross(Vector3.FORWARD) if absf(y.dot(Vector3.FORWARD)) < 0.95 else y.cross(Vector3.RIGHT)
	x = x.normalized()
	var z := x.cross(y).normalized()
	mi.transform = Transform3D(Basis(x, y * L, z), (a + b) * 0.5)


func _build(s: Dictionary, landmark: bool) -> void:
	var kind := String(s.get("t", ""))
	var root := Node3D.new()
	root.name = "%s_%d" % [kind, _items.size()]
	root.position = MapData.v3(s.get("pos", [0, 0, 0]))
	root.rotation.y = deg_to_rad(float(s.get("yaw", 0.0)))
	add_child(root)
	var it := {"kind": kind, "spec": s, "node": root, "cur": 0.0, "from": 0.0, "to": 0.0, "t": 1.0, "dur": 0.8,
		"wave": 0, "gear": 0, "landmark": landmark, "flash": [], "at": root.position}
	match kind:
		"panel":
			var w := float(s.get("w", 3.0))
			var h := float(s.get("h", 3.4))
			var slide := float(s.get("slide", w))
			var rail := _box(root, Vector3(absf(slide) + w + 0.4, 0.16, 0.22), Vector3(slide * 0.5, h * 0.5 + 0.28, 0.11), "dark")
			rail.name = "rail"
			# The rail is bolted to the face at its two ends.
			for ex in [-w * 0.5 - 0.1, slide + w * 0.5 + 0.1]:
				_box(root, Vector3(0.14, 0.4, 0.06), Vector3(ex, h * 0.5 + 0.28, 0.03), "dark")
			var pane := Node3D.new()
			root.add_child(pane)
			var body := _box(pane, Vector3(w, h, 0.16), Vector3(0, 0, 0.3), "panel")
			for hx in [-w * 0.3, w * 0.3]:
				_box(pane, Vector3(0.06, 0.34, 0.06), Vector3(hx, h * 0.5 + 0.08, 0.2), "dark")
			it["pane"] = pane
			it["slide"] = slide
			it["flash"] = [body]
			it["dur"] = float(s.get("dur", 0.9))
		"shutter":
			var w := float(s.get("w", 2.6))
			var h := float(s.get("h", 2.6))
			_box(root, Vector3(w, h, 0.04), Vector3(0, 0, 0.02), "ink")   # the black window behind
			var hood := _box(root, Vector3(w + 0.3, 0.42, 0.42), Vector3(0, h * 0.5 + 0.21, 0.21), "dark")
			for gx in [-w * 0.5 - 0.06, w * 0.5 + 0.06]:
				_box(root, Vector3(0.1, h, 0.14), Vector3(gx, 0, 0.07), "dark")
			var curtain := _box(root, Vector3(w, 1.0, 0.07), Vector3(0, 0, 0.1), "steel")
			it["curtain"] = curtain
			it["h"] = h
			it["flash"] = [curtain, hood]
			it["dur"] = float(s.get("dur", 0.7))
		"fan":
			var d := float(s.get("d", 2.6))
			var hb := _box(root, Vector3(d, 1.0, d), Vector3(0, 0.5, 0), "dark")
			for k in 4:   # the shroud: a square frame standing on the housing
				var a := k * PI * 0.5
				var off := Vector3(cos(a), 0, sin(a)) * (d * 0.5 - 0.06)
				var sz := Vector3(0.12, 0.45, d) if k % 2 == 0 else Vector3(d, 0.45, 0.12)
				_box(root, sz, off + Vector3(0, 1.22, 0), "steel")
			var rotor := Node3D.new()
			rotor.position = Vector3(0, 1.18, 0)
			root.add_child(rotor)
			_cyl(rotor, 0.22, 0.3, Vector3.ZERO, "steel", true, 10)
			var blades := []
			for k in 4:
				var bl := _box(rotor, Vector3(d * 0.42, 0.05, 0.42), Vector3.ZERO, "steel")
				var a := k * PI * 0.5
				bl.transform = Transform3D(Basis(Vector3.UP, a) * Basis(Vector3.RIGHT, 0.35), Basis(Vector3.UP, a) * Vector3(d * 0.23, 0, 0))
				blades.append(bl)
			it["rotor"] = rotor
			it["flash"] = [hb] + blades
			it["dur"] = float(s.get("dur", 1.4))
			_fans.append(it)
		"vent":
			var h := float(s.get("h", 1.8))
			var stack := _cyl(root, 0.38, h, Vector3(0, h * 0.5, 0), "dark", true, 12)
			_cyl(root, 0.5, 0.18, Vector3(0, h + 0.05, 0), "steel", true, 12)
			_box(root, Vector3(1.3, 0.3, 1.3), Vector3(0, 0.15, 0), "dark")
			var p := CPUParticles3D.new()
			p.position = Vector3(0, h + 0.2, 0)
			p.amount = 22
			p.lifetime = 2.4
			p.local_coords = false
			p.emitting = false
			p.direction = Vector3.UP
			p.spread = 12.0
			p.initial_velocity_min = 2.2
			p.initial_velocity_max = 3.6
			p.gravity = Vector3(0, 0.4, 0)
			p.damping_min = 0.6
			p.damping_max = 1.0
			p.scale_amount_min = 0.8
			p.scale_amount_max = 1.4
			p.scale_amount_curve = _grow_curve()
			p.color_ramp = _steam_ramp()
			p.mesh = _steam_mesh()
			p.visibility_range_end = PROP_FADE
			p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			root.add_child(p)
			it["steam"] = p
			it["flash"] = [stack]
			it["dur"] = 0.4
		"crane":
			_build_crane(root, s, it)
		"crown":
			_build_crown(root, s, it)
		"lift":
			_build_lift(root, s, it)
		_:
			push_warning("shift world: unknown prop kind '%s'" % kind)
			root.queue_free()
			return
	_merge_static(root, it)
	if landmark and DisplayServer.get_name() != "headless":   # (no sound headless: playbacks outlive a quick quit)
		var sfx := AudioStreamPlayer3D.new()
		if ResourceLoader.exists("res://assets/audio/shift.wav"):
			sfx.stream = load("res://assets/audio/shift.wav")
		sfx.volume_db = -2.0
		sfx.unit_size = 60.0
		sfx.max_distance = 520.0
		sfx.position = it.get("sfx_at", Vector3.ZERO)
		root.add_child(sfx)
		it["sfx"] = sfx
	_items.append(it)


func _pose(it: Dictionary, v: float, _d: int, k := 1.0) -> void:
	match String(it["kind"]):
		"panel":
			(it["pane"] as Node3D).position.x = float(it["slide"]) * v
		"shutter":
			var h: float = it["h"]
			var c := clampf(1.0 - v, 0.0, 1.0) * h + 0.05   # shut: the full bay; open: rolled into the hood
			var cur: MeshInstance3D = it["curtain"]
			cur.scale.y = c
			cur.position.y = h * 0.5 - c * 0.5
		"fan":
			pass   # the rate is it["cur"]; _process turns the rotor
		"vent":
			(it["steam"] as CPUParticles3D).emitting = float(it["to"]) > 0.5
		"crane":
			(it["slew"] as Node3D).rotation.y = deg_to_rad(v)
			var tr := _lerp_seq(it, "trolley", k)
			(it["trolley_n"] as Node3D).position.x = tr
		"crown":
			(it["rotor"] as Node3D).rotation.y = deg_to_rad(v)
			var tw := deg_to_rad(_lerp_seq(it, "twist", k))
			for b in it["blades"]:
				(b as Node3D).rotation.y = tw
			(it["rotor"] as Node3D).position.y = float(it["rotor_y"]) + _lerp_seq(it, "rise", k)
		"lift":
			_pose_lift(it, v)


## A secondary per-gear value (the crane's trolley, the crown's blade twist and lift), eased with
## the main one: from where it was when the front arrived to the new gear's value.
const SUB_KEYS := ["trolley", "twist", "rise"]


func _sub(it: Dictionary, key: String, d: int) -> float:
	var seq: Array = it["spec"].get(key, [])
	return 0.0 if seq.is_empty() else float(seq[clampi(d, 0, seq.size() - 1)])


func _sub_start(it: Dictionary, d: int, snap: bool) -> void:
	for key in SUB_KEYS:
		var to := _sub(it, key, d)
		it[key + "_from"] = to if snap else float(it.get(key + "_cur", to))
		it[key + "_to"] = to
		it[key + "_cur"] = to if snap else it[key + "_from"]


func _lerp_seq(it: Dictionary, key: String, k: float) -> float:
	var v := lerpf(float(it.get(key + "_from", 0.0)), float(it.get(key + "_to", 0.0)), k)
	it[key + "_cur"] = v
	return v


# ---- landmarks ------------------------------------------------------------------------------

## A tower crane standing on a roof: mast, slewing deck, jib and counter-jib, apex and ties,
## a trolley with its hook hanging on a cable. The jib slews to a new heading on every shift.
func _build_crane(root: Node3D, s: Dictionary, it: Dictionary) -> void:
	var H := float(s.get("h", 40.0))
	var L := float(s.get("jib", 36.0))
	var C := float(s.get("counter", 13.0))
	_box(root, Vector3(4.2, 1.2, 4.2), Vector3(0, 0.6, 0), "dark", false)   # the footing on the roof
	var mast := _box(root, Vector3(2.0, H, 2.0), Vector3(0, H * 0.5, 0), "yellow", false)
	var y := 3.0
	while y < H - 1.0:   # the lattice's bands
		_box(root, Vector3(2.25, 0.22, 2.25), Vector3(0, y, 0), "dark", false)
		y += 3.2
	var slew := Node3D.new()
	slew.position = Vector3(0, H, 0)
	root.add_child(slew)
	_box(slew, Vector3(3.2, 1.0, 3.2), Vector3(0, 0.5, 0), "dark", false)
	_box(slew, Vector3(2.0, 2.2, 2.2), Vector3(-1.6, 2.1, 1.6), "dark", false)   # the cab (black glass)
	var jib := _box(slew, Vector3(L, 1.3, 1.4), Vector3(L * 0.5, 1.65, 0), "yellow", false)
	var cj := _box(slew, Vector3(C, 1.1, 1.6), Vector3(-C * 0.5, 1.55, 0), "yellow", false)
	_box(slew, Vector3(3.0, 3.2, 2.6), Vector3(-C + 1.8, 0.4, 0), "dark", false)   # counterweight hung under the counter-jib
	var apex := Vector3(0, 9.0, 0)
	_box(slew, Vector3(1.2, 7.4, 1.2), Vector3(0, 5.3, 0), "yellow", false)
	_strut(slew, apex, Vector3(L * 0.72, 2.3, 0), 0.14, "dark")
	_strut(slew, apex, Vector3(-C + 0.4, 2.1, 0), 0.14, "dark")
	var tip := _box(slew, Vector3(0.5, 0.5, 0.5), Vector3(L - 0.2, 2.55, 0), "tip", false)
	_box(slew, Vector3(0.5, 0.5, 0.5), apex + Vector3(0, 0.45, 0), "tip", false)
	var trolley := Node3D.new()
	trolley.position = Vector3(L * 0.6, 1.0, 0)
	slew.add_child(trolley)
	_box(trolley, Vector3(1.8, 0.5, 1.8), Vector3(0, -0.1, 0), "dark", false)
	var drop := float(s.get("drop", 12.0))
	_strut(trolley, Vector3(-0.3, -0.3, 0), Vector3(-0.3, -drop, 0), 0.07, "dark")
	_strut(trolley, Vector3(0.3, -0.3, 0), Vector3(0.3, -drop, 0), 0.07, "dark")
	_box(trolley, Vector3(1.3, 1.6, 1.3), Vector3(0, -drop - 0.8, 0), "yellow", false)
	it["slew"] = slew
	it["trolley_n"] = trolley
	it["flash"] = [mast, jib, cj, tip]
	it["dur"] = float(s.get("dur", 3.2))
	it["sfx_at"] = Vector3(0, H, 0)
	it["at"] = root.position


## A crown on a tower: a core standing on the roof, a rotor of spokes and a ring on top, tall
## blades round the ring. On every shift the rotor turns and the blades twist.
func _build_crown(root: Node3D, s: Dictionary, it: Dictionary) -> void:
	var H := float(s.get("h", 22.0))
	var R := float(s.get("r", 8.0))
	var core := _cyl(root, 2.4, H, Vector3(0, H * 0.5, 0), "steel", false, 20)
	var rotor := Node3D.new()
	rotor.position = Vector3(0, H, 0)
	root.add_child(rotor)
	var hub := _cyl(rotor, 3.4, 1.4, Vector3(0, 0.7, 0), "dark", false, 20)
	var flash := [core, hub]
	for k in 4:
		var a := k * PI * 0.5 + PI * 0.25
		var sp := _box(rotor, Vector3(R, 0.6, 0.8), Vector3(cos(a), 0, sin(a)) * R * 0.5 + Vector3(0, 0.7, 0), "dark", false)
		sp.rotation.y = -a
	var n := 20
	for k in n:
		var a := TAU * (k + 0.5) / n
		var seg := _box(rotor, Vector3(TAU * R / n + 0.15, 0.7, 0.7), Vector3(cos(a), 0, sin(a)) * R + Vector3(0, 0.7, 0), "steel", false)
		seg.rotation.y = -a + PI * 0.5
	var blades := []
	var nb := int(s.get("blades", 10))
	var bh := float(s.get("blade_h", 9.0))
	for k in nb:
		var a := TAU * k / nb
		var holder := Node3D.new()
		holder.position = Vector3(cos(a), 0, sin(a)) * R + Vector3(0, 1.05, 0)
		holder.rotation.y = -a
		rotor.add_child(holder)
		var pivot := Node3D.new()
		holder.add_child(pivot)
		var b := _box(pivot, Vector3(0.45, bh, 3.0), Vector3(0, bh * 0.5, 0), "panel", false)
		blades.append(pivot)
		flash.append(b)
	_box(rotor, Vector3(0.6, 0.6, 0.6), Vector3(0, 1.7, 0), "tip", false)
	it["rotor"] = rotor
	it["rotor_y"] = H
	it["blades"] = blades
	it["flash"] = flash
	it["dur"] = float(s.get("dur", 2.8))
	it["sfx_at"] = Vector3(0, H, 0)


## A lift bridge: two pylons standing on two roofs, a portal beam between their heads, and the
## span hung from it on cables; on every shift the span rides up or down the pylons.
func _build_lift(root: Node3D, s: Dictionary, it: Dictionary) -> void:
	# root at pylon A's foot; "b" is pylon B's foot relative to it (same height), "h" pylon height.
	var b := MapData.v3(s.get("b", [30, 0, 0]))
	root.rotation.y = 0.0
	var H := float(s.get("h", 30.0))
	var yb := b.y
	var span := Vector2(b.x, b.z).length()
	var ang := atan2(-b.z, b.x)
	var frame := Node3D.new()
	frame.rotation.y = ang
	root.add_child(frame)
	var flash := []
	for px in [0.0, span]:
		var y0 := 0.0 if px == 0.0 else yb
		flash.append(_box(frame, Vector3(3.0, H - y0, 3.0), Vector3(px, y0 + (H - y0) * 0.5, 0), "steel", false))
		_box(frame, Vector3(4.0, 1.0, 4.0), Vector3(px, y0 + 0.5, 0), "dark", false)
	var beam := _box(frame, Vector3(span + 3.0, 2.0, 3.0), Vector3(span * 0.5, H + 1.0, 0), "steel", false)
	flash.append(beam)
	var deck_l := span - 3.4
	var deck := Node3D.new()
	frame.add_child(deck)
	var dm := _box(deck, Vector3(deck_l, 1.4, 6.0), Vector3(span * 0.5, 0, 0), "dark", false)
	_box(deck, Vector3(deck_l, 0.5, 0.4), Vector3(span * 0.5, 0.95, 2.8), "steel", false)
	_box(deck, Vector3(deck_l, 0.5, 0.4), Vector3(span * 0.5, 0.95, -2.8), "steel", false)
	flash.append(dm)
	var cables := []
	for cx in [2.2, span - 2.2]:
		for cz in [-2.6, 2.6]:
			cables.append([_box(frame, Vector3(0.12, 1.0, 0.12), Vector3.ZERO, "dark", false), Vector3(cx, H, cz)])
	# Counterweights inside the pylons' faces ride the other way.
	var cw := []
	for px in [1.8, span - 1.8]:
		cw.append(_box(frame, Vector3(0.6, 3.0, 2.4), Vector3(px, 0, 0), "dark", false))
	it["deck"] = deck
	it["cables"] = cables
	it["cw"] = cw
	it["lo"] = float(s.get("lo", maxf(yb, 0.0) + 6.0))
	it["hi"] = H - 2.5
	it["flash"] = flash
	it["dur"] = float(s.get("dur", 3.0))
	it["sfx_at"] = Vector3(b.x * 0.5, H, b.z * 0.5)
	it["at"] = root.position + Vector3(b.x * 0.5, 0, b.z * 0.5)


func _pose_lift(it: Dictionary, v: float) -> void:
	var lo: float = it["lo"]
	var hi: float = it["hi"]
	var y := lerpf(lo, hi, clampf(v, 0.0, 1.0))
	(it["deck"] as Node3D).position.y = y
	for c in it["cables"]:
		var top: Vector3 = c[1]
		_aim_strut(c[0], top, Vector3(top.x, y + 0.7, top.z), 0.12)
	for w in it["cw"]:
		(w as Node3D).position.y = lo + hi - y


# ---- steam ----------------------------------------------------------------------------------

var _steam: QuadMesh   ## (instance, not static: a static resource is still held at exit)


func _steam_mesh() -> QuadMesh:
	if _steam:
		return _steam
	var q := QuadMesh.new()
	q.size = Vector2(1.6, 1.6)
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = _puff_tex()
	m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD   # FeelFx's lesson: mixed alpha draws black discs here
	q.material = m
	_steam = q
	return q


## FeelFx's soft disc, made here (FeelFx keeps its copy in a static).
func _puff_tex() -> ImageTexture:
	var n := 64
	var img := Image.create(n, n, false, Image.FORMAT_RGBA8)
	for y in n:
		for x in n:
			var d := Vector2(x + 0.5 - n * 0.5, y + 0.5 - n * 0.5).length() / (n * 0.5)
			var a := clampf(1.0 - d, 0.0, 1.0)
			img.set_pixel(x, y, Color(1, 1, 1, a * a * (3.0 - 2.0 * a)))
	return ImageTexture.create_from_image(img)


static func _grow_curve() -> Curve:
	var c := Curve.new()
	c.max_value = 4.0
	c.add_point(Vector2(0.0, 0.6))
	c.add_point(Vector2(1.0, 3.6))
	return c


static func _steam_ramp() -> Gradient:
	var g := Gradient.new()
	g.set_color(0, Color(0.62, 0.63, 0.66, 0.0))
	g.set_color(1, Color(0.62, 0.63, 0.66, 0.0))
	g.add_point(0.12, Color(0.62, 0.63, 0.66, 0.30))
	g.add_point(0.6, Color(0.5, 0.51, 0.54, 0.14))
	return g


## Perf (web, 2026-11-21): a prop's or landmark's parts that never move on their own and never
## flash (a crane's lattice bands, a crown's ring segments, a shroud's four sides) are one mesh per
## parent, material, draw distance and shadow setting, instead of one draw each. Same triangles in
## the same places, so it looks the same; the parts the poses and flashes use are left alone.
func _merge_static(root: Node3D, it: Dictionary) -> void:
	var keep := {}
	var mark := func(v, self_ref: Callable) -> void:
		if v is MeshInstance3D:
			keep[v] = true
		elif v is Array:
			for e in v:
				self_ref.call(e, self_ref)
	for k in it:
		if k != "flash":
			mark.call(it[k], mark)
	# (parts that flash: they all take the overlay at once, so flashing ones merge among themselves)
	var flashing := {}
	for m in it.get("flash", []):
		if m is MeshInstance3D:
			flashing[m] = true
	var parents: Array = [root] + root.find_children("*", "Node3D", true, false).filter(func(n): return not (n is MeshInstance3D))
	for p in parents:
		var groups := {}
		for c in p.get_children():
			var mi := c as MeshInstance3D
			if mi == null or keep.has(mi) or mi.get_child_count() > 0 or mi.mesh == null or String(mi.name) == "rail":
				continue
			var key := [mi.material_override, mi.visibility_range_end, mi.cast_shadow, flashing.has(mi)]
			if not groups.has(key):
				groups[key] = []
			groups[key].append(mi)
		for key in groups:
			var list: Array = groups[key]
			if list.size() < 2:
				continue
			var st := SurfaceTool.new()
			for mi in list:
				st.append_from((mi as MeshInstance3D).mesh, 0, (mi as MeshInstance3D).transform)
			var merged := MeshInstance3D.new()
			merged.mesh = st.commit()
			merged.material_override = key[0]
			merged.visibility_range_end = key[1]
			merged.cast_shadow = key[2]
			p.add_child(merged)
			if key[3]:
				var fl: Array = it["flash"]
				for mi in list:
					fl.erase(mi)
				fl.append(merged)
			for mi in list:
				(mi as Node).free()


## A prop's small bits draw only near, and cast no shadow (perf: 70 props were ~600 meshes).
func _small_bit(mi: MeshInstance3D) -> void:
	var e := mi.get_aabb().size
	if maxf(e.x, maxf(e.y, e.z)) < 0.5:
		mi.visibility_range_end = BIT_FADE if mi.visibility_range_end == 0.0 else minf(mi.visibility_range_end, BIT_FADE)
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
