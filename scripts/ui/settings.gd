extends Node
## Autoload "Settings": the player's settings (controls, sound, video), saved to
## user://settings.cfg and applied on boot. The settings screen (scripts/ui/settings_screen.gd)
## edits them through set_value(); everything applies live.
##
## Nothing here edits the player or the props. It hooks in from outside:
## - Look sensitivity and invert Y: the mouse motion is scaled (and its y flipped) in _input,
##   before the player reads it in _unhandled_input.
## - Field of view: the player sets camera.fov every frame (base 88 + speed, eased from the
##   camera's own value). The offset comes off first thing each frame (this node runs at a very
##   low process_priority) and goes back on from a hook node under the player, which processes
##   right after the player and before the HUD and the tutorial (they project the waypoint and
##   the tips through the camera, so they must see the FOV that's drawn).
## - SFX: every AudioStreamPlayer left on Master is moved to the SFX bus as it enters the tree
##   (the music sits on Music, the wind on Wind, which sends to SFX).
## - The world look stays in user://look.cfg (scripts/looks.gd): one source, shared with F7.
##
## --settings-file=<path> (a user arg, after --) reads and writes another file: captures and
## tests use it so they never touch the owner's real settings.

signal changed(key: String)

const Looks := preload("res://scripts/looks.gd")
const DEFAULT_CFG := "user://settings.cfg"
const BASE_FOV := 88.0  ## player.gd: the standing FOV the speed FOV opens from
const SFX_BUS := &"SFX"
const MUSIC_BUS := &"Music"

## The actions a player can rebind, in the order the settings list shows them: [action, name].
## Their defaults are whatever the input map holds at boot (dims.gd _setup_input).
const ACTIONS := [
	["move_forward", "Forward"], ["move_back", "Back"], ["move_left", "Left"], ["move_right", "Right"],
	["jump", "Jump"], ["crouch", "Slide"], ["shift_up", "Shift up"], ["shift_down", "Shift down"],
	["restart", "Restart"], ["spot_set", "Practice: mark a spot"], ["spot_go", "Practice: back to the spot"], ["inspect", "Inspect your item"],
]

## The controller buttons a player can rebind (owner 2026-11-21: "need a controller bind map"):
## [action, name, default button]. Sticks stay fixed (left moves, right looks); Start pauses and
## the d-pad drives the menus, so neither can be taken.
const PAD_ACTIONS := [
	["jump", "Jump", JOY_BUTTON_A], ["crouch", "Slide", JOY_BUTTON_B],
	["shift_up", "Shift up", JOY_BUTTON_RIGHT_SHOULDER], ["shift_down", "Shift down", JOY_BUTTON_LEFT_SHOULDER],
	["restart", "Restart", JOY_BUTTON_BACK], ["use", "Use a kiosk", JOY_BUTTON_X],
]

## Settings -> Sound -> Soundtrack values (music.gd soundtrack()): "auto" picks by the level's look,
## "mix" a set per city, or one of music.gd SETS. (A saved "concrete" falls back to auto: that set is gone.)
const MusicSets := preload("res://scripts/audio/music.gd")


static func soundtracks() -> Array:
	return ["auto", "mix"] + MusicSets.SETS.keys()


## Mix once this build has more than one set in its rotation (owner 2026-11-25: more variety), else auto.
static func default_soundtrack() -> String:
	return "mix" if MusicSets.mix_sets().size() > 1 else "auto"


