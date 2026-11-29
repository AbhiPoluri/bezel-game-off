extends Node
## Autoload "Boards": the leaderboards and ghosts (owner: a board for every city and level and the
## tutorial; in a run you race the best runner's ghost and your own best).
##
## - Your name: picked the first time you finish, with a password (owner 2026-11-22: "should add a
##   password when u set ur name"). The first to claim a name owns it; the same name and password
##   on another device sign that one in. The server hands back a token, which is all that's kept
##   here (user://profile.json), never the password. Old profiles with a random tag ("Wren#k3f9")
##   keep posting as before.
## - Your best per level, with its ghost: user://ghosts/<level hash>.json. It's uploaded when it's
##   new (or still waiting: offline, or no name yet), so a best set offline goes up later.
## - The API (server/leaderboard): POST /run, GET /board, GET /ghost. Where it is:
##   --lb-api=<url> (a user arg) or BEZEL_LB_API, else data/leaderboard.json "api"; in a browser on
##   the LAN dev server (tools/dev_server.py) its own /lb. "off" or "" is offline: local bests and
##   your own ghost only, and no errors.
## Every request is a fire-and-forget HTTPRequest; results come back on the signals. Nothing here
## runs in headless tests unless something calls it.

signal board_changed(level: String)  ## a board for `level` arrived (board_for(level))
signal world_ghost_changed(level: String)
signal name_changed
signal save_synced  ## saved cities / Gauntlet lessons arrived from the account (sync_save)
signal account_changed  ## the account's standing and bests arrived (fetch_account)
signal daily_changed  ## the daily city (or its board) arrived (fetch_daily)

## The account's standing and its best on every level, from the server (owner 2026-11-22: "the
## city counter doesn't reflect the actual account value"; the account page shows all of it):
## {you: {rank, points, levels}, total, mine: [{level, ticks, rank, total}]}; {} until it comes.
var account: Dictionary = {}
var account_best: Dictionary = {}  ## level path -> your best ticks on any device
var synced_at := 0  ## ms (Time.get_ticks_msec) the account last synced; 0 never

const PROFILE := "user://profile.json"
var ghost_dir := "user://ghosts"  ## (tests and captures point these elsewhere)
var profile_path := PROFILE
const CONFIG := "res://data/leaderboard.json"
const VERSION := "bezel-web-1"
const EndlessStore := preload("res://scripts/modes/endless_store.gd")
const NAME_MAX := 16  ## the API's limit (old names had a "#tag" on the end inside it)
const PASS_MIN := 4

var api := ""
var _profile := {}
var _boards := {}  ## level -> {top: [...], total, you, at, offline}
var _world := {}  ## level -> {name, ticks, ghost (decoded)} or {} (none)
var _world_asked := {}  ## level -> true once asked this session
var _busy := {}  ## level -> a submit in flight


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS  # the results screen pauses the tree
	api = _find_api()
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--lb-home="):  # (captures: a scratch profile and ghost folder)
			profile_path = a.substr(10).path_join("profile.json")
			ghost_dir = a.substr(10).path_join("ghosts")
	if FileAccess.file_exists(profile_path):
		var p = JSON.parse_string(FileAccess.get_file_as_string(profile_path))
		if p is Dictionary:
			_profile = p
	if DisplayServer.get_name() != "headless":
		flush_pending.call_deferred()
		sync_save.call_deferred()
		# the account keeps itself synced (owner 2026-11-22: "the sync should be automatic"): every few
		# minutes, as well as at start, on signing in and after each change here
		var t := Timer.new()
		t.wait_time = 300.0
		t.autostart = true
		t.timeout.connect(_auto_sync)
		add_child(t)


func _find_api() -> String:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--lb-api="):
			return _clean(a.substr(9))
	if OS.has_environment("BEZEL_LB_API"):
		return _clean(OS.get_environment("BEZEL_LB_API"))
	var cfg := {}
	if FileAccess.file_exists(CONFIG):
		var c = JSON.parse_string(FileAccess.get_file_as_string(CONFIG))
		if c is Dictionary:
			cfg = c
	if OS.has_feature("web") and bool(cfg.get("dev_same_origin", true)):
		# Served by the LAN dev server (not itch.io): its own board, under /lb.
		var origin = JavaScriptBridge.eval("location.origin", true)
		var host = JavaScriptBridge.eval("location.hostname", true)
		if origin is String and host is String and _lan_host(host):
			return origin + "/lb"
	var api := String(cfg.get("api", ""))
	if api == "same":
		# The hosted playtest serves the game and the board API from one origin (server/playtest).
		if OS.has_feature("web"):
			var o = JavaScriptBridge.eval("location.origin", true)
			return _clean(o) if o is String else ""
		return ""
	return _clean(api)


