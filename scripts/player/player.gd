class_name Player
extends CharacterBody3D
## First-person controller with Quake/Source-style movement.
##
## The whole simulation runs in tick(input, dt), called once per physics tick (120 Hz).
## Live play feeds it from the mouse and keyboard; tests and replays feed it recorded input
## by setting input_source. Nothing in tick() reads Input or wall-clock time, so the same
## inputs always give the same result. All the camera feel (FOV, bob, roll, landing dip)
## lives in _process and never feeds back into the sim.

signal ticked(p: Player)
signal died(reason: String)
signal respawned
signal landed(impact: float)
signal jumped
signal slide_started
signal wall_started(side: int)  ## +1 wall on the right, -1 on the left, 0 climbing (facing it)
signal mantle_started(vault: bool, height: float)
signal bonked  ## slammed into something: flow halved
signal tech(name: String)  ## a movement-tech move landed: "perfect shift", "shift cancel", "phase slide"

enum Move { GROUND, AIR, SLIDE, WALLRUN, CLIMB, MANTLE }

const UNIT := 0.0254  ## one Quake/Source unit in metres; constants below are written in units

# --- Tuning, in Source units so they're comparable to Half-Life/CS numbers ---------------
@export var max_speed_u := 320.0  ## run speed (8.13 m/s)
@export var crouch_speed_u := 140.0
# --- Flow (owner: "the point of the game is to keep moving but the only way to gain speed seems
# to be ledges and walls"). Keep moving fast and your legs' top speed climbs; stop and it's gone.
@export var flow_bonus := 7.0       ## m/s added to run speed at full flow (8.1 -> 15.1: Still, Drift, into Rush)
@export var flow_build := 6.0       ## s of flat-out movement from no flow to full
@export var flow_drain := 0.8       ## s to lose it all once you've stopped or slowed right down
@export var flow_band_cap := false  ## flow can't take your run speed past your band (shift up to go faster)
@export var flow_cap_margin := 0.3  ## m/s under the band top the capped run speed stops (above the next band's min)
@export var flow_tech := 0.12       ## flow each landed move adds (wall-run, pop, vault, long jump...)
@export var flow_bonk := 3.5        ## m/s lost in one tick (hitting something) halves your flow
@export var ground_accel := 14.0  ## sv_accelerate (owner found 10 "too slippery")
@export var air_accel := 2.5  ## sv_airaccelerate. Low on purpose: air strafing steers, it is not a speed source (owner: Mirror's Edge / Titanfall feel)
@export var air_turn_rate := 2.6   ## rad/s your keys turn your flight in the air (owner: "more control in air"); speed kept
@export var air_brake := 5.0       ## m/s^2 holding against your flight slows it
@export var air_slow_control := 4.5  ## below this speed (a standing jump) keys move you directly, up to it
@export var air_cap_u := 30.0  ## Quake's air wishspeed cap; this is what makes air strafing work
@export var friction := 10.0  ## sv_friction (Source default 4). High on purpose: Mirror's Edge plants you, Source slides
@export var stop_speed_u := 200.0  ## sv_stopspeed
@export var gravity_u := 800.0  ## world gravity: slopes and slides use this (level speeds depend on it)
@export var air_gravity_scale := 1.15  ## airborne bodies fall harder than slopes pull (owner: "weightless")
@export var fall_gravity_mult := 1.35  ## and harder still on the way down: a quick rise, a heavy drop
@export var jump_speed_u := 305.0
@export var step_height_u := 18.0
# --- Slide ----------------------------------------------------------------------------
@export var slide_min_speed_u := 240.0
@export var slide_boost_u := 150.0  ## 3.8 m/s kick (owner 2026-11-20: "the slide rn is too weak and useless"; was 70)
@export var slide_friction := 0.25
@export var slide_steer_accel := 1.5
@export var slide_cooldown := 1.2
@export var slide_relock := 1.0  ## no new slide (crouch tap or landing) this soon after the last one started (owner: "slide is too spammy")
# --- Parkour (Mirror's Edge / Titanfall; owner: "No double jump") -------------------------
@export var wallrun_entry_boost := 1.2  ## m/s added along the wall when a run catches (capped under the band top)
@export var wallrun_catch_angle := 55.0  ## deg: approaches shallower than this run the wall (never climb or bounce)
@export var air_walljump_limit := 1  ## wall jumps (off a wall you were not running on) per airtime
@export var wallrun_settle := 0.15  ## s: a press this early in a wall-run is the run starting, not a jump off
@export var wallrun_min_speed := 5.0  ## m/s horizontal to start a wall-run
@export var wallrun_target := 11.0  ## wall-runs pull you toward the middle of Drift
@export var wallrun_accel := 6.0
@export var wallrun_decel := 1.5  ## when entering faster than the target
@export var wallrun_max_time := 1.6
@export var wallrun_gravity := 0.08  ## fraction of gravity at the start, grows over the run
@export var wallrun_start_up := 1.8  ## most lift a run can start with
@export var wallrun_min_lift := 1.0  ## least: every run starts with a small arc up
@export var walljump_out := 7.0
@export var walljump_up := 7.2  ## raised with the heavier air gravity so wall-to-wall still carries
@export var climb_speed := 5.2  ## vertical wall-run (facing the wall), at full run-up
@export var climb_time := 0.36
@export var climb_min_entry := 3.5  ## m/s into the wall needed to climb at all; standing jumps just bump it
@export var wallkick_out := 6.5
@export var wallkick_up := 5.6
@export var walljump_steer := 3.0
@export var walljump_aim := 0.65   ## how far a wall jump bends toward where you look (0 none, 1 fully)
@export var walljump_min_out := 0.7  ## however you aim, at least this share of the jump goes away from the wall  ## how much your move keys bend a wall-jump
@export var climb_min_wall := 2.05  ## a wall must reach this high (above feet) to climb it; stops stair risers counting
@export var mantle_reach := 2.1  ## highest ledge (above feet) you can pull up onto
@export var vault_max := 1.15  ## ledges up to this high are vaulted at speed from the ground
@export var mantle_time := 0.34
@export var vault_time := 0.24
# --- Forgiveness ----------------------------------------------------------------------
@export var coyote_time := 0.1
@export var jump_buffer_time := 0.12
# --- Body -----------------------------------------------------------------------------
@export var radius := 0.4
@export var stand_height := 1.8
@export var crouch_height := 1.0
@export var stand_eye := 1.62
@export var crouch_eye := 0.85
@export var kill_y := -40.0
# --- Physics model (owner: "movement should be physics based rather than rule based") ---
## "physics": ground, slide and air are forces on a unit mass (gravity, normal force, shoe
## grip, Coulomb friction, drag). "rules": the Source/Quake model (tag rules-v1).
@export var model := "physics"  ## owner: "default to physics lets flesh out the physics controller" (rules stays on F2)
static var default_model := ""  ## tests set this so every Player they make uses one model
@export var shoe_grip := 3.0  ## legs' max force as a multiple of the normal force (3 x g ~ 60 m/s^2)
# --- Turning (owner 2026-11-18: "turns can be done on a dime and don't feel necessarily good") ---
## "snap": your legs' full grip (~60 m/s^2) goes into pointing your velocity where you want, so
## a run turns almost instantly at any speed (the original feel; the generator is measured on it).
## "carve": ground turning is grip-limited, Mirror's Edge / Titanfall style. Velocity swings
## toward your wish at most carve_lat / speed rad/s (wide arcs fast, tight turns slow); asking
## for much more than you're turning brakes you (trade speed for a tighter line); a reversal at
## speed plants (as hard as letting go) and pivots; and above run speed your legs only gain speed
## at carve_high_accel, so whatever a turn cost takes time to win back. Below carve_free_speed it's
## snap. Air steering is capped at the same turn rate (carve_air) so a hop isn't a faster turn.
## Physics model only (F2's rules model is untouched). Slides and wall-runs are the same in both.
## Opt-in: BEZEL_TURN=carve[:tight|medium|loose], or F6 in a level.
@export var turn_model := "snap"
static var default_turn := ""  ## tests (and F6) set this so every Player they make uses one turn model
static var default_carve_preset := ""
@export var carve_preset := "medium"  ## tight / medium / loose (apply_carve_preset)
@export var carve_lat := 18.0         ## m/s^2 sideways grip while carving: turn radius = v^2 / carve_lat
@export var carve_free_speed := 4.0   ## m/s: below this you turn on a dime (snap)
@export var carve_full_speed := 6.5   ## m/s: grip blends from snap's down to carve_lat between these two
@export var carve_brake_from := 40.0  ## deg: once your wish is this far off your line, your legs brake too
@export var carve_brake := 10.0       ## m/s^2 of that braking at its strongest (just short of a pivot)
@export var pivot_angle := 120.0      ## deg: a wish further off your line than this is a reversal: plant
@export var carve_high_accel := 8.0   ## m/s^2 your legs gain speed with above run speed: lost speed costs time
@export var carve_air := true         ## air steering turns no tighter than a carve at that speed (no hop-turn cheat)
const CARVE_PRESETS := {
	"tight": {"carve_lat": 26.0, "carve_brake": 14.0, "carve_high_accel": 12.0},
	"medium": {"carve_lat": 18.0, "carve_brake": 10.0, "carve_high_accel": 8.0},
	"loose": {"carve_lat": 13.0, "carve_brake": 6.0, "carve_high_accel": 6.0},
}
@export var coast_friction := 0.07  ## shoe scuff while carrying more speed than you can run
@export var slide_mu := 0.05  ## (was 0.07) Coulomb friction coefficient of a slide
@export var slide_drag := 0.007  ## (was 0.010) quadratic drag while sliding (body low, skidding): sets slope terminal speeds
@export var air_drag := 0.0015
# --- Bezel tech (owner: "Need different types of movement tech") -------------------------
@export var perfect_shift_boost := 1.0  ## m/s for shifting yourself while bleeding (up) or collapsing (down)
@export var phase_pop := true         ## shifting while inside a block of the band you turn to pops you out on top
@export var phase_pop_reach := 3.2    ## m: deepest inside a block you can be and still pop out of it
@export var phase_pop_speed := 7.0    ## m/s upward out of a phase pop
@export var phase_pop_kick := 2.0     ## m/s along your run (capped under the band top)
@export var bezel_boost_margin := 0.8  ## Bezel boosts stop this far under your new band's top speed, so they never start a bleed
@export var phase_slide_boost := 1.2  ## m/s for a shift during a slide, once per slide
# --- Momentum tech -------------------------------------------------------------------------
@export var perfect_land_window := 0.06  ## s after touching down: no friction, and a jump here is a perfect landing
@export var perfect_land_boost := 0.0    ## m/s for a perfect landing, only while under your band's top speed
@export var slope_boost := 0.25           ## share of your fall speed a downhill landing turns into forward speed
@export var long_jump_boost := 2.5       ## m/s forward for jumping out of a slide
@export var long_jump_height := 0.95
@export var long_jump_keep := 1.12        ## landing from a long jump keeps at most this x your take-off speed: a distance move, not a speed source
@export var long_jump_min_slide := 0.25  ## a slide must have lasted this long for its long-jump kick
@export var slide_land_cost := 0.0      ## share of speed lost landing straight into a slide (0 since 2026-11-20: the landing slide kicks)
@export var crouch_scrub := 9.0          ## m/s^2: crouch-walking over run speed scrubs it off (it isn't a slide)
# --- Wall and air tech -------------------------------------------------------------------
@export var ledge_pop_speed := 8.6   ## m/s forward when you pop over a lip (climb or pull-up + jump): back to a run
@export var ledge_pop_hop := 3.4 
@export var ledge_pop_arm := 0.6     ## s a tap at a wall (in the air, up to 3 m away) waits for the lip
@export var ledge_pop_time := 0.15  ## a pop is over the lip this fast     ## m/s up as you come off the top: a pop, not a step
@export var ledge_pop_reach := 2.7   ## a lip this high above your feet can be popped (higher than a pull-up)
@export var dodge_speed := 5.5       ## m/s sideways for a jump with only a strafe key held
@export var dodge_cooldown := 0.4     ## and it's this much of a normal jump's height: flatter, longer    ## m/s for a shift during a slide, once per slide
# Physics wall moves: grip and momentum instead of scripted speeds.
@export var wall_grip_time := 2.2      ## a wall-run's grip fades to nothing over this long
@export var wall_lift := 0.985          ## at full grip the wall carries this much of your weight
@export var wall_drive := 4.0          ## m/s^2 your legs can add along the wall, up to run speed
@export var wall_mu := 1.4             ## m/s^2 of scuff along the wall above run speed
@export var climb_efficiency := 0.55   ## share of your run into the wall that turns into climb speed
@export var wall_bounce_min_speed := 4.0  ## m/s you need to jump off a wall you're moving at
@export var climb_hold_time := 0.16  ## hold space this long at a wall to climb; a quicker tap kicks off it instead
@export var climb_min_speed := 7.0  ## m/s up the wall when you hold jump, whatever your run-up
# Walls play as flat (owner: "make all surfaces play as flat so they can all be wallrun on and not
# cause annoying moments where u get stuck"): a wall-run reads the wall's plane with rays from your
# middle, so the seams, staggers, pilasters, sills and dressing on a facade don't end it, and a
# bump sticking out of a wall is run round instead of stopping you.
@export var wall_curve_min_radius := 1.5  ## m: a run follows a wall curving no tighter than this (round towers); a sharper turn is a bump and is ignored
@export var wall_gap_grace := 0.25  ## m: a run carries across a gap in its wall this long; past it the wall has ended
@export var wall_bump_max := 0.65  ## m: anything sticking out of the wall you're on (or hugging) less than this is stepped round, not stopped at (the cities' facade pilasters stand 0.4 and 0.6 m proud)
@export var climb_gravity := 0.75      ## fraction of gravity while your feet are running up the wall  ## quadratic air drag, per metre
@export var mouse_sensitivity := 0.0022  ## radians per pixel
const PAD_YAW := 3.4    ## rad/s at full right-stick deflection
const PAD_PITCH := 2.4