const DEFAULTS := {
	"controls/sensitivity": 1.0,  ## × the player's own radians per pixel
	"controls/invert_y": false,
	"sound/master": 1.0,
	"sound/music": 1.0,  ## 100% = the tuned mix (the bus at music.gd BUS_DB)
	"sound/sfx": 1.0,
	"sound/mute": false,
	"sound/soundtrack": "auto",  ## auto (by the level's look) / mix / liquid / noir (scripts/audio/music.gd)
	## Whether the player has picked a soundtrack. Every save holds "auto" (the old default) whether
	## or not it was chosen: an unpicked "auto" reads as default_soundtrack(), so Mix reaches them.
	"sound/soundtrack_picked": false,
	"video/fullscreen": false,
	"video/vsync": false,  ## (owner 2026-11-30 on PC: "gpu cpu usage isnt high enough": frames uncapped by default)
	"video/fps_cap": "off",  ## off / 60 / 120 / 144 / 165 / 240: Engine.max_fps in a run (desktop)
	"video/menu_fps_cap": "60",  ## the same while a menu's open (owner 2026-11-30: "menus are uncapped add a fps cap for menus independant of gameplay cap"); scripts/ui/quality.gd
	"video/far_detail": "normal",  ## normal / full: far textures and meshes at full detail (scripts/ui/quality.gd)
	"video/uncapped": false,  ## (one-time: saves from before the change had vsync on; turned off once, then the player's choice)
	"video/fov": 88.0,
	"video/render_scale": 1.0,
	"video/quality": "auto",  ## auto / high / medium / low / lower / lowest (scripts/ui/quality.gd)
	"video/auto_level": 0,  ## where Auto settled (a Quality.LEVELS index), kept between sessions
	"video/filter": "none",  ## the retro screen filter (scripts/ui/retro.gd MODES)
	"video/ghosts": true,  ## race the world record's ghost (scripts/ghost)
	"video/ghost_mine": true,  ## race your own best run's ghost
	"video/weather": true,  ## the cities' weather (scripts/world/weather.gd); off: every city clear
	## Graphics, one thing each (owner 2026-11-30: "make the video settings more modular"; Settings >
	## Graphics, scripts/ui/settings_screen.gd). "preset" follows Quality.
	"video/aa": "preset",       ## preset / off / fxaa / msaa2 / msaa4 (scripts/ui/quality.gd)
	"video/retina": "auto",     ## desktop on a Retina screen: auto (full on High, half below) / full / half
	"video/shadows": "high",    ## high / low (nearer, two splits) / off: the moon's shadows (Level._apply_gfx)
	"video/glow": true,         ## the bloom on bright lights
	"video/haze": "high",       ## the lamps in the air: off / low 16 lamps / medium 32 / high 48 (Ambience)
	"video/post": true,         ## the ink outlines and the colour grade (shaders/post_ink)
	"video/ambience": true,     ## the city's life: dust, birds, steam, cables (scripts/world/ambience.gd)
	"video/fx_pools": false,    ## gear floors throw their colour under them (scripts/world/gta_fx.gd)
	"video/fx_glare": false,    ## lens glare on lamps
	"video/fx_adapt": false,    ## eye adaptation
	"video/fps": "fps",         ## the fps readout, top right: off / fps / ms / full (F3; scripts/world/gta_fx.gd)
}

var path := DEFAULT_CFG
var _v := {}
## Per action, the keys it had at boot ([physical keycode, ...]); the first one is the one a
## player rebinds, the rest (arrows, C) stay as alternates.
var _default_keys := {}
var _fov_cam: Camera3D
var _fov_on := 0.0
var _dirty := false
var _look := ""
var _scan_t := 0.0
var _headless := DisplayServer.get_name() == "headless"


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--settings-file="):
			path = a.substr(16)
	_ensure_buses()
	for row in ACTIONS:
		var keys: Array = []
		if InputMap.has_action(row[0]):
			for e in InputMap.action_get_events(row[0]):
				if e is InputEventKey:
					keys.append(_code(e))
		_default_keys[row[0]] = keys
	load_file()
	apply_all()
	get_tree().node_added.connect(_on_node_added)
	process_priority = -1000
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--menu-shots="):
			var shots: Node = load("res://scripts/ui/settings_shots.gd").new()
			shots.set("out_dir", a.substr(13))
			add_child(shots)


# ======================================================================================
# Store
# ======================================================================================

func load_file() -> void:
	_v = DEFAULTS.duplicate()
	var cf := ConfigFile.new()
	if cf.load(path) != OK:
		return
	for k: String in DEFAULTS:
		var parts := k.split("/")
		var v = cf.get_value(parts[0], parts[1], DEFAULTS[k])
		if typeof(v) == typeof(DEFAULTS[k]) or (DEFAULTS[k] is float and v is int):
			_v[k] = float(v) if DEFAULTS[k] is float else v
	if not bool(_v["video/uncapped"]):
		_v["video/vsync"] = false
		_v["video/uncapped"] = true
	for row in ACTIONS:
		var code := int(cf.get_value("keys", row[0], 0))
		if code > 0:
			_v["keys/" + row[0]] = code
	for row in PAD_ACTIONS:
		var b := int(cf.get_value("pad", row[0], -1))
		if b >= 0:
			_v["pad/" + row[0]] = b


