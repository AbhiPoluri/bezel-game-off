extends Node
## Route 2's trains, rails and lights, after the owner's playtest (2026-11-14): "the train rails
## don't connect and aren't round properly on turns so the train turns abruptly and goes through
## the wall and lots of floating lights", "I don't think the trains' timings are deterministic".
##
##  1. Trains turn smoothly: no point on any train route turns harder than MAX_TURN (degrees per
##     metre, about a 16 m radius), and no zero-length legs.
##  2. Trains run on rails: every point of every train route is within RAIL_TOL of a laid track.
##  3. Rails connect: a track run's ends meet another run, a train route's end (its portal door),
##     or a buffer; no loose ends floating in a tunnel.
##  4. No floating lights: every lamp touches something solid (a ray from it reaches rock or a
##     block within REACH), or hangs on a prop.
##  5. The timetable repeats: the same tick gives the same trains, on a fresh build and after a
##     restart.

var t := T.new("rails_lights")

const MAX_TURN := 3.5   ## deg/m (about R 16 m: a 16 m car still fits the tunnel)
const RAIL_TOL := 0.35  ## m
const END_TOL := 1.0    ## m: a track end this close to another track / a portal / a train end
const REACH := 0.45     ## m: a lamp this close to something solid is fixed to it


func _ready() -> void:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/route2.json"))
	var pieces: Array = m["pieces"]
	var tracks: Array = []  # [PackedVector3Array]
	var trains: Array = []  # [{name, pts: PackedVector3Array}]
	for p in pieces:
		var o := MapData.v3(p["pos"])
		if p["kind"] == "track":
			var a := PackedVector3Array()
			for q in p["pts"]:
				a.append(o + MapData.v3(q))
			tracks.append(a)
		elif p["kind"] == "train":
			var routes := [p["path"]] + Array(p.get("branches", []))
			for k in routes.size():
				var a := PackedVector3Array()
				for q in routes[k]:
					a.append(o + MapData.v3(q))
				trains.append({"name": "train %s band %d route %d" % [p.get("id", "?"), int(p.get("band", -1)), k], "pts": a})

	# 1 and 2: smooth, and on rails.
	for tr in trains:
		var pts: PackedVector3Array = tr["pts"]
		var worst := 0.0
		var worst_at := Vector3.ZERO
		var zero := 0
		for i in range(1, pts.size() - 1):
			var a := _flat(pts[i - 1])
			var b := _flat(pts[i])
			var c := _flat(pts[i + 1])
			if a.distance_to(b) < 0.05 or b.distance_to(c) < 0.05:
				zero += 1
				continue
			var turn := absf(rad_to_deg((b - a).angle_to(c - b)))
			var rate := turn / minf(a.distance_to(b), b.distance_to(c))
			if rate > worst:
				worst = rate
				worst_at = pts[i]
		t.check("%s turns smoothly (worst %.1f deg/m at %s)" % [tr["name"], worst, worst_at.snapped(Vector3.ONE * 0.1)], worst <= MAX_TURN and zero == 0, "zero-length legs %d" % zero)
		var off := 0.0
		var off_at := Vector3.ZERO
		for q in pts:
			var d := _to_tracks(_flat(q), tracks)
			if d > off:
				off = d
				off_at = q
		t.check("%s runs on rails (furthest %.2f m at %s)" % [tr["name"], off, off_at.snapped(Vector3.ONE * 0.1)], off <= RAIL_TOL)

	# 3: track ends connect.
	var loose := []
	for i in tracks.size():
		var tk: PackedVector3Array = tracks[i]
		for end in [tk[0], tk[tk.size() - 1]]:
			var e := _flat(end)
			var ok := false
			for j in tracks.size():
				if j != i and _to_line(e, tracks[j]) < END_TOL:
					ok = true
					break
			if not ok:
				for tr in trains:
					var tp: PackedVector3Array = tr["pts"]
					if _flat(tp[0]).distance_to(e) < 4.0 or _flat(tp[tp.size() - 1]).distance_to(e) < 4.0:
						ok = true  # a portal (the train's door) or the end of its run
						break
			if not ok and _near_kind(pieces, e, ["depot", "shutter", "block"], 3.0):
				ok = true  # buffer stop: a siding ends at the depot wall or a block
			if not ok:
				loose.append(end.snapped(Vector3.ONE * 0.1))
	t.check("every track end connects (%d loose)" % loose.size(), loose.is_empty(), str(loose))

	# 4: no floating lights.
	var level := MapBuilder.build(m)
	level.headless = true
	add_child(level)
	for i in 6:
		await get_tree().physics_frame
	var space := level.get_world_3d().direct_space_state
	var props := []
	for p in pieces:
		if p["kind"] == "prop":
			props.append(MapData.v3(p["pos"]))
	var dirs := [Vector3.UP, Vector3.DOWN, Vector3.LEFT, Vector3.RIGHT, Vector3.FORWARD, Vector3.BACK]
	var floating := []
	var lamps := 0
	# Map lamps, and the signal heads the trains put up beside their tracks (train.gd).
	var all_lamps := []
	for p in pieces:
		if p["kind"] == "lamp":
			all_lamps.append({"pos": MapData.v3(p["pos"]), "size": MapData.v3(p.get("size", [0.3, 0.1, 0.3]))})
		elif p["kind"] == "train":
			for q in p.get("signals", []):
				all_lamps.append({"pos": MapData.v3(p["pos"]) + MapData.v3(q), "size": Vector3(0.2, 0.42, 0.2), "post": true})
	for lp in all_lamps:
		lamps += 1
		var pos: Vector3 = lp["pos"]
		var sz: Vector3 = lp["size"] * 0.5
		var fixed := false
		if lp.get("post", false):
			# A signal stands on its mast (train.gd): the ground must be under it.
			var down := PhysicsRayQueryParameters3D.create(pos, pos + Vector3.DOWN * 3.2, 0xFFFFFFFF)
			fixed = not space.intersect_ray(down).is_empty()
		for d in dirs:
			# From the lamp's centre out past its own half-size plus the reach.
			var reach: float = absf(d.x) * sz.x + absf(d.y) * sz.y + absf(d.z) * sz.z + REACH
			var q := PhysicsRayQueryParameters3D.create(pos, pos + d * reach, 0xFFFFFFFF)
			if not space.intersect_ray(q).is_empty():
				fixed = true
				break
		if not fixed:
			for pr in props:
				if (pr as Vector3).distance_to(pos) < 4.0:
					fixed = true  # on a prop (a floodlight's head, a signal post)
					break
		if not fixed:
			floating.append(pos.snapped(Vector3.ONE * 0.1))
	t.check("no floating lights (%d of %d lamps)" % [floating.size(), lamps], floating.is_empty(), str(floating.slice(0, 25)))

	# Strip lights lie along their ceiling: both ends touch it (owner: "the rooflights can't
	# handle a slope, they are half in the air"). A level strip under a sloped ceiling touched
	# at one end only.
	var half_air := []
	for p in pieces:
		if p["kind"] != "lamp":
			continue
		var sz := MapData.v3(p.get("size", [0.3, 0.1, 0.3]))
		if sz.y <= 0.035 or sz.y > 0.13 or maxf(sz.x, sz.z) < 1.0:
			continue
		var b := Basis.from_euler(MapData.v3(p.get("rot", [0, 0, 0])) * (PI / 180.0))
		var along := b.z * (sz.z * 0.5 - 0.1) if sz.z >= sz.x else b.x * (sz.x * 0.5 - 0.1)
		var pos := MapData.v3(p["pos"])
		for e in [pos + along, pos - along]:
			var ok := false
			for d in [b.y, -b.y, b.x, -b.x, b.z, -b.z]:
				var q := PhysicsRayQueryParameters3D.create(e, e + d * 0.55, 0xFFFFFFFF)
				if not space.intersect_ray(q).is_empty():
					ok = true
					break
			if not ok:
				half_air.append(e.snapped(Vector3.ONE * 0.1))
				break
	t.check("strip lights touch along their length (%d with an end in the air)" % half_air.size(), half_air.is_empty(), str(half_air.slice(0, 20)))

	# Rails sit on floor: under every track point, solid ground at the rail's height (owner:
	# "this section is bad, you walk through the floor": a portal's track was drawn over a hole).
	var unsupported := []
	for tk in tracks:
		for i in tk.size():
			var q: Vector3 = tk[i]
			var down := PhysicsRayQueryParameters3D.create(q + Vector3.UP * 0.6, q + Vector3.DOWN * 0.5, 0xFFFFFFFF)
			if space.intersect_ray(down).is_empty():
				unsupported.append(q.snapped(Vector3.ONE * 0.1))
	t.check("every rail has floor under it (%d points over air)" % unsupported.size(), unsupported.is_empty(), str(unsupported.slice(0, 20)))

	# 5: the timetable repeats, so every attempt plays out the same.
	var first := _timetable(level)
	level.restart()
	await get_tree().physics_frame
	var again := _timetable(level)
	t.check("trains are where they were at the same ticks after a restart", first == again)
	var fresh := MapBuilder.build(m)
	fresh.headless = true
	add_child(fresh)
	await get_tree().physics_frame
	t.check("and on a fresh build of the map", _timetable(fresh) == first)
	t.finish(get_tree())


