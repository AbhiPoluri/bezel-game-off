class_name CinematicOverlay
extends CanvasLayer
## Pure 2D screen-space overlay & kinetic typography renderer for Bezel's launch trailer & intro.
## Hosts hardware-clipped sub-controls for razor-sharp geometric mask wipes and split-seam hits,
## driven deterministically from KineticType (scripts/cinematic/kinetic_type.gd).

const KT := preload("res://scripts/cinematic/kinetic_type.gd")
const INK := Color("#050506")
const BONE := Color("#e6e4de")

var _root: Control
var _clip_a: Control
var _clip_b: Control

# Fade curtain (0 = clear, 1 = solid ink) & Bezel-Ring Iris Wipe transition
var fade_alpha := 0.0
var wipe_active := false
var wipe_prog := 0.0
var wipe_closing := true

# Active kinetic mode & parameters (set each frame by cinematic.gd)
var kinetic_mode := ""
var kinetic_local_t := 0.0
var kinetic_dur := 1.0
var kinetic_screen_pos := Vector2.ZERO
var kinetic_shift_t := 1.3714
var kinetic_hspeed := 10.0
var kinetic_word := ""
var kinetic_side := -1
var kinetic_band := 0
var kinetic_hit_t := 0.0

var show_skip_hint := false

var _montage_st := {}
var _1v1_st := {}
var _endless_clip := Rect2()


func _ready() -> void:
	layer = 50
	_root = Control.new()
	_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	_root.draw.connect(_draw_root)

	# Two persistent clip_contents controls for razor-sharp mask wipes & 1V1 split halves
	_clip_a = Control.new()
	_clip_a.clip_contents = true
	_clip_a.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_clip_a)
	_clip_a.draw.connect(_draw_clip_a)

	_clip_b = Control.new()
	_clip_b.clip_contents = true
	_clip_b.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_root.add_child(_clip_b)
	_clip_b.draw.connect(_draw_clip_b)


func clear_kinetic() -> void:
	kinetic_mode = ""
	_montage_st = {}
	_1v1_st = {}
	_endless_clip = Rect2()


func refresh() -> void:
	if _root == null:
		return
	var vs := _root.size
	var s := vs.y / 720.0 if vs.y > 1.0 else 1.0
	_montage_st = {}
	_1v1_st = {}
	_endless_clip = Rect2()
	_clip_a.visible = false
	_clip_b.visible = false

	match kinetic_mode:
		"montage":
			_montage_st = KT.montage_hit_state(vs, s, kinetic_word, kinetic_side, kinetic_band, kinetic_local_t, kinetic_hit_t)
			if not _montage_st.is_empty():
				var r: Rect2 = _montage_st["clip"]
				_clip_a.position = r.position
				_clip_a.size = r.size
				_clip_a.visible = r.size.x > 1.0 and r.size.y > 1.0
		"mode_endless":
			_endless_clip = KT.mode_endless_clip(vs, s, kinetic_local_t)
			if _endless_clip.size.x > 1.0:
				_clip_a.position = _endless_clip.position
				_clip_a.size = _endless_clip.size
				_clip_a.visible = true
		"mode_1v1":
			_1v1_st = KT.mode_1v1_state(vs, s, kinetic_local_t)
			if not _1v1_st.is_empty():
				var rl: Rect2 = _1v1_st["left_clip"]
				var rr: Rect2 = _1v1_st["right_clip"]
				_clip_a.position = rl.position
				_clip_a.size = rl.size
				_clip_a.visible = true
				_clip_b.position = rr.position
				_clip_b.size = rr.size
				_clip_b.visible = true

	_root.queue_redraw()
	if _clip_a.visible:
		_clip_a.queue_redraw()
	if _clip_b.visible:
		_clip_b.queue_redraw()


func _draw_root() -> void:
	var vs := _root.size
	if vs.x <= 1.0 or vs.y <= 1.0:
		return
	var s := vs.y / 720.0

	# Unclipped kinetic pieces (drawn over 3D world)
	match kinetic_mode:
		"shift_dial":
			KT.draw_shift_dial(_root, vs, s, kinetic_local_t)
		"bridge_lock":
			KT.draw_bridge_lock(_root, vs, s, kinetic_local_t, kinetic_screen_pos, kinetic_shift_t, kinetic_band)
		"speed_shift":
			KT.draw_speed_shift(_root, vs, s, kinetic_local_t, kinetic_hspeed, kinetic_shift_t)
		"mode_coop":
			KT.draw_mode_coop(_root, vs, s, kinetic_local_t)

	# Ink fade curtain (also solid ink ground for logo end card)
	var curtain := 1.0 if kinetic_mode == "logo" else fade_alpha
	if curtain > 0.002:
		_root.draw_rect(Rect2(Vector2.ZERO, vs), Color(INK, clampf(curtain, 0.0, 1.0)))

	# Deliberate Bezel-Ring Iris Wipe (drawn over world, under logo/skip)
	if wipe_active:
		KT.draw_bezel_wipe(_root, vs, s, wipe_prog, wipe_closing)

	# Logo kinetic assembly drawn OVER solid ink
	if kinetic_mode == "logo":
		KT.draw_logo_kinetic(_root, vs, s, kinetic_local_t, kinetic_dur)

	if show_skip_hint and curtain < 0.9:
		var hf := Fonts.ui(500)
		var hfs := maxi(roundi(11.0 * s), 10)
		var htxt := "ESC · SKIP"
		var hw := hf.get_string_size(htxt, HORIZONTAL_ALIGNMENT_LEFT, -1, hfs).x
		_root.draw_string(hf, Vector2(vs.x - 48.0 * s - hw, vs.y - 28.0 * s), htxt,
			HORIZONTAL_ALIGNMENT_LEFT, -1, hfs, Color(BONE, 0.45))


func _draw_clip_a() -> void:
	var vs := _root.size
	var s := vs.y / 720.0
	if kinetic_mode == "montage" and not _montage_st.is_empty():
		KT.draw_montage_hit_clipped(_clip_a, _montage_st, s)
	elif kinetic_mode == "mode_endless" and _endless_clip.size.x > 1.0:
		KT.draw_mode_endless(_clip_a, vs, s, kinetic_local_t, _endless_clip)
	elif kinetic_mode == "mode_1v1" and not _1v1_st.is_empty():
		KT.draw_mode_1v1_half(_clip_a, _1v1_st, s, false)


func _draw_clip_b() -> void:
	var vs := _root.size
	var s := vs.y / 720.0
	if kinetic_mode == "mode_1v1" and not _1v1_st.is_empty():
		KT.draw_mode_1v1_half(_clip_b, _1v1_st, s, true)