## Saves at the end of the frame, once, however many values changed (a dragged slider).
func save() -> void:
	if not _dirty:
		_dirty = true
		_save_now.call_deferred()


func _save_now() -> void:
	_dirty = false
	var cf := ConfigFile.new()
	for k: String in _v:
		var parts := k.split("/")
		cf.set_value(parts[0], parts[1], _v[k])
	var err := cf.save(path)
	if err != OK:
		push_warning("Settings: could not save %s (%s)" % [path, error_string(err)])


func get_value(key: String) -> Variant:
	if key == "sound/soundtrack":
		var v := String(_v.get(key, DEFAULTS[key]))
		if v == "auto" and not bool(_v.get("sound/soundtrack_picked", false)):
			return default_soundtrack()
		if v == "mix" and MusicSets.mix_sets().size() < 2:
			return "auto"  # (a build with one set in the rotation: Mix is Auto)
		return v
	return _v.get(key, DEFAULTS.get(key))


func set_value(key: String, v: Variant) -> void:
	if key in ["sound/master", "sound/music", "sound/sfx"]:
		v = clampf(float(v), 0.0, 1.0)
	elif key == "sound/soundtrack":
		v = String(v) if String(v) in soundtracks() else "auto"
		_v["sound/soundtrack_picked"] = true
	elif key == "controls/sensitivity":
		v = clampf(snappedf(float(v), 0.05), 0.2, 3.0)
	elif key == "video/fov":
		v = clampf(roundf(float(v)), 70.0, 110.0)
	elif key == "video/render_scale":
		v = clampf(snappedf(float(v), 0.05), 0.5, 1.0)
	elif key == "video/quality":
		v = String(v) if String(v) in ["auto", "high", "medium", "low", "lower", "lowest"] else "auto"
		if v == "auto" and String(_v.get(key, "auto")) != "auto":
			_v["video/auto_level"] = 0  # (picking Auto again starts over from High)
	elif key == "video/auto_level":
		v = clampi(int(v), 0, 4)
	elif key == "video/filter":
		v = String(v) if String(v) in ["none", "ps2", "ps1", "vhs", "crt", "pocket"] else "none"
	_v[key] = v
	_apply(key)
	save()
	changed.emit(key)


# ======================================================================================
# Keys
# ======================================================================================

static func _code(e: InputEventKey) -> int:
	return int(e.physical_keycode) if e.physical_keycode != KEY_NONE else int(e.keycode)


## The key an action is bound to now (its rebindable one).
func key_for(action: String) -> int:
	if _v.has("keys/" + action):
		return int(_v["keys/" + action])
	var d: Array = _default_keys.get(action, [])
	return int(d[0]) if d.size() > 0 else KEY_NONE


## Every key an action answers to, for the readable list ("W / Up").
func keys_text(action: String) -> String:
	var parts: Array[String] = [key_name(key_for(action))]
	var d: Array = _default_keys.get(action, [])
	for i in range(1, d.size()):
		if int(d[i]) != key_for(action):
			parts.append(key_name(int(d[i])))
	return " / ".join(parts)


static func key_name(code: int) -> String:
	match code:
		KEY_NONE: return "—"
		KEY_SPACE: return "Space"
		KEY_CTRL: return "Ctrl"
		KEY_SHIFT: return "Shift"
		KEY_ALT: return "Alt"
		KEY_UP: return "Up"
		KEY_DOWN: return "Down"
		KEY_LEFT: return "Left"
		KEY_RIGHT: return "Right"
	return OS.get_keycode_string(code)


## Keys a player can't take: the menus and dev keys own them.
static func reserved(code: int) -> bool:
	return code in [KEY_ESCAPE, KEY_ENTER, KEY_KP_ENTER, KEY_F1, KEY_F2, KEY_F3, KEY_F4, KEY_F6, KEY_F7, KEY_F8, KEY_F9]


## Bind `action` to `code`. A key already used by another action swaps over to it, so no two
## actions ever share a key.
func bind(action: String, code: int) -> void:
	if reserved(code):
		return
	var old := key_for(action)
	for row in ACTIONS:
		if row[0] != action and key_for(row[0]) == code:
			_v["keys/" + row[0]] = old
	_v["keys/" + action] = code
	_apply_keys()
	save()
	changed.emit("keys")


## The controller button an action is on now.
func pad_for(action: String) -> int:
	if _v.has("pad/" + action):
		return int(_v["pad/" + action])
	for row in PAD_ACTIONS:
		if row[0] == action:
			return int(row[2])
	return JOY_BUTTON_INVALID


