class_name Train
extends Node3D
## Live trains on one line (route 2). Owner, 2026-11-14: "I want to have to dodge trains", "the
## train drives into a wall", and picked two concepts for the bezel and the trains:
##
## LICENSED TRAINS. A line has a `band`: its trains run in that gear, painted in its colour. In
## your gear they're solid and they kill; in any other gear they're ghosts that pass through you.
## Dodging a Rush train is a free down-shift; dodging a Still train means shifting up, which
## needs speed. (band -1: deadly in every gear.)
##
## GEAR-SET SWITCHES. A line can split: `path` runs to a junction, then each train takes one of
## `branches`. Cadence routes trains by your licence: the switch is set by your gear when a train
## reaches it (`switch_map[gear]` = branch). Shift, and the next train goes the other way.
##
## Trains run along polylines car by car (they follow bends), appear out of the dark at the start
## and run on round a bend into the dark at the end. Telegraphed by a headlight, a rumble, and
## signal lamps that light in the train's colour when one is coming at them. Deterministic: run
## on the player's tick (tests run many ticks a frame), timetabled from it.

@export var path: PackedVector3Array = [Vector3.ZERO, Vector3(0, 0, -100)]  ## to the junction (or the whole line)
@export var branches: Array[PackedVector3Array] = []  ## each carries on from the end of `path`
@export var switch_map: PackedInt32Array = [0, 0, 1, 1]  ## branch taken for your gear (Still, Drift, Rush, Redline)
@export var switch_lamps: PackedVector3Array = []  ## lamp i shows branch i % branches: lit when the switch is set to it
@export var band := -1  ## the gear these trains are licensed for; -1 = solid in every gear
@export var speed := 15.0  ## m/s
@export var period := 14.0  ## s between trains
@export var offset := 0.0  ## s: shifts this line's timetable
@export var cars := 3
@export var bore := 3.6  ## m: a train's width (what it kills across)
@export var signals: PackedVector3Array = []  ## lamp positions on the walls; they light ahead of a train
## Blast doors where the line goes in and out of the rock (route 2: "no dead ends"): solid until a
## train comes, they lift for it and drop behind it, so no train tunnel is a way in for you.
@export var doors: PackedVector3Array = []

const CAR_LEN := 16.0
const CAR_GAP := 1.2
const ROOF := 3.25  ## standing on top doesn't kill
const WARN := 75.0  ## m: a lamp lights this far ahead of a train

var player: Player
var _routes: Array = []  ## [PackedVector3Array] per branch (trunk + branch), or just the trunk
var _route_len: PackedFloat32Array = []
var _trunk_len := 0.0
var _train_len := 0.0
var _choice := {}  ## train number -> branch it took
var _last_tick := 0
var _slots: Array = []  ## per body: {"body", "cars": [Node3D], "meshes": [MeshInstance3D], "beam", "rumble", "ghost": bool}
var _ghost_mat: StandardMaterial3D
var _strip_mat: StandardMaterial3D
var _lamps: Array = []  ## {"mat", "where": [[route, u], ...]}
var _switch_mats: Array[StandardMaterial3D] = []
var _doors: Array = []  ## {"node", "body_shape", "route", "u", "open"}


