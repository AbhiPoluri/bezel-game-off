extends Node3D
## Reusable in-engine Bezel Launch Trailer & Skippable Intro Scene (scenes/cinematic.tscn).
##
## Architecture (12 shots, 49 bars @ 175 BPM = 67.20 s, 4,032 frames @ 60 fps):
## - First half (0–32.91 s): 7 cohesive, unhurried takes (1 cold open + 6 moving takes, ZERO move
##   labels) cutting continuously inside two real pre-baked 120 Hz physics runs (route1 end-to-end
##   & Gauntlet Wing 2) so runner velocity, direction, and lighting stay fluid across every cut.
## - Look-ahead smooth cameras driven by centred ±0.40 s Hann moving averages with capped angular
##   velocity & angular jerk + 0.42 m sphere-cast clearance (never lagging springs).
## - Deliberate 4-quarter Bezel-Ring Iris Wipes + matched blue-hour slate lighting for the Gears
##   beat (zero hard white flashes, zero black settle frames, zero FeelFx.warm() white streaks).
## - Pre-roll support (--preroll-frames=18) so every act's Frame 0 is 100% settled & at full speed.
## - Per-frame JSONL telemetry (--telemetry=<path>) proving speed, cut continuity, camera angular
##   velocity/jerk, on-screen runner delta, and 100% FP viewmodel visibility.

signal finished(skipped: bool)

const CamRig := preload("res://scripts/cinematic/cam_rig.gd")
const Overlay := preload("res://scripts/cinematic/overlay.gd")
const EndlessScene := preload("res://scripts/modes/endless.gd")
const NoirBackdropShader := preload("res://shaders/noir/noir_backdrop.gdshader")

const FPS := 60.0
const BEAT := 60.0 / 175.0   # 0.34285714 s per beat at 175 BPM
const BAR := 4.0 * BEAT      # 1.37142857 s per bar
const TOTAL_BARS := 49
const TOTAL_SECS := TOTAL_BARS * BAR  # 67.2000 s (4,032 frames @ 60 fps)
const WIPE_DUR := 0.18       # half-wipe duration on each side of a world-transition cut

# Gauntlet Wing 2 axis & bridge world anchors (data/maps/gauntlet.json)
const G_DIR := Vector3(0.8660254, 0.0, 0.5)
const G_YAW := -2.0943951  # deg_to_rad(-120.0)
const G1_CENTER := Vector3(58.024, 0.6, 33.5)

## Exact 12-shot table: [id, start_bar, end_bar]
## Exact match to docs/cinematic_plan.md & tools/render_cinematic.py
const SHOTS := [
	["01_cold_open",         0.0,  3.0],   # 0:  0.00–4.11 s (4.11 s)  Lit twilight city stillness
	["02_r1_chase_opening",  3.0,  7.0],   # 1:  4.11–9.60 s (5.49 s)  route1 continuous tau=0.72..6.21s (Chase: vaults + gap + climb/mantle)
	["03_r1_fp_wallrun",     7.0, 10.0],   # 2:  9.60–13.71s (4.11 s)  route1 continuous tau=6.21..10.32s (EXACT match-cut -> FP wall-run + vault)
	["04_r1_fp_slide_shift",10.0, 13.0],   # 3: 13.71–17.83s (4.11 s)  route1 continuous tau=14.79..18.90s (FP slide -> Bar 11 Bezel Twist + Dial Ring)
	["05_gears_bridge",     13.0, 16.0],   # 4: 17.83–21.94s (4.11 s)  gauntlet continuous tau=1.47..5.58s (Bezel Wipe -> G1 ghost bridge -> solid DRIFT)
	["06_gears_speed",      16.0, 19.0],   # 5: 21.94–26.06s (4.11 s)  gauntlet continuous tau=10.09..14.20s (G3 BUILD SPEED -> Bar 17.5 SHIFT UP Rush)
	["07_r1_chase_rush",    19.0, 24.0],   # 6: 26.06–32.91s (6.86 s)  route1 continuous tau=19.00..25.86s (Bezel Wipe -> Drift catwalk -> Rush hill)
	["08a_dusk_rise",       24.0, 28.0],   # 7: 32.91–38.40s (5.49 s)  Wide dusk city reveal — crane rise
	["08b_dusk_sweep",      28.0, 32.0],   # 8: 38.40–43.89s (5.49 s)  Wide dusk city reveal — crane silhouette sweep
	["09_mode_endless",     32.0, 36.0],   # 9: 43.89–49.37s (5.49 s)  endless continuous tau=1.20..6.69s (ENDLESS ticker + inter-district seam jump)
	["10_mode_1v1",         36.0, 40.0],   # 10:49.37–54.86s (5.49 s)  1v1 baked ghosts + trails + split 1V1
	["11_mode_coop",        40.0, 44.0],   # 11:54.86–60.34s (5.49 s)  Co-op 3 couriers formation + staggered CO-OP
	["12_logo_end",         44.0, 49.0],   # 12:60.34–67.20s (6.86 s)  Kinetic 4-quarter Bezel logo + BEZEL + GAME OFF 2026
]

# Pre-baked 120 Hz continuous track windows per shot: shot_id -> [track_name, tau0]
# Note: tau = tau0 + shot_local_t (exact 1:1 real-time 120 Hz game speed!)
const TRACK_MAP := {
	"02_r1_chase_opening":  ["route1",   0.88],
	"03_r1_fp_wallrun":     ["route1",   6.37],   # EXACT 0.00 s handoff from 02 (0.88 + 5.49 = 6.37), lands on depot_roof at 10.35s!
	"04_r1_fp_slide_shift": ["route1",  14.79],   # drift_shift (16.158s) lands on EXACT Bar 11 (local_t = 1.37s)!
	"05_gears_bridge":      ["gauntlet", 2.75],   # enters at 13.76 m/s (tight match to 04!), g1_shift at local_t=0.783s, exits at 15.05 m/s!
	"06_gears_speed":       ["gauntlet",10.09],   # g3_shift (12.150s) lands on EXACT Bar 17.5 (local_t = 2.06s), exits at 15.13 m/s!
	"07_r1_chase_rush":     ["route1",  19.00],   # Exact 15.13 m/s speed match from 06! Clean chasm landing (0 slow frames)!
	"09_mode_endless":      ["endless",  1.20],   # 100% > 9.1 m/s across seam jump!
}

## Optional scene to load after playback finishes or is skipped (when used as in-game intro).
@export var next_scene := ""

var _render_mode := false
var _from_shot := 0
var _to_shot := SHOTS.size() - 1
var _preroll_total := 0
var _preroll_left := 0
var _telemetry_path := ""
var _telemetry_file: FileAccess = null

var _start_frame := 0
var _end_frame := 0
var _frame := 0
var _t := 0.0
var _done := false

var _shot_idx := -1
var _shot_id := ""
var _shot_t0 := 0.0
var _shot_t1 := 0.0
var _shot_local_t := 0.0

var _world_key := ""
var _world_holder: Node3D
var _level: Level
var _endless: Node
var _cam_rig: Node3D
var _overlay: CanvasLayer

# Baked 120 Hz continuous runs + 1v1/Co-op ghost tracks
var _baked_runs := {}
var _prev_track_name := ""
var _prev_track_tau := -1.0
var _ghost_data := {}
var _ghost_nodes: Array[GhostRunner] = []
var _trail_nodes: Array[MeshInstance3D] = []
var _ghost_tick := 0.0

# Live in-game synced audio stems (disabled in --cinematic-render)
var _stems: Array[AudioStreamPlayer] = []
var _audio_started := false


