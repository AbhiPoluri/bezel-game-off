class_name RouteBot
extends RefCounted
## Runs a route of waypoints [x, y, z, {flags}] by pure pursuit (flags: jump, climb, crouch, gear),
## recording a trace for the score card (tests/score_test.gd). The same driving as
## tests/the_slot_test.gd's bot.

var level: Level
var sim: Sim
var _last := -100
## Probes per sample: what's under the feet, how wide the surface is, how far the drop beside.
var probe := true
## Shift up whenever at the top of the gear, on stretches with no gear flag (a good player
## does: the bleed is the prompt), up to Rush. Generated districts set it (routes _meta auto_up).
var auto_up := false
## Play style (the harness's Player policies, docs/HARNESS.md): "ace" (the exact line, the
## jump taken at the lip), "sloppy" (each jump taken anywhere from 0.7 to 2.8 m before the lip,
## a little steering wobble, shifts up to 0.15 s late), "steady" (never shifts up unless the
## route asks for a gear: a player who ignores the bleed), "hold" (the Gear Beats no-shift
## control, docs/GEAR_BEATS.md: the ace, except that at a waypoint tagged {piece: k} it locks the
## gear it holds there, ignoring gear flags and auto_up, until the piece's last tagged waypoint is
## behind it; env PIECE=k limits that to one piece).
var policy := "ace"
## Policy hold only: the one piece to hold through ("" = every piece). From env PIECE.
var only_piece := OS.get_environment("PIECE")
var rng := RandomNumberGenerator.new()


func _init(l: Level, s: Sim) -> void:
	level = l
	sim = s


## Returns {done, secs, deaths, trace: [{t, x, y, z, hs, vy, dim, st, fl, tech, band, ny, w, drop}]}.
func run(wps: Array, every := 3) -> Dictionary:
	var p := level.player
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	_last = -100
	var st := _fresh()
	p.last_tech = ""
	var ticks := sim.run(120 * 120, func(pl, _k):
		return _step(pl, wps, st, every), func(pl):
		return _over(pl, st))
	return _result(p, ticks, wps, st)


## run(), one physics frame per tick (a port of tests/gear_demos_test.gd _bot_frames): for maps
## with morphs (gear_config.morphs), whose moved bodies only collide where they went once the
## physics server steps. The result also has morph_events: [{t, id, pos}], one per pose change.
func run_frames(wps: Array, every := 3) -> Dictionary:
	var p := level.player
	var tree := sim.tree
	level.restart()
	sim.place(level.get_node("Spawn").global_position, 0.0, Vector3.ZERO, 0)
	_last = -100
	for k in 3:
		await tree.physics_frame
	var st := _fresh()
	p.last_tech = ""
	var gr: Node = level.get_node_or_null("GearRules")
	var seen := {}
	if gr != null:
		for m in gr.morphs:
			seen[m["id"]] = m["to"]
	var n := 0
	while n < 120 * 120:
		n += 1
		p.tick(_step(p, wps, st, every), Sim.DT)
		if gr != null:
			for m in gr.morphs:
				if not (m["to"] as Transform3D).is_equal_approx(seen[m["id"]]):
					seen[m["id"]] = m["to"]
					var o: Vector3 = (m["to"] as Transform3D).origin
					(st["morph_events"] as Array).append({"t": snappedf(n / 120.0, 0.001), "id": m["id"], "dim": Dims.dim(),
						"pos": [snappedf(o.x, 0.01), snappedf(o.y, 0.01), snappedf(o.z, 0.01)]})
		await tree.physics_frame
		if _over(p, st):
			break
	var r := _result(p, n, wps, st)
	r["morph_events"] = st["morph_events"]
	return r


func _fresh() -> Dictionary:
	return {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}


func _step(pl: Player, wps: Array, st: Dictionary, every: int) -> PlayerInput:
	st["k"] += 1
	var k: int = st["k"]
	var tech := ""
	if pl.last_tech != st["tech"]:
		tech = pl.last_tech
		st["tech"] = pl.last_tech
	if k % every == 0 or tech != "":
		(st["trace"] as Array).append(_sample(pl, k, tech))
	return _bot(pl, wps, st)


func _over(pl: Player, st: Dictionary) -> bool:
	return not level.running or pl.deaths > 0 or int(st["stall"]) > 120 * 5


func _result(p: Player, ticks: int, wps: Array, st: Dictionary) -> Dictionary:
	return {"done": not level.running and p.deaths == 0, "secs": snappedf(ticks / 120.0, 0.01), "deaths": p.deaths,
		"wp": st["i"], "of": wps.size(), "trace": st["trace"], "held": st.get("held", [])}