static func pad_reserved(b: int) -> bool:
	return b in [JOY_BUTTON_START, JOY_BUTTON_GUIDE, JOY_BUTTON_DPAD_UP, JOY_BUTTON_DPAD_DOWN, JOY_BUTTON_DPAD_LEFT, JOY_BUTTON_DPAD_RIGHT]


## Put `action` on button `b`; an action already on it swaps to the old one.
func bind_pad(action: String, b: int) -> void:
	if pad_reserved(b):
		return
	var old := pad_for(action)
	for row in PAD_ACTIONS:
		if row[0] != action and pad_for(row[0]) == b:
			_v["pad/" + row[0]] = old
	_v["pad/" + action] = b
	apply_pad()
	save()
	changed.emit("pad")


func reset_pad() -> void:
	for row in PAD_ACTIONS:
		_v.erase("pad/" + row[0])
	apply_pad()
	save()
	changed.emit("pad")


## The controller buttons into the input map (each action's joypad buttons replaced; its keys kept).
func apply_pad() -> void:
	for row in PAD_ACTIONS:
		var a: String = row[0]
		if not InputMap.has_action(a):
			InputMap.add_action(a)
		for e in InputMap.action_get_events(a):
			if e is InputEventJoypadButton:
				InputMap.action_erase_event(a, e)
		var ev := InputEventJoypadButton.new()
		ev.button_index = pad_for(a) as JoyButton
		InputMap.action_add_event(a, ev)


func reset_keys() -> void:
	for row in ACTIONS:
		_v.erase("keys/" + row[0])
	_apply_keys()
	save()
	changed.emit("keys")


func _apply_keys() -> void:
	for row in ACTIONS:
		var a: String = row[0]
		if not InputMap.has_action(a):
			continue
		# (only the keys: the controller's buttons and sticks on the same action stay)
		for e in InputMap.action_get_events(a):
			if e is InputEventKey:
				InputMap.action_erase_event(a, e)
		var codes: Array = [key_for(a)]
		var d: Array = _default_keys.get(a, [])
		for i in range(1, d.size()):
			# (an alternate another action has taken is dropped, so keys never double up)
			var taken := false
			for other in ACTIONS:
				if other[0] != a and key_for(other[0]) == int(d[i]):
					taken = true
			if not taken and not codes.has(int(d[i])):
				codes.append(int(d[i]))
		for c in codes:
			if int(c) == KEY_NONE:
				continue
			var ev := InputEventKey.new()
			ev.physical_keycode = int(c)
			InputMap.action_add_event(a, ev)


# ======================================================================================
# Apply
# ======================================================================================

func apply_all() -> void:
	for k: String in DEFAULTS:
		_apply(k)
	_apply_keys()


func _apply(key: String) -> void:
	match key:
		"sound/master", "sound/mute":
			var m := AudioServer.get_bus_index(&"Master")
			AudioServer.set_bus_volume_db(m, _db(float(get_value("sound/master"))))
			AudioServer.set_bus_mute(m, bool(get_value("sound/mute")))
		"sound/music":
			var i := AudioServer.get_bus_index(MUSIC_BUS)
			if i != -1:
				AudioServer.set_bus_volume_db(i, float(Music.BUS_DB) + _db(float(get_value("sound/music"))))
		"sound/sfx":
			var i := AudioServer.get_bus_index(SFX_BUS)
			if i != -1:
				AudioServer.set_bus_volume_db(i, _db(float(get_value("sound/sfx"))))
		"video/fullscreen":
			if _headless or OS.has_feature("web"):
				return
			var full := bool(get_value("video/fullscreen"))
			var cur := DisplayServer.window_get_mode()
			var is_full := cur in [DisplayServer.WINDOW_MODE_FULLSCREEN, DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN]
			if full != is_full:
				DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN if full else DisplayServer.WINDOW_MODE_WINDOWED)
		"video/vsync":
			if _headless or OS.has_feature("web"):
				return
			DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED if bool(get_value("video/vsync")) else DisplayServer.VSYNC_DISABLED)
		"video/fps_cap", "video/menu_fps_cap":
			var q := get_node_or_null(^"/root/Quality")
			if q:
				q.call("apply_cap")
		"video/filter":
			var r := get_node_or_null("/root/Retro")
			if r:
				r.set_mode(String(get_value("video/filter")))
		"video/render_scale", "video/quality", "video/auto_level", "video/aa", "video/retina", "video/far_detail":
			# (scripts/ui/quality.gd puts the level and the scale on the screen)
			var q := get_node_or_null(^"/root/Quality")
			if q:
				q.call("apply")
			else:
				var vp := get_tree().root
				vp.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
				vp.scaling_3d_scale = float(get_value("video/render_scale"))


