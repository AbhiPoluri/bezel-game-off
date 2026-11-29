class_name RecallNotice
extends Node3D
## A Cadence recall notice (design system 7.6): a white panel with a recall-red band, "PACER
## LINE RECALL", the recall line and the Cadence lockup. Faces +z (rotate the node to aim it).
## 2-3 per route, always readable from the route. The red band stays loud through the grade.

@export var size := Vector2(2.4, 1.6)
@export var code := "R-PC"

const INK := Color("#050506")
const RED := Color("#e01a2b")


func _ready() -> void:
	_quad(Vector3(0, 0, 0), size, Color.WHITE)
	var band_h := size.y * 0.2
	_quad(Vector3(0, size.y * 0.5 - band_h * 0.5, 0.005), Vector2(size.x, band_h), RED)
	var left := -size.x * 0.5 + size.x * 0.06
	_text(code, Fonts.ui(800), Color.WHITE, Vector3(left, size.y * 0.5 - band_h * 0.5, 0.01), band_h * 0.62)
	_text("PACER LINE\nRECALL", Fonts.ui(800), INK, Vector3(left, size.y * 0.12, 0.01), size.y * 0.15)
	_text("All Pacer units: proceed to the nearest depot\nand remain stationary. Thank you for your service.",
			Fonts.ui(400), INK, Vector3(left, -size.y * 0.2, 0.01), size.y * 0.055)
	_text("CADENCE LOGISTICS", Fonts.mono(500), INK, Vector3(left, -size.y * 0.4, 0.01), size.y * 0.05)


func _quad(pos: Vector3, s: Vector2, c: Color) -> void:
	var mi := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = s
	mi.mesh = q
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = c
	mi.material_override = m
	mi.position = pos
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)


## Left-aligned text whose cap height is about `h` metres.
func _text(t: String, font: Font, c: Color, pos: Vector3, h: float) -> void:
	var l := Label3D.new()
	l.text = t
	l.font = font
	l.font_size = 96
	l.outline_size = 0
	l.modulate = c
	l.shaded = false
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_LEFT
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	l.pixel_size = h / (96.0 * 0.72)
	l.position = pos  # left alignment: the text runs right from here
	add_child(l)
