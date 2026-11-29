extends Node
## Headless 120 Hz baker: records continuous end-to-end real physics bot runs for
##   1. route1 (continuous z=+4 -> -395: vaults, gap jump, climb/mantle, wall-run, depot vault,
##      downhill slide, Drift bezel twist, Drift catwalk, chasm hand-off, Rush hill)
##   2. gauntlet Wing 2 (continuous r=18 -> 218: full-speed G1 Drift bridge + G3 Rush bridge)
##   3. endless seed 7 (continuous start -> past first inter-district seam jump)
## Saves compact 120 Hz tracks to res://scripts/cinematic/baked_runs.json and prints landmark
## timestamps + speed profiles so cinematic.gd cuts inside continuous high-speed motion.

const EndlessScene := preload("res://scripts/modes/endless.gd")
const DT := 1.0 / 120.0
const G_DIR := Vector3(0.8660254, 0.0, 0.5)
const G_YAW := -2.0943951  # deg_to_rad(-120.0)


func _ready() -> void:
	call_deferred("_run")


func _run() -> void:
	Boards.api = ""
	Menu.booted = true
	Level.intro_seen = true
	var out := {}
	out["route1"] = await _bake_route1()
	out["gauntlet"] = await _bake_gauntlet()
	out["endless"] = await _bake_endless()

	var path := "res://scripts/cinematic/baked_runs.json"
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.store_string(JSON.stringify(out))
	f.close()
	print("WROTE %s (%d bytes)" % [path, FileAccess.get_file_as_bytes(path).size()])
	get_tree().quit(0)


func _make_rec() -> Dictionary:
	return {
		"fps": 120,
		"px": [], "py": [], "pz": [],
		"vx": [], "vy": [], "vz": [],
		"yaw": [], "st": [], "dim": [], "fl": [],
		"wnx": [], "wnz": [], "wt": [], "flow": [], "bleed": [], "ss": [], "ws": [],
		"marks": {},
	}


func _q(v: float) -> float:
	return snappedf(v, 0.001)


func _append_sample(rec: Dictionary, p: Player, ev: int, ws: int) -> void:
	var fl := ev
	if p.on_floor: fl |= 1
	if p.crouched: fl |= 2
	if p.mantle_vault: fl |= 4
	(rec["px"] as Array).append(_q(p.global_position.x))
	(rec["py"] as Array).append(_q(p.global_position.y))
	(rec["pz"] as Array).append(_q(p.global_position.z))
	(rec["vx"] as Array).append(_q(p.velocity.x))
	(rec["vy"] as Array).append(_q(p.velocity.y))
	(rec["vz"] as Array).append(_q(p.velocity.z))
	(rec["yaw"] as Array).append(_q(p.yaw))
	(rec["st"] as Array).append(int(p.move_state))
	(rec["dim"] as Array).append(Dims.dim())
	(rec["fl"] as Array).append(fl)
	(rec["wnx"] as Array).append(_q(p.wall_normal.x))
	(rec["wnz"] as Array).append(_q(p.wall_normal.z))
	var wt := p.mantle_t if p.move_state == Player.Move.MANTLE else p.wall_time
	(rec["wt"] as Array).append(_q(wt))
	(rec["flow"] as Array).append(_q(p.flow))
	(rec["bleed"] as Array).append(_q(Dims.bleed()))
	(rec["ss"] as Array).append(int(p.slide_style))
	(rec["ws"] as Array).append(ws)


