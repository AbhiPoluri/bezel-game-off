extends Node
## Opt-in gear rules for the gear direction demos (owner 2026-11-18: "the gear stuff ... doesnt
## feel like the point of the game ... make multiple demos for me to test"). A map turns one on
## with "gear_rules" in its JSON; MapBuilder then adds this node to the level. Every other level
## never has one, so it plays exactly as before.
##
##   "bodies"   (demo A) each gear is a different body: Still grips and climbs, Drift floats and
##              steers in the air, Rush runs fastest but is heavy with short jumps.
##   "city"     (demo B) whole structures move with the gear ("morph" blocks, see below).
##   "risk"     (demo C) a mistake in a high gear (a bonk, a heavy landing) drops you a gear.
##   "midmove"  (demo D) shifting during a wall-run snaps you onto the other gear's wall, and
##              shifts chained in the air or on walls count up a combo.
##
## Everything runs off the player's own tick (player.ticked), never _process or a Tween, so the
## test bots (which tick the player directly, with no frames between) see the same thing a
## player does.

## The modes on, as a set: gear_rules may stack them with '+' ("city+midmove": Gear Beats piece
## cities, docs/GEAR_BEATS.md). Setting mode re-parses it, so the tests' g.mode = "" still turns
## every rule off and g.mode = "risk" turns one back on.
var modes := {}
var mode := "":
	set(v):
		mode = v
		modes = {}
		for x in v.split("+", false):
			modes[x.strip_edges()] = true
var config := {}
var level: Node
var player: Player

## Demo A: each gear's body, as overrides of the player's tuning. Run pace sits inside each
## gear's speed window (Still 8-11, Drift 12.5-15, Rush 17-18.5), so the gear sets your pace.
const BODIES := {
	0: {  # Still: wall grip, strong climbs, a slow run
		"max_speed_u": 320.0, "flow_bonus": 3.0,
		"climb_min_speed": 12.0, "climb_gravity": 0.3, "climb_time": 0.85, "climb_speed": 8.0,
		"mantle_reach": 2.4, "ledge_pop_reach": 3.0, "wall_grip_time": 3.2, "climb_min_wall": 2.05,
	},
	1: {  # Drift: long, floaty jumps with air control
		"max_speed_u": 492.0, "flow_bonus": 2.5,
		"air_gravity_scale": 0.6, "fall_gravity_mult": 1.0, "air_turn_rate": 4.5, "air_accel": 5.0,
		"climb_min_speed": 3.5, "climb_time": 0.2, "climb_speed": 3.5, "climb_efficiency": 0.35,
	},
	2: {  # Rush: top speed, heavy, short jumps, can't climb
		"max_speed_u": 670.0, "flow_bonus": 1.5, "ground_accel": 18.0,
		"jump_speed_u": 225.0, "air_gravity_scale": 1.45, "fall_gravity_mult": 1.5, "air_turn_rate": 1.2,
		"climb_min_speed": 2.5, "climb_time": 0.15, "climb_speed": 2.5, "climb_efficiency": 0.2, "mantle_reach": 1.6,
	},
}
var _base := {}

## Demo B: morphs, structures with a pose per gear (gear_config "morphs": [{"id", "size",
## "poses": {"0": {"pos", "rot"}, ...}, "surface"}]). One solid body each, eased to the new pose
## over MORPH_TIME when you shift, carrying you if you're standing on it (or it rises under you);
## the other gears' poses show as ghosts in their gear's colour. A shift that would sweep a morph
## through you sideways jams the bezel (player.shift_gate), like turning into geometry does.
const MORPH_TIME := 0.25
## Flings (owner 2026-11-20: "can u let stuff like the bridge shift thing fling u", "make it"):
## a morph carrying you hands you its surface's velocity when you jump off it mid-move, and the
## FLING_KINDS (by the set piece in the morph's id, or "fling": true on the morph) move with an
## ease-in, so they snap into place at speed and throw you when they stop. Added velocity is
## FLING_K of the surface's, capped at FLING_MAX m/s.
const FLING_KINDS := ["jaws", "fulcrum", "piston"]
const FLING_K := 0.8
const FLING_MAX := 13.0
var _riding: Dictionary = {}   ## the morph carrying you this tick: {m, v} (v: its surface's velocity)
var _rode: Dictionary = {}     ## last tick's
var flings := 0                ## how many times a morph has thrown you (tests)

