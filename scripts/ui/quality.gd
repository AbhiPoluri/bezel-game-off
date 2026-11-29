extends Node
## Autoload "Quality": how much the GPU is asked to do (owner 2026-11-22: "optimise browser
## performance"). Settings -> Video -> Quality: Auto (the default), High, Medium, Low, Lowest.
##
## Measured in Chrome (tools/web_perf.py, city 8148 at 2x pixels to stand in for a weaker GPU):
## 4x MSAA 5.77 ms, 2x 4.67 ms, off with FXAA 4.00 ms; the hands' own 4x viewport about 0.25 ms.
## So the steps give up anti-aliasing first, then pixels:
##   High    4x MSAA (the world and the hands)           - the look as tuned
##   Medium  2x MSAA
##   Low     FXAA instead of MSAA
##   Lower   FXAA, 85% pixels
##   Lowest  FXAA, 70% pixels
## (each on top of the Render scale slider). Auto starts where it last settled and steps down
## when a run's frames run long (the median frame over 2 s past 19 ms, under ~52 fps); it never
## steps up on its own, since a capped frame can't show headroom. Picking Auto again starts over.

const LEVELS := [
	{"name": "High", "msaa": Viewport.MSAA_4X, "fxaa": false, "scale": 1.0},
	{"name": "Medium", "msaa": Viewport.MSAA_2X, "fxaa": false, "scale": 1.0},
	{"name": "Low", "msaa": Viewport.MSAA_DISABLED, "fxaa": true, "scale": 1.0},
	{"name": "Lower", "msaa": Viewport.MSAA_DISABLED, "fxaa": true, "scale": 0.85},
	{"name": "Lowest", "msaa": Viewport.MSAA_DISABLED, "fxaa": true, "scale": 0.7},
]
## Settings "video/quality" values -> level (auto: "video/auto_level").
const PICKS := {"high": 0, "medium": 1, "low": 2, "lower": 3, "lowest": 4}
const SLOW_MS := 19.0  ## a median frame past this (under ~52 fps) is too slow
const WINDOW := 2.0  ## s of frames judged at once
const SETTLE := 3.0  ## s after a scene change (shader compiles, loading) before frames count
const VM_GROUP := &"bz_vm_viewport"  ## the hands' SubViewport (scripts/ui/viewmodel.gd)

signal level_changed(level: int)

var _frames := PackedFloat32Array()
var _win_t := 0.0
var _up_at := 0  ## when it last stepped up (ms)
var _no_up := false  ## a step up that didn't hold: none more this session
var _fast := 0  ## windows in a row well under SLOW_MS (a step up after 3)
var _settle := SETTLE
var _scene: Node
var _last_us := 0
var _in_run := false
var _scan := 0.0
var _headless := DisplayServer.get_name() == "headless"


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	apply()


func _settings() -> Node:
	return get_node_or_null(^"/root/Settings")


## The level in use now.
func level() -> int:
	var st := _settings()
	if st == null:
		return 0
	var pick := String(st.call("get_value", "video/quality"))
	if PICKS.has(pick):
		return int(PICKS[pick])
	return clampi(int(st.call("get_value", "video/auto_level")), 0, LEVELS.size() - 1)


func level_name() -> String:
	return String(LEVELS[level()]["name"])


func msaa() -> Viewport.MSAA:
	return LEVELS[level()]["msaa"]


## The browser on a high-density screen (owner 2026-11-29: "triple the in game performance"): the
## canvas is drawn at the screen's own pixels, devicePixelRatio times the page's, so a Retina screen
## draws the 3D world at 4x the pixels and took 11.25 ms a frame moving through city 8202 where a
## normal screen took 6.2 (Chrome, this Mac). The 3D world is drawn at the page's pixels instead
## (1 / devicePixelRatio, at most 2x), 7.55 ms; the menus, the HUD and the text stay at full density.
## 1.0 on the desktop and on a normal screen.
func hidpi_scale() -> float:
	if not OS.has_feature("web"):
		# (the desktop on a Retina screen too, 2026-11-30 speed work: the 3D at the window's points, not
		# its pixels; the menus, HUD and text stay at full density. City 24 at 1600x900: 5.8 -> 4.9 ms)
		var ds := DisplayServer.screen_get_scale(DisplayServer.window_get_current_screen())
		return 1.0 / clampf(ds, 1.0, 2.0)
	var r = JavaScriptBridge.eval("window.devicePixelRatio || 1", true)
	var dpr := float(r) if r != null else 1.0
	return 1.0 / clampf(dpr, 1.0, 2.0)