# --- Sim state (everything here is hashed) --------------------------------------------
var yaw := 0.0
var pitch := 0.0
var move_state: Move = Move.AIR
var on_floor := false
var crouched := false
var coyote := 0.0
var jump_buffer := 0.0
var air_walljumps := 0  ## wall bounces used this airtime (owner: "limit to one wall jump ... while mid air")
var pop_window := 0.0  ## a jump tapped in the air at a wall: pop the lip as soon as it is in reach
var slide_cd := 0.0
var slide_lock := 0.0
var lj_cap := 0.0       ## set by a long jump: the most horizontal speed its landing keeps (0 = none)
var prev_jump := false
var prev_crouch := false
var tick_count := 0
var checkpoint := {"pos": Vector3.ZERO, "yaw": 0.0, "dim": 0}
var deaths := 0
var wall_normal := Vector3.ZERO  ## the wall we're running or climbing on
var wall_time := 0.0
var last_wall_normal := Vector3.ZERO  ## can't wall-run this plane again until grounded
var wall_locked := false
var climb_used := false  ## one wall-climb per airtime
var climb_power := 1.0
var shift_cancel_used := false  ## a mid-air shift has already reset your wall moves this airtime
var phase_slide_used := false   ## this slide already got its phase-slide burst
var last_tech := ""
var since_land := 9.0
var coiled := false
var slide_earned := false  ## this slide was started on the ground with a crouch press (not landed into)
var slide_time := 0.0    ## crouched in the air: feet tucked up, head where it was
var dodge_cd := 0.0  ## time since you last touched down
var jump_held := 0.0       ## how long space has been held
var air_press := false     ## the current press started in the air and hasn't been used yet
var _jump_released := false
var _held_at_release := 0.0  ## 0.6..1 from how fast you hit the wall
var since_jump := 9.0
var mantle_from := Vector3.ZERO
var mantle_to := Vector3.ZERO
var mantle_t := 0.0
var mantle_dur := 0.4
var mantle_exit := Vector3.ZERO  ## velocity when the mantle finishes
var mantle_vault := false

## Callable() -> PlayerInput. Null means live input.
var input_source: Callable
## Tests set this and call tick() themselves, so no tick ever runs outside their control.
var manual := false
## Testing hook: plants a known bug so an oracle can prove it catches it.
## "nan", "no_cap", "no_crush", "no_respawn"
var plant := ""
## Set by the test harness for checks after each tick.
var last_event := DimState.Event.NONE
var last_event_speed := 0.0
var last_event_dim := 0  ## the dimension the event moved you into (before any death/respawn)
var last_shift_overlap := false  ## inside geometry right after a shift and still alive
var last_death_reason := ""
var last_input: PlayerInput

# --- Visual-only state ----------------------------------------------------------------
var camera: Camera3D
var _shape: CylinderShape3D
var _col: CollisionShape3D
var _probe_shape := CylinderShape3D.new()
var _look_acc := Vector2.ZERO  ## raw mouse radians not yet consumed by a tick
var _shift_pending := 0
var shift_block := false  ## out of shifts (limited shifts, scripts/modes/shift_limit.gd): your shifts don't go through
var _eye := 1.62
var _step_offset := 0.0
var _side_offset := Vector3.ZERO  ## presentation: the camera eases over a bump-out instead of jumping
var _wall_miss := 0.0  ## m run since the wall-run last found its wall
var _pull := Vector3.ZERO  ## the pull onto the wall the run added last tick (taken back out before it's re-read)
var bump_outs := 0  ## times a bump on a wall was stepped round (tests read it)
var _bumped := false  ## this tick's move was a bump-out (its contacts are the bump's, now passed)
var _dt := 1.0 / 120.0
var _land_dip := 0.0
var _land_vel := 0.0
var _bob_t := 0.0
var _bob_w := 0.0       ## 0..1: how much bob (fades in on the ground, out in the air)
var _step_n := 0        ## footfalls so far (render-side, for dust and step sounds)
var _slide_rumble := 0.0
## Render-side footfall (visual and audio only; not part of the sim).
signal stepped(speed: float)
var _roll := 0.0
## Carve mode only: how hard you're turning, -1..1 of carve_lat (+ left). Written by the sim, read
## only by the camera roll; not sim state (never read back by tick), so not hashed.
var carve_lean := 0.0
var _fov_kick := 0.0
var _shake := 0.0
## Which slide pose this slide uses (presentation only, not part of the sim or its hash):
## 0 left leg out, 1 right leg out, 2 both legs out, 3 on both knees. Never the same twice in
## a row (owner: "add some variance"). Picked from the tick count, so replays look the same.
var slide_style := 0

var flow := 0.0  ## 0..1, see the Flow exports
var last_flow_tech := 0  ## hash of the last move that fed flow (repeats give half)
## Opt-in (the gear demos, scripts/dims/gear_rules.gd): Callable(target_dim) -> bool, false jams
## the bezel like turning into geometry does. Unset everywhere else.
var shift_gate := Callable()
## A cap the level puts on your run speed (route 2's water: wading). INF = none.
var speed_limit := INF
var max_speed: float:
	get:
		var v := minf(max_speed_u * UNIT + flow * flow_bonus, speed_limit)
		if flow_band_cap:
			# Bands as gears: flow fills your band, never past it, so running alone can't
			# shift you; turning the bezel up is how you go faster (owner: "we're losing the shift").
			v = minf(v, maxf(max_speed_u * UNIT, Tuning.band_max(Dims.dim()) - flow_cap_margin))
		return v
var hspeed: float:
	get: return Vector2(velocity.x, velocity.z).length()


func _ready() -> void:
	if default_model != "":
		model = default_model
	if default_turn != "":
		turn_model = default_turn
	if default_carve_preset != "":
		carve_preset = default_carve_preset
	var env_turn := OS.get_environment("BEZEL_TURN")  # BEZEL_TURN=carve or carve:tight
	if env_turn != "" and default_turn == "":
		var parts := env_turn.split(":")
		turn_model = parts[0]
		if parts.size() > 1:
			carve_preset = parts[1]
	if turn_model == "carve":
		apply_carve_preset(carve_preset)
		# Extras off, to A/B them: BEZEL_TURN=carve:medium:noair (air steering as snap) and/or
		# :nopower (full grip to regain speed above run speed, as snap).
		var flags := env_turn.split(":")
		if flags.has("noair"):
			carve_air = false
		if flags.has("nopower"):
			carve_high_accel = shoe_grip * gravity_u * UNIT
	tech.connect(_flow_from_tech)  # emitted inside tick(), so deterministic
	collision_layer = 1 << 9  # layer 10: player
	collision_mask = Dims.mask_for(Dims.dim())
	floor_max_angle = deg_to_rad(46.0)
	floor_snap_length = 0.3
	floor_stop_on_slope = true
	floor_constant_speed = false
	floor_block_on_wall = false
	max_slides = 6
	safe_margin = 0.01

	_shape = CylinderShape3D.new()
	_shape.radius = radius
	_shape.height = stand_height
	_col = CollisionShape3D.new()
	_col.shape = _shape
	_col.position.y = stand_height * 0.5
	add_child(_col)
	_probe_shape.radius = radius - 0.04

	camera = Camera3D.new()
	camera.top_level = true
	camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	camera.fov = 90.0
	camera.near = 0.03
	camera.far = 600.0
	camera.cull_mask = 0xFFFFF & ~DimLayer.HIDDEN_RENDER_LAYER
	add_child(camera)
	camera.current = true

	yaw = rotation.y
	checkpoint = {"pos": global_position, "yaw": yaw, "dim": Dims.dim()}
	_eye = stand_eye


# ======================================================================================
# Live input
# ======================================================================================

func _unhandled_input(event: InputEvent) -> void:
	if input_source.is_valid():
		return
	if event is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		_look_acc += event.screen_relative * mouse_sensitivity
	elif event is InputEventMouseButton and event.pressed:
		if Input.mouse_mode != Input.MOUSE_MODE_CAPTURED:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		elif event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_shift_pending = 1
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_shift_pending = -1
	elif event.is_action_pressed("shift_up"):
		_shift_pending = 1
	elif event.is_action_pressed("shift_down"):
		_shift_pending = -1
	elif event is InputEventKey and event.pressed and event.physical_keycode == KEY_ESCAPE:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _live_input() -> PlayerInput:
	var i := PlayerInput.new()
	var mv := Input.get_vector("move_left", "move_right", "move_back", "move_forward")
	i.move_x = int(round(mv.x * PlayerInput.MOVE_Q))
	i.move_y = int(round(mv.y * PlayerInput.MOVE_Q))
	# Quantise the mouse, keep the remainder so no movement is lost.
	# The right stick (scripts/ui/pad.gd binds look_*): a turn rate, squared for fine aim near
	# centre, scaled by the look sensitivity and invert like the mouse.
	if InputMap.has_action("look_left"):
		var st := Input.get_vector("look_left", "look_right", "look_up", "look_down")
		if st.length() > 0.0:
			var sens := 1.0
			var flip := 1.0
			var cfg := get_node_or_null(^"/root/Settings")
			if cfg:
				sens = float(cfg.call("get_value", "controls/sensitivity"))
				flip = -1.0 if bool(cfg.call("get_value", "controls/invert_y")) else 1.0
			st *= st.length()
			_look_acc += Vector2(st.x * PAD_YAW, st.y * PAD_PITCH * flip) * sens / Engine.physics_ticks_per_second
	i.look_yaw = int(_look_acc.x * PlayerInput.LOOK_Q)
	i.look_pitch = int(_look_acc.y * PlayerInput.LOOK_Q)
	_look_acc -= Vector2(i.look_yaw, i.look_pitch) / PlayerInput.LOOK_Q
	i.jump = Input.is_action_pressed("jump")
	i.crouch = Input.is_action_pressed("crouch")
	i.shift = 0 if shift_block else _shift_pending
	_shift_pending = 0
	return i


func _physics_process(dt: float) -> void:
	if manual:
		return
	var inp: PlayerInput = input_source.call() if input_source.is_valid() else _live_input()
	if inp == null:
		return
	tick(inp, dt)


# ======================================================================================
# The simulation
# ======================================================================================