func _hook_events(p: Player, ev_box: Dictionary) -> Array:
	var c_jump := func(): ev_box["ev"] = int(ev_box["ev"]) | 8
	var c_land := func(_imp): ev_box["ev"] = int(ev_box["ev"]) | 16
	var c_slide := func(): ev_box["ev"] = int(ev_box["ev"]) | 32
	var c_wall := func(side):
		ev_box["ev"] = int(ev_box["ev"]) | 64
		if side != 0:
			ev_box["ws"] = int(side)
	var c_shift := func(d, prev, _event):
		if d > prev: ev_box["ev"] = int(ev_box["ev"]) | 128
		elif d < prev: ev_box["ev"] = int(ev_box["ev"]) | 256
	p.jumped.connect(c_jump)
	p.landed.connect(c_land)
	p.slide_started.connect(c_slide)
	p.wall_started.connect(c_wall)
	Dims.shifted.connect(c_shift)
	return [c_jump, c_land, c_slide, c_wall, c_shift]


func _unhook_events(p: Player, cbs: Array) -> void:
	if p.jumped.is_connected(cbs[0]): p.jumped.disconnect(cbs[0])
	if p.landed.is_connected(cbs[1]): p.landed.disconnect(cbs[1])
	if p.slide_started.is_connected(cbs[2]): p.slide_started.disconnect(cbs[2])
	if p.wall_started.is_connected(cbs[3]): p.wall_started.disconnect(cbs[3])
	if Dims.shifted.is_connected(cbs[4]): Dims.shifted.disconnect(cbs[4])


# ---- 1. Continuous Route 1 Run (z = +4 -> -395) -------------------------------------------------

