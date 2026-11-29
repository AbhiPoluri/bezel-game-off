class_name MapIO
extends Node
## Reads and writes maps (data/maps/<name>.json) wherever the game is running:
##   - from the project (godot --path ~/bezel): straight to the files, so Claude's edits to the
##     same files show up in the editor (it watches their modified time);
##   - in the browser build: through the dev server (tools/dev_server.py: GET/PUT /maps/...),
##     which writes into the project's data/maps; packed maps are the fallback for reading, and
##     user:// (the browser's storage) for writing if the server can't take it.
## Every call is async: `var m = await io.load_map("route2")`.

signal note(text: String)

const BZM_DIR := "res://data/bzm/"
const MapPackDec := preload("res://scripts/maps/map_pack.gd")

var _web := OS.has_feature("web")
var _base := ""


func _ready() -> void:
	if _web:
		var origin = JavaScriptBridge.eval("window.location.origin", true)
		_base = String(origin) if origin != null else ""


func _project_dir() -> String:
	return ProjectSettings.globalize_path(MapData.DIR)


func _writable_local() -> bool:
	return not _web and DirAccess.dir_exists_absolute(ProjectSettings.globalize_path("res://tools"))


func list_maps() -> PackedStringArray:
	var out := PackedStringArray()
	if _web:
		var r := await _http(HTTPClient.METHOD_GET, "/maps/")
		if r["ok"]:
			var arr = JSON.parse_string(r["body"])
			if arr is Array:
				for n in arr:
					out.append(String(n))
	var d := DirAccess.open(MapData.DIR)
	if d:
		for f in d.get_files():
			var n := f.trim_suffix(".remap")
			if n.ends_with(".json") and not n.ends_with(".autosave.json") and not out.has(n.get_basename()):
				out.append(n.get_basename())
	var u := DirAccess.open("user://maps/")
	if u:
		for f in u.get_files():
			if f.ends_with(".json") and not out.has(f.get_basename()):
				out.append(f.get_basename())
	out.sort()
	return out


func load_map(name: String) -> Dictionary:
	if _web:
		var r := await _http(HTTPClient.METHOD_GET, "/maps/%s.json" % name.uri_encode())
		if r["ok"]:
			var m = JSON.parse_string(r["body"])
			if m is Dictionary:
				return m
		if FileAccess.file_exists("user://maps/%s.json" % name):
			return _read("user://maps/%s.json" % name)
		var packed := MapData.DIR + name + ".json"
		if not FileAccess.file_exists(packed) and not FileAccess.file_exists(packed + ".gz") \
				and not FileAccess.file_exists(BZM_DIR + name + ".bzm"):
			# Not in the pack: a city fetched on demand from beside the page (owner: "make like 1000
			# maps"; tools/web_export.py writes them to citymaps/<name>.json.gz next to index.html).
			return await _fetch_city(name)
	var client := get_node_or_null(^"/root/Client")
	if client and bool(client.call("on")):
		# (the desktop client: a city not in its pack downloads from the site, as on the web)
		var cp := MapData.DIR + name + ".json"
		if not FileAccess.file_exists(cp) and not FileAccess.file_exists(cp + ".gz") \
				and not FileAccess.file_exists(BZM_DIR + name + ".bzm"):
			return await _fetch_city(name)
	var path := MapData.DIR + name + ".json"
	if _writable_local():
		path = _project_dir() + name + ".json"
	return _read(path)


func save_map(name: String, map: Dictionary) -> bool:
	var text := JSON.stringify(map, "  ", false)
	if _web:
		var r := await _http(HTTPClient.METHOD_PUT, "/maps/%s.json" % name.uri_encode(), text)
		if r["ok"]:
			return true
		DirAccess.make_dir_recursive_absolute("user://maps")
		var f := FileAccess.open("user://maps/%s.json" % name, FileAccess.WRITE)
		if f:
			f.store_string(text)
			note.emit("Saved in the browser only (the dev server isn't taking saves)")
			return true
		return false
	var dir := _project_dir() if _writable_local() else "user://maps/"
	DirAccess.make_dir_recursive_absolute(dir)
	var fw := FileAccess.open(dir + name + ".json", FileAccess.WRITE)
	if fw == null:
		return false
	fw.store_string(text)
	fw.close()
	return true


## When the map's file last changed (seconds), to notice edits made outside the editor; -1 if
## it can't tell.
func mtime(name: String) -> int:
	if _web:
		var r := await _http(HTTPClient.METHOD_HEAD, "/maps/%s.json" % name.uri_encode())
		if r["ok"]:
			return int(r["headers"].get("x-mtime", "-1"))
		return -1
	var path := _project_dir() + name + ".json"
	return int(FileAccess.get_modified_time(path)) if FileAccess.file_exists(path) else -1


func _read(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		# (the web build ships its maps gzipped, <name>.json.gz: tools/web_export.py)
		if FileAccess.file_exists(path + ".gz"):
			var raw := FileAccess.get_file_as_bytes(path + ".gz")
			var txt := raw.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP).get_string_from_utf8()
			var mz = JSON.parse_string(txt)
			return mz if mz is Dictionary else {}
		# a city in the compact format (tools/map_pack.py; the web pack carries every city this way)
		var bzm := BZM_DIR + path.get_file().get_basename() + ".bzm"
		if FileAccess.file_exists(bzm):
			return MapPackDec.decode(FileAccess.get_file_as_bytes(bzm))
		return {}
	var m = JSON.parse_string(FileAccess.get_file_as_string(path))
	return m if m is Dictionary else {}


