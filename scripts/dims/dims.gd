extends Node
## Autoload "Dims". Owns the one DimState and tells the world when it changes.
## Physics layers: layer 1 = common geometry (solid in every dimension),
## layer 2 + d = geometry that only exists in dimension d.

signal shifted(dim: int, prev: int, event: int)
signal refused(dim: int)
signal reset_to(dim: int)

const COMMON_LAYER_BIT := 1  # layer 1

var state := DimState.new()


func _ready() -> void:
	_setup_input()


func dim() -> int:
	return state.dim


func bleed() -> float:
	return state.bleed


static func layer_bit(d: int) -> int:
	return 1 << (d + 1)


static func mask_for(d: int) -> int:
	return COMMON_LAYER_BIT | layer_bit(d)


func reset(to_dim: int = 0) -> void:
	state.reset(to_dim)
	reset_to.emit(to_dim)


func notify(event: int, prev: int) -> void:
	match event:
		DimState.Event.NONE:
			pass
		DimState.Event.REFUSED:
			refused.emit(state.dim)
		_:
			shifted.emit(state.dim, prev, event)


func _setup_input() -> void:
	var keys := {
		"move_forward": [KEY_W, KEY_UP],
		"move_back": [KEY_S, KEY_DOWN],
		"move_left": [KEY_A, KEY_LEFT],
		"move_right": [KEY_D, KEY_RIGHT],
		"jump": [KEY_SPACE],
		"crouch": [KEY_CTRL, KEY_C],  # not Shift: players hold it to "sprint" and end up sliding on ice
		"shift_up": [KEY_E],
		"shift_down": [KEY_Q],
		"restart": [KEY_R],
		"spot_set": [KEY_F],  # (practice from a spot: level.gd)
		"spot_go": [KEY_G],
		"inspect": [KEY_V],  # (look at the item in the watch hand: scripts/cosmetics)
		"debug_overlay": [KEY_F3],
		"record_toggle": [KEY_F9],
		"model_toggle": [KEY_F2],
	}
	for action in keys:
		if InputMap.has_action(action):
			continue
		InputMap.add_action(action)
		for k in keys[action]:
			var ev := InputEventKey.new()
			ev.physical_keycode = k
			InputMap.action_add_event(action, ev)