func _ready() -> void:
	# Run BEFORE BodyRig (-1), Player._process (0), and Viewmodel (0) so all presentation reads fresh state!
	process_priority = -2
	Boards.api = ""
	Menu.booted = true
	Level.intro_seen = true
	# Prevent FeelFx.warm() from ever shooting dummy white speed streaks 4 m in front of the camera!
	FeelFx._warmed_particles = true

	var args := OS.get_cmdline_user_args()
	for a in args:
		if a == "--cinematic-render":
			_render_mode = true
		elif a.begins_with("--from-shot="):
			_from_shot = clampi(int(a.split("=")[1]), 0, SHOTS.size() - 1)
		elif a.begins_with("--to-shot="):
			_to_shot = clampi(int(a.split("=")[1]), 0, SHOTS.size() - 1)
		elif a.begins_with("--preroll-frames="):
			_preroll_total = clampi(int(a.split("=")[1]), 0, 60)
		elif a.begins_with("--telemetry="):
			_telemetry_path = a.split("=", true, 1)[1]

	if _to_shot < _from_shot:
		_to_shot = _from_shot
	if _render_mode:
		AudioServer.set_bus_mute(0, true)
		_start_frame = int(ceili(float(SHOTS[_from_shot][1]) * BAR * FPS))
		_end_frame = int(ceili(float(SHOTS[_to_shot][2]) * BAR * FPS))
		_frame = _start_frame
		_t = float(_frame) / FPS
		_preroll_left = _preroll_total
		if _telemetry_path != "":
			_telemetry_file = FileAccess.open(_telemetry_path, FileAccess.WRITE)
	else:
		_from_shot = 0
		_to_shot = SHOTS.size() - 1
		_frame = 0
		_t = 0.0

	_world_holder = Node3D.new()
	_world_holder.name = "WorldHolder"
	add_child(_world_holder)

	_cam_rig = CamRig.new()
	_cam_rig.name = "CamRig"
	add_child(_cam_rig)

	_overlay = Overlay.new()
	_overlay.name = "Overlay"
	_overlay.show_skip_hint = not _render_mode
	add_child(_overlay)

	_load_baked_runs()
	_load_ghost_tracks()
	_setup_live_music()

	# Enter initial shot immediately so even pre-roll frame 0 has the live world loaded!
	_enter_shot(_from_shot)
	if _preroll_left > 0:
		_step_preroll(1.0 / FPS)


func _unhandled_input(event: InputEvent) -> void:
	if _render_mode or _done:
		return
	var skip := false
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode in [KEY_ESCAPE, KEY_SPACE, KEY_ENTER, KEY_KP_ENTER]:
			skip = true
	elif event is InputEventJoypadButton and event.pressed:
		if event.button_index in [JOY_BUTTON_A, JOY_BUTTON_B, JOY_BUTTON_START]:
			skip = true
	if skip:
		get_viewport().set_input_as_handled()
		_finish(true)


func _finish(skipped: bool) -> void:
	if _done:
		return
	_done = true
	if _telemetry_file:
		_telemetry_file.flush()
		_telemetry_file.close()
		_telemetry_file = null
	for p in _stems:
		if is_instance_valid(p):
			p.stop()
	finished.emit(skipped)
	if _render_mode:
		print("CINEMATIC DONE frames=%d t=%.2fs" % [_frame, _t])
		get_tree().quit(0)
	elif next_scene != "":
		get_tree().change_scene_to_file(next_scene)
	else:
		get_tree().quit(0)


# ---- Main Deterministic Timeline Loop -----------------------------------------------------------

func _process(dt: float) -> void:
	if _done:
		return
	var step_dt := (1.0 / FPS) if _render_mode else minf(dt, 1.0 / 30.0)

	# Pre-roll frames: warm world, shaders, BodyRig, Viewmodel, and look-ahead camera smoothly
	# BEFORE real Frame 0 of the act (ffmpeg trims exact _preroll_total frames!).
	if _render_mode and _preroll_left > 0:
		_step_preroll(step_dt)
		_preroll_left -= 1
		if _preroll_left == 0:
			# Snap cleanly onto exact start of first real frame next tick (no duplicate step)
			pass
		return

	_t = float(_frame) / FPS if _render_mode else (_t + step_dt)
	_frame += 1

	if (_render_mode and _frame > _end_frame) or (not _render_mode and _t >= float(SHOTS[_to_shot][2]) * BAR):
		if _to_shot == SHOTS.size() - 1:
			_overlay.fade_alpha = 1.0
			_overlay.refresh()
		_finish(false)
		return

	var want_idx := _find_shot(_t)
	if want_idx != _shot_idx:
		_enter_shot(want_idx)

	_shot_local_t = maxf(_t - _shot_t0, 0.0)
	var dur := maxf(_shot_t1 - _shot_t0, 0.001)
	var u := clampf(_shot_local_t / dur, 0.0, 1.0)

	_enforce_no_hud()
	_step_shot_sim(step_dt)
	_update_shot_camera(u, step_dt)
	_update_shot_overlay(_shot_local_t, dur)
	_update_live_music(_t)
	_overlay.refresh()

	if _telemetry_file:
		_log_telemetry_frame()


func _step_preroll(step_dt: float) -> void:
	_enforce_no_hud()
	var back_s := float(_preroll_left) * step_dt
	if TRACK_MAP.has(_shot_id):
		var spec: Array = TRACK_MAP[_shot_id]
		var tname := String(spec[0])
		var tau0 := float(spec[1])
		var tau := maxf(tau0 - back_s, 0.0)
		_apply_track_sample(tname, tau, false)
	elif _shot_id in ["10_mode_1v1", "11_mode_coop"]:
		_step_ghosts(0.0)
	_update_shot_camera(0.0, step_dt)
	_update_shot_overlay(0.0, maxf(_shot_t1 - _shot_t0, 0.001))
	_overlay.refresh()


func _enforce_no_hud() -> void:
	if _level and is_instance_valid(_level):
		if _level.hud and _level.hud.visible: _level.hud.visible = false
		if _level.tutorial and _level.tutorial.visible: _level.tutorial.visible = false
		if _level.menu and _level.menu.visible: _level.menu.visible = false
	if _endless and is_instance_valid(_endless) and _endless.get("hud"):
		(_endless.get("hud") as CanvasItem).visible = false
	if _render_mode and Input.mouse_mode != Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _find_shot(t: float) -> int:
	var lo := _from_shot if _render_mode else 0
	var hi := _to_shot if _render_mode else (SHOTS.size() - 1)
	for i in range(lo, hi + 1):
		if t < float(SHOTS[i][2]) * BAR:
			return i
	return hi


# ---- Shot Staging (Zero Black Settle Frames!) ---------------------------------------------------