## Demo C: risk. In Drift or above, a mistake drops you a gear on the spot (rule A's clamp
## applies): a bonk, a heavy landing (falling more than ~2.5 m), or falling off your line (1.5 m
## under the last floor with nothing of your gear below).
## Then a second's grace so one mistake costs one gear. The HUD shows how long you've held the line.
const RISK_GRACE := 1.0
const RISK_LAND := 12.0     ## m/s of fall speed at touchdown that counts as a heavy landing
const RISK_FALL := 1.5      ## m under the last floor before falling off counts
const RISK_NET := 6.0       ## m: a floor of your gear within this far below means you're still on your line
var _grace := 0.0
var _last_floor_y := 0.0
var line_time := 0.0        ## s in your current gear (Drift or above) since the last drop
var best_line := 0.0
var drops := 0
var _line_label: Label
var _lost_t := 0.0

## Demo D: mid-move. Shift during a wall-run and, if the gear you turn to has a wall alongside
## (parallel, up to SNAP_REACH away, either side), you snap onto it and keep running with fresh
## grip. Shifts made in the air or on a wall without settling on the ground chain: each one after
## the first adds a little flow, and the HUD counts the chain.
const SNAP_REACH := 3.2
const CHAIN_SETTLE := 0.8   ## s on the ground that ends a chain (running a pad and off its edge keeps it)
const CHAIN_FLOW := 0.06
var chain_flow := CHAIN_FLOW  ## gear_config "chain_flow" (piece cities ship 0: the combo shows, speed stays as planned)
var chain := 0
var best_chain := 0
var snaps := 0
var _ground_t := 0.0
var _chain_label: Label
var morphs: Array = []  ## [{body, mesh, size, poses: {d: Transform3D}, from, to, t, ghosts}]
## gear_config "flow_band_cap_zones": [[x0, y0, z0, x1, y1, z1], ...]. The flow cap holds only while
## the runner is inside one (Gear Beats: a Still piece's window, the Sump); everywhere else it is
## what "flow_band_cap" says (default off).
var cap_zones: Array = []
var _cap_base := false


func has_mode(x: String) -> bool:
	return modes.has(x)


func _ready() -> void:
	level = get_parent()
	player = level.get_node("Player")
	player.ticked.connect(_on_tick)
	Dims.shifted.connect(_on_shifted)
	Dims.reset_to.connect(_on_reset)
	if config.get("pace") is Dictionary:
		# Each gear sets your run pace (gear_config "pace": {gear: [max_speed_u, flow_bonus]}).
		_base["max_speed_u"] = player.max_speed_u
		_base["flow_bonus"] = player.flow_bonus
	if has_mode("bodies"):
		for d in BODIES:
			for k in BODIES[d]:
				if not _base.has(k):
					_base[k] = player.get(k)
	if config.has("flow_band_cap"):
		# The shift gym's rule (owner saw it 2026-11-14): flow fills your gear, never past it, so
		# turning up is how you go faster.
		player.flow_band_cap = bool(config["flow_band_cap"])
	_cap_base = player.flow_band_cap
	for zb in config.get("flow_band_cap_zones", []):
		cap_zones.append(AABB(Vector3(zb[0], zb[1], zb[2]), Vector3(zb[3] - zb[0], zb[4] - zb[1], zb[5] - zb[2])))
	if config.has("chain_flow"):
		chain_flow = float(config["chain_flow"])
	if config.has("flow_bonus"):
		player.flow_bonus = float(config["flow_bonus"])
	if has_mode("risk"):
		player.bonked.connect(func(): _mistake("bonk"))
		player.landed.connect(func(impact: float): if impact > RISK_LAND: _mistake("landing"))
	if has_mode("city"):
		for m in config.get("morphs", []):
			_make_morph(m)
		player.shift_gate = _morph_gate
	_apply(Dims.dim())


func _exit_tree() -> void:
	# The player is freed with the level; put nothing back on it. Only the autoload's signals
	# outlive us.
	if Dims.shifted.is_connected(_on_shifted):
		Dims.shifted.disconnect(_on_shifted)
	if Dims.reset_to.is_connected(_on_reset):
		Dims.reset_to.disconnect(_on_reset)