func _sample(pl: Player, k: int, tech: String) -> Dictionary:
	var pos := pl.global_position
	var s := {"t": snappedf(k / 120.0, 0.001), "x": snappedf(pos.x, 0.01), "y": snappedf(pos.y, 0.01), "z": snappedf(pos.z, 0.01),
		"hs": snappedf(pl.hspeed, 0.01), "vy": snappedf(pl.velocity.y, 0.01), "dim": Dims.dim(), "st": int(pl.move_state),
		"fl": pl.on_floor, "tech": tech}
	if probe and pl.on_floor:
		var space := level.get_world_3d().direct_space_state
		var mask := Dims.mask_for(Dims.dim())
		# What's under the feet: a band's piece (its layer) or common ground; and its slope.
		var q := PhysicsRayQueryParameters3D.create(pos + Vector3.UP * 0.3, pos + Vector3.DOWN * 0.4, mask)
		var h := space.intersect_ray(q)
		s["band"] = -1
		s["ny"] = 1.0
		if not h.is_empty():
			s["ny"] = snappedf((h["normal"] as Vector3).y, 0.001)
			# (CSG shapes carry their own collision layer; they aren't CollisionObject3Ds)
			var co: Object = h["collider"]
			var layer = co.get("collision_layer") if co != null else null
			if layer != null and (int(layer) & Dims.COMMON_LAYER_BIT) == 0:
				s["band"] = Dims.dim()
		# Width of the running surface across the direction of travel, and the drop beside it.
		var fwd := Vector3(pl.velocity.x, 0, pl.velocity.z)
		fwd = fwd.normalized() if fwd.length() > 0.5 else Basis(Vector3.UP, pl.yaw) * Vector3.FORWARD
		var side := fwd.cross(Vector3.UP).normalized()
		var widths := []
		var drops := []
		for sg in [-1.0, 1.0]:
			var edge := 6.0
			for off in [0.5, 1.0, 1.5, 2.0, 3.0, 4.5, 6.0]:
				var o: Vector3 = pos + side * sg * float(off)
				var r := space.intersect_ray(PhysicsRayQueryParameters3D.create(o + Vector3.UP * 0.6, o + Vector3.DOWN * 0.6, mask))
				if r.is_empty():
					edge = float(off) - 0.25
					break
			widths.append(edge)
			# The drop just past that edge.
			var o2: Vector3 = pos + side * sg * (edge + 0.75)
			var r2 := space.intersect_ray(PhysicsRayQueryParameters3D.create(o2 + Vector3.UP * 0.3, o2 + Vector3.DOWN * 40.0, mask))
			drops.append(40.0 if r2.is_empty() else snappedf(pos.y - (r2["position"] as Vector3).y, 0.1))
		s["w"] = snappedf(float(widths[0]) + float(widths[1]), 0.01)
		s["drop"] = maxf(float(drops[0]), float(drops[1]))
	return s