func tick(inp: PlayerInput, dt: float) -> void:
	tick_count += 1
	_dt = dt
	last_input = inp
	last_event = DimState.Event.NONE
	last_tech = ""

	# Look.
	yaw -= inp.look_yaw / PlayerInput.LOOK_Q
	pitch = clampf(pitch - inp.look_pitch / PlayerInput.LOOK_Q, -1.55, 1.55)
	rotation = Vector3(0, yaw, 0)

	# Timers and edges.
	var jump_pressed := inp.jump and not prev_jump
	var crouch_pressed := inp.crouch and not prev_crouch
	_jump_released = prev_jump and not inp.jump
	_held_at_release = jump_held if _jump_released else 0.0
	jump_held = jump_held + dt if inp.jump else 0.0
	if jump_pressed:
		air_press = not on_floor and coyote <= 0.0
		if air_press and _wall_within(Basis(Vector3.UP, yaw) * Vector3.FORWARD, 3.0):
			pop_window = ledge_pop_arm  # owner: the mantle was eating early ledge-pop taps
	pop_window = maxf(pop_window - dt, 0.0) if not jump_pressed else pop_window
	if on_floor:
		pop_window = 0.0
	prev_jump = inp.jump
	prev_crouch = inp.crouch
	if jump_pressed:
		jump_buffer = jump_buffer_time
	elif move_state != Move.MANTLE and move_state != Move.CLIMB:  # a press mid-climb/mantle waits for the top
		jump_buffer = maxf(jump_buffer - dt, 0.0)
	coyote = coyote_time if on_floor else maxf(coyote - dt, 0.0)
	slide_cd = maxf(slide_cd - dt, 0.0)
	slide_lock = maxf(slide_lock - dt, 0.0)
	dodge_cd = maxf(dodge_cd - dt, 0.0)

	var mv := inp.move()
	var wishdir := (Basis(Vector3.UP, yaw) * Vector3(mv.x, 0, -mv.y))
	var wishlen := minf(wishdir.length(), 1.0)
	if wishlen > 0.0001:
		wishdir = wishdir.normalized()

	_update_crouch(inp.crouch, crouch_pressed)
	var g := gravity_u * UNIT
	var wishspeed := wishlen * (crouch_speed_u * UNIT if crouched and move_state != Move.SLIDE else max_speed)

	since_jump += dt
	since_land += dt
	slide_time = slide_time + dt if move_state == Move.SLIDE else 0.0

	var h0 := hspeed
	if move_state == Move.MANTLE:
		_tick_mantle(inp, mv, dt)
	else:
		_tick_move(inp, wishdir, wishspeed, mv, g, dt)
	_tick_flow(mv, h0, dt)

	_tick_dims(inp, dt)

	if global_position.y < kill_y and plant != "no_respawn":
		die("fell")
	if plant == "nan" and tick_count == 10:
		velocity.x = NAN  # planted at the end of the tick so only the oracle sees it

	ticked.emit(self)


func _tick_move(inp: PlayerInput, wishdir: Vector3, wishspeed: float, mv: Vector2, g: float, dt: float) -> void:
	var fwd := Basis(Vector3.UP, yaw) * Vector3.FORWARD

	# Jumps. From the ground (or coyote time / a slide), off a wall-run, or kicking off a
	# wall-climb. There is no jump in open air: no double jump.
	var did_jump := false
	if jump_buffer > 0.0 and move_state == Move.WALLRUN and wall_time < wallrun_settle:
		jump_buffer = 0.0  # owner: "wall jumping instead by accident": pressed as you hit the wall
	if jump_buffer > 0.0:
		if move_state == Move.WALLRUN:
			# Owner: "the wall jump feels uncontrollable". Off a run it's the same jump as off any
			# wall: your speed, pointed where you look (at least walljump_min_out away from it).
			var hv := Vector3(velocity.x, 0, velocity.z)
			var n := wall_normal
			_leave_wall()
			_launch_off_wall(n, fwd, maxf(hv.length(), walljump_out))
			did_jump = true
		elif move_state == Move.CLIMB and fwd.dot(wall_normal) < 0.2 and mv.y > -0.3 \
				and _try_mantle(fwd, 0.3, ledge_pop_reach, true, fwd * ledge_pop_speed):
			# Ledge pop: a lip within reach while climbing: vault over it at speed instead of
			# kicking off or pulling up slowly.
			_make_pop()
			did_jump = true
		elif move_state == Move.AIR and not air_press_blocked() and _try_mantle(fwd, 0.3, ledge_pop_reach, true, velocity):
			# Ledge pop from a jump: tap jump at a lip in reach, no climb needed.
			_make_pop()
			did_jump = true
		elif move_state == Move.CLIMB and fwd.dot(wall_normal) < 0.2 and mv.y > -0.3:
			pass  # facing the wall with no lip yet: the press waits (frozen buffer) and pops at the top
		elif move_state == Move.CLIMB:
			# Kick straight back off the wall, or toward where you look once you've turned away
			# from it (Mirror's Edge turn-off).
			var kick := fwd if fwd.dot(wall_normal) > 0.2 else wall_normal
			velocity = kick * wallkick_out + Vector3.UP * wallkick_up
			_leave_wall()
			did_jump = true
		elif _wall_bounce(fwd, mv):
			did_jump = true
		elif on_floor and dodge_cd <= 0.0 and absf(mv.x) > 0.9 and absf(mv.y) < 0.3 and move_state != Move.SLIDE \
				and since_land > perfect_land_window and not _ceiling_blocked():
			# (Not on the landing frame of a hop: hop chains with A/D held stay hop chains.)
			# Side dodge: jump with only a strafe key: a low sideways hop. It redirects what you
			# carry forward rather than adding to it.
			var hv := Vector3(velocity.x, 0, velocity.z)
			var side := Basis(Vector3.UP, yaw) * Vector3(signf(mv.x), 0, 0)
			var keep_fwd := maxf(hv.dot(fwd), 0.0) * 0.6
			var out := fwd * keep_fwd + side * dodge_speed
			out = out.normalized() * minf(out.length(), maxf(hv.length(), dodge_speed))
			velocity = out + Vector3.UP * jump_speed_u * UNIT * 0.6
			dodge_cd = dodge_cooldown
			on_floor = false
			move_state = Move.AIR
			did_jump = true
			last_tech = "dodge"
			tech.emit(last_tech)
		elif (on_floor or coyote > 0.0) and not _ceiling_blocked():
			# Push off the ground on the takeoff tick (no friction), so hopping from a
			# standstill still gets you moving. Above run speed this adds nothing, so
			# bunny hops don't gain from it.
			if on_floor and move_state != Move.SLIDE and (turn_model == "snap" or hspeed <= carve_free_speed):
				# (Carve: only from slow. At speed your velocity lags the view, and this would
				# kick you sideways: a hop-turn that's faster than carving and a speed source.)
				_accelerate(wishdir, wishspeed, ground_accel, dt)  # a push-off only adds, never brakes
			velocity.y = jump_speed_u * UNIT
			var run_dir := Vector3(velocity.x, 0, velocity.z)
			run_dir = run_dir.normalized() if run_dir.length() > 0.1 else fwd
			if move_state == Move.SLIDE and slide_earned and slide_time >= long_jump_min_slide:
				# Slide long-jump: flatter and longer. Only from a slide you started on the ground
				# and held a moment (not one you landed into): holding crouch and hopping isn't it.
				velocity.y *= long_jump_height
				lj_cap = Vector2(velocity.x, velocity.z).length() * long_jump_keep
				velocity += run_dir * long_jump_boost
				last_tech = "long jump"
				tech.emit(last_tech)
			elif since_land <= perfect_land_window and since_jump > 0.2 and not crouched:
				# Perfect landing: jumped right as you touched down, so nothing was lost; a small
				# kick on top, but only up to your band's top speed (shift up to go further).
				if hspeed < Tuning.band_max(Dims.dim()):
					velocity += run_dir * perfect_land_boost
				last_tech = "perfect landing"
				tech.emit(last_tech)
			on_floor = false
			did_jump = true
			if move_state == Move.SLIDE or move_state == Move.GROUND:
				move_state = Move.AIR
		if did_jump:
			jump_buffer = 0.0
			coyote = 0.0
			since_jump = 0.0
			air_press = false
			jumped.emit()
		if move_state == Move.MANTLE:
			return  # a ledge pop started a mantle: it owns the body from now (was overwritten below)


	if not did_jump and pop_window > 0.0 and move_state == Move.AIR \
			and _try_mantle(fwd, 0.3, ledge_pop_reach, true, velocity):
		_make_pop()  # the tap you made on the way in
		return

	match move_state:
		Move.WALLRUN:
			_wallrun_velocity(inp, mv, wishdir, g, dt)
		Move.CLIMB:
			wall_time += dt
			if model == "physics":
				# Your run-up became upward speed on contact; now gravity (partly carried by
				# your feet on the wall) eats it. The climb ends when you stop rising.
				var vy := velocity.y - g * climb_gravity * dt
				var gap_pull := 0.6 if get_slide_collision_count() > 0 else 2.5  # close the gap to the wall
				velocity = -wall_normal * gap_pull + Vector3.UP * vy
				if vy <= 0.4 or mv.y < -0.3 or inp.crouch:  # letting go of jump keeps climbing (tap to pop)
					_leave_wall()
			else:
				var k := clampf(wall_time / climb_time, 0.0, 1.0)
				# Strong first step, then it dies away fast: a scramble, not an elevator.
				var gap_pull_r := 0.6 if get_slide_collision_count() > 0 else 2.5
				velocity = -wall_normal * gap_pull_r + Vector3.UP * climb_speed * climb_power * (1.0 - 0.85 * k * k)
				if wall_time >= climb_time or mv.y < -0.3 or inp.crouch:
					_leave_wall()
		_:
			if on_floor and not did_jump and model == "physics":
				if move_state == Move.SLIDE:
					_slide_physics(wishdir, wishspeed, g, dt)
					if hspeed < crouch_speed_u * UNIT + 0.3 or not inp.crouch:
						move_state = Move.GROUND
				else:
					move_state = Move.GROUND
					# The landing window only protects speed you're carrying above run speed.
					if since_land > perfect_land_window or hspeed <= max_speed or crouched:
						_ground_physics(wishdir, wishspeed, g, dt)
					elif turn_model == "carve" and wishspeed > 0.01:
						# Carve's turn, minus the scuff (same reason as the push-off above).
						var hv := _carve(Vector3(velocity.x, 0, velocity.z), wishdir, wishspeed, g * get_floor_normal().y, dt)
						velocity.x = hv.x
						velocity.z = hv.z
					else:
						_accelerate(wishdir, wishspeed, ground_accel, dt)
				velocity.y = minf(velocity.y, 0.0)
			elif on_floor and not did_jump:
				if move_state == Move.SLIDE:
					_apply_friction(slide_friction, dt)
					_slope_accel(g, dt)
					_air_accelerate(wishdir, wishspeed, slide_steer_accel, dt)
					if hspeed < crouch_speed_u * UNIT + 0.3 or not inp.crouch:
						move_state = Move.GROUND
				else:
					move_state = Move.GROUND
					if since_land > perfect_land_window or hspeed <= max_speed or crouched:
						_apply_friction(friction, dt)
					_accelerate(wishdir, wishspeed, ground_accel, dt)
				velocity.y = minf(velocity.y, 0.0)
			else:
				move_state = Move.AIR
				var pre_h := hspeed
				_air_steer(wishdir, wishspeed, dt)
				_air_accelerate(wishdir, wishspeed, air_accel, dt)
				# Steering turns you; it never makes you faster than you were (or a run).
				var lim := maxf(pre_h, max_speed)
				var hh := Vector2(velocity.x, velocity.z)
				if hh.length() > lim:
					hh = hh.normalized() * lim
					velocity.x = hh.x
					velocity.z = hh.y
				velocity.y -= g * air_gravity_scale * (fall_gravity_mult if velocity.y < 0.0 else 1.0) * dt
				if model == "physics":
					_drag(air_drag, dt)

	# Hard speed cap (horizontal).
	var cap := Tuning.num("hard_speed_cap")
	if plant != "no_cap" and hspeed > cap:
		var c := cap / hspeed
		velocity.x *= c
		velocity.z *= c

	# Move, with stair stepping.
	var was_floor := on_floor
	var fall_speed := -velocity.y
	var pre_vel := velocity
	var pre_pos := global_position
	move_and_slide()
	# A bump on the wall you're running along or hugging (a pilaster, a sill, a staggered block,
	# dressing) is stepped round: the wall plays as flat. Then step up a low ledge you clip, on
	# the ground or in the air once you're not rising fast (hopping up stairs used to stop dead
	# on every riser edge you clipped).
	# (On a wall-run the bump-out goes first, so a sill isn't stepped onto; on foot a step you can
	# climb is climbed.)
	var running := move_state == Move.WALLRUN
	var bumped := running and _bump_out(pre_vel, pre_pos, dt)
	var stepped := not bumped and (was_floor or pre_vel.y < 1.0) and _step_after_block(pre_vel, pre_pos, dt)
	if not running and not stepped:
		bumped = _bump_out(pre_vel, pre_pos, dt)
	_bumped = bumped
	on_floor = (is_on_floor() and not (bumped and running)) or stepped

	if on_floor and not was_floor:
		landed.emit(fall_speed)
		since_land = 0.0
		if lj_cap > 0.0:
			if hspeed > lj_cap:
				var k := lj_cap / hspeed
				velocity.x *= k
				velocity.z *= k
			lj_cap = 0.0
		coiled = false
		_slope_boost(fall_speed)
		# The camera dips with the drop: ~10 cm off a jump, ~25 cm off a big drop (owner 2026-11-18: the
		# landing "feels non existent" at 0.085, a 3-6 cm dip). Presentation only.
		_land_vel = -fall_speed * 0.4
		if move_state == Move.WALLRUN or move_state == Move.CLIMB:
			_leave_wall()
		move_state = Move.GROUND
		# Landing while holding crouch at speed goes straight into a slide, with the slide's kick
		# (owner 2026-11-20: "u dont get the slide boost when u land into it"). The kick's own
		# cooldown (slide_cooldown) and the relock keep a slide-hop chain from stacking it (the
		# old reason for a landing cost: holding slide and bunny-hopping was a dominant strat).
		if inp.crouch and crouched and hspeed >= slide_min_speed_u * UNIT:
			_start_slide(true)
	if on_floor:
		wall_locked = false
		climb_used = false
		air_walljumps = 0
		shift_cancel_used = false
		if move_state == Move.AIR:
			move_state = Move.GROUND

	_parkour_transitions(inp, mv, fwd, pre_vel, was_floor)