func _enter_shot(idx: int) -> void:
	var prev_id := _shot_id
	_shot_idx = idx
	var def: Array = SHOTS[idx]
	_shot_id = String(def[0])
	_shot_t0 = float(def[1]) * BAR
	_shot_t1 = float(def[2]) * BAR
	_shot_local_t = 0.0
	_overlay.clear_kinetic()
	_overlay.wipe_active = false

	if _render_mode:
		print("SHOT %s  t=%.2f..%.2fs  frame=%d" % [_shot_id, _shot_t0, _shot_t1, _frame])

	_clear_ghosts()
	_prev_track_name = ""
	_prev_track_tau = -1.0

	match _shot_id:
		"01_cold_open":
			_ensure_world("city_8148_noir")
			_apply_dusk_grade(0.38)
			Dims.reset(0)
			_park_player(Vector3(470.3, 10.05, 300.5), PI, 0)
			_cam_rig.use_cinematic(true, 58.0)

		"02_r1_chase_opening":
			_ensure_world("route1")
			_apply_blue_hour_grade()
			_apply_track_sample("route1", float(TRACK_MAP[_shot_id][1]), true)
			_cam_rig.use_cinematic(true, 62.0)

		"03_r1_fp_wallrun":
			_ensure_world("route1")
			_apply_blue_hour_grade()
			# Exact continuous 0.00 s handoff from 02 into First Person on the wall-run jump!
			var snap_dim := (prev_id != "02_r1_chase_opening")
			_apply_track_sample("route1", float(TRACK_MAP[_shot_id][1]), snap_dim)
			_level.player.pitch = deg_to_rad(-14.5)
			if _level.player.camera:
				_level.player.camera.rotation = Vector3(_level.player.pitch, 0.0, _level.player._roll)
				_level.player.camera.reset_physics_interpolation()
			if _level.viewmodel and _level.viewmodel.vm_camera():
				_level.viewmodel.vm_camera().fov = 78.0
				_level.viewmodel.vm_camera().position = Vector3(0.0, -0.11, 0.06)
				_level.viewmodel.vm_camera().rotation_degrees = Vector3(-9.0, 0.0, 0.0)
			_cam_rig.use_first_person(86.0)

		"04_r1_fp_slide_shift":
			_ensure_world("route1")
			_apply_blue_hour_grade()
			_apply_track_sample("route1", float(TRACK_MAP[_shot_id][1]), true)
			_level.player.pitch = deg_to_rad(-14.5)
			if _level.player.camera:
				_level.player.camera.rotation = Vector3(_level.player.pitch, 0.0, _level.player._roll)
				_level.player.camera.reset_physics_interpolation()
			if _level.viewmodel and _level.viewmodel.vm_camera():
				_level.viewmodel.vm_camera().fov = 78.0
				_level.viewmodel.vm_camera().position = Vector3(0.0, -0.11, 0.06)
				_level.viewmodel.vm_camera().rotation_degrees = Vector3(-9.0, 0.0, 0.0)
			_cam_rig.use_first_person(86.0)

		"05_gears_bridge":
			_ensure_world("gauntlet")
			_apply_gauntlet_slate_grade()
			_apply_track_sample("gauntlet", float(TRACK_MAP[_shot_id][1]), true)
			_cam_rig.use_cinematic(true, 62.0)

		"06_gears_speed":
			_ensure_world("gauntlet")
			_apply_gauntlet_slate_grade()
			_apply_track_sample("gauntlet", float(TRACK_MAP[_shot_id][1]), true)
			_cam_rig.use_cinematic(true, 66.0)

		"07_r1_chase_rush":
			_ensure_world("route1")
			_apply_blue_hour_grade()
			_apply_track_sample("route1", float(TRACK_MAP[_shot_id][1]), true)
			_cam_rig.use_cinematic(true, 66.0)

		"08a_dusk_rise":
			_ensure_world("city_8148_noir")
			_apply_dusk_grade(1.0)
			_park_player(Vector3(461.0, 11.5, 150.0), 0.0, 0)
			_cam_rig.use_cinematic(false, 58.0)

		"08b_dusk_sweep":
			_ensure_world("city_8148_noir")
			_apply_dusk_grade(1.0)
			_cam_rig.use_cinematic(false, 56.0)

		"09_mode_endless":
			_ensure_world("endless")
			_apply_blue_hour_grade(0.78)
			_apply_track_sample("endless", float(TRACK_MAP[_shot_id][1]), true)
			if _endless:
				_endless.call("_fill", true)
			_cam_rig.use_cinematic(true, 66.0)

		"10_mode_1v1":
			_ensure_world("city_8148_gear")
			_apply_blue_hour_grade(0.75)
			_park_player(Vector3(470.0, 10.0, 350.0), 0.0, 2)
			_setup_1v1_ghosts()
			_cam_rig.use_cinematic(false, 64.0)

		"11_mode_coop":
			_ensure_world("city_8148_noir")
			_apply_dusk_grade(0.45)
			_park_player(Vector3(470.0, 10.0, 250.0), 0.0, 2)
			_setup_coop_runners()
			_cam_rig.use_cinematic(false, 64.0)

		"12_logo_end":
			_cleanup_world()


# ---- Pre-Baked 120 Hz Track Playback ------------------------------------------------------------

func _load_baked_runs() -> void:
	var path := "res://scripts/cinematic/baked_runs.json"
	if not FileAccess.file_exists(path):
		push_error("Missing res://scripts/cinematic/baked_runs.json — run bake_runs.tscn first!")
		return
	var raw = JSON.parse_string(FileAccess.get_file_as_string(path))
	if raw is Dictionary:
		_baked_runs = raw


func _apply_track_sample(track_name: String, tau: float, reset_dim := false) -> void:
	if _level == null or _level.player == null or not _baked_runs.has(track_name):
		return
	var tr: Dictionary = _baked_runs[track_name]
	var px: Array = tr["px"]
	var py: Array = tr["py"]
	var pz: Array = tr["pz"]
	var vx: Array = tr["vx"]
	var vy: Array = tr["vy"]
	var vz: Array = tr["vz"]
	var yaw_a: Array = tr["yaw"]
	var st_a: Array = tr["st"]
	var dim_a: Array = tr["dim"]
	var fl_a: Array = tr["fl"]
	var wnx: Array = tr["wnx"]
	var wnz: Array = tr["wnz"]
	var wt_a: Array = tr["wt"]
	var flow_a: Array = tr["flow"]
	var bleed_a: Array = tr["bleed"]
	var ss_a: Array = tr["ss"]
	var ws_a: Array = tr["ws"]
	var n := px.size()
	if n == 0:
		return

	var fps := float(tr.get("fps", 120))
	var f := clampf(tau * fps, 0.0, float(n - 1))
	var i0 := mini(int(floor(f)), n - 1)
	var i1 := mini(i0 + 1, n - 1)
	var a := f - float(i0)

	var p := _level.player
	p.manual = true
	p.global_position = Vector3(
		lerpf(float(px[i0]), float(px[i1]), a),
		lerpf(float(py[i0]), float(py[i1]), a),
		lerpf(float(pz[i0]), float(pz[i1]), a)
	)
	p.velocity = Vector3(
		lerpf(float(vx[i0]), float(vx[i1]), a),
		lerpf(float(vy[i0]), float(vy[i1]), a),
		lerpf(float(vz[i0]), float(vz[i1]), a)
	)
	var yw := CamRig.smooth_track_yaw(tr, tau, 0.14) if _shot_id in ["03_r1_fp_wallrun", "04_r1_fp_slide_shift"] else lerp_angle(float(yaw_a[i0]), float(yaw_a[i1]), a)
	p.yaw = yw
	p.rotation.y = yw
	p.move_state = int(st_a[i0])
	var fl := int(fl_a[i0])
	p.on_floor = (fl & 1) != 0
	p.crouched = (fl & 2) != 0
	p.mantle_vault = (fl & 4) != 0
	p.wall_normal = Vector3(float(wnx[i0]), 0.0, float(wnz[i0]))
	if p.move_state == Player.Move.MANTLE:
		p.mantle_t = lerpf(float(wt_a[i0]), float(wt_a[i1]), a)
	else:
		p.wall_time = lerpf(float(wt_a[i0]), float(wt_a[i1]), a)
	p.flow = lerpf(float(flow_a[i0]), float(flow_a[i1]), a)
	p.slide_style = int(ss_a[i0])
	p.reset_physics_interpolation()

	var want_dim := int(dim_a[i0])
	Dims.state.bleed = lerpf(float(bleed_a[i0]), float(bleed_a[i1]), a)

	if reset_dim or _prev_track_name != track_name or _prev_track_tau < 0.0 or tau < _prev_track_tau:
		if Dims.dim() != want_dim or reset_dim:
			Dims.reset(want_dim)
			Dims.reset_to.emit(want_dim)
		# Prime wall_side in Viewmodel if entering mid-wallrun
		if p.move_state == Player.Move.WALLRUN:
			p.wall_started.emit(int(ws_a[i0]))
	else:
		# Emit real gameplay signals for every event between previous frame and now!
		var prev_i := clampi(int(floor(_prev_track_tau * fps)), 0, n - 1)
		for k in range(prev_i + 1, i0 + 1):
			var fk := int(fl_a[k])
			if (fk & 8) != 0:
				p.jumped.emit()
			if (fk & 16) != 0:
				p.landed.emit(6.5)
			if (fk & 32) != 0:
				p.slide_started.emit()
			if (fk & 64) != 0:
				p.wall_started.emit(int(ws_a[k]))
			if (fk & 128) != 0:
				var nd := int(dim_a[k])
				var od := maxi(nd - 1, 0)
				Dims.state.dim = nd
				Dims.shifted.emit(nd, od, DimState.Event.MANUAL_UP)
			elif (fk & 256) != 0:
				var nd := int(dim_a[k])
				var od := mini(nd + 1, Tuning.dim_count() - 1)
				Dims.state.dim = nd
				Dims.shifted.emit(nd, od, DimState.Event.MANUAL_DOWN)
		if Dims.dim() != want_dim:
			var od := Dims.dim()
			Dims.state.dim = want_dim
			Dims.shifted.emit(want_dim, od, DimState.Event.MANUAL_UP if want_dim > od else DimState.Event.MANUAL_DOWN)

	_prev_track_name = track_name
	_prev_track_tau = tau