static func _db(v: float) -> float:
	return linear_to_db(v) if v > 0.001 else -80.0


func _ensure_buses() -> void:
	# default_bus_layout.tres has them; this covers a project opened without it.
	for b in [MUSIC_BUS, SFX_BUS]:
		if AudioServer.get_bus_index(b) == -1:
			AudioServer.add_bus()
			var i := AudioServer.bus_count - 1
			AudioServer.set_bus_name(i, b)
			AudioServer.set_bus_send(i, &"Master")
	var w := AudioServer.get_bus_index(&"Wind")
	if w != -1:
		AudioServer.set_bus_send(w, SFX_BUS)


func _on_node_added(n: Node) -> void:
	if n is Player:
		_add_fov_hook.call_deferred(n)
		return
	if n is AudioStreamPlayer or n is AudioStreamPlayer2D or n is AudioStreamPlayer3D:
		if StringName(n.get("bus")) == &"Master":
			n.set("bus", SFX_BUS)


## The world look (scripts/looks.gd), live in the level if one is up, saved to look.cfg.
func look() -> String:
	return _look if _look != "" else Looks.current()


func set_look(n: String, level: Node, persist := true) -> void:
	if not Looks.PRESETS.has(n):
		return
	_look = n  # (a --look=<name> launch arg would otherwise keep winning in Looks.current())
	if persist:
		Looks.save(n)
	# The same steps as level.gd's F7.
	if level and level.has_method("_apply_look") and level.call("_night") and level.get("_ink_mat"):
		level.set("world_look", n)
		level.call("_apply_look")
		level.call("_apply_env", level.call("_env_for", Dims.dim()))
	changed.emit("video/look")


# ======================================================================================
# Mouse and FOV hooks
# ======================================================================================

func _input(e: InputEvent) -> void:
	if e is InputEventMouseMotion and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		var mm := e as InputEventMouseMotion
		var s := float(get_value("controls/sensitivity"))
		var flip := -1.0 if bool(get_value("controls/invert_y")) else 1.0
		mm.screen_relative = Vector2(mm.screen_relative.x * s, mm.screen_relative.y * s * flip)
		mm.relative = Vector2(mm.relative.x * s, mm.relative.y * s * flip)


## Off before anything processes this frame (the player eases from the camera's own value).
func _process(dt: float) -> void:
	# (node_added misses the boot scene's player: look for players without the hook now and then)
	_scan_t -= dt
	if _scan_t <= 0.0:
		_scan_t = 0.5
		var cur := get_tree().current_scene
		if cur:
			var found: Array[Node] = cur.find_children("*", "Player", true, false)
			if cur is Player:
				found.append(cur)
			for pl in found:
				if pl.get_node_or_null("SettingsFov") == null:
					_add_fov_hook(pl)
	if _fov_cam and is_instance_valid(_fov_cam) and _fov_on != 0.0:
		_fov_cam.fov -= _fov_on
	_fov_cam = null
	_fov_on = 0.0


## Back on right after the player has set its FOV (FovHook, under the player).
func fov_apply(cam: Camera3D) -> void:
	if cam == null or _fov_on != 0.0:
		return
	var off := float(get_value("video/fov")) - BASE_FOV
	if absf(off) < 0.01:
		return
	_fov_cam = cam
	_fov_on = off
	cam.fov += off


func _add_fov_hook(p: Node) -> void:
	if is_instance_valid(p) and p.is_inside_tree() and p.get_node_or_null("SettingsFov") == null:
		var h := FovHook.new()
		h.name = "SettingsFov"
		h.player = p
		p.add_child(h)


## Processes after its parent, the player (tree order), and before the player's later siblings.
class FovHook extends Node:
	var player: Node

	func _ready() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS  # paused too: the frozen frame keeps the FOV

	func _process(_dt: float) -> void:
		var cam = player.get("camera") if player else null
		if cam is Camera3D:
			Settings.fov_apply(cam)
