extends Node
## Autoload "Music": soundtracks, each a menu theme and a four-stem run cue that follows the gear.
## (The concrete cyber-funk set is gone: owner 2026-11-22, "drop the concrete track, we don't need it".)
##
##   liquid   - liquid drum & bass, picked in Settings (owner 2026-11-22: "liquid is good i like it"):
##              a Muse kit break, sub, Suitcase piano, violins, reese, alto sax (A minor, 175 bpm,
##              32 bars, tools/music/drafts.py). Its menu theme is the run loop without break or sax.
##   nightdrive - liquid's night-drive sibling (owner 2026-11-25: "i like night drive"): a reese-sub,
##              Muse violin pads, a sparse Wurly melody on a delay (F minor 9ths, 170 bpm, 32 bars,
##              tools/music/drafts_more.py). In Mix's rotation with liquid, sunny, rainy and dusk.
##   sunny    - liquid's sunny sibling, the ALTO lead (owner 2026-11-25: "add sunny alto and rainy to mix
##              and dusk"): bouncy Muse electric bass, bright Suitcase stabs, a short punchy alto sax hook
##              (D major, 172 bpm, tools/music/drafts_more.py sunny2).
##   rainy    - "Rainy rooftops": deep rolling sub, lush Suitcase, a soft ride, a sparse Wurly melody on a
##              delay (E minor / dorian, 168 bpm, drafts_more.py rainy).
##   dusk     - from the liquid recipe (tools/music/recipes/dusk.json): rolling bass, Suitcase comping,
##              a punchy alto sax line (C minor, 171 bpm).
##   noir     - for the noir art maps (map art style "noir", look "noir"): the bebop set,
##              "Night Shift" on the menus, "Rooftop Changes" in a run (C minor, 175 bpm, AABA).
## Settings -> Sound -> Soundtrack ("sound/soundtrack": auto / mix / one set) can pin one; auto
## plays liquid, noir on the noir looks. Mix (owner 2026-11-25: "I want more music so there's some
## variety") gives each city one of the sets marked "mix", picked from the city's seed so a city
## always keeps its music, and consecutive cities rotate through them (mix_pick); the noir looks
## still take noir, and the menus keep a calm theme (the auto set's), only a run follows the city.
## Mix is the default once more than one "mix" set is installed (Settings.default_soundtrack).
## A new set is its folder under assets/music/ plus one entry in SETS. A change crossfades the sets
## (CUE_FADE); nothing else restarts.
##
## Each run cue is four stems of one loop, identical in length to the sample (1,935,360 samples
## at 44.1 kHz for liquid and for noir, 1,992,282 nightdrive, 1,969,116 sunny, 2,016,000 rainy, 1,980,632 dusk). The four players of a set start in the same frame, so the
## AudioServer starts them in the same mix block, and identical lengths keep them locked as they
## loop. (AudioStreamSynchronized would do the same, but in 4.7.2 it leaks its playback at quit.)
## Each gear sets which stems are up:
##                 liquid                                      noir
##   Still   - half-time kick, rim, 8th shaker, pad          | walking bass + ride and kit
##   Drift   - + the break, swung 16th hats, sub              | + piano comping
##   Rush    - + Suitcase keys, violins, reese, ride          | + muted trumpet head
##   Redline - + alto sax line, crashes, risers, shaker       | + tenor double-time, hot kit
## nightdrive: Still a dark pad, half-time kick, rim, shaker; Drift + the break, shuffle hats,
## reese-sub; Rush + violin pads, echoed plucks, ride; Redline + the Wurly melody, crashes, risers.
## A shift fades the stems toward the new gear; nothing restarts, so the groove never breaks.
## Everything runs on its own "Music" bus, under the SFX. Pause ducks the run cue.
## The audio is rendered by tools/music/drafts.py (liquid) and tools/music/build.py (noir): Muse
## Sounds via MuseScore 4, plus numpy synthesis.