func _step_shot_sim(dt: float) -> void:
	if TRACK_MAP.has(_shot_id):
		var spec: Array = TRACK_MAP[_shot_id]
		var tname := String(spec[0])
		var tau := float(spec[1]) + _shot_local_t
		_apply_track_sample(tname, tau, false)
		if tname == "endless" and _endless:
			_endless.call("_fill", false)

		# Smooth FP pitch keeping hands & watch steadily visible in 100% of FP frames!
		if _shot_id in ["03_r1_fp_wallrun", "04_r1_fp_slide_shift"] and _level and _level.player:
			var p := _level.player
			var target_deg := -15.0  # tilts Viewmodel rig +15 deg up -> both forearms + watch cleanly in view!
			if p.move_state == Player.Move.WALLRUN:
				target_deg = -14.5   # wall-run palm is camera-locked; staying at -14.5 prevents drop on wall-jump exit!
			elif p.move_state == Player.Move.SLIDE:
				target_deg = -12.0   # lead arm, watch & legs cleanly in frame during downhill slide
			elif _shot_id == "04_r1_fp_slide_shift" and _shot_local_t >= BAR - 0.15 and _shot_local_t <= BAR + 0.85:
				target_deg = -8.0    # watch bezel twist is camera-locked center-frame
			p.pitch = lerpf(p.pitch, deg_to_rad(target_deg), 1.0 - exp(-dt * 5.0))

	if _shot_id in ["10_mode_1v1", "11_mode_coop"] and not _ghost_nodes.is_empty():
		_step_ghosts(dt)


# ---- World Management & Cohesive Visual Grades --------------------------------------------------

func _ensure_world(key: String) -> bool:
	if _world_key == key and _level != null and is_instance_valid(_level):
		return false
	_cleanup_world()
	_world_key = key

	match key:
		"route1":
			_level = (load("res://levels/route1.tscn") as PackedScene).instantiate()
			_world_holder.add_child(_level)
			_upgrade_backdrop_to_lit(_level)
		"gauntlet":
			var mpath := "res://data/maps/gauntlet.json"
			var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(mpath))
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
			_level = MapBuilder.build(m)
			_level.map_path = ""
			_world_holder.add_child(_level)
		"city_8148_noir":
			var mpath := "res://data/maps/city_8148_noir.json"
			var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(mpath))
			_level = MapBuilder.build(m)
			_level.map_path = mpath
			_world_holder.add_child(_level)
		"city_8148_gear":
			var mpath := "res://data/maps/city_8148_gear.json"
			var m: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(mpath))
			_level = MapBuilder.build(m)
			_level.map_path = mpath
			_world_holder.add_child(_level)
		"endless":
			EndlessScene.seed = 7
			EndlessScene.redline = false
			EndlessScene.daily = false
			EndlessScene.headless = false
			_endless = EndlessScene.new()
			_world_holder.add_child(_endless)
			_level = _endless.get("level") as Level

	if _level:
		_sanitize_level(_level)
		_cam_rig.attach(_level)
	return true


func _upgrade_backdrop_to_lit(lvl: Level) -> void:
	for cb in lvl.find_children("*", "CityBackdrop", true, false):
		for mmi in cb.find_children("*", "MultiMeshInstance3D", true, false):
			var mat := ShaderMaterial.new()
			mat.shader = NoirBackdropShader
			mat.set_shader_parameter("detail_tex", preload("res://assets/textures/concrete_panels.png"))
			mat.set_shader_parameter("base", Color(0.08, 0.095, 0.14, 1.0))
			mat.set_shader_parameter("win_col", Color(1.0, 0.64, 0.30, 1.0))
			mat.set_shader_parameter("win_energy", 1.8)
			mat.set_shader_parameter("win_share", 0.20)
			mat.set_shader_parameter("floor_y", -28.0)
			(mmi as MultiMeshInstance3D).material_override = mat


func _cleanup_world() -> void:
	_clear_ghosts()
	_cam_rig.detach()
	if _endless and is_instance_valid(_endless):
		_endless.queue_free()
	elif _level and is_instance_valid(_level):
		_level.queue_free()
	_endless = null
	_level = null
	_world_key = ""


func _sanitize_level(lvl: Level) -> void:
	# Neutralize deferred _warm_gears() (which flashes all gears for 12 frames then teleports player
	# back to Spawn) and _on_died(); _setup_presentation() already ran during add_child()!
	lvl.headless = true
	lvl.player.manual = true
	lvl.player.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	var body := lvl.player.get_node_or_null("Body")
	if body:
		body.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	if lvl.viewmodel and lvl.viewmodel.vm_rig():
		lvl.viewmodel.vm_rig().physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	lvl.running = true
	lvl._timing = false
	lvl._intro_on = false
	if lvl.player.died.is_connected(Callable(lvl, "_on_died")):
		lvl.player.died.disconnect(Callable(lvl, "_on_died"))
	if lvl.hud: lvl.hud.visible = false
	if lvl.tutorial: lvl.tutorial.visible = false
	if lvl.menu:
		lvl.menu.visible = false
		if lvl.menu.has_method("_close"):
			lvl.menu.call("_close")
	if _endless and _endless.get("hud"):
		(_endless.get("hud") as CanvasItem).visible = false
	for c in lvl.get_children():
		var sc: Script = c.get_script()
		if sc and sc.resource_path.contains("gauntlet"):
			c.queue_free()
	for cl in lvl.find_children("*", "CanvasLayer", true, false):
		if cl != lvl.viewmodel:
			(cl as CanvasLayer).visible = false
	lvl._tips_done = lvl._tips.duplicate()
	_strip_3d_text(lvl)
	if _render_mode:
		for ap in lvl.find_children("*", "AudioStreamPlayer", true, false):
			(ap as AudioStreamPlayer).volume_db = -80.0
		for ap3 in lvl.find_children("*", "AudioStreamPlayer3D", true, false):
			(ap3 as AudioStreamPlayer3D).volume_db = -80.0


func _strip_3d_text(root_node: Node) -> void:
	for n in root_node.find_children("*", "Label3D", true, false):
		(n as Node3D).visible = false
	for n in root_node.find_children("*", "Node3D", true, false):
		var sc: Script = n.get_script()
		if sc and (sc.resource_path.contains("recall_notice") or sc.resource_path.contains("signage")):
			(n as Node3D).visible = false


func _set_look(look_name: String) -> void:
	if _level == null:
		return
	_level.world_look = look_name
	if _level.has_method("_apply_look"):
		_level.call("_apply_look")
	if _level.has_method("_apply_env") and _level.has_method("_env_for"):
		_level.call("_apply_env", _level.call("_env_for", Dims.dim()))


