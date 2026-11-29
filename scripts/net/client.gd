extends Node
## Autoload "Client": the downloadable desktop build (owner 2026-11-22: "a client for people to
## download", "release updates and it auto detects and updates"). Only on when the pack carries
## res://data/client.json (tools/client_release.py writes it: {version, site}): the editor, tests
## and the web build have none. The launcher (client/launcher) updates at start; this notices a
## newer release while the game's open (on the title, never mid-match) and offers a restart.

signal update_ready
signal webrtc_changed  ## desktop co-op became possible (its library arrived) or couldn't

const CHECK_S := 600.0  ## s between checks while the game's open

var config: Dictionary = {}  ## {version, site}
var newer := 0  ## the newest release seen, when it's newer than ours
var _t := 3.0
## Co-op on the desktop (owner 2026-11-23): WebRTC there is Godot's add-on (addons/webrtc_native),
## a native library that has to sit beside the game program. The packs don't carry it; the
## manifest names one zip per system (client_release.py), fetched once, checked against its
## sha256, unpacked beside the program and loaded on the spot. "" | getting | ready | failed
var webrtc := ""
const RTC_EXT := "res://addons/webrtc_native/webrtc_native.gdextension"
## The library's own file per system (beside the program), and the small config that loads it from
## there (written next to it): loaded only when co-op opens, never at start (see the .gdextension).
const RTC_LIBS := {"windows": ["windows.release.x86_64", "libwebrtc_native.windows.template_release.x86_64.dll"],
	"macos": ["macos.release", "libwebrtc_native.macos.template_release.universal.framework"],
	"linux": ["linux.release.x86_64", "libwebrtc_native.linux.template_release.x86_64.so"]}
const RTC_CFG := "webrtc_runtime.gdextension"
var _manifest := {}
var _want_rtc := false  ## co-op asked for the library (load it once it's here)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--menu-stress="):
			# (the main-menu crash hunt: scripts/debug/menu_stress.gd drives the game)
			get_tree().root.add_child.call_deferred(load("res://scripts/debug/menu_stress.gd").new())
		if a.begins_with("--webrtc-install="):
			# (the release check: unpack this zip beside the program, load it, say if it works)
			var ok := install_webrtc(FileAccess.get_file_as_bytes(a.substr(17)))
			print("WEBRTC installed=%s available=%s" % [ok, CoopLink.available()])
			get_tree().quit.call_deferred()
			return
	if "--webrtc-check" in OS.get_cmdline_user_args():
		# (support and the release check: can this build make co-op connections? then out)
		var at_start := CoopLink.available()
		print("WEBRTC available=%s" % (at_start or _load_webrtc()))
		print("WEBRTC loaded at start=%s" % at_start)
		get_tree().quit.call_deferred()
		return
	if not OS.has_feature("web"):
		get_tree().auto_accept_quit = false  # (the close button quits through quit_clean)
	if OS.has_feature("web") or not FileAccess.file_exists("res://data/client.json"):
		return
	var c = JSON.parse_string(FileAccess.get_file_as_string("res://data/client.json"))
	config = c if c is Dictionary else {}


func on() -> bool:
	return not config.is_empty()


func version() -> int:
	return int(config.get("version", 0))


## Where the web build lives on the site (cities not in the pack download from beside it).
func play_url(rel: String) -> String:
	return String(config.get("site", "")).trim_suffix("/") + "/play/" + rel


## The launcher that started us (it passes its path), to run again for the update.
func launcher() -> String:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--launcher="):
			return a.substr(11)
	return ""


func _process(dt: float) -> void:
	if not on() or newer > 0:
		return
	_t -= dt
	if _t > 0.0:
		return
	_t = CHECK_S
	var rq := HTTPRequest.new()
	rq.timeout = 12.0
	add_child(rq)
	rq.request_completed.connect(func(result: int, code: int, _h, body: PackedByteArray):
		rq.queue_free()
		if result != HTTPRequest.RESULT_SUCCESS or code != 200:
			return
		var m = JSON.parse_string(body.get_string_from_utf8())
		if m is Dictionary:
			_manifest = m
			if webrtc == "getting" and not _rtc_file_ok():
				_get_webrtc(m, true)  # (co-op's open and waiting on it)
			elif not _rtc_file_ok():
				_get_webrtc(m, false)  # (fetched now, loaded when co-op opens)
		if m is Dictionary and int(m.get("version", 0)) > version():
			newer = int(m["version"])
			print("CLIENT update ready: %d (this is %d)" % [newer, version()])
			update_ready.emit())
	rq.request(String(config.get("site", "")).trim_suffix("/") + "/client/latest.json?t=%d" % Time.get_unix_time_from_system())


func _rtc_system() -> String:
	match OS.get_name():
		"macOS":
			return "macos"
		"Windows":
			return "windows"
		"Linux", "FreeBSD":
			return "linux"
	return ""


## The manifest's library for this system, when co-op can't connect yet: download, check, install.
func _rtc_file_ok() -> bool:
	var e: Array = RTC_LIBS.get(_rtc_system(), [])
	if e.is_empty():
		return false
	var p := OS.get_executable_path().get_base_dir().path_join(String(e[1]))
	return FileAccess.file_exists(p) or DirAccess.dir_exists_absolute(p)