func _bake_route1() -> Dictionary:
	var level: Level = (load("res://levels/route1.tscn") as PackedScene).instantiate()
	level.headless = true
	add_child(level)
	var p := level.player
	p.manual = true
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	level.restart()
	Dims.reset(0)
	p.reset_full(Vector3(0.0, 0.05, 4.0), 0.0, 0)
	p.velocity = Vector3(0.0, 0.0, -7.8)

	var rec := _make_rec()
	var ev_box := {"ev": 0, "ws": 1}
	var cbs := _hook_events(p, ev_box)
	var flags := {
		"climbed": false, "released": false, "ran_wall": false,
		"last_shift": -100, "shifted_drift": false, "shifted_rush": false,
	}
	var marks: Dictionary = rec["marks"]

	for i in 5200:
		var z := p.global_position.z
		var x := p.global_position.x
		var y := p.global_position.y
		var t := float(i) / 120.0

		# Record key landmarks first time reached
		if not marks.has("out_garage") and z < -2.0: marks["out_garage"] = _q(t)
		if not marks.has("vault1") and z < -9.0: marks["vault1"] = _q(t)
		if not marks.has("vault2") and z < -16.0: marks["vault2"] = _q(t)
		if not marks.has("gap1") and z < -21.0: marks["gap1"] = _q(t)
		if not marks.has("climb_start") and z < -32.0 and (p.move_state == Player.Move.CLIMB or p.move_state == Player.Move.MANTLE):
			marks["climb_start"] = _q(t)
		if not marks.has("upper_roof") and z < -36.0 and y > 2.7 and p.on_floor:
			marks["upper_roof"] = _q(t)
		if not marks.has("wallrun_start") and p.move_state == Player.Move.WALLRUN:
			marks["wallrun_start"] = _q(t)
		if not marks.has("far_roof") and z < -63.0 and p.on_floor:
			marks["far_roof"] = _q(t)
		if not marks.has("vault_rail") and z < -77.0: marks["vault_rail"] = _q(t)
		if not marks.has("depot_roof") and z < -92.0 and p.on_floor: marks["depot_roof"] = _q(t)
		if not marks.has("vault_box2") and z < -140.0: marks["vault_box2"] = _q(t)
		if not marks.has("slide_start") and z < -160.0 and p.move_state == Player.Move.SLIDE:
			marks["slide_start"] = _q(t)
		if not marks.has("drift_shift") and z < -170.0 and Dims.dim() >= 1:
			marks["drift_shift"] = _q(t)
		if not marks.has("drift_lane") and z < -195.0: marks["drift_lane"] = _q(t)
		if not marks.has("catwalk") and z < -223.0: marks["catwalk"] = _q(t)
		if not marks.has("chasm_jump") and z < -261.0: marks["chasm_jump"] = _q(t)
		if not marks.has("hill_deck") and z < -285.0 and p.on_floor: marks["hill_deck"] = _q(t)
		if not marks.has("hill_slide") and z < -301.0 and p.move_state == Player.Move.SLIDE:
			marks["hill_slide"] = _q(t)
		if not marks.has("rush_shift") and z < -300.0 and Dims.dim() >= 2:
			marks["rush_shift"] = _q(t)

		var mx := 0.0
		var my := 1.0
		var jump := false
		var crouch := false
		var shift := 0

		if z > -36.5:
			# Section 1-2: double vault (ac_box, ac_box_2), 4 m gap jump, climb_wall + mantle
			var gap := p.on_floor and z < -20.4 and z > -21.9
			var near_wall := z < -29.0
			var on_wall := p.move_state == Player.Move.CLIMB or p.move_state == Player.Move.MANTLE
			if on_wall:
				flags["climbed"] = true
			var hold := near_wall and not bool(flags["released"]) and y < 1.6
			if bool(flags["climbed"]) and y >= 1.6:
				flags["released"] = true
			var tap := bool(flags["released"]) and on_wall and not p.prev_jump
			jump = gap or hold or tap
		elif z > -63.0:
			# Section 3: steer cleanly to x=+3.9 on upper_roof, jump onto run_wall, wall-run across chasm
			if p.move_state == Player.Move.WALLRUN:
				flags["ran_wall"] = true
			if not bool(flags["ran_wall"]):
				if z > -45.5:
					mx = clampf((3.9 - x) * 0.85, -1.0, 1.0)
				else:
					mx = 0.32
				jump = p.on_floor and z < -45.0 and z > -48.0
			else:
				mx = 0.0
		elif z > -158.0:
			# Section 4-5: steer back to center (x=0), vault_rail, jump off far_roof -> depot_roof -> vault_box2
			mx = clampf((0.0 - x) * 0.45, -0.6, 0.6)
			jump = p.on_floor and z < -82.4 and z > -83.8
		elif z > -206.0:
			# Section 6: downhill slide on slide_ramp -> build Drift bleed -> shift Still->Drift -> yellow drift_lane
			mx = clampf((0.0 - x) * 0.45, -0.5, 0.5)
			crouch = z < -161.0 and z > -193.5
			if Dims.dim() == 0 and (Dims.bleed() > 0.35 or z < -186.0) and p.hspeed >= Tuning.band_min(1) + 0.05 and i - int(flags["last_shift"]) > 12:
				shift = 1
				flags["last_shift"] = i
		elif z > -262.5:
			# Section 7: carve smoothly onto yellow Drift catwalk_ramp + catwalk (x=-4.5)
			mx = clampf((-4.5 - x) * 0.72, -1.0, 1.0)
			if z < -259.5 and z > -261.9 and p.on_floor:
				jump = true
		elif z > -287.0:
			# Section 8: chasm hand-off in air: shift Drift -> Still onto still_pad -> hill_deck
			mx = clampf((-4.0 - x) * 0.45, -0.6, 0.6)
			if not p.on_floor and z < -266.0 and Dims.dim() > 0 and i - int(flags["last_shift"]) > 10:
				shift = -1
				flags["last_shift"] = i
		else:
			# Section 9-10: hill slide -> shift Still->Drift->Rush -> through phase wall to subway mouth!
			mx = clampf((0.0 - x) * 0.45, -0.6, 0.6)
			crouch = z < -301.0 and z > -362.0
			var d := Dims.dim()
			if d < 2 and p.hspeed >= Tuning.band_min(d + 1) + 0.05 and i - int(flags["last_shift"]) > 14:
				if (d == 0 and (z < -305.0 or Dims.bleed() > 0.2)) or (d == 1 and (z < -335.0 or Dims.bleed() > 0.25)):
					shift = 1
					flags["last_shift"] = i

		ev_box["ev"] = 0
		p.tick(PlayerInput.make(mx, my, jump, crouch, shift), DT)
		_append_sample(rec, p, int(ev_box["ev"]), int(ev_box["ws"]))
		if p.deaths > 0:
			print("ROUTE1 DEATH at t=%.2fs pos=%s dim=%d reason=%s" % [t, p.global_position, Dims.dim(), p.last_death_reason])
			break
		if z < -392.0:
			break

	_unhook_events(p, cbs)
	var n := (rec["px"] as Array).size()
	print("BAKED route1: ticks=%d dur=%.2fs deaths=%d end_z=%.1f marks=%s" % [n, n / 120.0, p.deaths, p.global_position.z, marks])
	_print_speed_summary("route1", rec)
	level.queue_free()
	await get_tree().process_frame
	return rec