## Crisp blue-hour city lighting for route1 & endless (well-lit concrete, zero black void).
func _apply_blue_hour_grade(lift := 1.0) -> void:
	if _level == null:
		return
	_set_look("midnight")
	var sky: ShaderMaterial = _level.get("_sky_mat") as ShaderMaterial
	var env: Environment = _level.get("_env") as Environment
	var sun: DirectionalLight3D = _level.get("_sun") as DirectionalLight3D
	var post: ShaderMaterial = _level.get("_ink") as ShaderMaterial
	if sky:
		sky.set_shader_parameter("zenith", Color("#111b36").lerp(Color("#1d2c52"), lift))
		sky.set_shader_parameter("horizon", Color("#2a3c60").lerp(Color("#465d82"), lift))
		sky.set_shader_parameter("glow", Color("#7088ad").lerp(Color("#d8a484"), lift * 0.45))
		sky.set_shader_parameter("clouds", 0.30)
		sky.set_shader_parameter("city_glow", 0.72)
		sky.set_shader_parameter("city_col", Color("#ff9852"))
	if sun:
		sun.rotation_degrees = Vector3(-28.0, -34.0, 0.0)
		sun.light_color = Color("#d0dcf4")
		sun.light_energy = lerpf(0.62, 0.78, lift)
	if env:
		env.fog_light_color = Color("#243352")
		env.fog_density = 0.0022
		env.fog_sky_affect = 0.30
		env.ambient_light_color = Color("#7e94bc")
		env.ambient_light_energy = lerpf(0.28, 0.36, lift)
		env.tonemap_exposure = lerpf(0.86, 0.92, lift)
		env.glow_intensity = 0.72
		env.glow_bloom = 0.04
	if post:
		post.set_shader_parameter("ramp_lo", 0.0)
		post.set_shader_parameter("ramp_hi", 1.24)
		post.set_shader_parameter("ramp_gamma", 1.32)
		post.set_shader_parameter("dark_grey", 0.28)
		post.set_shader_parameter("grade_mix", 0.72)
		post.set_shader_parameter("tint_shadow", Color("#182544"))
		post.set_shader_parameter("tint_shadow_amt", 0.30)
		post.set_shader_parameter("tint_high", Color("#eef2fa"))
		post.set_shader_parameter("tint_high_amt", 0.10)
		post.set_shader_parameter("halation", 0.40)


## Cohesive blue-hour architectural slate grade for Gauntlet Wing 2 so the Gears beat sits
## naturally with the rest of the film (zero blinding white flash!) while yellow & purple bridges POP!
func _apply_gauntlet_slate_grade() -> void:
	if _level == null:
		return
	_set_look("midnight")
	var env: Environment = _level.get("_env") as Environment
	var sun: DirectionalLight3D = _level.get("_sun") as DirectionalLight3D
	var post: ShaderMaterial = _level.get("_ink") as ShaderMaterial
	if sun:
		sun.rotation_degrees = Vector3(-36.0, -52.0, 0.0)
		sun.light_color = Color("#c0d2f0")
		sun.light_energy = 0.64
	if env:
		env.fog_light_color = Color("#1e2a44")
		env.fog_density = 0.0032
		env.ambient_light_color = Color("#758cb4")
		env.ambient_light_energy = 0.38
		env.tonemap_exposure = 0.84
		env.glow_intensity = 0.78
		env.glow_bloom = 0.05
	if post:
		post.set_shader_parameter("ramp_lo", 0.0)
		post.set_shader_parameter("ramp_hi", 1.22)
		post.set_shader_parameter("ramp_gamma", 1.28)
		post.set_shader_parameter("dark_grey", 0.26)
		post.set_shader_parameter("grade_mix", 0.74)
		post.set_shader_parameter("tint_shadow", Color("#14203c"))
		post.set_shader_parameter("tint_shadow_amt", 0.40)
		post.set_shader_parameter("tint_high", Color("#d4e0f4"))
		post.set_shader_parameter("tint_high_amt", 0.14)
		post.set_shader_parameter("halation", 0.45)


func _apply_dusk_grade(strength := 1.0) -> void:
	if _level == null:
		return
	_set_look("midnight")
	var sky: ShaderMaterial = _level.get("_sky_mat") as ShaderMaterial
	var env: Environment = _level.get("_env") as Environment
	var sun: DirectionalLight3D = _level.get("_sun") as DirectionalLight3D
	var post: ShaderMaterial = _level.get("_ink") as ShaderMaterial
	if sky:
		sky.set_shader_parameter("zenith", Color("#162040").lerp(Color("#121738"), strength))
		sky.set_shader_parameter("horizon", Color("#4e4260").lerp(Color("#d86442"), strength))
		sky.set_shader_parameter("glow", Color("#d89a74").lerp(Color("#ffbc6e"), strength))
		sky.set_shader_parameter("clouds", lerpf(0.28, 0.46, strength))
		sky.set_shader_parameter("city_glow", lerpf(0.75, 0.95, strength))
		sky.set_shader_parameter("city_col", Color("#ff8a48"))
	if sun:
		sun.rotation_degrees = Vector3(lerpf(-26.0, -11.0, strength), lerpf(-42.0, 142.0, strength), 0.0)
		sun.light_color = Color("#cad6f0").lerp(Color("#ffaa62"), strength)
		sun.light_energy = lerpf(0.85, 1.28, strength)
	if env:
		env.fog_light_color = Color("#283456").lerp(Color("#4c2d3e"), strength)
		env.fog_density = lerpf(0.0032, 0.0024, strength)
		env.fog_height = -18.0
		env.fog_height_density = 0.016
		env.fog_sky_affect = lerpf(0.32, 0.18, strength)
		env.ambient_light_color = Color("#8fa2c8").lerp(Color("#a48292"), strength)
		env.ambient_light_energy = lerpf(0.36, 0.38, strength)
		env.tonemap_exposure = lerpf(1.02, 1.06, strength)
		env.glow_intensity = 0.85
		env.glow_bloom = 0.06
		env.glow_hdr_threshold = 0.85
	if post:
		post.set_shader_parameter("tint_shadow", Color("#141e3e"))
		post.set_shader_parameter("tint_shadow_amt", 0.45)
		post.set_shader_parameter("tint_high", Color("#ffbe78"))
		post.set_shader_parameter("tint_high_amt", lerpf(0.26, 0.38, strength))
		post.set_shader_parameter("halation", 0.62)


func _park_player(pos: Vector3, yaw: float, dim: int) -> void:
	if _level == null or _level.player == null:
		return
	var p := _level.player
	p.manual = true
	Dims.reset(dim)
	p.reset_full(pos, yaw, dim)
	p.velocity = Vector3.ZERO
	p.pitch = 0.0
	p.reset_physics_interpolation()


# ---- Ghost Tracks & Replay-Style Trails (1v1 & Co-op) -------------------------------------------

func _load_ghost_tracks() -> void:
	var path := "res://scripts/cinematic/ghost_tracks.json"
	if not FileAccess.file_exists(path):
		return
	var raw = JSON.parse_string(FileAccess.get_file_as_string(path))
	if raw is Dictionary and raw.has("tracks"):
		for k in raw["tracks"]:
			_ghost_data[k] = GhostCodec.decode(String(raw["tracks"][k]))


func _clear_ghosts() -> void:
	for g in _ghost_nodes:
		if is_instance_valid(g): g.queue_free()
	for tr in _trail_nodes:
		if is_instance_valid(tr): tr.queue_free()
	_ghost_nodes.clear()
	_trail_nodes.clear()