func _bot(pl: Player, wps: Array, st: Dictionary) -> PlayerInput:
	var i: int = st["i"]
	if i >= wps.size():
		return PlayerInput.make(0, 1)
	var wp: Array = wps[i]
	var target := Vector3(wp[0], wp[1], wp[2])
	var f: Dictionary = wp[3] if wp.size() > 3 and wp[3] is Dictionary else {}
	var pos := pl.global_position
	var flat := Vector2(target.x - pos.x, target.z - pos.z)
	var passed := false
	if i > 0:
		var prev: Array = wps[i - 1]
		var leg := Vector2(target.x - prev[0], target.z - prev[2])
		passed = leg.length() > 0.5 and leg.dot(Vector2(pos.x - target.x, pos.z - target.z)) > 0.0
	var level_ok := absf(target.y - pos.y) < 2.5
	# A jump point is held until the runner has jumped (left the floor) or run past it, so a
	# lip-tight jump isn't skipped by reaching the point's 1.6 m radius first.
	var f0: Dictionary = wp[3] if wp.size() > 3 and wp[3] is Dictionary else {}
	var hold: bool = f0.get("jump", false) and pl.on_floor and not passed
	if f0.get("air", false) and f0.get("jump", false):
		hold = not passed and int(st.get("jumped", -1)) != i   # {air} jump points (the Shutters): held, in the air too, until jumped from
	if (flat.length() < 1.6 or passed) and level_ok and not hold:
		st["i"] = i + 1
		st["best"] = INF
		st["stall"] = 0
		return _bot(pl, wps, st)
	if flat.length() < float(st["best"]) - 0.05:
		st["best"] = flat.length()
		st["stall"] = 0
	else:
		st["stall"] += 1
	var aim := flat
	if i > 0:
		var prev: Array = wps[i - 1]
		var a := Vector2(prev[0], prev[2])
		var b := Vector2(target.x, target.z)
		var ab := b - a
		if ab.length() > 0.5:
			var u := clampf((Vector2(pos.x, pos.z) - a).dot(ab) / ab.length_squared(), 0.0, 1.0)
			var on := a + ab * u
			var ahead := on + ab.normalized() * minf(3.5, (b - on).length())
			aim = ahead - Vector2(pos.x, pos.z)
	var want_yaw := atan2(-aim.x, -aim.y)
	var dyaw := wrapf(want_yaw - pl.yaw, -PI, PI)
	var jump := false
	# (policy "early": the ace before 2026-11-18, for comparison)
	# How far short of the jump point (0.5 m in from the edge) the runner takes off, measured
	# along the leg it's running: ace at the lip (within 0.6 m, a perfect player; it used to
	# go anywhere inside 2 m, up to 2.5 m short of the edge the planner measures gaps from),
	# sloppy anywhere from 0.7 to 2.8 m short.
	var lip := 0.6 if policy != "sloppy" else 2.0
	if policy == "early":
		lip = 2.0          # the old ace: anywhere inside 2 m of the jump point
	if policy == "sloppy":
		if int(st.get("jt_i", -1)) != i:
			st["jt_i"] = i
			st["jt"] = rng.randf_range(0.7, 2.8)
		lip = float(st["jt"])
	var togo := flat.length()
	if i > 0:
		var pv: Array = wps[i - 1]
		var lg := Vector2(target.x - pv[0], target.z - pv[2])
		if lg.length() > 0.5:
			togo = Vector2(target.x - pos.x, target.z - pos.z).dot(lg.normalized())
	if f.get("jump", false) and togo < lip and pl.on_floor and flat.length() < 6.0:
		jump = true
		st["jumped"] = i
	if f.get("climb", false) and flat.length() < 4.0:
		var on_wall: bool = pl.move_state == Player.Move.CLIMB or pl.move_state == Player.Move.MANTLE
		jump = (on_wall or pl.on_floor) and not (on_wall and not pl.prev_jump and pos.y > target.y - 0.6)
	var sh := 0
	if policy == "hold" and _holding(f, st):
		sh = 0          # the control: no shift at all through the piece (flags and auto_up off)
	elif f.has("gear"):
		if not (f.get("air", false) and pl.on_floor):  # {air: true}: shift only once airborne (the Piston, the Shutters)
			sh = _toward(pl, int(f["gear"]))
	elif auto_up and policy != "steady" and pl.on_floor and Dims.dim() < 2 and pl.hspeed >= Tuning.band_min(Dims.dim() + 1) + 0.05:
		sh = _toward(pl, Dims.dim() + 1)
	if sh != 0 and policy == "sloppy" and rng.randf() < 0.85:
		sh = 0          # late: the shift goes in on a later tick (~0.15 s on average)
	var turn := -clampf(dyaw, -0.09, 0.09)
	if policy == "sloppy":
		turn += rng.randf_range(-0.012, 0.012)
	return PlayerInput.make(0, 1.0, jump, bool(f.get("crouch", false)), sh, turn)


func _toward(pl: Player, want: int) -> int:
	var d := Dims.dim()
	if want == d or pl.tick_count - _last < 8:
		return 0
	if want > d and pl.hspeed < Tuning.band_min(d + 1) + 0.05:
		return 0
	_last = pl.tick_count
	return 1 if want > d else -1


## Policy hold: is the bot inside a piece it holds its gear through? The lock starts when it first
## steers toward a waypoint tagged {piece: k} (so the piece's own line-up shift never goes in) and
## ends once it steers toward an untagged one. st["held"] logs [{piece, gear}] per piece held.
func _holding(f: Dictionary, st: Dictionary) -> bool:
	if not f.has("piece") or (only_piece != "" and str(f["piece"]) != only_piece):
		st["hold_k"] = null
		return false
	if st.get("hold_k") != str(f["piece"]):
		st["hold_k"] = str(f["piece"])
		if not st.has("held"):
			st["held"] = []
		(st["held"] as Array).append({"piece": str(f["piece"]), "gear": Dims.dim()})
	return true