func _on_tick(_p: Player) -> void:
	if not cap_zones.is_empty():
		var inside := false
		for z in cap_zones:
			if (z as AABB).has_point(player.global_position):
				inside = true
				break
		player.flow_band_cap = inside or _cap_base
	if level.get("hud") != null and level.hud.key_prompts:
		level.hud.key_prompts = false
	if level.get("_tips") is Dictionary and not (level._tips as Dictionary).is_empty():
		# Dispatch's tip cards name keys ("Press E"); none in the demos (this level's copy only).
		level._tips = {}
	var dt := 1.0 / float(Engine.physics_ticks_per_second)
	_rode = _riding
	_riding = {}
	for m in morphs:
		_step_morph(m, dt)
	# Left a morph that was carrying you last tick while it moved: you keep its velocity. Any
	# morph if you jumped off; a fling piece however contact broke (a bascule tipping up sheds
	# you before it stops, at its fastest: the test caught a 5.4 m swing losing you at 83%).
	if not _rode.is_empty() and _riding.is_empty() \
			and (player.velocity.y > 0.5 or bool((_rode["m"] as Dictionary).get("fling", false))):
		_fling(_rode["v"], bool((_rode["m"] as Dictionary).get("launch", false)))
	if has_mode("risk"):
		_risk_tick(dt)
	if has_mode("midmove"):
		_chain_tick(dt)


func _on_shifted(d: int, _prev: int, e: int) -> void:
	_apply(d)
	if has_mode("midmove") and (e == DimState.Event.MANUAL_UP or e == DimState.Event.MANUAL_DOWN):
		_midmove_shift(d)


func _on_reset(d: int) -> void:
	_apply(d)
	_grace = 0.0
	line_time = 0.0
	best_line = 0.0
	drops = 0
	_lost_t = 0.0
	_last_floor_y = player.global_position.y
	if has_mode("risk"):
		_risk_hud()
	chain = 0
	best_chain = 0
	snaps = 0
	_ground_t = 0.0
	for m in morphs:
		var xf: Transform3D = _pose(m, d)
		m["from"] = xf
		m["to"] = xf
		m["t"] = 1.0
		_place_morph(m, xf)


func _apply(d: int) -> void:
	for m in morphs:
		var to: Transform3D = _pose(m, d)
		if not to.is_equal_approx(m["to"]):
			m["from"] = (m["body"] as Node3D).transform
			m["to"] = to
			m["t"] = 0.0
		_ghosts(m, d)
	if has_mode("bodies"):
		for k in _base:
			player.set(k, _base[k])
		var body: Dictionary = BODIES.get(d, {})
		for k in body:
			player.set(k, body[k])
	elif config.get("pace") is Dictionary:
		# (a gear the pace leaves out runs at the map's own pace: "pace": {"3": [...]} is Redline's
		# alone, and shifting back down puts the run pace back)
		var pc = config["pace"].get(str(d))
		if pc is Array:
			player.max_speed_u = float(pc[0])
			player.flow_bonus = float(pc[1])
		else:
			player.max_speed_u = float(_base["max_speed_u"])
			player.flow_bonus = float(_base["flow_bonus"])


# --------------------------------------------------------------------------------------------
# Demo B: morphs
# --------------------------------------------------------------------------------------------

func _make_morph(spec: Dictionary) -> void:
	var size := MapData.v3(spec.get("size", [4, 1, 4]))
	var m := {"id": String(spec.get("id", "")), "size": size, "poses": {}, "t": 1.0, "ghosts": {}}
	m["fling"] = bool(spec.get("fling", FLING_KINDS.any(func(kd): return ("_%s_" % kd) in m["id"])))
	m["launch"] = bool(spec.get("launch", false))   # (see _fling)
	MorphPivot.read(m, spec)      # "pivot": its hinge, in the body's own frame (morphs/pivot.gd)
	var poses: Dictionary = spec.get("poses", {})
	for k in poses:
		var pz: Dictionary = poses[k]
		var b := Basis.from_euler(MapData.v3(pz.get("rot", [0, 0, 0])) * (PI / 180.0))
		m["poses"][int(k)] = Transform3D(b, MapData.v3(pz.get("pos")))
	var body := StaticBody3D.new()
	body.name = "morph_" + m["id"]
	body.collision_layer = Dims.COMMON_LAYER_BIT
	body.collision_mask = 0
	var cs := CollisionShape3D.new()
	var bs := BoxShape3D.new()
	bs.size = size
	cs.shape = bs
	body.add_child(cs)
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	var body_mat := DimLayer.surface_material(String(spec.get("surface", "concrete")), size * 0.5)
	# Set-piece machinery is painted (owner 2026-11-20: "make the blocks part of the gear object
	# yellow"): caution yellow over the metal's texture, a deeper amber than Drift's yellow roofs.
	if bool(spec.get("paint", true)):
		DimLayer.paint_gear(body_mat)
	mi.material_override = body_mat
	body.add_child(mi)
	level.add_child.call_deferred(body)
	m["body"] = body
	m["mesh"] = mi
	# A ghost per gear whose pose differs from another's: edges and hatch in that gear's colour.
	for d in m["poses"]:
		var g := MeshInstance3D.new()
		g.name = "morph_ghost_%s_%d" % [m["id"], d]
		var gm := BoxMesh.new()
		gm.size = size + Vector3.ONE * (0.024 + 0.012 * d)
		g.mesh = gm
		var mat := ShaderMaterial.new()
		mat.shader = preload("res://shaders/ghost.gdshader")
		mat.set_shader_parameter("tint", Tuning.band_color(d))
		mat.set_shader_parameter("band_id", d)
		mat.render_priority = d
		g.material_override = mat
		g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		g.transform = m["poses"][d]
		level.add_child.call_deferred(g)
		m["ghosts"][d] = g
	var xf := _pose(m, Dims.dim())
	m["from"] = xf
	m["to"] = xf
	body.transform = xf
	morphs.append(m)