func _spawn_ghost(col: Color, alpha := 0.92) -> GhostRunner:
	var fig := GhostRunner.new()
	fig.tint = col
	_level.add_child(fig)
	fig.set_tag("")
	if fig._label: fig._label.visible = false
	var gm: ShaderMaterial = fig.get("_mat")
	if gm:
		gm.set_shader_parameter("near_fade", 0.0)
		gm.set_shader_parameter("far_fade", 0.01)
		gm.set_shader_parameter("alpha", alpha)
	fig.want_visible = true
	fig._vis = 1.0
	_ghost_nodes.append(fig)
	return fig


func _spawn_trail(g: Dictionary, col: Color, width := 0.18) -> MeshInstance3D:
	var pos: PackedVector3Array = g.get("pos", PackedVector3Array())
	var step := int(g.get("step", GhostCodec.STEP))
	var v := PackedVector3Array()
	var uv := PackedVector2Array()
	var cols := PackedColorArray()
	var idx := PackedInt32Array()
	var lc := col.srgb_to_linear()
	for i in pos.size():
		var a := pos[maxi(i - 1, 0)]
		var b := pos[mini(i + 1, pos.size() - 1)]
		var d := Vector3(b.x - a.x, 0.0, b.z - a.z)
		var side := Vector3.RIGHT if d.length() < 0.001 else d.normalized().cross(Vector3.UP) * width
		var p := pos[i] + Vector3.UP * 0.08
		v.append(p - side); v.append(p + side)
		cols.append(lc); cols.append(lc)
		var tk := float(i * step)
		uv.append(Vector2(tk, 0.0)); uv.append(Vector2(tk, 1.0))
		if i > 0 and pos[i].distance_to(pos[i - 1]) < 8.0:
			var o := (i - 1) * 2
			idx.append_array(PackedInt32Array([o, o + 1, o + 2, o + 1, o + 3, o + 2]))
	var mi := MeshInstance3D.new()
	if idx.is_empty():
		return mi
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_COLOR] = cols
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	mi.mesh = m
	var sh := Shader.new()
	sh.code = """shader_type spatial;
render_mode unshaded, cull_disabled, blend_add, depth_draw_never;
uniform float now = 0.0;
uniform float window = 260.0;
void fragment() {
	float age = now - UV.x;
	if (age < 0.0 || age > window) discard;
	float k = pow(1.0 - age / window, 1.5);
	ALBEDO = COLOR.rgb * 1.45;
	ALPHA = k * 0.85;
}
"""
	var mat := ShaderMaterial.new()
	mat.shader = sh
	mi.material_override = mat
	_level.add_child(mi)
	_trail_nodes.append(mi)
	return mi


func _setup_1v1_ghosts() -> void:
	if not _ghost_data.has("r1") or not _ghost_data.has("r_safe"):
		return
	_ghost_tick = 1420.0
	_spawn_ghost(Color("#e6e4de"), 0.94)
	_spawn_ghost(Color("#7ee8dc"), 0.94)
	_spawn_trail(_ghost_data["r1"], Color("#e6e4de"), 0.18)
	_spawn_trail(_ghost_data["r_safe"], Color("#7ee8dc"), 0.18)
	Dims.reset(2)
	_step_ghosts(0.0)


func _setup_coop_runners() -> void:
	if not _ghost_data.has("r1"):
		return
	_ghost_tick = 1280.0
	_spawn_ghost(Color("#e6e4de"), 0.96)
	_spawn_ghost(Color("#ffd21f"), 0.92)
	_spawn_ghost(Color("#8f55ff"), 0.92)
	Dims.reset(2)
	_step_ghosts(0.0)


func _step_ghosts(dt: float) -> void:
	_ghost_tick += dt * 120.0
	if _shot_id == "10_mode_1v1" and _ghost_nodes.size() >= 2:
		var s0 := GhostCodec.sample(_ghost_data["r1"], _ghost_tick)
		var s1 := GhostCodec.sample(_ghost_data["r_safe"], _ghost_tick)
		_ghost_nodes[0].show_at(s0, _cam_rig.cam, maxf(dt, 0.001))
		_ghost_nodes[1].show_at(s1, _cam_rig.cam, maxf(dt, 0.001))
		if _ghost_nodes[0]._label: _ghost_nodes[0]._label.visible = false
		if _ghost_nodes[1]._label: _ghost_nodes[1]._label.visible = false
		for tr in _trail_nodes:
			(tr.material_override as ShaderMaterial).set_shader_parameter("now", _ghost_tick)
		if not s0.is_empty():
			var g := GhostCodec.gear_of(int(s0["state"]))
			if g != Dims.dim():
				Dims.reset(g)
	elif _shot_id == "11_mode_coop" and _ghost_nodes.size() >= 3:
		var g1: Dictionary = _ghost_data["r1"]
		var specs := [[_ghost_tick, 0.0], [_ghost_tick - 26.0, 0.90], [_ghost_tick - 54.0, -0.90]]
		for i in 3:
			var sm := GhostCodec.sample(g1, float(specs[i][0]))
			if not sm.is_empty():
				var yaw := float(sm["yaw"])
				var right := Vector3(cos(yaw), 0.0, -sin(yaw))
				sm["pos"] = (sm["pos"] as Vector3) + right * float(specs[i][1])
			_ghost_nodes[i].show_at(sm, _cam_rig.cam, maxf(dt, 0.001))
			if _ghost_nodes[i]._label: _ghost_nodes[i]._label.visible = false


# ---- Look-Ahead Smoothed Cameras per Shot -------------------------------------------------------

