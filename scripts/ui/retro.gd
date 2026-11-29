extends CanvasLayer
## Autoload "Retro": the retro screen filter (shaders/retro_filter.gdshader; owner 2026-11-21:
## "i want to experiment with different retro filters like a ps2 filter"). Settings -> Video ->
## Filter picks one (video/filter); F8 cycles them anywhere and names the one on screen.
## Layer 3: over the world, the hands (2) and under the HUD (4), so the timer and prompts stay
## sharp and the HUD's glitch vignette runs over the filtered frame. The menus (9, 10) draw clean.

const MODES := ["none", "ps2", "ps1", "vhs", "crt", "pocket"]
const NAMES := {"none": "None", "ps2": "PS2", "ps1": "PS1", "vhs": "VHS", "crt": "CRT", "pocket": "Pocket"}

var _rect: ColorRect
var _mat: ShaderMaterial
var _toast: Label
var _toast_t := 0.0


func _ready() -> void:
	layer = 3
	process_mode = Node.PROCESS_MODE_ALWAYS
	_rect = ColorRect.new()
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mat = ShaderMaterial.new()
	_mat.shader = load("res://shaders/retro_filter.gdshader")
	_rect.material = _mat
	add_child(_rect)
	_toast = Label.new()
	_toast.add_theme_font_override("font", Fonts.ui(600))
	_toast.add_theme_font_size_override("font_size", 14)
	_toast.add_theme_color_override("font_color", Color.WHITE)
	_toast.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_toast.position = Vector2(-220, 24)
	_toast.size = Vector2(196, 24)
	_toast.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_toast.visible = false
	add_child(_toast)
	set_mode(String(Settings.get_value("video/filter")))


func set_mode(m: String) -> void:
	if _mat == null:
		return  # (Settings applies before this autoload is ready; _ready reads the setting itself)
	var i := maxi(MODES.find(m), 0)
	_mat.set_shader_parameter("mode", i)
	_rect.visible = i != 0


func _unhandled_key_input(e: InputEvent) -> void:
	var k := e as InputEventKey
	if k.pressed and not k.echo and k.physical_keycode == KEY_F8:
		var i := MODES.find(String(Settings.get_value("video/filter")))
		var nxt: String = MODES[wrapi(i + 1, 0, MODES.size())]
		Settings.set_value("video/filter", nxt)
		_toast.text = "Filter · " + NAMES[nxt]
		_toast.visible = true
		_toast_t = 1.4
		get_viewport().set_input_as_handled()


func _process(delta: float) -> void:
	if _toast_t > 0.0:
		_toast_t -= delta
		_toast.visible = _toast_t > 0.0
