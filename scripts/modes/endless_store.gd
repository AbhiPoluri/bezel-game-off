extends RefCounted
## Endless's bests and boards (distance: higher is better, so none of this goes through RunStats
## or the time boards). Local bests in user://endless.json; the boards on the server's /endless
## (server/leaderboard/lib/endless.js) through the Boards autoload's connection and name:
##   "endless"          any Endless run (any seed)
##   "endless_redline"  Redline or bust
##   "daily:<date>"     the day's Daily Endless (one seed for everyone, a board per day)
## The Daily Endless streak is its own (user://endless_streak.json), apart from the Daily city's.

const FILE := "user://endless.json"
const STREAK_FILE := "user://endless_streak.json"
const VERSION: int = preload("res://scripts/modes/endless_gen.gd").VERSION  ## boards are per generator version

static var file := FILE  ## (tests point these at scratch files)
static var streak_file := STREAK_FILE
static var boards := {}  ## key -> {top: [{name, dist, secs}], total, me: {rank, dist}|null, offline}
static var daily := {}  ## the server's /endless?op=daily: {date, today, seed, ends_at, total, top, me}


static func key(red: bool, day: bool, date: String) -> String:
	if day:
		return "daily:" + (date if date != "" else pacific_date())
	return "endless_redline" if red else "endless"


## The day's seed: the same hash the server uses (lib/endless.js seedFor), so the course is known
## offline too.
static func daily_seed(date: String) -> int:
	var h := ("bezel-endless:" + date).sha256_buffer()
	return ((h[0] << 24) | (h[1] << 16) | (h[2] << 8) | h[3]) % 99999989 + 1


## Today's date in Pacific time (the jam's, as the Daily city's): the server's when we have it,
## else from the clock (UTC-8; a day boundary off by DST at worst for an hour, offline only).
static func pacific_date() -> String:
	if not daily.is_empty() and String(daily.get("today", "")) != "":
		return String(daily["today"])
	var t := Time.get_unix_time_from_system() - 8.0 * 3600.0
	return Time.get_date_string_from_unix_time(int(t))


static func _load() -> Dictionary:
	if not FileAccess.file_exists(file):
		return {}
	var d = JSON.parse_string(FileAccess.get_file_as_string(file))
	return d if d is Dictionary else {}


static func _save(d: Dictionary) -> void:
	var f := FileAccess.open(file, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify(d))
		f.close()


## Your best distance for a key (m), 0 if none.
static func best(k: String) -> float:
	var e = _load().get(k)
	return float(e.get("dist", 0.0)) if e is Dictionary else 0.0


## A run ended: kept if it's your best for the key, sent to the board. Returns the previous best.
static func submit(k: String, dist: float, secs: float, run_seed: int) -> float:
	var d := _load()
	var prev := best(k)
	dist = snappedf(dist, 0.1)
	if dist > prev:
		d[k] = {"dist": dist, "secs": snappedf(secs, 0.01), "seed": run_seed, "sent": false, "v": VERSION}
		_save(d)
	_send(k, dist, secs, run_seed)
	return prev


static func _boards_node() -> Node:
	var ml := Engine.get_main_loop()
	if ml is SceneTree:
		return (ml as SceneTree).root.get_node_or_null(^"Boards")
	return null


## Onto the server's board (every run: a day's board keeps your day's best, the server decides).
static func _send(k: String, dist: float, secs: float, run_seed: int) -> void:
	var b := _boards_node()
	if b == null or not b.call("online") or not b.call("signed_in"):
		return
	var body := {"op": "run", "board": k, "name": b.call("full_name"), "dist": dist, "secs": snappedf(secs, 0.01), "seed": run_seed,
		"v": VERSION, "client_version": b.get("VERSION")}
	var prof: Dictionary = b.get("_profile")
	if prof.has("token"):
		body["token"] = String(prof["token"])
	b.call("_req", "/endless", HTTPClient.METHOD_POST, JSON.stringify(body), func(code: int, out):
		if code == 200 and out is Dictionary and out.get("ok"):
			boards[k] = {"top": out.get("top", []), "total": int(out.get("total", 0)), "me": out.get("me"), "offline": false}
			var d := _load()
			if d.get(k) is Dictionary and float(d[k].get("dist", 0.0)) <= dist + 0.05:
				d[k]["sent"] = true
				_save(d)
		elif code == 400 or code == 413:
			var d := _load()
			if d.get(k) is Dictionary:
				d[k]["sent"] = true
				_save(d)
		else:
			fetch_board(k))