func _ready() -> void:
	_trunk_len = _length(path)
	if branches.is_empty():
		_routes = [path]
	else:
		for br in branches:
			var r := PackedVector3Array(path)
			var from := 1 if br.size() > 0 and br[0].is_equal_approx(path[path.size() - 1]) else 0
			for i in range(from, br.size()):
				r.append(br[i])
			_routes.append(r)
	for r in _routes:
		_route_len.append(_length(r))
	_train_len = cars * CAR_LEN + (cars - 1) * CAR_GAP
	var col := Tuning.band_color(band) if band >= 0 else Color(1.0, 0.85, 0.6)
	_ghost_mat = StandardMaterial3D.new()
	_ghost_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ghost_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_ghost_mat.albedo_color = Color(col, 0.07)
	_ghost_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	_ghost_mat.no_depth_test = false
	_strip_mat = StandardMaterial3D.new()
	_strip_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_strip_mat.albedo_color = col * 1.6
	# The rounded metro (cab nose, windscreen, head and tail lamps; tools/oddlings/city_props.py),
	# the same car the depot's parked trains use.
	var carp := "res://assets/props/city/metro_car.glb"
	var scene: PackedScene = load(carp) if ResourceLoader.exists(carp) else null
	var audio := DisplayServer.get_name() != "headless" and ResourceLoader.exists("res://assets/audio/train_rumble.wav")
	var rumble_stream: AudioStream = null
	var horn_stream: AudioStream = null
	if audio:
		# The rumble loops (wheels over rail joints); the horn sounds as a train leaves its portal.
		var w: AudioStreamWAV = (load("res://assets/audio/train_rumble.wav") as AudioStreamWAV).duplicate()
		w.loop_mode = AudioStreamWAV.LOOP_FORWARD
		w.loop_begin = 0
		w.loop_end = w.data.size() / 2
		rumble_stream = w
		horn_stream = load("res://assets/audio/train_horn.wav")
	var longest := 0.0
	for l in _route_len:
		longest = maxf(longest, l)
	var n := int(ceil((longest + _train_len) / maxf(speed * period, 0.001))) + 1
	for k in n:
		var slot := {"cars": [], "meshes": [], "ghost": false}
		for i in cars:
			var car := Node3D.new()
			car.top_level = true
			add_child(car)
			if scene:
				var m: Node3D = scene.instantiate()
				CityDeco._matte(m)
				m.scale = Vector3(bore / 2.9 * 0.97, 1.0, 1.0)
				car.add_child(m)
				for mi in m.find_children("*", "MeshInstance3D", true, false):
					slot["meshes"].append(mi)
			# Lit cabins: the window band glows from inside, dim and failing (some windows dead).
			for sx in [-1.0, 1.0]:
				var win := MeshInstance3D.new()
				var qm := QuadMesh.new()
				qm.size = Vector2(CAR_LEN * 0.78, 0.82)
				win.mesh = qm
				var wm := ShaderMaterial.new()
				wm.shader = preload("res://shaders/train_windows.gdshader")
				wm.set_shader_parameter("seed", float(k * 7 + i * 3) + (1.0 if sx > 0 else 0.0))
				win.material_override = wm
				win.position = Vector3(sx * (bore * 0.5 * 0.97 + 0.035), 2.25, -0.6)
				win.rotation_degrees = Vector3(0, 90.0 * sx, 0)
				car.add_child(win)
				slot["meshes"].append(win)
			# The licence, head-on: a light bar in the line's colour across the nose of the lead
			# car and the tail of the last (you read it as it comes at you, not only from the side).
			if i == 0 or i == cars - 1:
				var bar := MeshInstance3D.new()
				var bb := BoxMesh.new()
				bb.size = Vector3(bore * 0.62, 0.12, 0.05)
				bar.mesh = bb
				bar.material_override = _strip_mat
				bar.position = Vector3(0, 1.28, (CAR_LEN * 0.5 + 0.2) * (1.0 if i == 0 else -1.0))
				car.add_child(bar)
			# The line's colour down both sides: you read its licence before it reaches you.
			for sx in [-1.0, 1.0]:
				var strip := MeshInstance3D.new()
				var bm := BoxMesh.new()
				bm.size = Vector3(0.05, 0.22, CAR_LEN - 1.0)
				strip.mesh = bm
				strip.material_override = _strip_mat
				strip.position = Vector3(sx * (bore * 0.5 + 0.03), 1.6, 0)
				car.add_child(strip)
			slot["cars"].append(car)
		var lead: Node3D = slot["cars"][0]
		var beam := SpotLight3D.new()
		beam.position = Vector3(0, 1.4, CAR_LEN * 0.5 + 0.3)
		beam.rotation_degrees = Vector3(-4, 180, 0)
		beam.light_color = Color(1.0, 0.92, 0.75).lerp(col, 0.35)
		beam.light_energy = 6.0
		beam.spot_range = 60.0
		beam.spot_angle = 24.0
		beam.shadow_enabled = false
		lead.add_child(beam)
		slot["beam"] = beam
		if audio:
			var r := AudioStreamPlayer3D.new()
			r.stream = rumble_stream
			r.pitch_scale = clampf(speed / 15.0, 0.7, 1.3)
			r.volume_db = -3.0
			r.unit_size = 10.0
			r.max_distance = 120.0
			lead.add_child(r)
			slot["rumble"] = r
			var hn := AudioStreamPlayer3D.new()
			hn.stream = horn_stream
			hn.volume_db = -6.0
			hn.unit_size = 16.0
			hn.max_distance = 160.0
			lead.add_child(hn)
			slot["horn"] = hn
		_slots.append(slot)
	for pos in signals:
		var m := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.2, 0.42, 0.2)
		m.mesh = bm
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.albedo_color = Color(0.12, 0.12, 0.13)
		m.material_override = mat
		add_child(m)
		m.global_position = pos
		var where := []
		for ri in _routes.size():
			var u := _project(_routes[ri], pos)
			if u[1] < bore + 2.0:
				where.append([ri, u[0]])
		_lamps.append({"mat": mat, "where": where})
		# Its post: a mast down to the trackbed, so a signal beside an open trench or between
		# tracks stands on something (owner: "lots of floating lights").
		var floor_y := pos.y - 2.6
		var best := INF
		for ri in _routes.size():
			var u2 := _project(_routes[ri], pos)
			if u2[1] < best:
				best = u2[1]
				floor_y = _point(_routes[ri], u2[0]).y
		var h := pos.y - 0.21 - floor_y
		if h > 0.2:
			var post := MeshInstance3D.new()
			var pm := BoxMesh.new()
			pm.size = Vector3(0.09, h, 0.09)
			post.mesh = pm
			var steel := StandardMaterial3D.new()
			steel.albedo_color = Color(0.2, 0.21, 0.22)
			steel.roughness = 0.7
			post.material_override = steel
			add_child(post)
			post.global_position = Vector3(pos.x, floor_y + h * 0.5, pos.z)
	for pos in switch_lamps:
		var m := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.22
		sm.height = 0.44
		m.mesh = sm
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.material_override = mat
		add_child(m)
		m.global_position = pos
		_switch_mats.append(mat)
	for pos in doors:
		_make_door(pos)
	_update(0)