# ---- 2. Continuous Gauntlet Wing 2 Run (r = 18 -> 218) ------------------------------------------

func _bake_gauntlet() -> Dictionary:
	var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/gauntlet.json"))
	m["story"] = ""
	m.erase("lessons")
	m.erase("intro_lines")
	m.erase("gauntlet")
	var kept: Array = []
	for pc in m.get("pieces", []):
		if pc is Dictionary and (pc.has("gate") or String(pc.get("kind", "")) == "trigger"):
			continue
		kept.append(pc)
	m["pieces"] = kept
	var level := MapBuilder.build(m)
	level.headless = true
	level.map_path = ""
	add_child(level)
	var p := level.player
	p.manual = true
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(20)
	Dims.reset(0)
	p.reset_full(G_DIR * 20.0 + Vector3(0.0, 0.05, 0.0), G_YAW, 0)
	p.velocity = G_DIR * 8.2

	var rec := _make_rec()
	var ev_box := {"ev": 0, "ws": 1}
	var cbs := _hook_events(p, ev_box)
	var marks: Dictionary = rec["marks"]
	var last_shift := -100

	for i in 2800:
		var r := Vector2(p.global_position.x, p.global_position.z).length()
		var t := float(i) / 120.0
		var d := Dims.dim()

		if not marks.has("g1_lip") and r >= 60.0: marks["g1_lip"] = _q(t)
		if not marks.has("g1_shift") and r >= 50.0 and d == 1: marks["g1_shift"] = _q(t)
		if not marks.has("g2_lip") and r >= 88.0: marks["g2_lip"] = _q(t)
		if not marks.has("g3_start") and r >= 135.0: marks["g3_start"] = _q(t)
		if not marks.has("g3_shift") and r >= 170.0 and d == 2: marks["g3_shift"] = _q(t)
		if not marks.has("g3_lip") and r >= 188.0: marks["g3_lip"] = _q(t)

		# Use small jump-hops / slides where needed to build real physics speed above band_min!
		var jump := false
		var crouch := false
		var shift := 0

		# Keep centered on Wing 2 axis
		var right := Vector3(-G_DIR.z, 0.0, G_DIR.x)
		var lat := p.global_position.dot(right)
		var mx := clampf(-lat * 0.5, -0.5, 0.5)

		if r < 60.0:
			# Build speed into Drift before G1 (r=60..74): short bunny-hop or slide-boost gives >9.5 m/s naturally!
			if p.on_floor and r > 32.0 and r < 34.5:
				jump = true
			if p.on_floor and r > 44.0 and r < 47.0:
				crouch = true
			if d == 0 and r >= 56.5 and i - last_shift > 12:
				if p.hspeed >= Tuning.band_min(1):
					shift = 1
					last_shift = i
		elif r < 86.0:
			# Cross G1 Drift bridge (r=60..74), then drop down to Still before G2 (r=88..100)
			if d == 1 and r >= 82.0 and i - last_shift > 12:
				shift = -1
				last_shift = i
		elif r < 103.0:
			# Cross G2 Still bridge (r=88..100) cleanly
			pass
		else:
			# Long Floor 3 runway (r=100..188): build speed up into Drift -> Rush before G3 (r=188..202)!
			if p.on_floor and ((r > 108.0 and r < 110.5) or (r > 136.0 and r < 138.5) or (r > 158.0 and r < 160.5)):
				jump = true
			if p.on_floor and r > 120.0 and r < 126.0:
				crouch = true
			if d == 0 and r >= 106.0 and p.hspeed >= Tuning.band_min(1) and i - last_shift > 12:
				shift = 1
				last_shift = i
			elif d == 1 and r >= 184.5 and p.hspeed >= Tuning.band_min(2) and i - last_shift > 12:
				shift = 1
				last_shift = i

		ev_box["ev"] = 0
		p.tick(PlayerInput.make(mx, 1.0, jump, crouch, shift), DT)
		_append_sample(rec, p, int(ev_box["ev"]), int(ev_box["ws"]))
		if p.deaths > 0:
			print("GAUNTLET DEATH at t=%.2fs r=%.1f spd=%.2f dim=%d" % [t, r, p.hspeed, Dims.dim()])
			break
		if r >= 216.0:
			break

	_unhook_events(p, cbs)
	var n := (rec["px"] as Array).size()
	print("BAKED gauntlet: ticks=%d dur=%.2fs deaths=%d end_r=%.1f marks=%s" % [n, n / 120.0, p.deaths, Vector2(p.global_position.x, p.global_position.z).length(), marks])
	_print_speed_summary("gauntlet", rec)
	level.queue_free()
	await get_tree().process_frame
	return rec