func _wallrun_velocity(inp: PlayerInput, mv: Vector2, wishdir: Vector3, g: float, dt: float) -> void:
	wall_time += dt
	var n := wall_normal
	var hv := Vector3(velocity.x, 0, velocity.z)
	# Take back last tick's pull onto the wall (what of it the wall didn't already stop) before
	# reading your speed along it: once the wall turns under you, that pull reads as speed along
	# it (a round tower gave 17 m/s from 9). A kick from anything else (a perfect shift) stays.
	if _pull != Vector3.ZERO:
		var pl := _pull.length()
		var pd := _pull / pl
		hv -= pd * clampf(hv.dot(pd), 0.0, pl)
	_pull = Vector3.ZERO
	var along := hv - n * hv.dot(n)
	var s := along.length()
	if s < 0.01:
		_leave_wall()
		return
	along /= s
	if model == "physics":
		_wallrun_physics(inp, mv, wishdir, along, s, g, dt)
		return
	if s < wallrun_target:
		s = minf(s + wallrun_accel * dt, wallrun_target)
	else:
		s = maxf(s - wallrun_decel * dt, wallrun_target)
	var vy := velocity.y - g * wallrun_gravity * (1.0 + 1.5 * wall_time / wallrun_max_time) * dt
	vy = maxf(vy, -2.0)
	var away := wishdir.dot(n) > 0.85 or (absf(mv.x) > 0.5 and wishdir.dot(n) > 0.5)  # turned well away, or strafing off
	# Let go any time: crouch, pull back, or steer away from the wall.
	if wall_time >= wallrun_max_time or inp.crouch or mv.y < -0.3 or away:
		velocity = along * s + Vector3.UP * vy + (n * 1.5 if away else Vector3.ZERO)
		_leave_wall()
		return
	_pull = -n * _wall_pull()
	velocity = along * s + Vector3.UP * vy + _pull  # close a gap fast


## Physics wall-run: you keep the momentum you brought. Your legs can push you along up to run
## speed; above it, the wall scuffs you down. The wall carries most of your weight at first
## and less as your grip fades, so the run arcs down on its own and ends when the grip is gone
## or you're too slow. No target speed, no timer.
func _wallrun_physics(inp: PlayerInput, mv: Vector2, wishdir: Vector3, along: Vector3, s: float, g: float, dt: float) -> void:
	var n := wall_normal
	var t := clampf(wall_time / wall_grip_time, 0.0, 1.0)
	var grip := 1.0 - t * t * t  # holds strong, then gives out
	if s < max_speed:
		s = minf(s + wall_drive * grip * dt, max_speed)
	else:
		s = maxf(s - (wall_mu * t + air_drag * s * s) * dt, max_speed)  # fresh grip holds your speed
	var vy := velocity.y - g * (1.0 - grip * wall_lift) * dt
	vy = maxf(vy, -6.0)
	var away := wishdir.dot(n) > 0.85 or (absf(mv.x) > 0.5 and wishdir.dot(n) > 0.5)  # turned well away, or strafing off
	# You peel off once the grip has mostly gone, or when you're too slow to hold the wall.
	if grip < 0.35 or s < wallrun_min_speed * 0.6 or inp.crouch or mv.y < -0.3 or away:
		velocity = along * s + Vector3.UP * vy + (n * 1.5 if away else Vector3.ZERO)
		_leave_wall()
		return
	_pull = -n * _wall_pull()
	velocity = along * s + Vector3.UP * vy + _pull  # close a gap fast


## Is what a wall-run just hit across its way a wall (true), or a bump on the wall it runs along
## that stepping out by wall_bump_max clears (false: the bump-out takes it)?
func _wall_across(tang: Vector3) -> bool:
	var xf := global_transform
	var shift := wall_normal * wall_bump_max
	if test_move(xf, shift, null, safe_margin):
		return true
	xf.origin += shift
	return test_move(xf, tang * 0.3, null, safe_margin)


## How hard a wall-run holds you onto its wall: gently in contact, harder across a gap to it,
## and not at all while the wall is missing (crossing a gap, or past its end).
func _wall_pull() -> float:
	if _wall_miss > 0.0:
		return 0.0
	return 0.8 if get_slide_collision_count() > 0 else 3.0


func _leave_wall() -> void:
	if move_state == Move.WALLRUN:
		last_wall_normal = wall_normal  # (a curved wall: the lock is where you left it)
	if move_state == Move.WALLRUN or move_state == Move.CLIMB:
		move_state = Move.AIR
	wall_time = 0.0
	_wall_miss = 0.0
	_pull = Vector3.ZERO


## After moving: start a mantle, vault, wall-climb or wall-run, or keep/lose the current wall.
func _parkour_transitions(inp: PlayerInput, mv: Vector2, fwd: Vector3, pre_vel: Vector3, was_floor: bool) -> void:
	var wall := _touching_wall()
	var forward_in := mv.y > 0.3

	# Keep hold of the wall while running or climbing on it.
	var lost_wall := false
	if move_state == Move.WALLRUN:
		# A wall across the run's way (an inside corner, the end wall of a street) ends the run
		# against it: you drop off facing it, free to climb it, instead of being held running into
		# it until your grip gave out (that pinned a runner ~2 s in Route 1's chasm street).
		var tang := Vector3(velocity.x, 0, velocity.z)
		tang -= wall_normal * tang.dot(wall_normal)
		if tang.length() > 0.5 and not _bumped:
			tang = tang.normalized()
			for i in get_slide_collision_count():
				var cn := get_slide_collision(i).get_normal()
				if absf(cn.y) >= 0.3:
					continue
				var hn := Vector3(cn.x, 0, cn.z).normalized()
				if hn.dot(tang) < -0.7 and _wall_across(tang):
					var into := velocity.dot(-hn)
					if into > 0.0:
						velocity += hn * into
					_leave_wall()
					break
	if move_state == Move.WALLRUN:
		# The wall's plane from rays out of your middle (a run catches from as far as the side
		# probes in _touching_wall reach, 0.65, so it holds from there too). A ray beside you sees
		# the face you're running along, never the side of a pilaster or the corner of the next
		# block, so a facade of many pieces reads as one wall.
		var flat := _flat_wall(wall_normal)
		var step := Vector3(velocity.x, 0, velocity.z).length() * _dt
		if flat != Vector3.ZERO:
			_wall_miss = 0.0
			# Follow curves no tighter than wall_curve_min_radius (a round tower, a faceted one, a
			# gentle bend); a sharper jump in the normal is a bump or a seam and is smoothed over.
			var ang := wall_normal.angle_to(flat)
			var turn := step / wall_curve_min_radius
			if ang > 0.0001:
				wall_normal = wall_normal.slerp(flat, minf(1.0, turn / ang)).normalized()
		else:
			# A gap in the wall (between blocks, a doorway) is crossed on the plane you were on;
			# past wall_gap_grace of nothing the wall has ended (its end corner).
			_wall_miss += maxf(step, 0.001)
			if _wall_miss > wall_gap_grace:
				# The wall ran out: drop the pull that held you onto it, or you drift sideways.
				var into := velocity.dot(-wall_normal)
				if into > 0.0:
					velocity += wall_normal * into
				_leave_wall()
				return
	elif move_state == Move.CLIMB:
		var probe := KinematicCollision3D.new()
		var pn := Vector3(probe.get_normal().x, 0, probe.get_normal().z).normalized() \
				if test_move(global_transform, -wall_normal * 0.5, probe, safe_margin) and absf(probe.get_normal().y) < 0.3 else Vector3.ZERO
		if pn != Vector3.ZERO:
			wall_normal = pn
		else:
			lost_wall = true

	# Mantle: pushing forward into a wall with a ledge within reach.
	var facing := wall != Vector3.ZERO and fwd.dot(-wall) > 0.6
	var climb_held := inp.jump and move_state == Move.CLIMB  # holding jump up a wall pulls you over the top
	if (forward_in or climb_held) and facing and move_state != Move.WALLRUN:
		if not on_floor or move_state == Move.CLIMB:
			if _try_mantle(fwd, 0.5, mantle_reach, false, pre_vel):
				return
		elif was_floor and Vector3(pre_vel.x, 0, pre_vel.z).length() > 4.0:
			if _try_mantle(fwd, step_height_u * UNIT, vault_max, true, pre_vel):
				return

	if lost_wall:
		_leave_wall()  # climbed past the top with no ledge to take, or the wall ended
		return

	if on_floor or wall == Vector3.ZERO:
		return

	# Wall-run first: moving along a wall fast enough runs it, whatever you hold or look at.
	var pre_h := Vector3(pre_vel.x, 0, pre_vel.z)
	var wish0 := Basis(Vector3.UP, yaw) * Vector3(mv.x, 0, -mv.y)
	# (The wall's plane, not the contact's normal: a contact on a block's corner or a pilaster's
	# edge leans up to 45 degrees off the wall it's part of.)
	# A run only catches once the rays that hold it see the wall beside you (the sweep in
	# _touching_wall can touch a wall's leading corner before you're along it).
	var run_wall := _flat_wall(wall, pre_h.normalized()) if move_state == Move.AIR else Vector3.ZERO
	if move_state == Move.AIR and not (run_wall != Vector3.ZERO and _runnable(run_wall, pre_h)) and pre_h.length() > 0.1:
		# What you touched was the end of a pilaster or the next block ahead: the wall beside you
		# is the one to run.
		var side := pre_h.normalized().cross(Vector3.UP)
		for near in [side, -side]:
			var fw := _flat_wall(near, pre_h.normalized())
			if fw != Vector3.ZERO and _runnable(fw, pre_h):
				run_wall = fw
				break
	if move_state == Move.AIR and run_wall != Vector3.ZERO and _runnable(run_wall, pre_h) and mv.length() > 0.2 and wish0.dot(run_wall) < 0.5:
		_start_wallrun(run_wall, pre_h)
		return

	# Wall-climb (Mirror's Edge). Owner: "holding jump should cause climbing no matter what
	# when facing a wall". In the air, facing a tall enough wall, holding jump climbs it: no
	# forward key, run-up speed or jump timing needed (a slow approach just climbs less).
	# Without jump held, the old rule still applies: jump into it fast, pushing forward.
	var facing_wall := fwd.dot(-wall) > 0.7
	var run_into := Vector3(pre_vel.x, 0, pre_vel.z).dot(-wall)
	var held_long := inp.jump and jump_held >= climb_hold_time
	var wants_climb := held_long or (forward_in and fwd.dot(-wall) > 0.8 and since_jump < 0.5 and run_into >= climb_min_entry)
	if move_state == Move.AIR and facing_wall and wants_climb and not climb_used and _wall_ahead(-wall, climb_min_wall):
		move_state = Move.CLIMB
		wall_normal = wall
		wall_time = 0.0
		climb_used = true
		jump_buffer = 0.0  # the press that got you here doesn't also kick you off
		climb_power = clampf(Vector3(pre_vel.x, 0, pre_vel.z).dot(-wall) / max_speed, 0.6, 1.0)
		if held_long:
			climb_power = 1.0  # holding jump: a full-strength scramble, whatever the run-up
		if model == "physics":
			# Momentum into the wall turns into climbing speed, added to any rise you had;
			# holding jump always gives at least a short scramble.
			var v_into := maxf(run_into, 0.0)
			velocity.y = sqrt(pow(maxf(velocity.y, 0.0), 2.0) + pow(climb_efficiency * v_into, 2.0))
			if held_long:
				velocity.y = maxf(velocity.y, climb_min_speed)
		wall_started.emit(0)
		return