## A board: done() once it's in (boards[k] has it, or {offline}).
static func fetch_board(k: String, done := Callable()) -> void:
	var b := _boards_node()
	# (a best set offline or before you signed in goes up now; its answer brings the board)
	var mine = _load().get(k)
	if b != null and b.call("online") and b.call("signed_in") and mine is Dictionary and not bool(mine.get("sent", true)) \
			and int(mine.get("v", VERSION)) == VERSION and not k.begins_with("daily:"):
		_send(k, float(mine["dist"]), float(mine.get("secs", 1.0)), int(mine.get("seed", 1)))
	if b == null or not b.call("online"):
		boards[k] = {"top": [], "total": 0, "me": null, "offline": true}
		if done.is_valid():
			done.call_deferred()  # (never inside the caller's own drawing)
		return
	var q := "/endless?op=board&board=%s&v=%d" % [k.uri_encode(), VERSION]
	if b.call("has_name"):
		q += "&name=" + String(b.call("full_name")).uri_encode()
	b.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
		if code == 200 and out is Dictionary and out.get("ok"):
			boards[k] = {"top": out.get("top", []), "total": int(out.get("total", 0)), "me": out.get("me"), "offline": false}
		elif not boards.has(k):
			boards[k] = {"top": [], "total": 0, "me": null, "offline": true}
		if done.is_valid():
			done.call())


## Today's Daily Endless (seed, board, time left): done() once it's in (daily may stay {} offline).
static func fetch_daily(done := Callable()) -> void:
	var b := _boards_node()
	if b == null or not b.call("online"):
		if done.is_valid():
			done.call_deferred()  # (never inside the caller's own drawing)
		return
	var q := "/endless?op=daily&v=%d" % VERSION
	if b.call("has_name"):
		q += "&name=" + String(b.call("full_name")).uri_encode()
	b.call("_req", q, HTTPClient.METHOD_GET, "", func(code: int, out):
		if code == 200 and out is Dictionary and out.get("ok"):
			daily = out
			boards["daily:" + String(out.get("date", ""))] = {"top": out.get("top", []), "total": int(out.get("total", 0)),
				"me": out.get("me"), "offline": false}
		if done.is_valid():
			done.call())


# ---- Daily Endless streak ---------------------------------------------------------------------

static func streak() -> Dictionary:
	if not FileAccess.file_exists(streak_file):
		return {"last": "", "count": 0, "best": {}}
	var d = JSON.parse_string(FileAccess.get_file_as_string(streak_file))
	return d if d is Dictionary else {"last": "", "count": 0, "best": {}}


static func _day_gap(a: String, b: String) -> int:
	if a == "" or b == "":
		return 9999
	return int(round((Time.get_unix_time_from_datetime_string(b + "T12:00:00") - Time.get_unix_time_from_datetime_string(a + "T12:00:00")) / 86400.0))


## A Daily Endless run ended on `date` (any run counts: there's no finish line): the run of days
## goes on, or starts again; the day's best is kept.
static func mark_daily_played(date: String, dist: float) -> void:
	var st := streak()
	var gap := _day_gap(String(st.get("last", "")), date)
	var bests: Dictionary = st.get("best", {}) if st.get("best") is Dictionary else {}
	bests[date] = maxf(float(bests.get(date, 0.0)), snappedf(dist, 0.1))
	for k in bests.keys():
		if _day_gap(String(k), date) > 30:
			bests.erase(k)  # (a month of days is plenty)
	var count := int(st.get("count", 0))
	if gap != 0:
		count = count + 1 if gap == 1 else 1
	var f := FileAccess.open(streak_file, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify({"last": date, "count": count, "best": bests}))
		f.close()


## The account's run of days (Boards: the later one wins), keeping this device's day bests.
static func write_streak(last: String, count: int) -> void:
	if last == "":
		return
	var st := streak()
	var f := FileAccess.open(streak_file, FileAccess.WRITE)
	if f:
		f.store_string(JSON.stringify({"last": last, "count": maxi(count, 0), "best": st.get("best", {}) if st.get("best") is Dictionary else {}}))
		f.close()


## Days in a row as of `today` (0 once a day's been missed).
static func streak_days(today: String) -> int:
	var st := streak()
	return int(st.get("count", 0)) if _day_gap(String(st.get("last", "")), today) <= 1 else 0


static func day_best(date: String) -> float:
	var b = streak().get("best", {})
	return float(b.get(date, 0.0)) if b is Dictionary else 0.0


static func fmt_m(d: float) -> String:
	var n := int(round(d))
	var s := str(n)
	if n >= 1000:
		s = "%d,%03d" % [n / 1000, n % 1000]
	return s + " m"
