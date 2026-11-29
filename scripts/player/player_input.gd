class_name PlayerInput
extends RefCounted
## One tick of player input. Live play fills it from Input; tests and replays fill it from a
## recording. Everything is quantised to ints so a replay reproduces the exact same floats.

const LOOK_Q := 8192.0  ## look units per radian
const MOVE_Q := 127.0

const BTN_JUMP := 1
const BTN_CROUCH := 2

var move_x: int = 0  ## -127..127, strafe right is +
var move_y: int = 0  ## -127..127, forward is +
var look_yaw: int = 0  ## per-tick yaw delta (mouse right is +)
var look_pitch: int = 0  ## per-tick pitch delta (mouse down is +)
var jump: bool = false  ## held
var crouch: bool = false  ## held
var shift: int = 0  ## -1, 0 or +1 bezel clicks this tick


func move() -> Vector2:
	var v := Vector2(move_x / MOVE_Q, move_y / MOVE_Q)
	return v.limit_length(1.0)


func to_array() -> Array:
	var b := (BTN_JUMP if jump else 0) | (BTN_CROUCH if crouch else 0)
	return [move_x, move_y, look_yaw, look_pitch, b, shift]


static func from_array(a: Array) -> PlayerInput:
	var i := PlayerInput.new()
	i.move_x = int(a[0])
	i.move_y = int(a[1])
	i.look_yaw = int(a[2])
	i.look_pitch = int(a[3])
	i.jump = (int(a[4]) & BTN_JUMP) != 0
	i.crouch = (int(a[4]) & BTN_CROUCH) != 0
	i.shift = int(a[5])
	return i


static func make(mx: float, my: float, jump_held := false, crouch_held := false, shift_req := 0, yaw_rad := 0.0) -> PlayerInput:
	var i := PlayerInput.new()
	i.move_x = int(round(clampf(mx, -1, 1) * MOVE_Q))
	i.move_y = int(round(clampf(my, -1, 1) * MOVE_Q))
	i.look_yaw = int(round(yaw_rad * LOOK_Q))
	i.jump = jump_held
	i.crouch = crouch_held
	i.shift = shift_req
	return i