static func _lan_host(h: String) -> bool:
	return h == "localhost" or h == "127.0.0.1" or h.begins_with("192.168.") or h.begins_with("10.") \
		or h.ends_with(".local") or (h.begins_with("172.") and h.get_slice(".", 1).to_int() >= 16 and h.get_slice(".", 1).to_int() <= 31)


static func _clean(u: String) -> String:
	u = u.strip_edges().trim_suffix("/")
	return "" if u == "off" else u


func online() -> bool:
	return api != ""


# --- your name ------------------------------------------------------------------------------

func has_name() -> bool:
	return String(_profile.get("name", "")) != ""


## "Wren" (or an old "Wren#k3f9"), or "" before you've picked one.
func full_name() -> String:
	if not has_name():
		return ""
	return ("%s#%s" % [_profile["name"], _profile["tag"]]) if _profile.has("tag") else String(_profile["name"])


## Can runs go up under the name: an old tagged one, or a claimed one this device is signed in to.
func signed_in() -> bool:
	return has_name() and (_profile.has("tag") or String(_profile.get("token", "")) != "")


## The board's up but this device isn't signed in to a name: the results screen asks for one.
func needs_sign_in() -> bool:
	return online() and not signed_in()


func _save_profile() -> void:
	var f := FileAccess.open(profile_path, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(_profile))


## Sign this device out of its name (its local bests and saves stay here).
func sign_out() -> void:
	_profile = {}
	_save_profile()
	name_changed.emit()


## Claim the name with password `pw`, or sign in to it. done(err): "" on success, else what to tell the player.
func claim(t: String, pw: String, done: Callable) -> void:
	var n := clean_name(t)
	if n == "":
		done.call("Type a name first.")
		return
	if NameFilter.blocked(n):
		done.call("That name isn't allowed. Pick another.")
		return
	if pw.length() < PASS_MIN:
		done.call("Pick a password: %d characters or more." % PASS_MIN)
		return
	if not online():
		done.call("The boards are out of reach.")
		return
	_req("/claim", HTTPClient.METHOD_POST, JSON.stringify({"name": n, "pass": pw}), func(code: int, out):
		if code == 200 and out is Dictionary and out.get("ok"):
			_profile = {"name": String(out.get("name", n)), "token": String(out.get("token", ""))}
			_save_profile()
			name_changed.emit()
			flush_pending()
			sync_save()
			done.call("")
		elif code == 403:
			done.call("That name's taken. If it's yours, check the password.")
		elif code == 429:
			done.call("Too many tries. Wait a minute.")
		elif code == 400 and out is Dictionary and String(out.get("error", "")) == "name not allowed":
			done.call("That name isn't allowed. Pick another.")
		elif code == 400:
			done.call("Names can't have a #. Passwords are 4 to 64 characters.")
		else:
			done.call("Can't reach the boards. Try again in a bit."))


func display_name() -> String:
	return String(_profile.get("name", ""))


## Clean what was typed into a name: printable, trimmed, at most NAME_MAX. "" if nothing is left.
static func clean_name(t: String) -> String:
	var out := ""
	for i in t.length():
		var c := t.unicode_at(i)
		if c >= 32 and c != 127 and not (c >= 0x80 and c < 0xA0) and c != 0x23:  # no control chars, no '#'
			out += String.chr(c)
	return out.strip_edges().left(NAME_MAX).strip_edges()


func pick_name(t: String) -> bool:
	var n := clean_name(t)
	if n == "" or NameFilter.blocked(n):
		return false
	# (with the boards off: a name kept here; with them on, claim() it with a password)
	_profile = {"name": n}
	_save_profile()
	name_changed.emit()
	flush_pending()
	return true


# --- your account's save (owner 2026-11-22: "can we save based on account becyase saved cities
# wiped"): saved cities and Gauntlet lessons follow the name. The first sync on a device merges
# what's here with the account's (nothing lost); after that the account's copy is the truth and
# every change here goes up at once.