## Co-op's about to be used (the Co-op screen, a join): load the library now (fetching it first if it
## isn't here yet). webrtc_changed when it's ready or couldn't be.
func ensure_webrtc() -> void:
	_want_rtc = true
	if not on() or CoopLink.available() or webrtc == "getting":
		return
	if _rtc_file_ok():
		webrtc = "ready" if _load_webrtc() else "failed"
		print("CLIENT co-op library: %s" % webrtc)
		webrtc_changed.emit()
	elif not _manifest.is_empty():
		_get_webrtc(_manifest, true)
	else:
		webrtc = "getting"  # (the manifest's on its way: _process asks for it)
		_t = 0.0


func _get_webrtc(m: Dictionary, load_after := true) -> void:
	if CoopLink.available():
		return
	var lib: Dictionary = (m.get("libs", {}) as Dictionary).get(_rtc_system(), {})
	if lib.is_empty():
		return
	webrtc = "getting"
	var rq := HTTPRequest.new()
	rq.timeout = 120.0
	add_child(rq)
	rq.request_completed.connect(func(result: int, code: int, _h, body: PackedByteArray):
		rq.queue_free()
		var ok := result == HTTPRequest.RESULT_SUCCESS and code == 200 \
			and body.size() == int(lib.get("size", -1)) and _sha256(body) == String(lib.get("sha256", "")) and _unpack_webrtc(body)
		if not load_after and not _want_rtc:
			webrtc = "" if ok else "failed"
			return
		webrtc = "ready" if ok and _load_webrtc() else "failed"
		print("CLIENT co-op library: %s" % webrtc)
		webrtc_changed.emit())
	if rq.request(String(config.get("site", "")).trim_suffix("/") + "/" + String(lib.get("file", ""))) != OK:
		rq.queue_free()
		webrtc = "failed"


func _sha256(b: PackedByteArray) -> String:
	var h := HashingContext.new()
	h.start(HashingContext.HASH_SHA256)
	h.update(b)
	return h.finish().hex_encode()


## Unpack the library zip beside the game program and load it now (the test flag's way).
func install_webrtc(zip: PackedByteArray) -> bool:
	return _unpack_webrtc(zip) and _load_webrtc()


## The library zip unpacked beside the game program. Only plain names inside the zip (nothing
## climbing out of the folder).
func _unpack_webrtc(zip: PackedByteArray) -> bool:
	var dir := OS.get_executable_path().get_base_dir()
	var tmp := OS.get_user_data_dir().path_join("webrtc.zip")
	var f := FileAccess.open(tmp, FileAccess.WRITE)
	if f == null:
		return false
	f.store_buffer(zip)
	f.close()
	var z := ZIPReader.new()
	if z.open(tmp) != OK:
		return false
	for name in z.get_files():
		if name.contains("..") or name.begins_with("/") or name.contains(":") or name.ends_with("/"):
			continue
		var out := dir.path_join(name)
		DirAccess.make_dir_recursive_absolute(out.get_base_dir())
		var w := FileAccess.open(out, FileAccess.WRITE)
		if w == null:
			z.close()
			return false
		w.store_buffer(z.read_file(name))
		w.close()
	z.close()
	DirAccess.remove_absolute(tmp)
	return true


## Load the library from beside the program, through a config written next to it (the packed one
## only names the editor's).
func _load_webrtc() -> bool:
	if CoopLink.available():
		return true
	var e: Array = RTC_LIBS.get(_rtc_system(), [])
	if e.is_empty():
		return false
	var cfg := OS.get_executable_path().get_base_dir().path_join(RTC_CFG)
	var f := FileAccess.open(cfg, FileAccess.WRITE)
	if f == null:
		return false
	f.store_string('[configuration]\n\nentry_symbol = "webrtc_extension_init"\ncompatibility_minimum = 4.3\n\n[libraries]\n\n%s = "%s"\n' % [e[0], e[1]])
	f.close()
	var st := GDExtensionManager.load_extension(cfg)
	print("CLIENT co-op library load: %d" % st)
	return CoopLink.available()


## Restart into the launcher, which fetches the update and starts the new version.
func restart() -> void:
	var l := launcher()
	if l == "" or not FileAccess.file_exists(l):
		return
	if OS.create_process(l, PackedStringArray()) > 0:
		get_tree().quit()


## Quit without crashing (owner 2026-11-22, the Windows client: quitting after a level had been
## played crashed, 0xC0000005, while quitting from the title didn't): unload the level first and
## let a few frames pass, then quit, so the level isn't torn down with the autoloads at once. The
## window's close button comes here too.
func quit_clean() -> void:
	if _quitting:
		return
	_quitting = true
	get_tree().paused = false
	var cur := get_tree().current_scene
	if cur:
		get_tree().current_scene = null
		cur.queue_free()
	for i in 3:
		await get_tree().process_frame
	get_tree().quit()


var _quitting := false


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST and not OS.has_feature("web"):
		quit_clean()
