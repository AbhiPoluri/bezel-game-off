extends Node
## The Slot's alternative tech lines (tools/gen_the_slot.py): each one, run with exact inputs
## in the sim, must work with the game's real movement. Owner: the section "falls flat in terms of
## alternative tech" - so every stretch has more than one way, and each way is proven here.
##   up:     phase-pop launcher (Still into the Drift block, shift up inside, pop, climb, over)
##           climb chain (arrive in Drift, climb, shift down mid-climb, climb again, pop the lip)
##   across: Rush line (slide the slope, long-jump onto a Rush cap, hop, onto the bridge)
##           wall-jump skip (ride the wall-run past the brackets, kick off onto the bridge)

var t := T.new("slot_tech")
var level: Level
var p: Player
var sim: Sim
var techs := []


func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/the_slot.json"))
	level = MapBuilder.build(m)
	level.headless = true
	add_child(level)
	p = level.player
	p.tech.connect(func(n): techs.append(n))
	sim = Sim.new(get_tree()).use_player(p)
	await sim.settle(20)

	# ---- Up, by the phase-pop launcher.
	var r := await _go(Vector3(-10.5, 0.05, 14.0), 0, Vector3(0, 0, -9.8), 4.0, func(pl: Player, st: Dictionary) -> PlayerInput:
		var sh := 0
		if not st.get("shifted", false) and pl.global_position.z < -0.5 and pl.global_position.y < 2.0:
			sh = 1
			st["shifted"] = true
		var jump: bool = st.get("shifted", false) and pl.global_position.z < -1.6
		return PlayerInput.make(0, 1, jump, false, sh, 0.0),
		func(pl: Player) -> bool: return pl.on_floor and pl.global_position.y > 5.9)
	t.check("up by the phase-pop launcher: on the chimney top (%.1f m, %s)" % [r["y"], r["techs"]], r["ok"] and r["techs"].has("phase pop"), str(r))

	# ---- Up, by the climb chain.
	r = await _go(Vector3(-7.2, 0.05, 14.0), 1, Vector3(0, 0, -11.5), 4.0, func(pl: Player, st: Dictionary) -> PlayerInput:
		var sh := 0
		var jump := pl.global_position.z < -0.6
		if pl.move_state == Player.Move.CLIMB:
			st["climbed"] = true
		if st.get("climbed", false) and not st.get("shifted", false) and pl.move_state != Player.Move.CLIMB and pl.global_position.y > 1.0 \
				and pl.global_position.y < 5.0:
			sh = -1  # the shift cancel: down to Still mid-air resets the climb
			st["shifted"] = true
			st["gap"] = 3
		# The second climb: at its top, tap jump again to pop the lip.
		if st.get("shifted", false) and pl.move_state == Player.Move.CLIMB:
			st["climb2"] = true
		if st.get("climb2", false) and not st.get("tapped", false) and pl.velocity.y < 1.2:
			st["tapped"] = true
			st["gap"] = 2
		if int(st.get("gap", 0)) > 0:
			st["gap"] = int(st["gap"]) - 1
			jump = false  # let go and press again
		return PlayerInput.make(0, 1, jump, false, sh, 0.0),
		func(pl: Player) -> bool: return pl.on_floor and pl.global_position.y > 5.9)
	t.check("up by the climb chain: on the chimney top (%.1f m, %s)" % [r["y"], r["techs"]], r["ok"] and "shift cancel" in str(r["techs"]), str(r))

	# ---- Across, the Rush line.
	var line := [Vector3(-3.7, 5.6, -35.0), Vector3(-3.4, 5.0, -40.6), Vector3(-6.5, 3.6, -52.0), Vector3(-6.6, 3.6, -53.2),
		Vector3(-6.8, 3.4, -62.0), Vector3(-6.4, 3.4, -63.2), Vector3(-3.0, 3.6, -71.0), Vector3(-3.0, 3.6, -77.0)]
	r = await _go(Vector3(-4.3, 6.05, -27.0), 2, Vector3(0.5, 0, -14.5), 4.0, func(pl: Player, st: Dictionary) -> PlayerInput:
		var i := int(st.get("i", 0))
		var pos := pl.global_position
		while i < line.size() - 1 and Vector2(pos.x - line[i].x, pos.z - line[i].z).length() < 1.4:
			i += 1
		if i < line.size() - 1 and pos.z < line[i].z - 0.5:
			i += 1
		st["i"] = i
		var aim := Vector2(line[i].x - pos.x, line[i].z - pos.z)
		var dyaw := wrapf(atan2(-aim.x, -aim.y) - pl.yaw, -PI, PI)
		var crouch := (i == 1 or i == 2) and pos.z < -35.5 and pos.z > -41.0   # slide the slope into the long jump
		var jump := pl.on_floor and ((i <= 2 and pos.z < -40.4) or (i <= 4 and pos.z < -52.9 and pos.y < 4.0) or (i <= 6 and pos.z < -62.9 and pos.y < 4.0))
		var sh := 1 if Dims.dim() < 2 and pl.hspeed > 13.6 else 0
		return PlayerInput.make(0, 1, jump, crouch, sh, -clampf(dyaw, -0.09, 0.09)),
		func(pl: Player) -> bool: return pl.on_floor and pl.global_position.z < -74.0 and absf(pl.global_position.y - 3.6) < 0.3)
	t.check("across by the Rush line: on the bridge (%s)" % [r["techs"]], r["ok"] and r["techs"].has("long jump"), str(r))

	# ---- Across, the wall-jump skip.
	r = await _go(Vector3(-3.5, 5.05, -36.5), 1, Vector3(0.1, 0, -12.5), 3.5, func(pl: Player, st: Dictionary) -> PlayerInput:
		var pos := pl.global_position
		var jump := false
		var look := 0.0
		if pl.on_floor and pos.z < -40.7 and not st.get("off", false):
			jump = true
			st["off"] = true
		var strafe := 0.6 if st.get("off", false) and pos.z > -44.0 else 0.0   # drift onto the tower's flank
		if pl.move_state == Player.Move.WALLRUN:
			st["ran"] = true
		if pl.on_floor and st.get("off", false) and pos.z < -54.0 and pos.y > 4.0 and pos.y < 6.0:
			st["bracket"] = true  # touched a bracket: not the skip
		if st.get("ran", false) and not st.get("kicked", false) and pos.z < -57.0 and pl.move_state == Player.Move.WALLRUN:
			jump = true
			st["kicked"] = true
			look = 0.25  # look a little left, off the wall, toward the bridge
		st["touched"] = st.get("bracket", false)
		return PlayerInput.make(strafe, 1, jump, false, 0, look),
		func(pl: Player) -> bool: return pl.on_floor and pl.global_position.z < -64.0 and absf(pl.global_position.y - 3.6) < 0.3)
	t.check("across by the wall-jump skip: on the bridge, brackets skipped (%s)" % [r["techs"]], r["ok"] and not r["st"].get("bracket", false) and r["techs"].has("wall jump"), str(r))
	t.finish(get_tree())


## Run scripted inputs from a start (pos, gear, velocity) for up to `secs`; ok when `done` holds,
## alive. Returns where it got and the tech that fired.
func _go(at: Vector3, dim: int, vel: Vector3, secs: float, inputs: Callable, done: Callable) -> Dictionary:
	level.restart()
	sim.place(at, atan2(-vel.x, -vel.z), vel, dim)
	techs.clear()
	var st := {}
	var ok := {"v": false}
	await sim.run(int(secs * 120.0), func(pl, _k):
		if OS.has_environment("TECH_TRACE") and _k % 6 == 0:
			print("T%d pos %s v %.1f vy %.1f dim %d state %s floor %s st %s" % [_k, pl.global_position.snapped(Vector3.ONE * 0.01), pl.hspeed, pl.velocity.y, Dims.dim(), pl.move_state, pl.on_floor, str(st)])
		return inputs.call(pl, st), func(pl):
		if done.call(pl):
			ok["v"] = true
			return true
		return pl.deaths > 0)
	return {"ok": ok["v"] and p.deaths == 0, "y": snappedf(p.global_position.y, 0.1), "pos": p.global_position.snapped(Vector3.ONE * 0.1),
		"techs": techs.duplicate(), "deaths": p.deaths, "st": st}