func _make_door(pos: Vector3) -> void:
	var best := [0, 0.0, INF]
	for ri in _routes.size():
		var pr := _project(_routes[ri], pos)
		if pr[1] < best[2]:
			best = [ri, pr[0], pr[1]]
	var route: PackedVector3Array = _routes[best[0]]
	var dir := _seg_dir(route, best[1])
	var n := Node3D.new()
	n.top_level = true
	add_child(n)
	n.global_position = _point(route, best[1])
	n.global_basis = Basis.looking_at(-dir)
	var w := bore + 1.0
	var h := 4.6
	var body := StaticBody3D.new()
	body.collision_layer = Dims.COMMON_LAYER_BIT
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = Vector3(w, h, 0.5)
	cs.shape = bs
	cs.position = Vector3(0, h * 0.5, 0)
	body.add_child(cs)
	n.add_child(body)
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.2, 0.21, 0.23)
	mat.metallic = 0.6
	mat.roughness = 0.5
	var slab := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = Vector3(w, h, 0.4)
	slab.mesh = bm
	slab.material_override = mat
	slab.position = Vector3(0, h * 0.5, 0)
	body.add_child(slab)
	var stripe := MeshInstance3D.new()
	var sm := BoxMesh.new()
	sm.size = Vector3(w, 0.35, 0.42)
	stripe.mesh = sm
	var hz := ShaderMaterial.new()
	hz.shader = preload("res://shaders/hazard.gdshader")
	stripe.material_override = hz
	stripe.position = Vector3(0, 0.4, 0)
	body.add_child(stripe)
	_doors.append({"node": body, "shape": cs, "route": best[0], "u": best[1], "open": 0.0})


func _update_doors(ts: Array) -> void:
	var dt := 1.0 / float(Engine.physics_ticks_per_second)
	for dr in _doors:
		var want := 0.0
		for x in ts:
			if _routes.size() > 1 and int(x["route"]) != int(dr["route"]) and float(x["s"]) >= _trunk_len:
				continue
			var s: float = x["s"]
			if s > float(dr["u"]) - 40.0 and s - _train_len < float(dr["u"]) + 6.0:
				want = 1.0
		dr["open"] = move_toward(float(dr["open"]), want, dt / 0.9)
		(dr["node"] as Node3D).position.y = 4.4 * float(dr["open"])
		(dr["shape"] as CollisionShape3D).disabled = float(dr["open"]) > 0.4


## Near misses (visual only, never the sim): a live train passing within a few metres shakes the
## camera, harder the closer it is. The camera's h/v offsets move the view, not the player.
static var _shake_owner: Train
const SHAKE_R := 7.0