## A morph's pose in gear d: its own, or the nearest gear below that has one (then above).
func _pose(m: Dictionary, d: int) -> Transform3D:
	var poses: Dictionary = m["poses"]
	for k in range(d, -1, -1):
		if poses.has(k):
			return poses[k]
	for k in range(d, Tuning.dim_count()):
		if poses.has(k):
			return poses[k]
	return Transform3D()


func _ghosts(m: Dictionary, d: int) -> void:
	var cur: Transform3D = _pose(m, d)
	for k in m["ghosts"]:
		var g: MeshInstance3D = m["ghosts"][k]
		var xf: Transform3D = m["poses"][k]
		# Only the other gears' poses, and each pose once (the nearest gear to yours shows it).
		var show := not xf.is_equal_approx(cur)
		for k2 in m["ghosts"]:
			if k2 != k and absi(k2 - d) < absi(k - d) and (m["poses"][k2] as Transform3D).is_equal_approx(xf):
				show = false
		g.visible = show
		var mat := g.material_override as ShaderMaterial
		var near := absi(k - d) == 1
		mat.set_shader_parameter("edge_alpha", 0.85 if near else 0.45)
		mat.set_shader_parameter("dashed", 1.0 if k < d else 0.0)


func _place_morph(m: Dictionary, xf: Transform3D) -> void:
	(m["body"] as Node3D).transform = xf


func _step_morph(m: Dictionary, dt: float) -> void:
	if float(m["t"]) >= 1.0:
		return
	var body: StaticBody3D = m["body"]
	var old := body.transform
	m["t"] = minf(float(m["t"]) + dt / MORPH_TIME, 1.0)
	var t := float(m["t"])
	# (a fling piece eases in: fastest as it snaps home, so it throws what it carries)
	var k := t * t if bool(m.get("fling", false)) else smoothstep(0.0, 1.0, t)
	var from: Transform3D = m["from"]
	var to: Transform3D = m["to"]
	var xf := MorphPivot.lerp_pose(m, from, to, k)
	var v: Variant = _carry(m, old, xf, dt)
	body.transform = xf
	if v != null and bool(m.get("fling", false)) and t >= 1.0:
		_fling(v, bool(m.get("launch", false)))   # it stopped dead under you: you keep going
		_riding = {}


## If you stand on the morph (or it comes up under your feet), you go with it.
## -> the velocity of the surface under you (null if it isn't carrying you).
func _carry(m: Dictionary, old: Transform3D, new: Transform3D, dt := 1.0 / 120.0) -> Variant:
	var half: Vector3 = m["size"] * 0.5
	var feet := player.global_position
	var lo := old.affine_inverse() * feet
	var r := player.radius
	if absf(lo.x) > half.x + r or absf(lo.z) > half.z + r:
		return null
	var ln := new.affine_inverse() * feet
	var on_top := lo.y >= half.y - 0.15 and lo.y <= half.y + 0.35 and player.velocity.y <= 0.5
	var rising_into := ln.y < half.y and lo.y >= half.y - 0.6
	if not (on_top or rising_into):
		return null
	# Where the point of the top under your feet goes.
	var top_old := old * Vector3(lo.x, half.y, lo.z)
	var top_new := new * Vector3(lo.x, half.y, lo.z)
	var d := top_new - top_old
	player.global_position += Vector3(0, d.y, 0) if not on_top else d
	if rising_into:
		player.global_position.y = maxf(player.global_position.y, top_new.y + 0.01)
	if d.y > 0.0:
		player.velocity.y = maxf(player.velocity.y, 0.0)  # carried up (a fling, if any, comes at the end)
	var v := d / maxf(dt, 1e-4)
	_riding = {"m": m, "v": v}
	return v