# ---- 3. Continuous Endless Run (seed = 7) -------------------------------------------------------

func _bake_endless() -> Dictionary:
	EndlessScene.seed = 7
	EndlessScene.redline = false
	EndlessScene.daily = false
	EndlessScene.headless = true
	var endless := EndlessScene.new()
	add_child(endless)
	var level: Level = endless.get("level") as Level
	level.headless = true
	var p := level.player
	p.manual = true
	var sim := Sim.new(get_tree()).use_player(p)
	await sim.settle(15)
	var bot := RouteBot.new(level, sim)
	bot.auto_up = true
	bot.probe = false
	var st := {"i": 0, "best": INF, "stall": 0, "k": 0, "tech": "", "trace": [], "morph_events": []}

	var rec := _make_rec()
	var ev_box := {"ev": 0, "ws": 1}
	var cbs := _hook_events(p, ev_box)
	for i in 1200:
		if bool(endless.get("ended")):
			break
		var inp := bot._step(p, endless.get("wps"), st, 24)
		ev_box["ev"] = 0
		p.tick(inp, DT)
		endless.call("_fill", false)
		_append_sample(rec, p, int(ev_box["ev"]), int(ev_box["ws"]))

	_unhook_events(p, cbs)
	var n := (rec["px"] as Array).size()
	print("BAKED endless: ticks=%d dur=%.2fs best_d=%.1f" % [n, n / 120.0, float(endless.get("best_d"))])
	_print_speed_summary("endless", rec)
	endless.queue_free()
	await get_tree().process_frame
	return rec


func _print_speed_summary(tag: String, rec: Dictionary) -> void:
	var vx: Array = rec["vx"]
	var vz: Array = rec["vz"]
	var st: Array = rec["st"]
	var dim: Array = rec["dim"]
	var n := vx.size()
	var out := PackedStringArray()
	for s in range(0, n, 120):
		var spd := Vector2(float(vx[s]), float(vz[s])).length()
		out.append("t=%ds:%.1f(st%d,d%d)" % [s / 120, spd, int(st[s]), int(dim[s])])
	print("  %s speeds: %s" % [tag, " ".join(out)])