## name: the Settings label; mix: in Mix's rotation (noir stays on its own looks: it's the noir maps' score).
const SETS := {
	"liquid": {
		"name": "Liquid",
		"mix": true,
		"menu": "res://assets/music/liquid/menu_liquid.ogg",
		"stems": [
			"res://assets/music/liquid/run_still.ogg",
			"res://assets/music/liquid/run_drift.ogg",
			"res://assets/music/liquid/run_rush.ogg",
			"res://assets/music/liquid/run_redline.ogg",
		],
	},
	"nightdrive": {
		"name": "Night drive",
		"mix": true,
		"menu": "res://assets/music/nightdrive/menu_nightdrive.ogg",
		"stems": [
			"res://assets/music/nightdrive/run_still.ogg",
			"res://assets/music/nightdrive/run_drift.ogg",
			"res://assets/music/nightdrive/run_rush.ogg",
			"res://assets/music/nightdrive/run_redline.ogg",
		],
	},
	"sunny": {
		"name": "Sunny",
		"mix": true,
		"menu": "res://assets/music/sunny/menu_sunny.ogg",
		"stems": [
			"res://assets/music/sunny/run_still.ogg",
			"res://assets/music/sunny/run_drift.ogg",
			"res://assets/music/sunny/run_rush.ogg",
			"res://assets/music/sunny/run_redline.ogg",
		],
	},
	"rainy": {
		"name": "Rainy rooftops",
		"mix": true,
		"menu": "res://assets/music/rainy/menu_rainy.ogg",
		"stems": [
			"res://assets/music/rainy/run_still.ogg",
			"res://assets/music/rainy/run_drift.ogg",
			"res://assets/music/rainy/run_rush.ogg",
			"res://assets/music/rainy/run_redline.ogg",
		],
	},
	"dusk": {
		"name": "Dusk",
		"mix": true,
		"menu": "res://assets/music/dusk/menu_dusk.ogg",
		"stems": [
			"res://assets/music/dusk/run_still.ogg",
			"res://assets/music/dusk/run_drift.ogg",
			"res://assets/music/dusk/run_rush.ogg",
			"res://assets/music/dusk/run_redline.ogg",
		],
	},
	"noir": {
		"name": "Noir jazz",
		"mix": false,
		"menu": "res://assets/music/menu_night_shift.ogg",
		"stems": [
			"res://assets/music/run_still.ogg",
			"res://assets/music/run_drift.ogg",
			"res://assets/music/run_rush.ogg",
			"res://assets/music/run_redline.ogg",
		],
	},
}
const DEFAULT_SET := "liquid"  ## (owner 2026-11-22: "set liquid to default soundtrack"; "auto" plays it but on noir looks)
## Looks / map art looks that take the noir set on "auto" (scripts/looks.gd, docs/ART_HOOK.md).
const NOIR_LOOKS := ["noir"]
const BUS := &"Music"
const BUS_DB := -10.0  ## (Settings offsets the Music bus from this by its slider) the music sits under the SFX (shift -14 dB, steps, wind at 0 dB on their streams)
const PAUSE_DUCK := 0.35  ## linear gain on the run cue while paused
## Linear gain per stem for each gear (rows: Still, Drift, Rush, Redline).
const LAYERS := [
	[1.0, 0.0, 0.0, 0.0],
	[1.0, 1.0, 0.0, 0.0],
	[1.0, 1.0, 1.0, 0.0],
	[1.0, 0.9, 0.85, 1.0],
]
const STEM_IN := 0.35  ## s for a stem to come up on an upshift (lands with the shift)
const STEM_OUT := 1.2  ## s for a stem to drop away on a downshift
const CUE_FADE := 1.5  ## s crossfade between the menu theme and the run cue, and between sets

enum Cue { NONE, MENU, RUN }

