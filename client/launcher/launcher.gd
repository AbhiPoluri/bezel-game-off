extends Control
## Bezel's launcher (owner 2026-11-22: "need to be able to release updates and it auto detects and
## updates in the desktop client"). On start: ask the site for the newest game (client/latest.json:
## version, pack, sha256, size, min_launcher), download its pack if ours is older (to a temp file,
## checked against its sha256, then put in place; the old one's kept till then), and start the game
## from it. Godot's release builds won't take another pack on the command line (--main-pack is
## compiled out), so the game is this same engine program copied into the user folder as
## game/BezelGame, with the game's pack beside it as game/BezelGame.pck: a Godot program loads the
## pack named like itself. Offline: the last good pack.
## The game itself (scripts/net/client.gd) notices a newer release on its title screen and offers a
## restart, which runs this again.
##   launcher [-- --site=https://...]     (a test site; the release one's SITE)

const SITE := "https://bezel-playtest.vercel.app"
const LAUNCHER_VERSION := 2  ## a manifest asking for more: this download's too old, get a new one
## (2: the Mac program may load the co-op library beside it, disable_library_validation; owner
## 2026-11-23, desktop co-op. Bumping it also makes the game's copy of this program fresh.)
const INK := Color("#050506")
const BONE := Color("#e6e4de")
const TEAL := Color("#7ee8dc")

var site := SITE
var _title: Label
var _status: Label
var _bar: ColorRect
var _bar_back: ColorRect
var _dl: HTTPRequest
var _want: Dictionary = {}


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--site="):
			site = a.substr(7).trim_suffix("/")
	var bg := ColorRect.new()
	bg.color = INK
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	_title = _label("Bezel", 44, BONE, Vector2(48, 120))
	_status = _label("Checking for updates…", 15, Color(1, 1, 1, 0.7), Vector2(50, 190))
	_bar_back = ColorRect.new()
	_bar_back.color = Color(1, 1, 1, 0.12)
	_bar_back.position = Vector2(50, 236)
	_bar_back.size = Vector2(540, 3)
	add_child(_bar_back)
	_bar = ColorRect.new()
	_bar.color = TEAL
	_bar.position = _bar_back.position
	_bar.size = Vector2(0, 3)
	add_child(_bar)
	_check()


func _label(t: String, size: int, c: Color, pos: Vector2) -> Label:
	var l := Label.new()
	l.text = t
	l.add_theme_font_size_override("font_size", size)
	l.add_theme_color_override("font_color", c)
	l.position = pos
	add_child(l)
	return l


const GAME_DIR := "user://game/"
const PACK := GAME_DIR + "BezelGame.pck"


func _bin() -> String:
	match OS.get_name():
		"Windows":
			return GAME_DIR + "BezelGame.exe"
		"Linux", "FreeBSD":
			return GAME_DIR + "BezelGame.x86_64"
	return GAME_DIR + "BezelGame"


func _say(t: String) -> void:
	_status.text = t
	print("LAUNCHER ", t.replace("\n", " "))


func _installed() -> Dictionary:
	var f := "user://installed.json"
	if not FileAccess.file_exists(f) or not FileAccess.file_exists(PACK):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(f))
	if not (d is Dictionary):
		return {}
	d["file"] = PACK
	return d


func _check() -> void:
	var rq := HTTPRequest.new()
	rq.timeout = 12.0
	add_child(rq)
	rq.request_completed.connect(func(result: int, code: int, _h, body: PackedByteArray):
		rq.queue_free()
		var m = JSON.parse_string(body.get_string_from_utf8()) if result == HTTPRequest.RESULT_SUCCESS and code == 200 else null
		_decide(m if m is Dictionary else {}))
	if rq.request(site + "/client/latest.json?t=%d" % Time.get_unix_time_from_system()) != OK:
		_decide({})


func _decide(m: Dictionary) -> void:
	var have := _installed()
	if m.is_empty():
		if have.is_empty():
			_fail("Can't reach the server, and the game hasn't been downloaded yet.\nCheck your connection and open Bezel again.")
		else:
			_say("Offline: starting the version you have.")
			_launch(have)
		return
	if int(m.get("min_launcher", 1)) > LAUNCHER_VERSION:
		_fail("This download of Bezel is too old to update itself.\nGet the new one from %s" % site)
		return
	if not have.is_empty() and int(have.get("version", 0)) >= int(m.get("version", 0)):
		_say("Up to date. Starting…")
		_launch(have)
		return
	_want = m
	_download()