## The surface's velocity added to yours (FLING_K of it, capped), once.
## launch (a morph's "launch": true, the Gauntlet's launch plate): it also takes you off your feet,
## so a plate that stops dead under you throws you rather than your ground step eating the throw
## (owner: "the seesaw catapult doesnt launch"). The cities' set pieces don't set it: their routes
## were bot-verified with the flings as they are.
func _fling(v: Vector3, launch := false) -> void:
	if v.y < 1.0 or v.y < 0.4 * v.length():
		return   # only a surface moving mostly up throws you: one dropping or sliding away lets you go
	var add := (v * FLING_K).limit_length(FLING_MAX)
	if add.length() < 1.5:
		return
	player.velocity += add
	if add.y > 0.5:
		player.global_position.y += 0.05   # off the surface, so the next tick is airborne
		if launch:
			player.on_floor = false
			player.move_state = Player.Move.AIR
	flings += 1


## Turning to gear d is refused if a morph would sweep through you on the way (not counting one
## you stand on, which carries you).
func _morph_gate(d: int) -> bool:
	var feet := player.global_position
	var r := player.radius
	var h := player.stand_height if not player.crouched else player.crouch_height
	for m in morphs:
		var cur: Transform3D = (m["body"] as Node3D).transform
		var to: Transform3D = _pose(m, d)
		if cur.is_equal_approx(to):
			continue
		var half: Vector3 = m["size"] * 0.5
		var lc := cur.affine_inverse() * feet
		if absf(lc.x) <= half.x + r and absf(lc.z) <= half.z + r and lc.y >= half.y - 0.15:
			continue  # on it or above it: it carries you
		for i in range(1, 7):
			var xf := MorphPivot.lerp_pose(m, cur, to, float(i) / 6.0)
			var inv := xf.affine_inverse()
			for y in [0.1, h * 0.5, h - 0.1]:
				var lp := inv * (feet + Vector3(0, y, 0))
				if absf(lp.x) < half.x + r * 0.8 and absf(lp.y) < half.y and absf(lp.z) < half.z + r * 0.8:
					return false
	return true


# --------------------------------------------------------------------------------------------
# Demo C: risk
# --------------------------------------------------------------------------------------------

func _risk_tick(dt: float) -> void:
	_grace = maxf(_grace - dt, 0.0)
	_lost_t = maxf(_lost_t - dt, 0.0)
	var d := Dims.dim()
	if player.on_floor:
		_last_floor_y = player.global_position.y
	elif d > 0 and player.velocity.y < 0.0 and player.global_position.y < _last_floor_y - RISK_FALL \
			and player.move_state == Player.Move.AIR and not _floor_below(Dims.mask_for(d), RISK_NET):
		_mistake("fell")
	if Dims.dim() > 0:
		line_time += dt
		best_line = maxf(best_line, line_time)
	_risk_hud()


func _floor_below(mask: int, reach: float) -> bool:
	var at := player.global_position
	var q := PhysicsRayQueryParameters3D.create(at + Vector3.UP * 0.1, at + Vector3.DOWN * reach, mask, [player.get_rid()])
	return not player.get_world_3d().direct_space_state.intersect_ray(q).is_empty()


## A mistake in Drift or above: down a gear now, clamped to its top speed (rule A's clamp).
const MISTAKE_LINES := {"bonk": "Hit it: dropped a gear", "landing": "Heavy landing: dropped a gear",
	"fell": "Off the line: dropped a gear"}