func _local_save() -> Dictionary:
	var wings := {}
	for k in Level.wings_done():
		wings[String(k)] = true
	var out := {"saved": Menu.saved_cities(), "wings": wings}
	var cos := get_node_or_null(^"/root/Cosmetics")
	if cos:
		out["cos"] = cos.call("data")
	var st := streak()
	if String(st.get("last", "")) != "":
		out["daily"] = st
	var es := EndlessStore.streak()  # (Daily Endless's days in a row, as the Daily city's)
	if String(es.get("last", "")) != "":
		out["edaily"] = {"last": String(es["last"]), "count": int(es.get("count", 0))}
	return out


# ---- days in a row on the daily city (owner 2026-11-23: keep it; on the account with the saves) ----

const STREAK_FILE := "user://daily_streak.json"


## {last: "YYYY-MM-DD" (Pacific, the daily's own date), count}.
func streak() -> Dictionary:
	if not FileAccess.file_exists(STREAK_FILE):
		return {"last": "", "count": 0}
	var d = JSON.parse_string(FileAccess.get_file_as_string(STREAK_FILE))
	return d if d is Dictionary else {"last": "", "count": 0}


func _write_streak(st: Dictionary) -> void:
	var f := FileAccess.open(STREAK_FILE, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify({"last": String(st.get("last", "")), "count": int(st.get("count", 0))}))
		f.close()


static func _day_gap(a: String, b: String) -> int:
	if a == "" or b == "":
		return 9999
	return int(round((Time.get_unix_time_from_datetime_string(b + "T12:00:00") - Time.get_unix_time_from_datetime_string(a + "T12:00:00")) / 86400.0))


## A daily run finished on `date`: the run of days goes on (or starts again).
func played_daily(date: String) -> void:
	var st := streak()
	var gap := _day_gap(String(st.get("last", "")), date)
	if gap == 0:
		return
	var count := int(st.get("count", 0)) + 1 if gap == 1 else 1
	_write_streak({"last": date, "count": count})
	streak_reward(count, date)
	push_save()


# ---- a case on days 3, 7 and 14 of the daily city's run of days (approved 2026-11-24) -------------

const STREAK_DAYS := [3, 7, 14]


## Pay the case for reaching `count` days on `date` (once: the key's the day it was reached, so a new
## run of days pays again, and two devices reaching it the same day pay once).
func streak_reward(count: int, date: String) -> bool:
	var cos := get_node_or_null(^"/root/Cosmetics")
	if cos == null or not STREAK_DAYS.has(count):
		return false
	return bool(cos.call("earn", "streak:%d:%s" % [count, date], 1, "%d days in a row" % count))


## The Daily screen's quiet line: the next day that pays, as of `today` ("" past the last).
func streak_next(today: String) -> String:
	var days := streak_days(today)
	var played_today := _day_gap(String(streak().get("last", "")), today) == 0
	for d in STREAK_DAYS:
		if d > days or (d == days and not played_today):
			return "Day %d: a case" % d
	return ""


## Days in a row as of `today` (0 once a day's been missed).
func streak_days(today: String) -> int:
	var st := streak()
	return int(st.get("count", 0)) if _day_gap(String(st.get("last", "")), today) <= 1 else 0


func _write_local_save(d: Dictionary) -> void:
	var f := FileAccess.open(Menu.SAVED_CITIES, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(d.get("saved", [])))
		f.close()
	var g := FileAccess.open(Level.WINGS_FILE, FileAccess.WRITE)
	if g:
		g.store_string(JSON.stringify(d.get("wings", {})))
		g.close()
	if d.get("cos") is Dictionary and get_node_or_null(^"/root/Cosmetics"):
		get_node(^"/root/Cosmetics").call("merge", d["cos"])  # (the account's cosmetics and cases, merged)
	if d.get("daily") is Dictionary:
		# (the later run of days wins: the account's or this computer's)
		var here := streak()
		var acct: Dictionary = d["daily"]
		if _day_gap(String(here.get("last", "")), String(acct.get("last", ""))) > 0 or (String(here.get("last", "")) == String(acct.get("last", "")) and int(acct.get("count", 0)) > int(here.get("count", 0))):
			_write_streak(acct)
	if d.get("edaily") is Dictionary:
		# (Daily Endless's run of days: the same rule; this device's day bests stay)
		var eh := EndlessStore.streak()
		var ea: Dictionary = d["edaily"]
		if _day_gap(String(eh.get("last", "")), String(ea.get("last", ""))) > 0 and _day_gap(String(eh.get("last", "")), String(ea.get("last", ""))) < 9999 \
				or String(eh.get("last", "")) == "" \
				or (String(eh.get("last", "")) == String(ea.get("last", "")) and int(ea.get("count", 0)) > int(eh.get("count", 0))):
			EndlessStore.write_streak(String(ea.get("last", "")), int(ea.get("count", 0)))