## Catch a wall-run: all your horizontal speed turns along the wall, plus a small kick (owner:
## "make it seamless and add speed"), capped under the band top so it never starts a bleed.
func _start_wallrun(wall: Vector3, hv: Vector3) -> void:
	move_state = Move.WALLRUN
	lj_cap = 0.0   # caught a wall: the long jump's landing trim no longer applies
	jump_buffer = 0.0
	wall_normal = wall
	wall_time = 0.0
	_wall_miss = 0.0
	_pull = Vector3.ZERO
	last_wall_normal = wall
	wall_locked = true
	air_walljumps = 0
	add_flow(flow_tech)
	var along := hv + wall * hv.dot(-wall)
	var dir := along.normalized() if along.length() > 0.01 else Basis(Vector3.UP, yaw) * Vector3.FORWARD
	var cap := maxf(Tuning.band_max(Dims.dim()) - bezel_boost_margin, hv.length())
	var sp := minf(hv.length() + wallrun_entry_boost, cap)
	velocity = dir * sp + Vector3.UP * clampf(velocity.y, wallrun_min_lift, wallrun_start_up)
	var right := Basis(Vector3.UP, yaw).x
	wall_started.emit(1 if wall.dot(right) < 0.0 else -1)


## Could you run on this wall, given how you're moving? Speed along it, an approach shallower
## than wallrun_catch_angle, and not the wall you just left. Look direction doesn't matter
## (owner's brother: "kept accidentally climbing and wall jumping").
func _runnable(n: Vector3, hv: Vector3) -> bool:
	if hv.dot(n) > 0.3:
		return false  # moving away from it (e.g. past the end of the wall you just ran): no catch
	var into := maxf(-hv.dot(n), 0.0)
	var along := (hv + n * hv.dot(-n)).length()
	if along < wallrun_min_speed * 0.8:
		return false
	if into > along * tan(deg_to_rad(wallrun_catch_angle)):
		return false
	return not (wall_locked and n.dot(last_wall_normal) > 0.87)


## The plane of the wall beside you, roughly facing near (horizontal unit normal), or ZERO if
## there's no wall level with your middle. Rays at knee, waist and chest height along -near, out
## to a wall reach (0.7 m) from your side, from your middle and from 0.35 m either side of it along the
## wall. The normal is the one most of them agree on, so the wall a pillar, a pilaster or the
## next block stands on reads as that wall, not as the piece in front of it; a curved wall's
## rays all differ a little and average to its normal at your middle. With heading (catching a
## run), a wall starting just ahead of your middle counts too: 0.2 m, inside wall_gap_grace, so the
## hold finds it before the grace runs out.
func _flat_wall(near: Vector3, heading := Vector3.ZERO, reach := 0.7) -> Vector3:
	if near == Vector3.ZERO:
		return Vector3.ZERO
	var space := get_world_3d().direct_space_state
	var along := Vector3.UP.cross(near).normalized()
	var lead := 0.0
	if heading.dot(along) > 0.5:
		lead = 0.2
	elif heading.dot(along) < -0.5:
		lead = -0.2
	var offs: Array[float] = [0.0, -0.35, 0.35]
	if lead != 0.0:
		offs.append(lead)
	var ns: Array[Vector3] = []
	var beside := false
	for off in offs:
		for h: float in [0.4, 0.9, 1.45]:
			var o := global_position + Vector3.UP * h + along * off
			var q := PhysicsRayQueryParameters3D.create(o, o - near * (radius + reach), collision_mask, [get_rid()])
			var hit := space.intersect_ray(q)
			if hit.is_empty():
				continue
			var n: Vector3 = hit["normal"]
			if absf(n.y) >= 0.3:
				continue
			n = Vector3(n.x, 0, n.z).normalized()
			if n.dot(near) > 0.5:
				ns.append(n)
				beside = beside or off == 0.0 or off == lead
	if not beside:
		return Vector3.ZERO
	var best := ns[0]
	var most := 0
	for a in ns:
		var c := 0
		for b in ns:
			if a.dot(b) > 0.99:
				c += 1
		if c > most:
			most = c
			best = a
	var sum := Vector3.ZERO
	for b in ns:
		if b.dot(best) > 0.99:
			sum += b
	return sum.normalized()


## Walls play as flat: a bump on the wall you're running along or hugging (a pilaster, a sill,
## the next block standing a few cm proud, a box of dressing) stopped you dead, or (a sill under
## a wall-run) caught you as a floor. If moving out from the wall by up to wall_bump_max clears
## what this tick's move hit, take that move instead, at the speed you had. Only along a wall:
## running into a wall, or along one at an angle, slides as it always did.
func _bump_out(pre_vel: Vector3, pre_pos: Vector3, dt: float) -> bool:
	if move_state == Move.MANTLE or move_state == Move.CLIMB or get_slide_collision_count() == 0:
		return false
	var hv := Vector3(pre_vel.x, 0, pre_vel.z)
	var running := move_state == Move.WALLRUN
	# Along the wall: on a wall-run, the run's direction on the wall's plane (not the velocity,
	# which also holds you in toward the wall).
	var dir := (hv - wall_normal * hv.dot(wall_normal)) if running else hv
	if dir.length() < 2.5:
		return false
	dir = dir.normalized()
	var want := hv * dt
	var moved := Vector3(global_position.x - pre_pos.x, 0, global_position.z - pre_pos.z)
	var hit_cap := false
	var out := wall_normal if running else Vector3.ZERO  # away from the wall we're along
	if running:
		for i in get_slide_collision_count():
			if absf(get_slide_collision(i).get_normal().y) >= 0.3:
				hit_cap = true  # landed on a sill of the wall's own, or hit your head on one
	var blocked := false
	for i in get_slide_collision_count():
		var n := get_slide_collision(i).get_normal()
		if absf(n.y) >= 0.3:
			continue
		var hn := Vector3(n.x, 0, n.z).normalized()
		if running and hn.dot(wall_normal) > 0.9:
			continue  # the wall itself
		if not running and absf(hn.dot(dir)) < 0.26:
			if out == Vector3.ZERO:
				out = hn  # a face along your run: the wall you're hugging
		elif hn.dot(dir) < -0.3:
			blocked = true
	if out == Vector3.ZERO and blocked:
		# Not touching the wall you're running along this tick: one a hand's width off your side.
		var side := dir.cross(Vector3.UP)
		for near in [side, -side]:
			var fw := _flat_wall(near, Vector3.ZERO, 0.15)
			if fw != Vector3.ZERO:
				out = fw
				break
	if out == Vector3.ZERO or not (blocked or hit_cap):
		return false
	if not hit_cap and moved.dot(dir) > want.dot(dir) * 0.85:
		return false  # not held up
	# A sill under (or over) a wall-run is bumped out of only if it's narrower than any ledge a
	# route stands on (0.5 m in the cities): a real ledge still catches you.
	var reach := wall_bump_max if blocked else minf(wall_bump_max, 0.2)
	# On foot the move is level, a hair above the floor (snapped back down after); in the air it's
	# the whole move.
	var grounded := move_state == Move.GROUND or move_state == Move.SLIDE
	var motion := want if grounded else pre_vel * dt
	var start := Transform3D(global_transform.basis, pre_pos + (Vector3.UP * 0.02 if grounded else Vector3.ZERO))
	var k := 0.05
	while k <= reach + 0.001:
		var shift := out * k
		if test_move(start, shift, null, safe_margin):
			return false  # no room to move out
		var xf := start
		xf.origin += shift
		# Clear on along the wall too, for 3x the step out (at least a metre): a bump ends; a wall
		# bending in toward you (an inside corner, the next building yawed in) doesn't, and is slid
		# along as before. (Bends under 26 degrees read as the wall itself, and 3x rules out any
		# steeper than 18.)
		if not test_move(xf, motion, null, safe_margin) and not test_move(Transform3D(xf.basis, xf.origin + motion), dir * maxf(1.0, 3.0 * k), null, safe_margin):
			xf.origin += motion
			global_transform = xf
			_side_offset -= shift
			bump_outs += 1
			velocity.x = pre_vel.x
			velocity.z = pre_vel.z
			if move_state == Move.WALLRUN:
				velocity.y = pre_vel.y
			elif grounded:
				apply_floor_snap()
			return true
		k += 0.05
	return false


## Nearest wall touched this tick (from the slide, or a short side probe when airborne so
## running parallel to a wall still catches it). ZERO if none.
func _touching_wall() -> Vector3:
	for i in get_slide_collision_count():
		var n := get_slide_collision(i).get_normal()
		if absf(n.y) < 0.3:
			return Vector3(n.x, 0, n.z).normalized()
	if on_floor:
		return Vector3.ZERO
	var b := Basis(Vector3.UP, yaw)
	# Ahead first (a wall you're facing but not yet touching: climb it), then the sides.
	# Sides reach further (owner: "wallrun trigger is a bit jank"): a wall within a long step
	# beside you catches the run and the run's pull closes the gap.
	for probe in [[-b.z, 0.45], [b.x, 0.65], [-b.x, 0.65]]:
		var col := KinematicCollision3D.new()
		var dir: Vector3 = probe[0]
		if test_move(global_transform, dir * float(probe[1]), col, safe_margin) and absf(col.get_normal().y) < 0.3:
			return Vector3(col.get_normal().x, 0, col.get_normal().z).normalized()
	return Vector3.ZERO


## Wall jump (owner: "slide into a wall jump and jump off seamlessly keeping my momentum").
## On the jump press, in the air, moving fast at a wall at an angle: the
## part of your speed going into the wall bounces back out (at least a wall-jump's push), the
## part along it carries on, total speed is kept, plus the wall-jump's lift. Head-on or slow
## approaches are left to the normal jump and hold-to-climb.
func _wall_bounce(fwd: Vector3, mv := Vector2.ZERO) -> bool:
	if on_floor:
		return false  # owner: "require u to be in the air to wall jump"
	var hv := Vector3(velocity.x, 0, velocity.z)
	var speed := hv.length()
	if speed < wall_bounce_min_speed:
		return false
	var n := _wall_near(hv / speed, fwd)
	if n == Vector3.ZERO:
		return false
	var into := -hv.dot(n)
	var along := hv + n * into
	if into < 0.3 or along.length() < 1.5:
		return false
	# A wall you could run on is a wall-run, not a bounce (owner: "i find myself wall jumping
	# instead by accident"): the run catches and eats the press.
	if move_state == Move.AIR and mv.length() > 0.2 and _runnable(n, hv):
		return false
	if air_walljumps >= air_walljump_limit:
		return false  # owner: "limit to one wall jump ... while mid air"
	air_walljumps += 1
	if move_state == Move.SLIDE or move_state == Move.GROUND:
		move_state = Move.AIR
	_launch_off_wall(n, fwd, speed)  # owner: "move a bit too fast too easy": keep speed, don't add
	return true


## Every wall jump: speed kept, pointed where you look, but at least walljump_min_out away from
## the wall and never back against the way you were going along it (no air 180).
func _launch_off_wall(n: Vector3, look: Vector3, speed: float) -> void:
	velocity = _aim_wall_jump(n, look, Vector3(velocity.x, 0, velocity.z)) * speed + Vector3.UP * walljump_up
	last_wall_normal = n
	wall_locked = true  # no instant wall-run back onto the wall you just left
	on_floor = false
	last_tech = "wall jump"
	tech.emit(last_tech)


## Directional wall jumps (owner: "add directional velocity to the wall jump"): bend the jump's
## direction toward where you're looking, never back into the wall. Returns a unit vector.
func _aim_wall_jump(n: Vector3, look: Vector3, hv: Vector3) -> Vector3:
	# One rule, so the same look gives the same jump: go where you look, clamped into the
	# fan between "walljump_min_out off the wall, carrying on along it" and "straight out".
	var l := Vector3(look.x, 0, look.z).normalized()
	var t := l - n * l.dot(n)  # along the wall, the way you look
	var carry := hv - n * hv.dot(n)
	if carry.length() > 0.5 and t.dot(carry) < 0.0:
		t = Vector3.ZERO  # looking back the way you came: straight out, not a reversal
	var outward := maxf(l.dot(n), walljump_min_out)
	if t.length() < 0.001:
		return n
	return (t.normalized() * sqrt(1.0 - outward * outward) + n * outward).normalized()