func _update_shot_camera(u: float, dt: float) -> void:
	match _shot_id:
		"01_cold_open":
			_cam_rig.apply_curve(u, [
				[0.0, Vector3(472.6, 12.1, 289.2)],
				[0.5, Vector3(471.9, 12.4, 291.6)],
				[1.0, Vector3(471.1, 12.7, 294.2)],
			], [
				[0.0, Vector3(469.5, 11.4, 314.0)],
				[0.5, Vector3(469.0, 11.8, 336.0)],
				[1.0, Vector3(468.0, 12.4, 360.0)],
			], lerpf(56.0, 62.0, u), 0.0, Vector3.INF, dt, 0.6, 8.0)

		"02_r1_chase_opening":
			# Continuous look-ahead chase on route1: smooth right->left glide above parapet & upper_roof
			# so the climb reads as one unbroken Steadicam move and run_wall (+X) never occludes!
			var tau := float(TRACK_MAP[_shot_id][1]) + _shot_local_t
			_cam_rig.apply_track_chase(_baked_runs["route1"], tau, u, dt, [
				[0.0, Vector3(2.1, 1.65, 3.8)],
				[0.45, Vector3(2.0, 1.65, 3.7)],
				[0.72, Vector3(0.3, 2.05, 4.0)],
				[1.0, Vector3(-1.4, 1.95, 3.8)],
			], 0.35, 1.15, [
				[0.0, 62.0], [0.5, 65.0], [1.0, 68.0],
			], lerpf(-1.0, 1.0, u), Vector3.FORWARD, 0.50, 1.15, 16.0)

		"03_r1_fp_wallrun", "04_r1_fp_slide_shift":
			pass  # Real FP camera driven natively by Player._process() (interpolation OFF)

		"05_gears_bridge":
			# Smooth level look-ahead chase inside Gauntlet Wing 2 approaching G1 Drift bridge
			var tau := float(TRACK_MAP[_shot_id][1]) + _shot_local_t
			_cam_rig.apply_track_chase(_baked_runs["gauntlet"], tau, u, dt, [
				[0.0, Vector3(1.55, 1.95, 4.0)],
				[0.5, Vector3(1.40, 1.85, 3.7)],
				[1.0, Vector3(1.10, 1.70, 3.5)],
			], 0.40, 0.95, [
				[0.0, 62.0], [0.5, 65.0], [1.0, 68.0],
			], 0.0, G_DIR, 0.42, 1.00, 14.0)

		"06_gears_speed":
			# Tight fast look-ahead chase inside Gauntlet Wing 2 accelerating toward G3 Rush bridge
			var tau := float(TRACK_MAP[_shot_id][1]) + _shot_local_t
			_cam_rig.apply_track_chase(_baked_runs["gauntlet"], tau, u, dt, [
				[0.0, Vector3(-1.55, 1.80, 3.6)],
				[0.5, Vector3(-1.25, 1.65, 3.3)],
				[1.0, Vector3(-0.85, 1.70, 3.5)],
			], 0.40, 0.95, [
				[0.0, 66.0], [0.5, 71.0], [1.0, 74.0],
			], lerpf(1.0, -1.0, u), G_DIR, 0.42, 1.00, 14.0)

		"07_r1_chase_rush":
			# High-speed smooth look-ahead low chase on route1: yellow Drift catwalk -> clean chasm leap -> Rush hill slide!
			var tau := float(TRACK_MAP[_shot_id][1]) + _shot_local_t
			_cam_rig.apply_track_chase(_baked_runs["route1"], tau, u, dt, [
				[0.0, Vector3(1.6, 1.85, 3.9)],
				[0.50, Vector3(1.3, 1.90, 4.0)],
				[1.0, Vector3(-1.2, 1.65, 3.8)],
			], 0.35, 1.05, [
				[0.0, 66.0], [0.5, 68.0], [1.0, 74.0],
			], lerpf(-0.8, 1.2, u), Vector3.FORWARD, 0.45, 1.15, 16.0)

		"08a_dusk_rise":
			_cam_rig.apply_curve(u, [
				[0.0, Vector3(434.0, 30.0, 232.0)],
				[0.5, Vector3(408.0, 41.0, 218.0)],
				[1.0, Vector3(382.0, 52.0, 206.0)],
			], [
				[0.0, Vector3(305.0, 26.0, 162.0)],
				[0.5, Vector3(265.0, 30.0, 142.0)],
				[1.0, Vector3(225.0, 34.0, 124.0)],
			], lerpf(56.0, 60.0, u), 0.0, Vector3.INF, dt, 0.8, 10.0)

		"08b_dusk_sweep":
			_cam_rig.apply_curve(u, [
				[0.0, Vector3(378.0, 54.0, 265.0)],
				[0.5, Vector3(358.0, 62.0, 222.0)],
				[1.0, Vector3(342.0, 68.0, 178.0)],
			], [
				[0.0, Vector3(260.0, 34.0, 175.0)],
				[0.5, Vector3(220.0, 38.0, 130.0)],
				[1.0, Vector3(190.0, 42.0, 95.0)],
			], lerpf(54.0, 60.0, u), 0.0, Vector3.INF, dt, 0.8, 10.0)

		"09_mode_endless":
			var tau := float(TRACK_MAP[_shot_id][1]) + _shot_local_t
			_cam_rig.apply_track_chase(_baked_runs["endless"], tau, u, dt, [
				[0.0, Vector3(0.55, 2.35, 4.7)],
				[0.5, Vector3(-0.35, 2.05, 4.3)],
				[1.0, Vector3(0.45, 2.45, 4.8)],
			], 0.40, 1.10, [
				[0.0, 66.0], [0.5, 70.0], [1.0, 68.0],
			], 0.0, Vector3.ZERO, 0.42, 1.20, 18.0)

		"10_mode_1v1":
			if _ghost_nodes.size() < 2 or not _ghost_data.has("r1") or not _ghost_data.has("r_safe"):
				return
			var pa_sm := CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick, 54.0)
			var pb_sm := CamRig.smooth_ghost_pos(_ghost_data["r_safe"], _ghost_tick, 54.0)
			var mid := (pa_sm + pb_sm) * 0.5
			var sep := clampf(pa_sm.distance_to(pb_sm), 1.0, 14.0)
			var fwd := CamRig.smooth_ghost_dir(_ghost_data["r1"], _ghost_tick, 72.0)
			var right := fwd.cross(Vector3.UP).normalized()
			var desired_pos := mid + right * lerpf(2.4, -1.6, u) + Vector3.UP * (lerpf(3.4, 6.2, u) + sep * 0.24) - fwd * (lerpf(6.2, 8.6, u) + sep * 0.32)
			var aim_sm := (CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick + 36.0, 48.0) + CamRig.smooth_ghost_pos(_ghost_data["r_safe"], _ghost_tick + 36.0, 48.0)) * 0.5
			var desired_aim := aim_sm + Vector3.UP * 1.1
			_cam_rig.apply_curve(0.0, [[0.0, desired_pos]], [[0.0, desired_aim]], lerpf(62.0, 66.0, u), 0.0, mid + Vector3.UP * 1.5, dt, 1.1, 16.0)

		"11_mode_coop":
			if _ghost_nodes.size() < 3 or not _ghost_data.has("r1"):
				return
			var p0_sm := CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick, 54.0)
			var p1_sm := CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick - 26.0, 54.0)
			var p2_sm := CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick - 54.0, 54.0)
			var mid := (p0_sm + p1_sm + p2_sm) / 3.0
			var fwd := CamRig.smooth_ghost_dir(_ghost_data["r1"], _ghost_tick, 66.0)
			var right := fwd.cross(Vector3.UP).normalized()
			var desired_pos := mid + right * lerpf(-3.6, 3.2, u) + Vector3.UP * lerpf(2.2, 2.8, u) - fwd * lerpf(6.0, 7.2, u)
			var desired_aim := CamRig.smooth_ghost_pos(_ghost_data["r1"], _ghost_tick + 24.0, 48.0) + Vector3.UP * 1.05
			_cam_rig.apply_curve(0.0, [[0.0, desired_pos]], [[0.0, desired_aim]], lerpf(62.0, 66.0, u), 0.0, mid + Vector3.UP * 1.4, dt, 1.1, 16.0)

		"12_logo_end":
			pass


# ---- Beat-Locked Kinetic Overlays & Deliberate Bezel-Ring Iris Wipes ----------------------------

func _update_shot_overlay(lt: float, dur: float) -> void:
	# ZERO black settle frames! Only deliberate ink fades at cold open, dusk breath, and logo end.
	var fade := 0.0
	if _shot_id == "01_cold_open" and lt < 0.75:
		fade = 1.0 - smoothstep(0.0, 0.75, lt)
	elif _shot_id == "07_r1_chase_rush" and lt > dur - 0.22:
		fade = smoothstep(dur - 0.22, dur, lt)
	elif _shot_id == "08a_dusk_rise" and lt < 0.30:
		fade = 1.0 - smoothstep(0.0, 0.30, lt)
	elif _shot_id == "11_mode_coop" and lt > dur - 0.40:
		fade = smoothstep(dur - 0.40, dur, lt)
	_overlay.fade_alpha = fade

	# Deliberate Bezel-Ring Iris Wipe across world transitions (04 -> 05 and 06 -> 07)!
	_overlay.wipe_active = false
	if _shot_id in ["04_r1_fp_slide_shift", "06_gears_speed"] and lt > dur - WIPE_DUR:
		_overlay.wipe_active = true
		_overlay.wipe_closing = true
		_overlay.wipe_prog = clampf((lt - (dur - WIPE_DUR)) / WIPE_DUR, 0.0, 1.0)
	elif _shot_id in ["05_gears_bridge", "07_r1_chase_rush"] and lt < WIPE_DUR:
		_overlay.wipe_active = true
		_overlay.wipe_closing = false
		_overlay.wipe_prog = clampf(lt / WIPE_DUR, 0.0, 1.0)

	_overlay.kinetic_local_t = lt
	_overlay.kinetic_dur = dur

	# Kinetic type ONLY for Gears beat, Modes, and Logo — ZERO VAULT/SLIDE/CLIMB labels!
	match _shot_id:
		"04_r1_fp_slide_shift":
			# Sweeping bezel dial ring starts on EXACT Bar 11 (lt = BAR = 1.37s, right on watch bezel twist!)
			if lt >= BAR - 0.02:
				_overlay.kinetic_mode = "shift_dial"
				_overlay.kinetic_local_t = maxf(lt - BAR, 0.0)
			else:
				_overlay.clear_kinetic()

		"05_gears_bridge":
			_overlay.kinetic_mode = "bridge_lock"
			_overlay.kinetic_band = 1
			_overlay.kinetic_shift_t = 0.783  # exact g1_shift frame (3.533 - 2.75 = 0.783s!)
			var active_cam := get_viewport().get_camera_3d()
			if active_cam and not active_cam.is_position_behind(G1_CENTER):
				_overlay.kinetic_screen_pos = active_cam.unproject_position(G1_CENTER)
			else:
				_overlay.kinetic_screen_pos = get_viewport().get_visible_rect().size * Vector2(0.5, 0.48)

		"06_gears_speed":
			_overlay.kinetic_mode = "speed_shift"
			_overlay.kinetic_shift_t = 1.5 * BAR  # exact Bar 17.5 (g3_shift = 12.15 - 10.09 = 2.06s!)
			_overlay.kinetic_hspeed = _level.player.hspeed if (_level and _level.player) else 15.0

		"09_mode_endless":
			_overlay.kinetic_mode = "mode_endless"

		"10_mode_1v1":
			_overlay.kinetic_mode = "mode_1v1"

		"11_mode_coop":
			_overlay.kinetic_mode = "mode_coop"

		"12_logo_end":
			_overlay.kinetic_mode = "logo"

		_:
			_overlay.clear_kinetic()