func _can_sync() -> bool:
	return online() and has_name() and String(_profile.get("token", "")) != ""


var _push_after_sync := false
var _syncing := false


## Bring the account's save here (merging with this device's the first time), then send it back.
func sync_save() -> void:
	if not _can_sync():
		return
	_syncing = true
	_req("/save", HTTPClient.METHOD_POST, JSON.stringify({"name": full_name(), "token": String(_profile["token"])}), func(code: int, out):
		_syncing = false
		if code != 200 or not (out is Dictionary) or not (out.get("data") is Dictionary):
			if code == 403:
				_profile.erase("token")
				_save_profile()
				name_changed.emit()
			return
		var acct: Dictionary = out["data"]
		var merged := acct
		if not bool(_profile.get("synced", false)):
			var mine := _local_save()
			var saved: Array = (acct.get("saved", []) as Array).duplicate()
			for c in mine["saved"]:
				if not saved.has(c):
					saved.append(c)
			var wings: Dictionary = (acct.get("wings", {}) as Dictionary).duplicate()
			wings.merge(mine["wings"])
			merged = {"saved": saved, "wings": wings}
			if acct.get("daily") is Dictionary:
				merged["daily"] = acct["daily"]
			if acct.get("edaily") is Dictionary:
				merged["edaily"] = acct["edaily"]
			if acct.get("cos") is Dictionary:
				merged["cos"] = acct["cos"]
			_profile["synced"] = true
			_save_profile()
		_write_local_save(merged)
		synced_at = Time.get_ticks_msec()
		save_synced.emit()
		fetch_account()
		# (always back up: this device's Locker merged with the account's goes to the account)
		_push_after_sync = false
		push_save())


func _auto_sync() -> void:
	if _can_sync():
		flush_pending()
		sync_save()


## The account's standing and bests (see `account`); after every sync, and after a new best.
func fetch_account() -> void:
	if not has_name() or not online():
		return
	_req("/overall?limit=1&mine=1&name=%s" % full_name().uri_encode(), HTTPClient.METHOD_GET, "", func(code: int, out):
		if code != 200 or not (out is Dictionary):
			return
		account = out
		account_best = {}
		for m in out.get("mine", []):
			if m is Dictionary:
				account_best[String(m.get("level", ""))] = int(m.get("ticks", 0))
		account_changed.emit())


## Your best on `level` here or on the account (ticks, 0 none).
func best_anywhere(level: String, local_ticks: int) -> int:
	var a := int(account_best.get(level, 0))
	if local_ticks > 0 and (a <= 0 or local_ticks < a):
		return local_ticks
	return a


## This device's saved cities and lessons, up to the account (after a change here).
func push_save() -> void:
	if not _can_sync():
		return
	if synced_at == 0:
		# (not caught up with the account yet: sending now would put this device's Locker over the
		# account's; the sync sends it, merged, when it's done)
		_push_after_sync = true
		if not _syncing:
			sync_save()
		return
	_req("/save", HTTPClient.METHOD_POST, JSON.stringify({"name": full_name(), "token": String(_profile["token"]), "data": _local_save()}),
		func(_code: int, _out): pass)


# --- your best per level, with its ghost ----------------------------------------------------

static func level_key(level: String) -> String:
	return level.md5_text().substr(0, 16)


func _best_path(level: String) -> String:
	return "%s/%s.json" % [ghost_dir, level_key(level)]


## {level, ticks, ghost (encoded), sent} or {}.
func local_best(level: String) -> Dictionary:
	var p := _best_path(level)
	if not FileAccess.file_exists(p):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(p))
	return d if d is Dictionary and String(d.get("level", "")) == level else {}


func _save_best(d: Dictionary) -> void:
	DirAccess.make_dir_recursive_absolute(ghost_dir)
	var f := FileAccess.open(_best_path(String(d["level"])), FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(d))


## A finished run: kept if it's your best (with its ghost), and sent to the board if it's new.
## Returns true if it was a new personal best.
# ---- the daily city (owner 2026-11-23; lib/daily.js): one city a day for everyone, its own board --------