func _mistake(why: String) -> void:
	if not has_mode("risk") or _grace > 0.0 or Dims.dim() == 0:
		return
	var s := Dims.state
	var prev := s.dim
	s.dim -= 1
	s.reset(s.dim)  # clears bleed and timers, keeps the new gear
	var cap := Tuning.band_max(s.dim)
	var hv := Vector3(player.velocity.x, 0, player.velocity.z)
	if hv.length() > cap:
		hv = hv.normalized() * cap
		player.velocity.x = hv.x
		player.velocity.z = hv.z
	player.collision_mask = Dims.mask_for(s.dim)
	_grace = RISK_GRACE
	drops += 1
	line_time = 0.0
	_lost_t = 1.2
	var hud = level.get("hud")
	if hud != null:
		hud.collapse_line = MISTAKE_LINES.get(why, hud.collapse_line)
	Dims.notify(DimState.Event.COLLAPSE, prev)
	if hud != null:
		hud.collapse_line = "Too slow: dropped a gear"


## The line readout, in the HUD's own type, beside the flow: your gear's line and how long you've
## held it; "line lost" for a moment after a drop.
func _risk_hud() -> void:
	var hud = level.get("hud")
	if hud == null:
		return
	if _line_label == null:
		_line_label = hud._text(Fonts.ui(600), 12, Color.WHITE, Vector2(Hud.M, -112), 0.0, 1.0)
	var d := Dims.dim()
	if _lost_t > 0.0:
		_line_label.text = "Line lost"
		_line_label.add_theme_color_override("font_color", Hud.BONE)
		_line_label.visible = true
	elif d > 0:
		_line_label.text = "%s line  %.1f s" % [String(Tuning.bands()[d]["name"]), line_time]
		_line_label.add_theme_color_override("font_color", Tuning.band_color(d).lightened(0.35))
		_line_label.visible = true
	else:
		_line_label.visible = false


# --------------------------------------------------------------------------------------------
# Demo D: mid-move
# --------------------------------------------------------------------------------------------

func _midmove_shift(d: int) -> void:
	var airborne := not player.on_floor or player.move_state == Player.Move.WALLRUN
	if player.move_state == Player.Move.WALLRUN:
		_wall_snap(d)
	if airborne:
		chain += 1
		best_chain = maxi(best_chain, chain)
		if chain >= 2:
			if chain_flow > 0.0:
				player.add_flow(chain_flow)


## On a wall-run, the gear you just turned to: is there a wall of that gear alongside? Snap to it.
func _wall_snap(d: int) -> void:
	var n := player.wall_normal
	if n == Vector3.ZERO:
		return
	var space := player.get_world_3d().direct_space_state
	var from := player.global_position + Vector3.UP * 1.0
	var best := {}
	for dir in [-n, n]:
		var q := PhysicsRayQueryParameters3D.create(from, from + dir * SNAP_REACH, Dims.layer_bit(d), [player.get_rid()])
		var hit := space.intersect_ray(q)
		if hit.is_empty():
			continue
		var hn: Vector3 = hit["normal"]
		hn = Vector3(hn.x, 0, hn.z)
		if hn.length() < 0.7 or absf(hn.normalized().dot(n)) < 0.9:
			continue
		var dist := from.distance_to(hit["position"])
		if best.is_empty() or dist < float(best["dist"]):
			best = {"dist": dist, "pos": hit["position"], "n": hn.normalized()}
	if best.is_empty():
		return
	var nn: Vector3 = best["n"]
	var hp: Vector3 = best["pos"]
	# Feet beside the new face, at your height; all your speed along it, none into or off it.
	var target := Vector3(hp.x, player.global_position.y, hp.z) + nn * (player.radius + 0.03)
	player.global_position = target
	var v := player.velocity
	var along := Vector3(v.x, 0, v.z) - nn * Vector3(v.x, 0, v.z).dot(nn)
	player.velocity = Vector3(along.x, maxf(v.y, 0.8), along.z)
	player.wall_normal = nn
	player.last_wall_normal = nn
	player.wall_time = 0.0
	snaps += 1
	player.last_tech = "wall snap"
	player.tech.emit("wall snap")


func _chain_tick(dt: float) -> void:
	if player.on_floor and player.move_state != Player.Move.WALLRUN:
		_ground_t += dt
		if _ground_t > CHAIN_SETTLE:
			chain = 0
	else:
		_ground_t = 0.0
	var hud = level.get("hud")
	if hud == null:
		return
	if _chain_label == null:
		# Under the risk line readout when both are on (they'd share Hud.M, -112).
		_chain_label = hud._text(Fonts.ui(600), 12, Color.WHITE, Vector2(Hud.M, -132 if has_mode("risk") else -112), 0.0, 1.0)
	_chain_label.visible = chain >= 2
	_chain_label.text = "Shift chain  ×%d" % chain