static func _flat(v: Vector3) -> Vector2:
	return Vector2(v.x, v.z)


static func _to_line(q: Vector2, line: PackedVector3Array) -> float:
	var best := INF
	for i in range(1, line.size()):
		var a := _flat(line[i - 1])
		var b := _flat(line[i])
		best = minf(best, Geometry2D.get_closest_point_to_segment(q, a, b).distance_to(q))
	return best


static func _to_tracks(q: Vector2, tracks: Array) -> float:
	var best := INF
	for tk in tracks:
		best = minf(best, _to_line(q, tk))
	return best


static func _near_kind(pieces: Array, q: Vector2, kinds: Array, r: float) -> bool:
	for p in pieces:
		if kinds.has(p["kind"]) and _flat(MapData.v3(p["pos"])).distance_to(q) < r + 0.5 * maxf(float(p.get("size", [0, 0, 0])[0]), float(p.get("size", [0, 0, 0])[2])):
			return true
	return false


## Where every train is at a spread of ticks (rounded), as a string to compare.
static func _timetable(lv: Level) -> String:
	var out := []
	for n in lv.find_children("*", "Train", true, false):
		var tr := n as Train
		for tick in [0, 600, 1800, 4321, 9000, 20000]:
			for x in tr.trains_at(tick):
				out.append("%s@%d:%d,%.2f,%d" % [tr.name, tick, int(x["n"]), float(x["s"]), int(x["route"])])
	return ";".join(out)