# ---- Per-Frame Verification Telemetry -----------------------------------------------------------

func _log_telemetry_frame() -> void:
	var is_fp := _shot_id in ["03_r1_fp_wallrun", "04_r1_fp_slide_shift"]
	var pos := Vector3.ZERO
	var vel := Vector3.ZERO
	var st := 0
	var dim := Dims.dim()

	if _shot_id in ["10_mode_1v1", "11_mode_coop"] and not _ghost_nodes.is_empty():
		pos = _ghost_nodes[0].global_position
		var gkey := "r1"
		if _ghost_data.has(gkey):
			var sm := GhostCodec.sample(_ghost_data[gkey], _ghost_tick)
			if sm.has("vel"):
				vel = sm["vel"]
	elif _level and _level.player:
		pos = _level.player.global_position
		vel = _level.player.velocity
		st = int(_level.player.move_state)

	var active_cam := get_viewport().get_camera_3d()
	var cam_p := active_cam.global_position if active_cam else Vector3.ZERO
	var cam_q := active_cam.global_transform.basis.orthonormalized().get_rotation_quaternion() if active_cam else Quaternion.IDENTITY
	var scr = null
	if active_cam and not is_fp and _shot_id not in ["12_logo_end", "08a_dusk_rise", "08b_dusk_sweep"]:
		var target_pt := pos + Vector3.UP * 1.0
		if not active_cam.is_position_behind(target_pt):
			var sp := active_cam.unproject_position(target_pt)
			scr = [snappedf(sp.x, 0.1), snappedf(sp.y, 0.1)]

	# Check FP viewmodel visibility by projecting left/right hand, wrist & watch into _vm_cam viewport!
	var vm_vis := false
	var vm_joints := 0
	if is_fp and _level and _level.viewmodel and _level.viewmodel.visible:
		var vm := _level.viewmodel
		var vcam: Camera3D = vm.vm_camera()
		if vcam:
			var vr := vcam.get_viewport().get_visible_rect().size
			var pts: Array[Node3D] = []
			if vm.arm_l and vm.arm_l.end: pts.append(vm.arm_l.end)
			if vm.arm_l and vm.arm_l.lower: pts.append(vm.arm_l.lower)
			if vm.arm_r and vm.arm_r.end: pts.append(vm.arm_r.end)
			if vm.arm_r and vm.arm_r.lower: pts.append(vm.arm_r.lower)
			if vm.get("_watch_root"): pts.append(vm.get("_watch_root") as Node3D)
			for nd in pts:
				if nd and is_instance_valid(nd) and nd.is_inside_tree():
					var wp := nd.global_position
					if not vcam.is_position_behind(wp):
						var pp := vcam.unproject_position(wp)
						if pp.x >= -20.0 and pp.x <= vr.x + 20.0 and pp.y >= -20.0 and pp.y <= vr.y + 40.0:
							vm_joints += 1
			vm_vis = vm_joints > 0

	var row := {
		"f": _frame - 1,
		"shot": _shot_id,
		"t": snappedf(_t, 0.0001),
		"pos": [snappedf(pos.x, 0.001), snappedf(pos.y, 0.001), snappedf(pos.z, 0.001)],
		"vel": [snappedf(vel.x, 0.01), snappedf(vel.y, 0.01), snappedf(vel.z, 0.01)],
		"hspeed": snappedf(Vector2(vel.x, vel.z).length(), 0.01),
		"spd3": snappedf(vel.length(), 0.01),
		"st": st,
		"dim": dim,
		"cam_p": [snappedf(cam_p.x, 0.001), snappedf(cam_p.y, 0.001), snappedf(cam_p.z, 0.001)],
		"cam_q": [snappedf(cam_q.x, 0.000001), snappedf(cam_q.y, 0.000001), snappedf(cam_q.z, 0.000001), snappedf(cam_q.w, 0.000001)],
		"scr": scr,
		"fp": is_fp,
		"vm_vis": vm_vis,
		"vm_joints": vm_joints,
	}
	_telemetry_file.store_line(JSON.stringify(row))


# ---- Live In-Game Liquid DnB Stem Playback (when used as skippable intro) -----------------------

func _setup_live_music() -> void:
	if _render_mode or DisplayServer.get_name() == "headless":
		return
	var paths := [
		"res://assets/music/liquid/menu_liquid.ogg",
		"res://assets/music/liquid/run_still.ogg",
		"res://assets/music/liquid/run_drift.ogg",
		"res://assets/music/liquid/run_rush.ogg",
		"res://assets/music/liquid/run_redline.ogg",
	]
	for p in paths:
		var ap := AudioStreamPlayer.new()
		ap.volume_db = -80.0
		if ResourceLoader.exists(p):
			var st := load(p) as AudioStreamOggVorbis
			if st:
				st.loop = true
				ap.stream = st
		add_child(ap)
		_stems.append(ap)


func _update_live_music(t: float) -> void:
	if _render_mode or _stems.is_empty():
		return
	if not _audio_started:
		_audio_started = true
		for ap in _stems:
			if ap.stream:
				ap.play(0.0)
	var b := t / BAR
	var g := [0.0, 0.0, 0.0, 0.0, 0.0]
	if b < 3.0:
		g[0] = clampf(t / 0.9, 0.0, 0.85)
	elif b < 11.0:
		g[0] = clampf(1.0 - (b - 3.0) / 0.8, 0.0, 0.85)
		g[1] = 0.90
	elif b < 17.5:
		g[1] = 0.90; g[2] = 0.96
	elif b < 24.0:
		g[1] = 0.90; g[2] = 0.96; g[3] = 0.88
	elif b < 31.0:
		g[0] = 0.72; g[1] = 0.58; g[3] = 0.52
	elif b < 32.0:
		g[1] = 0.92; g[2] = 0.94; g[3] = 0.88
	elif b < 44.0:
		g[1] = 0.92; g[2] = 0.94; g[3] = 0.88; g[4] = 0.95
	else:
		g[0] = 0.82 * clampf((TOTAL_SECS - t) / 2.0, 0.0, 1.0)
	for i in mini(g.size(), _stems.size()):
		_stems[i].volume_db = linear_to_db(maxf(float(g[i]), 0.0001))