## Per set name: {"menu": AudioStreamPlayer, "stems": Array[AudioStreamPlayer], "gain": float}
var _sets := {}
var _set := DEFAULT_SET  ## the set the run cue plays (or is fading up)
var _menu_set := DEFAULT_SET  ## the set the menu theme plays (Mix keeps the menus on the auto set)
var _mix_level: Level  ## Mix's pick, kept per level and map so it can't flip mid-run
var _mix_key := ""
var _mix_set := ""
var _gear := 0
var _stem_gain: Array[float] = [0.0, 0.0, 0.0, 0.0]
var _menu_gain := 0.0
var _run_gain := 0.0
var _level: Level
var _scene: Node
var _look_t := 0.0
## Headless (bots, CI): no audio out, and players left playing at quit leak their Ogg
## playbacks (the dummy driver never mixes the stop). Streams still load and are checked.
var _silent := DisplayServer.get_name() == "headless"


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_make_bus()
	for sname: String in SETS:
		var spec: Dictionary = SETS[sname]
		if not ResourceLoader.exists(spec["menu"]):
			continue  # (the web build ships without the noir jazz, owner: "drop the jazz track")
		var menu := _player(spec["menu"])
		var stems: Array[AudioStreamPlayer] = []
		var lengths: Array[float] = []
		for path: String in spec["stems"]:
			var p := _player(path)
			if p.stream:
				lengths.append(p.stream.get_length())
			stems.append(p)
		if lengths.size() == stems.size() and lengths.max() - lengths.min() > 0.001:
			push_error("Music: %s run stems differ in length %s; they must be one loop" % [sname, lengths])
		_sets[sname] = {"menu": menu, "stems": stems, "gain": 1.0 if sname == _set else 0.0,
			"menu_gain": 1.0 if sname == _menu_set else 0.0}
		print_verbose("Music: %s set, menu %s (%.3f s), %d run stems %s s" % [sname,
			"ok" if menu.stream else "MISSING", menu.stream.get_length() if menu.stream else 0.0, lengths.size(), lengths])
	Dims.shifted.connect(func(d: int, _p: int, _e: int) -> void: _gear = d)
	Dims.reset_to.connect(func(d: int) -> void: _set_gear_now(d))
	_set_gear_now(Dims.dim())
	if _silent:
		print_verbose("Music: headless, cues are tracked but nothing plays")


func _player(path: String) -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.bus = BUS
	p.volume_db = -80.0
	p.stream = _load_loop(path)
	add_child(p)
	return p


## Players still playing at quit keep their Ogg streams alive (leak warnings): release them.
func _exit_tree() -> void:
	for st: Dictionary in _sets.values():
		for p: AudioStreamPlayer in [st["menu"]] + st["stems"]:
			p.stop()
			p.stream = null


func _load_loop(path: String) -> AudioStreamOggVorbis:
	if not ResourceLoader.exists(path):
		push_error("Music: missing %s" % path)
		return null
	var s := load(path) as AudioStreamOggVorbis
	if s:
		s.loop = true
	return s


func _make_bus() -> void:
	if AudioServer.get_bus_index(BUS) != -1:
		return
	AudioServer.add_bus()
	var i := AudioServer.bus_count - 1
	AudioServer.set_bus_name(i, BUS)
	AudioServer.set_bus_send(i, &"Master")
	AudioServer.set_bus_volume_db(i, BUS_DB)


func _set_gear_now(d: int) -> void:
	_gear = clampi(d, 0, LAYERS.size() - 1)
	for i in _stem_gain.size():
		_stem_gain[i] = LAYERS[_gear][i]


static var _mix_sets_cache: Array[String] = []
static var _mix_sets_known := false


## The sets in Mix's rotation that this build has (the web build ships fewer), in SETS order.
## (Settings asks every frame via get_value: the files don't change while the game runs, so once.)
static func mix_sets() -> Array[String]:
	if not _mix_sets_known:
		for sname: String in SETS:
			if SETS[sname].get("mix", false) and ResourceLoader.exists(SETS[sname]["menu"]):
				_mix_sets_cache.append(sname)
		_mix_sets_known = true
	return _mix_sets_cache.duplicate()


## Mix's pick for a city: its seed modulo the pool, so a city always gets the same set and
## consecutive cities rotate through them. Empty pool: "".
static func mix_pick(city: int, pool: Array) -> String:
	if pool.is_empty():
		return ""
	return String(pool[posmod(city, pool.size())])


## A city's seed from its map: the digits of the path ("city_8148.json" -> 8148, "endless://5/redline"
## -> 5, a Daily's date -> 20261125), or a stable hash of the path when it has none.
static func city_seed(key: String) -> int:
	var digits := ""
	for c in (key.get_file().get_basename() if key.begins_with("res://") else key):
		if c.is_valid_int():
			digits += c
	if digits != "":
		return int(digits.right(15))
	return absi(key.hash())


func _pick() -> String:
	var st := get_node_or_null(^"/root/Settings")
	return String(st.call("get_value", "sound/soundtrack")) if st else "auto"