var daily := {}  ## today's (or the day being looked at): {date, today, level, ends_at, total, top, me}
var _daily_at := 0
var daily_failed := false  ## the last fetch_daily couldn't reach the server (Daily says so instead of loading forever)


## Today's city and board (or `date`'s). done() when it's in (daily may still be {} offline).
func fetch_daily(date := "", done := Callable()) -> void:
	if not online():
		if done.is_valid():
			done.call()
		return
	var q := "/daily?name=%s" % full_name().uri_encode() + ("&date=%s" % date if date != "" else "")
	_req(q, HTTPClient.METHOD_GET, "", func(code: int, out):
		daily_failed = not (code == 200 and out is Dictionary and out.get("ok"))
		if not daily_failed:
			daily = out
			_daily_at = Time.get_ticks_msec()
			daily_changed.emit()
		if done.is_valid():
			done.call())


## Is `level` today's daily city (and the day's still today)?
func is_daily(level: String) -> bool:
	return not daily.is_empty() and String(daily.get("level", "")) == level and String(daily.get("date", "")) == String(daily.get("today", "")) \
		and (daily.get("ends_at") == null or Time.get_unix_time_from_system() * 1000.0 < float(daily["ends_at"]))


## A finish on today's daily city: onto the day's board (every finish: the day's best can be slower
## than your best ever there).
func _submit_daily(level: String, ticks: int, ghost: String) -> void:
	if not online() or not signed_in():
		return
	var body := {"level": level, "name": full_name(), "ticks": ticks, "ghost": ghost, "client_version": VERSION, "daily": String(daily["date"])}
	if _profile.has("token"):
		body["token"] = String(_profile["token"])
	_req("/run", HTTPClient.METHOD_POST, JSON.stringify(body), func(code: int, out):
		if code == 200 and out is Dictionary and out.get("daily") is Dictionary:
			played_daily(String(daily["date"]))
			if get_node_or_null(^"/root/Cosmetics"):
				get_node(^"/root/Cosmetics").call("on_daily", String(daily["date"]))
			daily["me"] = {"rank": out["daily"].get("rank"), "ticks": out["daily"].get("best")}
			daily["total"] = int(out["daily"].get("total", daily.get("total", 0)))
			daily_changed.emit()
			fetch_daily())


func finished_run(level: String, ticks: int, ghost: String) -> bool:
	if is_daily(level):
		_submit_daily(level, ticks, ghost)
	var b := local_best(level)
	var pb := b.is_empty() or ticks < int(b.get("ticks", 0))
	if pb:
		b = {"level": level, "ticks": ticks, "ghost": ghost, "sent": false}
		_save_best(b)
		if int(account_best.get(level, 0)) <= 0 or ticks < int(account_best[level]):
			account_best[level] = ticks  # (the counters follow at once; the standing on the next fetch)
	if not bool(b.get("sent", false)):
		_submit(b)
	elif online():
		refresh_board(level)
	return pb


## Bests set offline or before you had a name go up now (a name was picked, or the game started).
func flush_pending() -> void:
	if not online() or not signed_in():
		return
	var d := DirAccess.open(ghost_dir)
	if d == null:
		return
	# (once, after the boards moved to a new database on 2026-11-22: every best goes up again, the old
	# store's "sent" marks meant nothing there; owner 2026-11-24, "they're not being displayed properly")
	var resend := not bool(_profile.get("resent_v2", false))
	for f in d.get_files():
		if not f.ends_with(".json"):
			continue
		var v = JSON.parse_string(FileAccess.get_file_as_string(ghost_dir + "/" + f))
		if v is Dictionary and v.has("level") and (resend or not bool(v.get("sent", false))):
			_queue_send(v)
	if resend:
		_profile["resent_v2"] = true
		_save_profile()


## Bests waiting to go up, one every few seconds (the server takes 12 runs a minute from one address).
var _send_q: Array = []
var _send_t := 0.0
const SEND_GAP_S := 6.0


func _queue_send(b: Dictionary) -> void:
	for q in _send_q:
		if String(q.get("level", "")) == String(b.get("level", "")):
			return
	_send_q.append(b)


func _process(dt: float) -> void:
	if _send_q.is_empty():
		return
	_send_t -= dt
	if _send_t > 0.0:
		return
	_send_t = SEND_GAP_S
	var b: Dictionary = _send_q.pop_front()
	var now := local_best(String(b["level"]))  # (the newest best for it, if it's improved since)
	_submit(now if not now.is_empty() else b)


# --- the API --------------------------------------------------------------------------------