func _process(_dt: float) -> void:
	if player == null or player.camera == null:
		return
	var amt := 0.0
	if live():
		var eye := player.camera.global_position
		for slot in _slots:
			for car in slot["cars"]:
				var c := car as Node3D
				if not c.visible:
					continue
				var rel := c.to_local(eye)
				var dz := maxf(absf(rel.z) - CAR_LEN * 0.5, 0.0)
				var d := Vector2(maxf(absf(rel.x) - bore * 0.5, 0.0), dz).length()
				amt = maxf(amt, clampf(1.0 - d / SHAKE_R, 0.0, 1.0))
	var cam := player.camera
	if amt > 0.0:
		_shake_owner = self
		var t := Time.get_ticks_msec() * 0.001
		var a := amt * amt * 0.06
		cam.h_offset = (sin(t * 47.0) + sin(t * 71.0) * 0.5) * a
		cam.v_offset = (sin(t * 53.0 + 1.3) + sin(t * 89.0) * 0.5) * a
	elif _shake_owner == self:
		_shake_owner = null
		cam.h_offset = 0.0
		cam.v_offset = 0.0


## Runs on the player's tick, not the frame (like TempoLane): tests drive many ticks a frame.
func _physics_process(_dt: float) -> void:
	if player == null:
		var lv := get_parent()
		player = lv.get("player") if lv else null
		if player and not player.ticked.is_connected(_on_tick):
			player.ticked.connect(_on_tick)


func _on_tick(p: Player) -> void:
	if p.tick_count < _last_tick:
		_choice.clear()  # a restart wound the clock back: the timetable starts over
	_last_tick = p.tick_count
	_update(p.tick_count)
	_hit(p)


## Trains running at this tick: [{"n": train number, "s": nose distance, "route": index}].
func trains_at(tick: int) -> Array:
	var t := float(tick) / float(Engine.physics_ticks_per_second)
	var out := []
	var newest := int(floor((t - offset) / period))
	for n in range(newest, newest - _slots.size(), -1):
		var s := (t - offset - n * period) * speed
		if s < 0.0:
			continue
		var route := 0
		if _routes.size() > 1:
			if s >= _trunk_len - 0.5:
				if not _choice.has(n):
					_choice[n] = clampi(switch_map[clampi(Dims.dim(), 0, switch_map.size() - 1)], 0, _routes.size() - 1)
				route = _choice[n]
			else:
				route = switch_map[clampi(Dims.dim(), 0, switch_map.size() - 1)]  # where it's heading as things stand
		if s - _train_len > _route_len[route]:
			continue
		out.append({"n": n, "s": s, "route": route})
	# Forget old choices.
	for k in _choice.keys():
		if k < newest - _slots.size() - 2:
			_choice.erase(k)
	return out


## Is this train dangerous to you right now (its licence is your gear)?
func live() -> bool:
	return band < 0 or Dims.dim() == band


func _update(tick: int) -> void:
	var ts := trains_at(tick)
	var ghost := not live()
	for k in _slots.size():
		var slot: Dictionary = _slots[k]
		var tr = null
		for x in ts:
			if posmod(int(x["n"]), _slots.size()) == k:
				tr = x
		for i in cars:
			var car: Node3D = slot["cars"][i]
			if tr == null:
				car.visible = false
				continue
			var route: PackedVector3Array = _routes[tr["route"]]
			var d: float = tr["s"] - (CAR_LEN * 0.5 + i * (CAR_LEN + CAR_GAP))
			var rl: float = _route_len[tr["route"]]
			car.visible = d > -CAR_LEN * 0.5 and d < rl + CAR_LEN * 0.5
			if car.visible:
				var front := _point(route, clampf(d + 5.6, 0.0, rl))
				var back := _point(route, clampf(d - 5.6, 0.0, rl))
				var dir := front - back
				dir.y = 0.0
				if dir.length() < 0.01:
					dir = _seg_dir(route, clampf(d, 0.0, rl))
				car.global_position = _point(route, clampf(d, 0.0, rl)) if d >= 0.0 and d <= rl else _point(route, clampf(d, 0.0, rl)) + dir.normalized() * (d - clampf(d, 0.0, rl))
				car.global_basis = Basis.looking_at(-dir.normalized())  # local +z along the track
				# A little roll as it runs (bogies over rail joints), different per car.
				car.global_basis = car.global_basis * Basis(Vector3.BACK, sin(float(tr["s"]) * 0.42 + i * 1.7) * 0.012)
		if slot["ghost"] != ghost:
			slot["ghost"] = ghost
			for mi in slot["meshes"]:
				var mi3 := mi as MeshInstance3D
				if not mi3.has_meta("solid_mat"):
					mi3.set_meta("solid_mat", mi3.material_override)  # its own (null: the model's)
				mi3.material_override = _ghost_mat if ghost else mi3.get_meta("solid_mat")
			(slot["beam"] as SpotLight3D).light_energy = 1.2 if ghost else 6.0
		if slot.has("rumble"):
			var r: AudioStreamPlayer3D = slot["rumble"]
			if tr != null and not r.playing:
				r.play()
				if slot.has("horn") and float(tr["s"]) < 40.0:
					(slot["horn"] as AudioStreamPlayer3D).play()  # out of the portal: a warning
			elif tr == null and r.playing:
				r.stop()
	var col := Tuning.band_color(band) if band >= 0 else Color(1.0, 0.2, 0.15)
	for lamp in _lamps:
		var lit := false
		for x in ts:
			for w in lamp["where"]:
				if int(w[0]) == int(x["route"]):
					var ahead: float = float(w[1]) - float(x["s"])
					if ahead > -_train_len and ahead < WARN:
						lit = true
		(lamp["mat"] as StandardMaterial3D).albedo_color = col * 1.5 if lit else Color(0.12, 0.12, 0.13)
	_update_doors(ts)
	var set_to := switch_map[clampi(Dims.dim(), 0, switch_map.size() - 1)]
	for i in _switch_mats.size():
		var on := branches.size() > 0 and i % branches.size() == set_to
		_switch_mats[i].albedo_color = Color(1.0, 1.0, 1.0) * 1.6 if on else Color(0.16, 0.16, 0.18)