func _download() -> void:
	var mb := float(_want.get("size", 0)) / 1048576.0
	_say("Downloading the update (%.0f MB)…" % mb)
	_dl = HTTPRequest.new()
	_dl.timeout = 600.0
	_dl.download_chunk_size = 262144
	_dl.download_file = "user://download.tmp"
	add_child(_dl)
	_dl.request_completed.connect(_downloaded)
	if _dl.request(site + "/" + String(_want.get("pack", ""))) != OK:
		_downloaded(HTTPRequest.RESULT_CANT_CONNECT, 0, [], PackedByteArray())


func _process(_dt: float) -> void:
	if _dl and is_instance_valid(_dl) and int(_want.get("size", 0)) > 0:
		var f := clampf(float(_dl.get_downloaded_bytes()) / float(_want["size"]), 0.0, 1.0)
		_bar.size.x = _bar_back.size.x * f
		_status.text = "Downloading the update: %d%% of %.0f MB" % [roundi(f * 100.0), float(_want["size"]) / 1048576.0]


func _downloaded(result: int, code: int, _h, _b) -> void:
	_dl.queue_free()
	_dl = null
	var tmp := "user://download.tmp"
	var have := _installed()
	if result != HTTPRequest.RESULT_SUCCESS or code != 200:
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp))
		_fallback(have, "The download didn't finish.")
		return
	if FileAccess.get_sha256(tmp) != String(_want.get("sha256", "")):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(tmp))
		_fallback(have, "The download came through damaged.")
		return
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(GAME_DIR))
	var dst := ProjectSettings.globalize_path(PACK)
	DirAccess.remove_absolute(dst + ".old")
	if FileAccess.file_exists(PACK):
		DirAccess.rename_absolute(dst, dst + ".old")
	if DirAccess.rename_absolute(ProjectSettings.globalize_path(tmp), dst) != OK:
		if FileAccess.file_exists(PACK + ".old"):
			DirAccess.rename_absolute(dst + ".old", dst)  # (put the old one back)
		_fallback(_installed(), "Couldn't install the update.")
		return
	DirAccess.remove_absolute(dst + ".old")
	var now := {"version": int(_want["version"]), "file": PACK, "sha256": String(_want["sha256"])}
	var f := FileAccess.open("user://installed.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(now))
	f.close()
	_bar.size.x = _bar_back.size.x
	_say("Updated. Starting…")
	_launch(now)


func _fallback(have: Dictionary, why: String) -> void:
	if have.is_empty():
		_fail(why + " Open Bezel again to retry.")
		return
	_say(why + " Starting the version you have.")
	_launch(have)


func _fail(msg: String) -> void:
	_say(msg)
	_bar.visible = false
	_bar_back.visible = false


func _launch(_rec: Dictionary) -> void:
	await get_tree().create_timer(0.4).timeout
	# the engine program beside the pack: a copy of this one (made again when this download's newer)
	var bin := ProjectSettings.globalize_path(_bin())
	var stamp := "%s %d" % [Engine.get_version_info().get("string", ""), LAUNCHER_VERSION]
	var stamp_file := GAME_DIR + "engine.txt"
	var have_stamp := FileAccess.get_file_as_string(stamp_file) if FileAccess.file_exists(stamp_file) else ""
	if not FileAccess.file_exists(_bin()) or have_stamp != stamp:
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(GAME_DIR))
		if DirAccess.copy_absolute(OS.get_executable_path(), bin) != OK:
			_fail("Couldn't set the game up in %s" % ProjectSettings.globalize_path(GAME_DIR))
			return
		if OS.get_name() != "Windows":
			OS.execute("chmod", ["+x", bin])
		var sf := FileAccess.open(stamp_file, FileAccess.WRITE)
		sf.store_string(stamp)
		sf.close()
	var pid := OS.create_process(bin, PackedStringArray(["--", "--launcher=" + OS.get_executable_path()]))
	if pid <= 0:
		_fail("Couldn't start the game.")
		return
	get_tree().quit()