func board_for(level: String) -> Dictionary:
	return _boards.get(level, {})


func busy(level: String) -> bool:
	return _busy.has(level)


func _submit(b: Dictionary) -> void:
	var level := String(b["level"])
	if not online() or not signed_in() or _busy.has(level):
		return
	_busy[level] = true
	var body := {"level": level, "name": full_name(), "ticks": int(b["ticks"]), "ghost": String(b.get("ghost", "")),
		"client_version": VERSION}
	if _profile.has("token"):
		body["token"] = String(_profile["token"])
	_req("/run", HTTPClient.METHOD_POST, JSON.stringify(body), func(code: int, out):
		_busy.erase(level)
		if code == 200 and out is Dictionary and out.get("ok"):
			var mine := local_best(level)
			if int(mine.get("ticks", -1)) == int(b["ticks"]):
				mine["sent"] = true
				_save_best(mine)
			_boards[level] = {"top": out.get("top", []), "total": int(out.get("total", 0)),
				"you": {"rank": out.get("rank"), "ticks": out.get("best")}, "offline": false}
			board_changed.emit(level)
			if out.get("rank") == 1.0 or out.get("rank") == 1:
				_world_asked.erase(level)
				world_ghost(level)
		elif code == 403:
			# Not signed in to the name any more (signed out, or the name's someone else's): ask again;
			# the run stays waiting and goes up once you're signed in.
			_profile.erase("token")
			_save_profile()
			name_changed.emit()
			refresh_board(level)
		elif code == 400 or code == 413:
			# The API won't take it (e.g. faster than it believes): don't keep retrying it.
			var mine := local_best(level)
			mine["sent"] = true
			_save_best(mine)
			refresh_board(level)
		else:
			_offline(level))


func refresh_board(level: String) -> void:
	if not online():
		_offline(level)
		return
	if _busy.has(level):
		return  # the submit's answer brings the board
	var q := "/board?level=%s&limit=10" % level.uri_encode()
	if has_name():
		q += "&name=" + full_name().uri_encode()
	_req(q, HTTPClient.METHOD_GET, "", func(code: int, out):
		if code == 200 and out is Dictionary:
			_boards[level] = {"top": out.get("top", []), "total": int(out.get("total", 0)), "you": out.get("you"), "offline": false}
			board_changed.emit(level)
			# (you're not on it, but you've a best here: it goes up; a board that lost it, or never had it)
			var mine := local_best(level)
			if out.get("you") == null and signed_in() and not mine.is_empty():
				_queue_send(mine)
		else:
			_offline(level))


func _offline(level: String) -> void:
	var old: Dictionary = _boards.get(level, {})
	if old.is_empty() or bool(old.get("offline", true)):
		_boards[level] = {"top": [], "total": 0, "you": null, "offline": true}
	board_changed.emit(level)


## The world's best ghost for a level: {name, ticks, ghost (decoded)}, {} if there's none (yet).
## Asked once a session per level (again after you take #1); world_ghost_changed says it's in.
func world_ghost(level: String) -> Dictionary:
	if not _world_asked.has(level) and online():
		_world_asked[level] = true
		_req("/ghost?level=%s&rank=1" % level.uri_encode(), HTTPClient.METHOD_GET, "", func(code: int, out):
			if code == 200 and out is Dictionary:
				var g := GhostCodec.decode(String(out.get("ghost", "")))
				if not g.is_empty():
					_world[level] = {"name": String(out.get("name", "")), "ticks": int(out.get("ticks", 0)), "ghost": g}
					world_ghost_changed.emit(level))
	return _world.get(level, {})


func _req(path: String, method: int, body: String, done: Callable) -> void:
	var h := HTTPRequest.new()
	h.timeout = 8.0
	h.accept_gzip = not OS.has_feature("web")  ## (the browser unpacks gzip itself: MapIO._get_beside)
	add_child(h)
	h.request_completed.connect(func(result: int, code: int, _hd, data: PackedByteArray):
		h.queue_free()
		var out = null
		if result == HTTPRequest.RESULT_SUCCESS:
			out = JSON.parse_string(data.get_string_from_utf8())
		done.call(code if result == HTTPRequest.RESULT_SUCCESS else 0, out))
	var hd := PackedStringArray(["Content-Type: application/json"]) if method == HTTPClient.METHOD_POST else PackedStringArray()
	if h.request(api + path, hd, method, body) != OK:
		h.queue_free()
		done.call(0, null)
