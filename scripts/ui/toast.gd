extends CanvasLayer
## (preloaded where it's used: `const Toast := preload("res://scripts/ui/toast.gd")`)
## A quiet line at the top right (a case earned, a weekly challenge done), over the menus, the run and the
## 1v1 / co-op / Knockout screens (theirs start lower), on a small ink plate, gold; fades after a few
## seconds. The one place a case is announced (the HUD hides under the menus, and a 1v1 or Knockout win
## lands on a screen that isn't paused).
##   Toast.say("+2 cases · Win two 1v1s")

const SECS := 4.5
const GOLD := Color(1.0, 0.85, 0.35)

var _label: Label
var _plate: ColorRect  ## a small ink plate behind it, so it reads over the title's dial or a bright frame
var _t := 0.0
var _queue: Array[String] = []  ## lines waiting their turn (two cases at one finish: one after the other)


static func say(text: String) -> void:
	var tree := Engine.get_main_loop() as SceneTree
	if tree == null or tree.root == null:
		return
	var t := tree.root.get_node_or_null(^"BzToast")
	if t == null:
		t = load("res://scripts/ui/toast.gd").new()
		t.name = "BzToast"
		tree.root.add_child.call_deferred(t)
		t._show.call_deferred(text)
		return
	t._show(text)


func _init() -> void:
	layer = 60  # (over the menus (10), co-op / 1v1 / Knockout (39-40) and the death strip (50))
	process_mode = Node.PROCESS_MODE_ALWAYS
	_label = Label.new()
	_label.add_theme_font_override("font", Fonts.ui(600))
	_label.add_theme_font_size_override("font_size", 13)
	_label.add_theme_color_override("font_color", GOLD)
	_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_plate = ColorRect.new()
	_plate.color = Color(0.027, 0.035, 0.047, 0.82)
	_plate.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_plate)
	add_child(_label)
	visible = false


func _show(text: String) -> void:
	if _t > 0.0:
		_queue.append(text)
		return
	_label.text = text
	_t = SECS


## The line as it'd sit now (ui_audit checks it fits).
func text() -> String:
	return _label.text if visible else ""


## Gone at once (ui_audit, between screens).
func clear() -> void:
	_t = 0.0
	_queue.clear()
	visible = false


func _process(dt: float) -> void:
	if _t <= 0.0:
		visible = false
		if not _queue.is_empty():
			_show(_queue.pop_front())
		return
	_t -= dt
	var vs := get_viewport().get_visible_rect().size
	_label.size = Vector2(minf(720.0, vs.x - 240.0), 20)
	_label.position = Vector2(vs.x - 48.0 - _label.size.x, 12.0)
	var tw := _label.get_minimum_size().x
	_plate.position = Vector2(vs.x - 48.0 - tw - 10.0, 8.0)
	_plate.size = Vector2(tw + 20.0, 26.0)
	_label.modulate.a = clampf(_t / 0.6, 0.0, 1.0) * clampf((SECS - _t) / 0.25 + 0.2, 0.0, 1.0)
	_plate.modulate.a = _label.modulate.a
	visible = true