## The soundtrack for where the player is: the Settings pick, or on "auto" the level's look
## (the noir art maps and the noir look take the bebop set; everything else, liquid); on "mix" the
## city's pick. `for_menu`: the menu theme's set, where Mix stays on the auto set (a calm theme).
func soundtrack(for_menu := false) -> String:
	var pick := _pick()
	if _sets.has(pick):
		return pick
	if _level and is_instance_valid(_level):
		if (_level.map_look in NOIR_LOOKS or _level.world_look in NOIR_LOOKS) and _sets.has("noir"):
			return "noir"
		if pick == "mix" and not for_menu:
			return _mix_for(_level)
		return DEFAULT_SET
	return _menu_set if for_menu else _set  # between levels: keep what's playing


func _mix_for(lvl: Level) -> String:
	var key := lvl.map_path if lvl.map_path != "" else lvl.scene_file_path
	if lvl != _mix_level or key != _mix_key:
		_mix_level = lvl
		_mix_key = key
		var pool: Array[String] = []
		for sname: String in mix_sets():
			if _sets.has(sname):
				pool.append(sname)
		_mix_set = mix_pick(city_seed(key), pool)
		if _mix_set == "":
			_mix_set = DEFAULT_SET
		print_verbose("Music: mix picks %s for %s (seed %d)" % [_mix_set, key, city_seed(key)])
	return _mix_set


## The level the player is in, if any (a route scene, or the level a MapPlay builds).
func _find_level() -> Level:
	var cur := get_tree().current_scene
	if cur != _scene:
		_scene = cur
		_level = null
		_look_t = 0.0
	if _level and is_instance_valid(_level):
		return _level
	_level = null
	_look_t -= get_process_delta_time()
	if cur and _look_t <= 0.0:
		_look_t = 0.25
		if cur is Level:
			_level = cur
		else:
			var found := cur.find_children("*", "Level", true, false)
			if found.size() > 0:
				_level = found[0] as Level
	return _level


func _cue() -> Cue:
	var lvl := _find_level()
	if lvl == null:
		return Cue.NONE
	var menu := lvl.menu
	if menu and menu.mode in [Menu.Mode.TITLE, Menu.Mode.ROUTES, Menu.Mode.CARD, Menu.Mode.RESULTS]:
		return Cue.MENU
	return Cue.RUN


func _process(dt: float) -> void:
	var cue := _cue()
	var want_set := soundtrack()
	if want_set != _set:
		print_verbose("Music: soundtrack %s -> %s" % [_set, want_set])
		_set = want_set
	_menu_set = soundtrack(true)
	var paused := _level != null and _level.menu != null and _level.menu.mode == Menu.Mode.PAUSE
	var menu_to := 1.0 if cue == Cue.MENU else 0.0
	var run_to := 0.0
	if cue == Cue.RUN:
		run_to = PAUSE_DUCK if paused else 1.0
	_menu_gain = move_toward(_menu_gain, menu_to, dt / CUE_FADE)
	_run_gain = move_toward(_run_gain, run_to, dt / CUE_FADE)
	for i in _stem_gain.size():
		var want: float = LAYERS[_gear][i]
		var rate := STEM_IN if want > _stem_gain[i] else STEM_OUT
		_stem_gain[i] = move_toward(_stem_gain[i], want, dt / rate)
	for sname: String in _sets:
		var st: Dictionary = _sets[sname]
		st["gain"] = move_toward(float(st["gain"]), 1.0 if sname == _set else 0.0, dt / CUE_FADE)
		st["menu_gain"] = move_toward(float(st["menu_gain"]), 1.0 if sname == _menu_set else 0.0, dt / CUE_FADE)
		_drive_menu(st["menu"], _menu_gain * float(st["menu_gain"]))
		_drive_run(st["stems"], _run_gain * float(st["gain"]))


## A menu theme starts from the top when it fades up from silence and stops once silent.
func _drive_menu(p: AudioStreamPlayer, g: float) -> void:
	if p.stream == null:
		return
	if g > 0.0 and not p.playing and not _silent:
		p.play()
	elif g <= 0.0 and p.playing:
		p.stop()
	p.volume_db = _db(g)


## A set's four stems always start and stop together (same frame), whatever the gear.
func _drive_run(stems: Array, g: float) -> void:
	var on := g > 0.0
	if on and not stems[0].playing and not _silent:
		for p: AudioStreamPlayer in stems:
			if p.stream:
				p.play()
	elif not on and stems[0].playing:
		for p: AudioStreamPlayer in stems:
			p.stop()
	for i in stems.size():
		stems[i].volume_db = _db(g * _stem_gain[i])


func _db(g: float) -> float:
	return linear_to_db(g) if g > 0.001 else -80.0