## A city's map from citymaps/<name>.json.gz beside the page (any static host: itch, the dev
## server). The server may have already un-gzipped it (Content-Encoding), so sniff the bytes.
## citymaps/index.json (city -> [bundle, offset, length]) and the bundles fetched so far, for the session.
static var _city_index = null
static var _bundles := {}


## A file beside the page (relative to it: itch.io serves a game from a folder on its CDN).
## This build's pack name (index-<hash>.pck), as a query on the files fetched beside the page: a
## CDN that once cached a 404 for a bare path (itch.io did, for a month, after a request landed
## before the upload was unpacked; 2026-11-29) can't hand it to this build.
static var _tag := ""


static func _build_tag() -> String:
	if _tag == "":
		var t = JavaScriptBridge.eval("(typeof GODOT_CONFIG !== 'undefined' && GODOT_CONFIG.mainPack) || ''", true)
		_tag = String(t).replace("index-", "").replace(".pck", "") if t != null and String(t) != "" else "1"
	return _tag


func _get_beside(rel: String) -> PackedByteArray:
	var client := get_node_or_null(^"/root/Client")
	var url = client.call("play_url", rel) if client and bool(client.call("on")) \
		else JavaScriptBridge.eval("new URL('%s', window.location.href).href" % (rel + "?v=" + _build_tag()), true)
	if url == null:
		return PackedByteArray()
	var rq := HTTPRequest.new()
	rq.accept_gzip = not OS.has_feature("web")  ## (the browser unpacks gzip itself; Godot unpacking again failed: itch.io sends citymaps gzipped, 2026-11-29)
	add_child(rq)
	rq.timeout = 30.0
	if rq.request(String(url)) != OK:
		rq.queue_free()
		return PackedByteArray()
	var rr: Array = await rq.request_completed
	rq.queue_free()
	if rr[0] != HTTPRequest.RESULT_SUCCESS or int(rr[1]) < 200 or int(rr[1]) >= 300:
		return PackedByteArray()
	return rr[3]


func _fetch_city(name: String) -> Dictionary:
	# from its bundle (tools/web_export.py: eight cities a file, for itch.io's 1000-file limit)
	if _city_index == null:
		var ix := await _get_beside("citymaps/index.json")
		var parsed = JSON.parse_string(ix.get_string_from_utf8()) if not ix.is_empty() else null
		_city_index = parsed if parsed is Dictionary else {}
	if (_city_index as Dictionary).has(name):
		var at: Array = _city_index[name]
		var bf := String(at[0])
		if not _bundles.has(bf):
			var bytes := await _get_beside("citymaps/" + bf.uri_encode())
			if not bytes.is_empty():
				_bundles[bf] = bytes
		if _bundles.has(bf):
			var all: PackedByteArray = _bundles[bf]
			var off := int(at[1])
			var n := int(at[2])
			if off + n <= all.size():
				var dm = MapPackDec.decode(all.slice(off, off + n))
				if dm is Dictionary and not (dm as Dictionary).is_empty():
					return dm
	# a lone .bzm, then the older gzipped JSON
	var one := await _get_beside("citymaps/%s.bzm" % name.uri_encode())
	if not one.is_empty():
		var d1 = MapPackDec.decode(one)
		if d1 is Dictionary and not (d1 as Dictionary).is_empty():
			return d1
	var url = JavaScriptBridge.eval("new URL('citymaps/%s.json.gz?v=%s', window.location.href).href" % [name.uri_encode(), _build_tag()], true)
	if url == null:
		return {}
	var req := HTTPRequest.new()
	req.accept_gzip = not OS.has_feature("web")  ## (as _get_beside)
	add_child(req)
	req.timeout = 20.0
	if req.request(String(url)) != OK:
		req.queue_free()
		return {}
	var res: Array = await req.request_completed
	req.queue_free()
	if res[0] != HTTPRequest.RESULT_SUCCESS or int(res[1]) < 200 or int(res[1]) >= 300:
		return {}
	var raw: PackedByteArray = res[3]
	if raw.size() > 2 and raw[0] == 0x1f and raw[1] == 0x8b:
		raw = raw.decompress_dynamic(-1, FileAccess.COMPRESSION_GZIP)
	var m = JSON.parse_string(raw.get_string_from_utf8())
	return m if m is Dictionary else {}


func _http(method: int, path: String, body := "") -> Dictionary:
	var req := HTTPRequest.new()
	req.accept_gzip = not OS.has_feature("web")  ## (as _get_beside)
	add_child(req)
	req.timeout = 6.0
	var headers := PackedStringArray(["Content-Type: application/json"])
	var err := req.request(_base + path, headers, method, body)
	if err != OK:
		req.queue_free()
		return {"ok": false, "body": "", "headers": {}}
	var res: Array = await req.request_completed
	req.queue_free()
	var hd := {}
	for h in res[2]:
		var i := String(h).find(":")
		if i > 0:
			hd[String(h).substr(0, i).strip_edges().to_lower()] = String(h).substr(i + 1).strip_edges()
	var body_text := (res[3] as PackedByteArray).get_string_from_utf8()
	return {"ok": res[0] == HTTPRequest.RESULT_SUCCESS and int(res[1]) >= 200 and int(res[1]) < 300, "body": body_text, "headers": hd}