## A wall you're touching or about to hit: last slide contacts, then chest-height rays along
## your motion and along your look. Horizontal normal, or ZERO.
func _wall_near(move_dir: Vector3, look: Vector3) -> Vector3:
	for i in get_slide_collision_count():
		var cn := get_slide_collision(i).get_normal()
		if absf(cn.y) < 0.3:
			return Vector3(cn.x, 0, cn.z).normalized()
	var space := get_world_3d().direct_space_state
	var side := look.cross(Vector3.UP).normalized()
	for d in [move_dir, look, side, -side]:
		var o := global_position + Vector3.UP * 0.9
		# Close walls only (owner: wall jump "uncontrollable": it fired off walls 1.5 m away).
		var q := PhysicsRayQueryParameters3D.create(o, o + (d as Vector3) * (radius + 0.45), collision_mask, [get_rid()])
		var hit := space.intersect_ray(q)
		if not hit.is_empty() and absf((hit["normal"] as Vector3).y) < 0.3:
			var hn: Vector3 = hit["normal"]
			return Vector3(hn.x, 0, hn.z).normalized()
	return Vector3.ZERO


## The normal of a wall you're facing within reach (a chest-height ray), or ZERO.
func _wall_normal_ahead(fwd: Vector3) -> Vector3:
	var o := global_position + Vector3.UP * 1.0
	var q := PhysicsRayQueryParameters3D.create(o, o + fwd * (radius + 0.6), collision_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	if hit.is_empty():
		return Vector3.ZERO
	var n: Vector3 = hit["normal"]
	if absf(n.y) > 0.3:
		return Vector3.ZERO
	n = Vector3(n.x, 0, n.z).normalized()
	return n if fwd.dot(-n) > 0.5 else Vector3.ZERO


## A wall face ahead within dist (chest-height ray).
func _wall_within(dir: Vector3, dist: float) -> bool:
	var o := global_position + Vector3.UP * 1.0
	var q := PhysicsRayQueryParameters3D.create(o, o + dir * dist, collision_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	return not hit.is_empty() and absf((hit["normal"] as Vector3).y) < 0.3


## Is there a wall face in direction dir at height h above the feet? A ray, so short
## features below h (stair risers, kerbs) don't count.
func _wall_ahead(dir: Vector3, h: float) -> bool:
	return _wall_hit(dir, h) != Vector3.INF


func _wall_hit(dir: Vector3, h: float) -> Vector3:
	var o := global_position + Vector3.UP * h
	var q := PhysicsRayQueryParameters3D.create(o, o + dir * (radius + 0.6), collision_mask, [get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(q)
	if hit.is_empty() or absf((hit["normal"] as Vector3).y) > 0.3:
		return Vector3.INF
	return hit["position"]


## Look for a ledge top in front of us between min_h and max_h above the feet, with room to
## stand on it. If found, start a mantle (or a fast vault that keeps your speed).
func _try_mantle(fwd: Vector3, min_h: float, max_h: float, vault: bool, pre_vel: Vector3) -> bool:
	var feet := global_position
	var space := get_world_3d().direct_space_state
	var probe_xz := feet + fwd * (radius + 0.3)
	var from := probe_xz + Vector3.UP * (max_h + 0.15)
	var q := PhysicsRayQueryParameters3D.create(from, probe_xz + Vector3.UP * (min_h - 0.05), collision_mask, [get_rid()])
	var hit := space.intersect_ray(q)
	if hit.is_empty() or (hit["normal"] as Vector3).y < 0.7:
		return false
	var top: float = (hit["position"] as Vector3).y
	var h := top - feet.y
	if h < min_h or h > max_h:
		return false
	# One face, not a staircase: a ray just under the lip and one lower down must hit the same
	# wall at the same distance. On stairs the lower ray hits a nearer riser (or nothing).
	var hi := _wall_hit(fwd, h - 0.1)
	var lo := _wall_hit(fwd, h - minf(0.6, h - 0.1))
	if hi == Vector3.INF or lo == Vector3.INF or absf((hi - lo).dot(fwd)) > 0.12:
		return false
	# Room to stand at the top, and to rise straight up to it first.
	var target := Vector3(probe_xz.x, top + 0.02, probe_xz.z) + fwd * 0.15
	_probe_shape.height = stand_height - 0.06
	if _overlaps_shape(_probe_shape, Transform3D(Basis(), target + Vector3(0, stand_height * 0.5 + 0.03, 0)), collision_mask):
		return false
	var lifted := Vector3(feet.x, top + 0.02, feet.z)
	if _overlaps_shape(_probe_shape, Transform3D(Basis(), lifted + Vector3(0, stand_height * 0.5 + 0.03, 0)), collision_mask):
		return false
	move_state = Move.MANTLE
	mantle_from = feet
	mantle_to = target
	mantle_t = 0.0
	mantle_vault = vault
	mantle_dur = vault_time if vault else mantle_time
	var keep := Vector3(pre_vel.x, 0, pre_vel.z).length()
	var exit_speed := keep * 0.95 if vault else maxf(keep * 0.5, 3.5)
	mantle_exit = fwd * exit_speed
	velocity = Vector3.ZERO
	if crouched:
		_set_crouched(false)
	mantle_started.emit(vault, h)
	return true


## In the air but only just left the ground (coyote time): that press is a normal jump.
func air_press_blocked() -> bool:
	return on_floor or coyote > 0.0


## Turn the current mantle into a ledge pop: off the top at a run, with a little hop.
func _make_pop() -> void:
	jump_buffer = 0.0
	pop_window = 0.0
	var dir := Vector3(mantle_to.x - mantle_from.x, 0, mantle_to.z - mantle_from.z).normalized()
	mantle_exit = dir * maxf(Vector3(mantle_exit.x, 0, mantle_exit.z).length(), ledge_pop_speed) + Vector3.UP * ledge_pop_hop
	mantle_dur = minf(mantle_dur, ledge_pop_time)
	last_tech = "ledge pop"
	tech.emit(last_tech)


## Mantle path: rise straight up the wall face, then forward over the top. Fixed per-tick
## progression (no tweens), so it's part of the deterministic sim.
func _tick_mantle(inp: PlayerInput, mv: Vector2, dt: float) -> void:
	# Early in the pull-up you can still let go: crouch or pull back drops you off the wall.
	if not mantle_vault and mantle_t < 0.4 and (inp.crouch or mv.y < -0.3):
		move_state = Move.AIR
		var back := Vector3(mantle_from.x - mantle_to.x, 0, mantle_from.z - mantle_to.z).normalized()
		velocity = back * 2.0
		return
	if not mantle_vault and (jump_buffer > 0.0 or pop_window > 0.0):
		# Ledge pop out of a pull-up: finish fast and come off the top at speed.
		mantle_vault = true
		mantle_dur = maxf(mantle_dur * 0.5, 0.12)
		_make_pop()
	mantle_t = minf(mantle_t + dt / mantle_dur, 1.0)
	var rise := clampf(mantle_t / 0.6, 0.0, 1.0)
	var over := clampf((mantle_t - 0.45) / 0.55, 0.0, 1.0)
	rise = 1.0 - (1.0 - rise) * (1.0 - rise)
	over = over * over * (3.0 - 2.0 * over)
	var p := Vector3(lerpf(mantle_from.x, mantle_to.x, over), lerpf(mantle_from.y, mantle_to.y, rise), lerpf(mantle_from.z, mantle_to.z, over))
	global_position = p
	velocity = Vector3.ZERO
	if mantle_t >= 1.0:
		move_state = Move.GROUND
		velocity = mantle_exit + Vector3.DOWN * 0.5
		move_and_slide()
		on_floor = is_on_floor()
		if not on_floor:
			move_state = Move.AIR
		wall_locked = false
		climb_used = false


## Running, as forces. Your legs push toward where you want to go, up to shoe_grip x the
## normal force. They speed you up to run speed, steer you, and plant you when you let go,
## but they never brake momentum you're carrying the way you're already going: extra speed
## from a slide, slope or wall-jump just coasts down (scuff friction + drag).
func _ground_physics(wishdir: Vector3, wishspeed: float, g: float, dt: float) -> void:
	var n := get_floor_normal()
	var normal_force := g * n.y
	# Gravity along the slope. Uphill it slows you; downhill your legs soak up whatever would
	# take you past run speed (sliding is how you gain speed from a slope).
	var before := hspeed
	_slope_accel(g, dt)
	var v := Vector3(velocity.x, 0, velocity.z)
	var cap := maxf(before, wishspeed)
	if v.length() > cap:
		v = v.normalized() * cap
	if turn_model == "carve" and wishspeed > 0.01 and v.length() > carve_free_speed:
		v = _carve(v, wishdir, wishspeed, normal_force, dt)
	else:
		carve_lean = 0.0
		var target := Vector3.ZERO
		if wishspeed > 0.01:
			target = wishdir * maxf(v.dot(wishdir), wishspeed)
		var dv := target - v
		var grip := shoe_grip * normal_force * dt
		if dv.length() > grip:
			dv = dv.normalized() * grip
		v += dv
	var sp := v.length()
	if sp > wishspeed and wishspeed > 0.01:
		var scrub := crouch_scrub if crouched else 0.0  # crouch-walking isn't sliding
		var loss := (coast_friction * normal_force + scrub + air_drag * sp * sp) * dt
		v *= maxf(sp - loss, wishspeed) / sp
	velocity.x = v.x
	velocity.z = v.z


## Carve-mode running at speed (turn_model "carve"). Your heading swings toward the wish at most
## carve_lat / speed rad/s; while the wish is well off your line your legs also brake (so holding a
## hard turn tightens it), a reversal plants you, and speed only builds along where you're going.
## Speed over run speed coasts off in _ground_physics as before.
func _carve(v: Vector3, wishdir: Vector3, wishspeed: float, normal_force: float, dt: float) -> Vector3:
	var sp := v.length()
	var dir := v / sp
	var ang := dir.signed_angle_to(wishdir, Vector3.UP)
	var a := absf(ang)
	if a > deg_to_rad(pivot_angle):
		# Plant: brake along your line, as hard as letting go of the keys, until you're slow
		# enough to turn on the spot.
		carve_lean = 0.0
		return dir * maxf(sp - shoe_grip * normal_force * dt, 0.0)
	var full := shoe_grip * normal_force
	var lat := lerpf(full, minf(carve_lat, full), smoothstep(carve_free_speed, carve_full_speed, sp))
	var step := minf(a, lat / sp * dt)
	dir = dir.rotated(Vector3.UP, signf(ang) * step)
	carve_lean = clampf(signf(ang) * (step / dt) * sp / carve_lat, -1.0, 1.0)
	var rem := a - step
	var from := deg_to_rad(carve_brake_from)
	if rem > from:
		var k := clampf((rem - from) / (deg_to_rad(pivot_angle) - from), 0.0, 1.0)
		sp = maxf(sp - carve_brake * sqrt(k) * dt, carve_free_speed * 0.98)
	elif sp < wishspeed:
		var acc := shoe_grip * normal_force if sp < max_speed_u * UNIT else carve_high_accel
		sp = minf(sp + acc * cos(rem) * dt, wishspeed)
	return dir * sp


## Turn model presets (tight / medium / loose: CARVE_PRESETS).
func apply_carve_preset(n: String) -> void:
	carve_preset = n if CARVE_PRESETS.has(n) else "medium"
	var pr: Dictionary = CARVE_PRESETS[carve_preset]
	for k in pr:
		set(k, pr[k])


## Sliding, as forces: gravity along the slope, Coulomb friction (mu x normal force) and
## quadratic drag. On a slope that's steep enough you speed up toward a terminal speed.
func _slide_physics(wishdir: Vector3, wishspeed: float, g: float, dt: float) -> void:
	var n := get_floor_normal()
	_slope_accel(g, dt)
	var v := Vector3(velocity.x, 0, velocity.z)
	var sp := v.length()
	if sp > 0.0001:
		var loss := (slide_mu * g * n.y + slide_drag * sp * sp) * dt
		v *= maxf(sp - loss, 0.0) / sp
	velocity.x = v.x
	velocity.z = v.z
	_air_accelerate(wishdir, wishspeed, slide_steer_accel, dt)


func _drag(k: float, dt: float) -> void:
	var sp := velocity.length()
	if sp > 0.0001:
		velocity *= maxf(sp - k * sp * sp * dt, 0.0) / sp


func _accelerate(wishdir: Vector3, wishspeed: float, accel: float, dt: float) -> void:
	var add := wishspeed - velocity.dot(wishdir)
	if add <= 0.0:
		return
	velocity += wishdir * minf(accel * dt * wishspeed, add)


## Air steering (owner: "give the player more control in air"): your keys turn where you're
## flying at air_turn_rate without changing speed, holding against it brakes, and slow
## (standing) jumps can be moved around directly. Never a speed source.
func _air_steer(wishdir: Vector3, wishspeed: float, dt: float) -> void:
	if wishspeed <= 0.001:
		return
	var h := Vector3(velocity.x, 0, velocity.z)
	var sp := h.length()
	if sp < air_slow_control:
		var target := wishdir * air_slow_control
		var d := target - h
		var step := minf(d.length(), 12.0 * dt)
		if d.length() > 0.0001:
			h += d / d.length() * step
		h = h.limit_length(maxf(sp, air_slow_control))
	else:
		var vdir := h / sp
		var ang := vdir.signed_angle_to(wishdir, Vector3.UP)
		if absf(ang) > 2.3:
			h = vdir * maxf(sp - air_brake * dt, 0.0)  # pulling back: brake
		else:
			var rate := air_turn_rate
			if turn_model == "carve" and carve_air:
				rate = minf(rate, carve_lat / sp)
			h = h.rotated(Vector3.UP, signf(ang) * minf(absf(ang), rate * dt))
	velocity.x = h.x
	velocity.z = h.z


## Quake air control: the speed you can add *along* wishdir is capped tiny (air_cap), but the
## acceleration uses the full wishspeed. Turning while strafing keeps finding new directions
## with room under the cap, which is why air strafing gains speed.
func _air_accelerate(wishdir: Vector3, wishspeed: float, accel: float, dt: float) -> void:
	var capped := minf(wishspeed, air_cap_u * UNIT)
	var add := capped - velocity.dot(wishdir)
	if add <= 0.0:
		return
	velocity += wishdir * minf(accel * wishspeed * dt, add)


func _apply_friction(fric: float, dt: float) -> void:
	var speed := hspeed
	if speed < 0.001:
		velocity.x = 0.0
		velocity.z = 0.0
		return
	var control := maxf(speed, stop_speed_u * UNIT)
	var k := maxf(speed - control * fric * dt, 0.0) / speed
	velocity.x *= k
	velocity.z *= k


func _slope_accel(g: float, dt: float) -> void:
	var n := get_floor_normal()
	var down_slope := Vector3(0, -g, 0) - n * (-g * n.y)
	velocity += down_slope * dt


func _update_crouch(held: bool, pressed: bool) -> void:
	if held and not crouched:
		_set_crouched(true)
		if not on_floor and move_state == Move.AIR:
			# Coil: in the air, crouching tucks your feet up; your head stays where it was.
			global_position.y += stand_height - crouch_height
			coiled = true
		elif pressed and on_floor and hspeed >= slide_min_speed_u * UNIT:
			_start_slide(true)
	elif not held and crouched and coiled and not on_floor:
		# Uncoil in the air: feet drop back down as far as there's room.
		var col := KinematicCollision3D.new()
		var drop := stand_height - crouch_height
		if test_move(global_transform, Vector3.DOWN * drop, col, safe_margin):
			drop = col.get_travel().length()
		global_position.y -= drop
		_set_crouched(false)
		coiled = false
	elif not held and crouched:
		if not _ceiling_blocked():
			_set_crouched(false)
			if move_state == Move.SLIDE:
				move_state = Move.GROUND if on_floor else Move.AIR


func _start_slide(boost: bool) -> void:
	if slide_lock > 0.0:
		return  # too soon: you just crouch
	slide_lock = slide_relock
	move_state = Move.SLIDE
	slide_earned = boost
	slide_time = 0.0
	slide_style = (slide_style + 1 + tick_count % 3) % 4
	phase_slide_used = false
	if boost and slide_cd <= 0.0:
		var dir := Vector3(velocity.x, 0, velocity.z).normalized()
		velocity += dir * slide_boost_u * UNIT
		slide_cd = slide_cooldown
	slide_started.emit()


func _set_crouched(c: bool) -> void:
	crouched = c
	var h := crouch_height if c else stand_height
	_shape.height = h
	_col.position.y = h * 0.5


func _ceiling_blocked() -> bool:
	if not crouched:
		return false
	# Would a standing capsule fit here?
	_probe_shape.height = stand_height - 0.08
	var xf := Transform3D(Basis(), global_position + Vector3(0, stand_height * 0.5 + 0.02, 0))
	return _overlaps_shape(_probe_shape, xf, collision_mask)


## Stair step, run after move_and_slide: if a wall-like surface stopped us while grounded,
## retry the blocked part of the move raised by step_height and drop back down onto the step.
## (Pre-testing the move doesn't work under Jolt once the body is resting inside its safe
## margin against the wall, so this works from where the slide actually stopped.)
func _step_after_block(pre_vel: Vector3, pre_pos: Vector3, dt: float) -> bool:
	var want := Vector3(pre_vel.x, 0, pre_vel.z) * dt
	if want.length() < 0.0005:
		return false
	var hit_wall := false
	for i in get_slide_collision_count():
		# Anything too steep to stand on counts, not only near-vertical walls: a 47-degree ridge a
		# few cm tall at a seam (just past floor_max_angle) stopped a runner dead and was never
		# tried as a step (this was |n.y| < 0.3).
		var ny := get_slide_collision(i).get_normal().y
		if ny < cos(floor_max_angle) and ny > -0.3:
			hit_wall = true
	if not hit_wall:
		return false
	var moved := Vector3(global_position.x - pre_pos.x, 0, global_position.z - pre_pos.z)
	var rest := want - want.normalized() * maxf(moved.dot(want.normalized()), 0.0)
	var fwd := want.normalized() * maxf(rest.length(), 0.08)
	var up := Vector3.UP * step_height_u * UNIT
	var xf := global_transform
	if test_move(xf, up, null, safe_margin):
		return false
	xf.origin += up
	if test_move(xf, fwd, null, safe_margin):
		return false  # taller than a step
	xf.origin += fwd
	var down := KinematicCollision3D.new()
	if not test_move(xf, -up, down, safe_margin):
		return false  # nothing to stand on
	xf.origin += down.get_travel()
	var rise := xf.origin.y - global_position.y
	# Any rise counts, however small: a 1-2 cm seam the capsule clipped had already stopped the
	# body dead, and refusing to step it (this was rise < 0.02) left a runner at 15 m/s stopped.
	if rise < -0.01:
		return false
	global_transform = xf
	_step_offset -= rise
	velocity = Vector3(pre_vel.x, 0.0, pre_vel.z)
	apply_floor_snap()
	return true


# ======================================================================================
# Dimensions
# ======================================================================================

func _tick_dims(inp: PlayerInput, dt: float) -> void:
	var s := Dims.state
	var speed := hspeed
	var event := DimState.Event.NONE
	var prev := s.dim
	var pop_lift := -1.0
	if phase_pop and inp.shift != 0 and s.can_enter(s.dim + inp.shift, speed):
		# You're inside a block that's only solid in the band you're turning to. Phase pop
		# (owner: "think outside the box"): it spits you out on top, with a jump. Too deep in
		# (or phase_pop off) and the bezel jams as before.
		pop_lift = _phase_pop_lift(s.dim + inp.shift)
	if pop_lift < 0.0 and inp.shift != 0 and s.can_enter(s.dim + inp.shift, speed) \
			and (overlaps_dim(s.dim + inp.shift) or (shift_gate.is_valid() and not shift_gate.call(s.dim + inp.shift))):
		event = DimState.Event.REFUSED  # the bezel jams: you'd be inside something there
	else:
		var r := s.step(speed, inp.shift, dt)
		event = r[0]
		prev = r[1]
	last_event = event
	last_event_speed = speed
	last_event_dim = s.dim
	last_shift_overlap = false
	if event == DimState.Event.NONE:
		return
	if event == DimState.Event.MANUAL_DOWN and Tuning.flag("down_clamp"):
		# Owner 2026-11-15: you can always shift down, but it drops you to the lower band's top
		# speed. Before the bezel tech, so a phase-slide kick can't put the speed back.
		var cap := Tuning.band_max(s.dim)
		var hv := Vector3(velocity.x, 0, velocity.z)
		if hv.length() > cap:
			hv = hv.normalized() * cap
			velocity.x = hv.x
			velocity.z = hv.z
	if event == DimState.Event.MANUAL_UP or event == DimState.Event.MANUAL_DOWN:
		_bezel_tech(event, prev, speed)
		if pop_lift >= 0.0:
			_do_phase_pop(pop_lift)
	collision_mask = Dims.mask_for(s.dim)
	Dims.notify(event, prev)
	if event == DimState.Event.MANUAL_UP or event == DimState.Event.MANUAL_DOWN \
			or event == DimState.Event.FORCED_UP or event == DimState.Event.COLLAPSE:
		_fov_kick = 1.0
		if event == DimState.Event.FORCED_UP or event == DimState.Event.COLLAPSE:
			if overlaps_dim(s.dim):
				if plant == "no_crush":
					last_shift_overlap = true
				else:
					die("crushed")
	elif event == DimState.Event.REFUSED:
		_shake = 1.0


## Flow: moving at (nearly) your current top speed with a key held builds it; stopping, crawling
## or standing still drains it; slamming into something halves it. Landed moves add a chunk
## (connected to the tech signal in _ready, and on catching a wall-run).
func _tick_flow(mv: Vector2, h0: float, dt: float) -> void:
	var base := max_speed_u * UNIT
	var moving := mv.length() > 0.2 or move_state == Move.SLIDE or move_state == Move.WALLRUN
	if h0 - hspeed > flow_bonk and move_state != Move.MANTLE:
		flow *= 0.5  # hit something
		bonked.emit()
	elif moving and hspeed >= max_speed * 0.85 and (move_state == Move.GROUND or move_state == Move.WALLRUN):
		# Feet on the ground or a wall only: hopping and air-strafing hold flow, they don't build
		# it (owner: holding slide and b-hopping was a dominant strat).
		flow = minf(flow + dt / flow_build, 1.0)
	elif (not moving and on_floor) or hspeed < base * 0.6:
		flow = maxf(flow - dt / flow_drain, 0.0)


## Landed moves feed flow, but variety counts: perfect landings (a hop chain's every landing)
## give nothing, and the same move twice running gives half.
func _flow_from_tech(n: String) -> void:
	if n == "perfect landing" or n == "perfect shift" or n == "shift cancel":
		return
	var id := hash(n)
	add_flow(flow_tech * (0.5 if id == last_flow_tech else 1.0))
	last_flow_tech = id


func add_flow(k: float) -> void:
	flow = clampf(flow + k, 0.0, 1.0)


## Slope boost: land on a downhill while moving down it and part of your fall turns into speed
## along the slope (the bit of the fall the slope doesn't stop).
func _slope_boost(fall_speed: float) -> void:
	var n := get_floor_normal()
	if n.y > 0.985 or fall_speed < 2.0:
		return
	var downhill := Vector3(n.x, 0, n.z).normalized()
	var hv := Vector3(velocity.x, 0, velocity.z)
	if hv.length() < 1.0 or hv.normalized().dot(downhill) < 0.3:
		return
	var sin_t := sqrt(maxf(1.0 - n.y * n.y, 0.0))
	var gain := fall_speed * sin_t * slope_boost
	velocity += downhill * gain
	if gain > 0.5:
		last_tech = "slope boost"
		tech.emit(last_tech)


## Movement tech from turning the bezel yourself:
##   perfect shift: shift up while you're bleeding (faster than your band allows) or down
##     while you're collapsing (slower than it allows), before the watch does it for you:
##     a speed kick along your run;
##   shift cancel: a shift in the air resets your wall-run lock and your climb, once per jump;
##   phase slide: a shift during a slide gives a burst, once per slide.
func _bezel_tech(event: int, from_dim: int, speed: float) -> void:
	var dir := Vector3(velocity.x, 0, velocity.z)
	dir = dir.normalized() if dir.length() > 0.1 else Basis(Vector3.UP, yaw) * Vector3.FORWARD
	var names := []
	var perfect := (event == DimState.Event.MANUAL_UP and speed > Tuning.band_max(from_dim)) \
			or (event == DimState.Event.MANUAL_DOWN and speed < Tuning.band_min(from_dim))
	# Owner: "the bezel boosts can cause me to accidentally bleed ... and die". A boost never
	# takes you past a margin under the top of the band you're now in.
	var room := maxf(Tuning.band_max(Dims.dim()) - bezel_boost_margin - hspeed, 0.0)
	if perfect:
		var kick := minf(perfect_shift_boost, room)
		velocity += dir * kick
		room -= kick
		names.append("perfect shift")
	if not on_floor and move_state != Move.MANTLE and not shift_cancel_used:
		shift_cancel_used = true
		climb_used = false
		wall_locked = false
		names.append("shift cancel")
	if move_state == Move.SLIDE and not phase_slide_used:
		phase_slide_used = true
		velocity += dir * minf(phase_slide_boost, room)
		names.append("phase slide")
	if not names.is_empty():
		last_tech = " + ".join(names)
		tech.emit(last_tech)


## Is the body inside geometry that exists in dimension d (or in common geometry)?
## If you're inside (or right under) a block that only exists in band d, how far up its top is
## from your feet, when that's within phase_pop_reach and there's room for you on it; else -1.
## A ray, not a shape test: deep inside a box the physics shape test sees no overlap.
func _phase_pop_lift(d: int) -> float:
	var space := get_world_3d().direct_space_state
	var q := PhysicsRayQueryParameters3D.create(global_position + Vector3.UP * (phase_pop_reach + 0.2),
			global_position + Vector3.UP * 0.1, Dims.layer_bit(d), [get_rid()])
	var hit := space.intersect_ray(q)
	if hit.is_empty() or (hit["normal"] as Vector3).y < 0.7:
		return -1.0
	var lift: float = (hit["position"] as Vector3).y - global_position.y
	if lift > phase_pop_reach:
		return -1.0
	_probe_shape.height = _shape.height - 0.1
	var xf := Transform3D(Basis(), global_position + Vector3(0, _shape.height * 0.5 + 0.08 + lift, 0))
	if _overlaps_shape(_probe_shape, xf, Dims.mask_for(d)):
		return -1.0  # no room on top
	return lift


## Phase pop: out on top of the block that just became solid around you, rising, with a kick
## along your run (capped under the band top like every bezel boost).
func _do_phase_pop(lift: float) -> void:
	global_position.y += lift + 0.05
	var dir := Vector3(velocity.x, 0, velocity.z)
	dir = dir.normalized() if dir.length() > 0.1 else Basis(Vector3.UP, yaw) * Vector3.FORWARD
	velocity.y = maxf(velocity.y, phase_pop_speed)
	var room := maxf(Tuning.band_max(Dims.dim()) - bezel_boost_margin - hspeed, 0.0)
	velocity += dir * minf(phase_pop_kick, room)
	on_floor = false
	if move_state == Move.GROUND or move_state == Move.SLIDE or move_state == Move.WALLRUN or move_state == Move.CLIMB:
		move_state = Move.AIR
	wall_time = 0.0
	last_tech = "phase pop"
	tech.emit(last_tech)


func overlaps_dim(d: int) -> bool:
	if d < 0 or d >= Tuning.dim_count():
		return false
	_probe_shape.height = _shape.height - 0.1
	var xf := Transform3D(Basis(), global_position + Vector3(0, _shape.height * 0.5 + 0.03, 0))
	return _overlaps_shape(_probe_shape, xf, Dims.mask_for(d))


func _overlaps_shape(shape: Shape3D, xf: Transform3D, mask: int) -> bool:
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = shape
	q.transform = xf
	q.collision_mask = mask
	q.exclude = [get_rid()]
	return not get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty()


# ======================================================================================
# Death and checkpoints
# ======================================================================================

func die(reason: String) -> void:
	deaths += 1
	last_death_reason = reason
	died.emit(reason)
	respawn()


func respawn() -> void:
	global_position = checkpoint["pos"]
	yaw = checkpoint["yaw"]
	pitch = 0.0
	rotation = Vector3(0, yaw, 0)
	velocity = Vector3.ZERO
	move_state = Move.AIR
	on_floor = false
	coyote = 0.0
	jump_buffer = 0.0
	pop_window = 0.0
	air_walljumps = 0
	flow = 0.0
	last_flow_tech = 0
	wall_normal = Vector3.ZERO
	wall_time = 0.0
	last_wall_normal = Vector3.ZERO
	wall_locked = false
	climb_used = false
	climb_power = 1.0
	shift_cancel_used = false
	phase_slide_used = false
	last_tech = ""
	jump_held = 0.0
	air_press = false
	slide_lock = 0.0
	lj_cap = 0.0
	since_land = 9.0
	coiled = false
	dodge_cd = 0.0
	slide_earned = false
	slide_time = 0.0
	_jump_released = false
	_held_at_release = 0.0
	since_jump = 9.0
	mantle_t = 0.0
	if crouched:
		_set_crouched(false)
	Dims.reset(int(checkpoint["dim"]))
	collision_mask = Dims.mask_for(Dims.dim())
	# CharacterBody3D keeps its own floor/wall/platform state from the last move_and_slide.
	# Clear it with a tiny upward move (snapping never applies moving up), then put the body
	# back exactly, so a restart is bit-identical to a fresh start.
	velocity = Vector3(0, 0.01, 0)
	move_and_slide()
	global_position = checkpoint["pos"]
	velocity = Vector3.ZERO
	on_floor = false
	reset_physics_interpolation()
	# Visual-only state too, so nothing from before the respawn (or a bad frame) lingers.
	_step_offset = 0.0
	_side_offset = Vector3.ZERO
	_land_dip = 0.0
	_land_vel = 0.0
	_roll = 0.0
	carve_lean = 0.0
	_bob_t = 0.0
	_fov_kick = 0.0
	_shake = 0.0
	respawned.emit()


## Back to a clean start: used by level restart, recordings and tests.
func reset_full(pos: Vector3, start_yaw: float, start_dim := 0) -> void:
	checkpoint = {"pos": pos, "yaw": start_yaw, "dim": start_dim}
	speed_limit = INF
	tick_count = 0
	deaths = 0
	prev_jump = false
	prev_crouch = false
	slide_cd = 0.0
	_look_acc = Vector2.ZERO
	_shift_pending = 0
	respawn()


func set_checkpoint(pos: Vector3, cp_yaw: float, dim: int) -> void:
	checkpoint = {"pos": pos, "yaw": cp_yaw, "dim": dim}


## Exact-bits hash of the whole sim state, in parts so a replay divergence says where.
func hash_parts() -> Dictionary:
	return {
		"pos": hash(var_to_bytes(global_position)),
		"vel": hash(var_to_bytes(velocity)),
		"look": hash(var_to_bytes([yaw, pitch])),
		"move": hash([move_state, on_floor, crouched, prev_jump, prev_crouch, tick_count, deaths, model]) if turn_model == "snap" \
			else hash([move_state, on_floor, crouched, prev_jump, prev_crouch, tick_count, deaths, model, turn_model, carve_lat, carve_brake, carve_high_accel, carve_air]),
		"timers": hash(var_to_bytes([coyote, jump_buffer, slide_cd, slide_lock, lj_cap, since_jump, wall_time, mantle_t, jump_held, air_press, pop_window, flow, last_flow_tech])),
		"parkour": hash(var_to_bytes([wall_normal, last_wall_normal, wall_locked, climb_used, mantle_from, mantle_to, mantle_exit, mantle_vault, mantle_dur, climb_power, shift_cancel_used, phase_slide_used, since_land, coiled, dodge_cd, slide_earned, slide_time, air_walljumps])),
		"dims": hash(Dims.state.hash_parts()),
	}


# ======================================================================================
# Camera feel (visual only, never touches the sim)
# ======================================================================================

func _process(delta: float) -> void:
	if camera == null or not velocity.is_finite():
		return
	var body := get_global_transform_interpolated()
	var target_eye := crouch_eye if crouched else stand_eye
	_eye = lerpf(_eye, target_eye, 1.0 - exp(-14.0 * delta))
	_step_offset = lerpf(_step_offset, 0.0, 1.0 - exp(-16.0 * delta))
	_side_offset = _side_offset.lerp(Vector3.ZERO, 1.0 - exp(-16.0 * delta))

	# Landing dip as a damped spring.
	_land_vel += (-_land_dip * 220.0 - _land_vel * 22.0) * delta
	_land_dip += _land_vel * delta
	_land_dip = clampf(_land_dip, -0.35, 0.1)

	var speed := hspeed
	# Head bob from a stride: cadence rises with speed (about 2.9 steps/s at run speed, 4 at
	# full flow). Each step is a dip and rise; the body sways side to side once per two steps.
	var grounded := on_floor and move_state == Move.GROUND and speed > 0.8
	_bob_w = lerpf(_bob_w, 1.0 if grounded else 0.0, 1.0 - exp(-(10.0 if grounded else 6.0) * delta))
	if grounded:
		var cadence := 1.6 + speed * 0.16
		_bob_t += delta * PI * cadence
		var n := int(_bob_t / PI)
		if n != _step_n:
			_step_n = n
			stepped.emit(speed)
	var amp := clampf(speed / 8.0, 0.0, 1.25) * _bob_w
	# Each step: low at heel strike (|cos| = 1 at the footfall), high mid-stride.
	var bob := (0.02 - 0.045 * absf(cos(_bob_t))) * amp
	var sway := sin(_bob_t) * 0.028 * amp
	var bob_roll := sin(_bob_t) * deg_to_rad(0.7) * amp
	var bob_pitch := -absf(cos(_bob_t)) * deg_to_rad(0.5) * amp

	# Strafe roll: lean into sideways velocity.
	var right := Basis(Vector3.UP, yaw).x
	var side := velocity.dot(right)
	var target_roll := -clampf(side / max_speed, -1, 1) * deg_to_rad(2.0)
	if move_state == Move.SLIDE:
		target_roll += deg_to_rad(3.0)
	elif turn_model == "carve" and move_state == Move.GROUND and on_floor:
		# Lean into a carve instead (velocity lags the view in one, so the strafe lean would
		# tip you out of the turn). Presentation only. carve_lean is + on a left turn
		# (signed_angle_to about UP), and + roll about FORWARD tips the head right, so negate:
		# head tips left into a left turn (owner 2026-11-19: "does the head lean the right way").
		target_roll = -carve_lean * deg_to_rad(3.5)
	if move_state == Move.WALLRUN:
		# Lean away from the wall, Titanfall style.
		target_roll = deg_to_rad(11.0) * signf(wall_normal.dot(right))
	_roll = lerpf(_roll, target_roll, 1.0 - exp(-10.0 * delta))

	_shake = maxf(_shake - delta * 4.0, 0.0)
	# Sliding rumbles, harder the faster you go.
	var rumble_to := clampf((speed - 3.0) / 12.0, 0.0, 1.0) if move_state == Move.SLIDE and on_floor else 0.0
	_slide_rumble = lerpf(_slide_rumble, rumble_to, 1.0 - exp(-12.0 * delta))
	var tms := Time.get_ticks_msec()
	var shake_off := Vector3(sin(tms * 0.09), cos(tms * 0.11), 0) * _shake * 0.02
	shake_off += Vector3(sin(tms * 0.37) * 0.6 + sin(tms * 0.83) * 0.4, cos(tms * 0.53) * 0.7 + sin(tms * 1.1) * 0.3, 0) * _slide_rumble * 0.006

	# Render look includes mouse movement not yet consumed by a tick: zero-latency feel.
	var ryaw := yaw - _look_acc.x
	var rpitch := clampf(pitch - _look_acc.y, -1.55, 1.55)
	var basis := Basis(Vector3.UP, ryaw) * Basis(Vector3.RIGHT, rpitch + bob_pitch) * Basis(Vector3.FORWARD, _roll + bob_roll)
	var mantle_dip := 0.0
	if move_state == Move.MANTLE:
		mantle_dip = -sin(mantle_t * PI) * (0.08 if mantle_vault else 0.16)
	var eye := Vector3(0, _eye + _step_offset + _land_dip + bob + mantle_dip, 0)
	camera.global_transform = Transform3D(basis, body.origin + eye + _side_offset + basis * (shake_off + Vector3(sway, 0, 0)))

	# FOV opens with speed, kicks on a shift.
	_fov_kick = maxf(_fov_kick - delta * 3.0, 0.0)
	# Opens from a jog: 88 standing, ~95 at run speed, ~104 at full flow, 110 flat out.
	var target_fov := 88.0 + clampf((speed - 3.0) / 19.0, 0, 1) * 22.0 + _fov_kick * 8.0
	camera.fov = lerpf(camera.fov, target_fov, 1.0 - exp(-8.0 * delta))