## Dead if a car of a live train has you: along the car, inside the bore, below the roof.
func _hit(p: Player) -> void:
	if not live():
		return
	for x in trains_at(p.tick_count):
		var route: PackedVector3Array = _routes[x["route"]]
		var rl: float = _route_len[x["route"]]
		for i in cars:
			var d: float = x["s"] - (CAR_LEN * 0.5 + i * (CAR_LEN + CAR_GAP))
			if d < -CAR_LEN * 0.5 or d > rl + CAR_LEN * 0.5:
				continue
			var c := _point(route, clampf(d, 0.0, rl))
			var dir := _point(route, clampf(d + 1.0, 0.0, rl)) - _point(route, clampf(d - 1.0, 0.0, rl))
			dir.y = 0.0
			if dir.length() < 0.01:
				continue
			dir = dir.normalized()
			var rel := p.global_position - c
			var along := rel.dot(dir)
			var lateral := absf(rel.x * -dir.z + rel.z * dir.x)
			if absf(along) < CAR_LEN * 0.5 + 0.4 and lateral < bore * 0.5 + 0.25 and rel.y < ROOF - 0.2 and rel.y > -1.0:
				if OS.has_environment("BEZEL_DEBUG_TRAIN"):
					print("TRAINKILL ", name, " band ", band, " route ", x["route"], " car ", i, " at ", c, " player ", p.global_position, " dim ", Dims.dim())
				p.die("train")
				return


# ---- Polylines ---------------------------------------------------------------------------------

static func _length(pts: PackedVector3Array) -> float:
	var l := 0.0
	for i in range(1, pts.size()):
		l += pts[i - 1].distance_to(pts[i])
	return l


static func _point(pts: PackedVector3Array, d: float) -> Vector3:
	var acc := 0.0
	for i in range(1, pts.size()):
		var seg := pts[i - 1].distance_to(pts[i])
		if d <= acc + seg or i == pts.size() - 1:
			return pts[i - 1].lerp(pts[i], clampf((d - acc) / maxf(seg, 0.001), 0.0, 1.0))
		acc += seg
	return pts[pts.size() - 1]


## The flat direction of the segment at distance d (never zero).
static func _seg_dir(pts: PackedVector3Array, d: float) -> Vector3:
	var acc := 0.0
	for i in range(1, pts.size()):
		var seg := pts[i - 1].distance_to(pts[i])
		if d <= acc + seg or i == pts.size() - 1:
			var v := pts[i] - pts[i - 1]
			v.y = 0.0
			return v.normalized() if v.length() > 0.001 else Vector3.FORWARD
		acc += seg
	return Vector3.FORWARD


## [distance along, distance from] the nearest point of the polyline to p (flat).
static func _project(pts: PackedVector3Array, p: Vector3) -> Array:
	var best := [0.0, INF]
	var acc := 0.0
	for i in range(1, pts.size()):
		var a := pts[i - 1]
		var b := pts[i]
		var ab := Vector3(b.x - a.x, 0, b.z - a.z)
		var seg := ab.length()
		var ap := Vector3(p.x - a.x, 0, p.z - a.z)
		var u := clampf(ap.dot(ab) / maxf(seg * seg, 0.0001), 0.0, 1.0)
		var dist := (ap - ab * u).length()
		if dist < best[1]:
			best = [acc + u * seg, dist]
		acc += seg
	return best