## Put the level on the screen (the root viewport, the hands' viewport, the pixel scale).
func apply() -> void:
	var lv: Dictionary = LEVELS[level()]
	var root := get_tree().root
	var msaa: Viewport.MSAA = lv["msaa"]
	var fxaa: bool = lv["fxaa"]
	var aa := String(_settings().call("get_value", "video/aa")) if _settings() else "preset"
	# (High on a Retina screen: MSAA 2x, not 4x. Its pixels are too small to tell them apart at 1:1, and
	# it's 1.35 ms a frame at the full screen; the speed work, 2026-11-30)
	if aa == "preset" and msaa == Viewport.MSAA_4X and not OS.has_feature("web") \
			and DisplayServer.screen_get_scale(DisplayServer.window_get_current_screen()) >= 2.0:
		msaa = Viewport.MSAA_2X
	match aa:  # (Settings > Graphics > Anti-aliasing: "preset" follows the level)
		"off": msaa = Viewport.MSAA_DISABLED; fxaa = false
		"fxaa": msaa = Viewport.MSAA_DISABLED; fxaa = true
		"msaa2": msaa = Viewport.MSAA_2X; fxaa = false
		"msaa4": msaa = Viewport.MSAA_4X; fxaa = false
	root.msaa_3d = msaa
	root.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA if fxaa else Viewport.SCREEN_SPACE_AA_DISABLED
	var user_scale := 1.0
	var st := _settings()
	if st:
		user_scale = float(st.call("get_value", "video/render_scale"))
	root.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
	# (the Retina halving only below High on the desktop: owner 2026-11-30, "resolution looks low on high")
	var ret := String(st.call("get_value", "video/retina")) if st else "auto"
	var hd := hidpi_scale()
	if not OS.has_feature("web"):
		hd = 1.0 if ret == "full" or (ret == "auto" and level() == 0) else hidpi_scale()
	root.scaling_3d_scale = clampf(user_scale * float(lv["scale"]) * hd, 0.35, 1.0)
	# Settings > Graphics > Distance detail (owner 2026-11-30: "resolution seems to drop off depending on
	# distance add an option to turn that off"): Full keeps far textures sharp (16x anisotropic, a
	# sharper mip pick) and meshes at their full detail (no automatic level of detail).
	var full := st != null and String(st.call("get_value", "video/far_detail")) == "full"
	root.anisotropic_filtering_level = Viewport.ANISOTROPY_16X if full else Viewport.ANISOTROPY_4X
	root.mesh_lod_threshold = 0.0 if full else 1.0
	root.texture_mipmap_bias = -0.5 if full else 0.0
	for v in get_tree().get_nodes_in_group(VM_GROUP):
		(v as Viewport).msaa_3d = msaa
	level_changed.emit(level())


## The frame cap: Settings' Frame cap in a run, its Menu frame cap while a menu's open (desktop;
## the browser paces frames itself).
var _capped_menu := -1


func apply_cap() -> void:
	_capped_menu = -1  # (the next frame sets it)


func _cap_frame() -> void:
	if _headless or OS.has_feature("web"):
		return
	var menu := false
	for n in get_tree().get_nodes_in_group(&"bz_menu"):
		if (n as Node).call("is_open"):
			menu = true
			break
	if int(menu) == _capped_menu:
		return
	_capped_menu = int(menu)
	var st := _settings()
	if st == null:
		return
	var cap := String(st.call("get_value", "video/menu_fps_cap" if menu else "video/fps_cap"))
	Engine.max_fps = 0 if cap == "off" else int(cap)


func _process(_dt: float) -> void:
	_cap_frame()
	var now := Time.get_ticks_usec()
	var ms := (now - _last_us) / 1000.0
	_last_us = now
	var st := _settings()
	if _headless or st == null or String(st.call("get_value", "video/quality")) != "auto":
		return
	var cur := get_tree().current_scene
	if cur != _scene:
		_scene = cur
		_settle = SETTLE
		_frames.clear()
		_win_t = 0.0
	# only a run's frames count: a player in the scene (looked for twice a second), nothing paused
	_scan -= ms / 1000.0
	if _scan <= 0.0:
		_scan = 0.5
		_in_run = cur != null and not cur.find_children("*", "Player", true, false).is_empty()
	if get_tree().paused or not _in_run:
		_frames.clear()
		_win_t = 0.0
		return
	if _settle > 0.0:
		_settle -= ms / 1000.0
		return
	feed(ms)


## Forget the frames gathered so far (a new run, or a test).
func reset_window() -> void:
	_frames.clear()
	_win_t = 0.0


## One run frame of `ms`: every WINDOW s, step down a level if the median frame was slow.
func feed(ms: float) -> void:
	var st := _settings()
	if st == null:
		return
	_frames.append(ms)
	_win_t += ms / 1000.0
	if _win_t < WINDOW:
		return
	var sorted := _frames.duplicate()
	sorted.sort()
	var median := sorted[sorted.size() / 2]
	_frames.clear()
	_win_t = 0.0
	var lvl := level()
	# (and back up, owner 2026-11-30 on PC: "gpu cpu usage isnt high enough": a level given up on a slow
	# stretch, or before the faster renderer, came back never. Three windows in a row well under the
	# mark step it up one; if the level it went up to proves slow within 30 s, it steps back down and
	# stays there for the session, so it doesn't seesaw.)
	var auto := String(st.call("get_value", "video/quality")) == "auto"
	if auto and lvl > 0 and median < SLOW_MS * 0.5 and not _no_up:
		_fast += 1
		if _fast >= 3:
			_fast = 0
			st.call("set_value", "video/auto_level", lvl - 1)
			_up_at = Time.get_ticks_msec()
			_settle = 2.0
			print_verbose("Quality: median frame %.1f ms -> up to %s" % [median, level_name()])
			return
	else:
		_fast = 0
	if median > SLOW_MS and lvl < LEVELS.size() - 1 and auto:
		if _up_at > 0 and Time.get_ticks_msec() - _up_at < 30000:
			_no_up = true  # (the level it stepped up to was too much: no more steps up this session)
		st.call("set_value", "video/auto_level", lvl + 1)
		_settle = 1.0  # (the new level's own first frames)
		print_verbose("Quality: median frame %.1f ms -> %s" % [median, level_name()])
