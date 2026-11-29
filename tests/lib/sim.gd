class_name Sim
extends RefCounted
## Drives a Player tick by tick from a script. The player is put in manual mode and the
## driver calls tick() directly: exactly one tick per input, no ticks between calls, and it
## runs as fast as the CPU allows. The world is static, so no physics step is needed between
## ticks (the level only needs a few real frames after loading for CSG collision to exist).

const DT := 1.0 / 120.0

var tree: SceneTree
var player: Player
var oracles: Oracles
var _i := 0


func _init(t: SceneTree) -> void:
	tree = t


func use_player(p: Player) -> Sim:
	player = p
	p.manual = true
	oracles = Oracles.new().attach(p)
	return self


## Runs up to n ticks with input_fn(player, i) -> PlayerInput. stop(player) -> bool is checked
## after each tick and ends early. Returns ticks run.
func run(n: int, input_fn: Callable, stop := Callable()) -> int:
	var done := 0
	for k in n:
		_i += 1
		player.tick(input_fn.call(player, _i), DT)
		done += 1
		if stop.is_valid() and stop.call(player):
			break
	return done


func idle(n: int) -> void:
	run(n, func(_p, _i): return PlayerInput.new())


## Lets the engine run real frames (e.g. after loading a level so CSG builds its collision).
func settle(frames := 10) -> void:
	for k in frames:
		await tree.physics_frame


## Spawn: put the player somewhere with a clean state and optional starting velocity.
func place(pos: Vector3, yaw := 0.0, vel := Vector3.ZERO, dim := 0) -> void:
	player.reset_full(pos, yaw, dim)
	player.velocity = vel
