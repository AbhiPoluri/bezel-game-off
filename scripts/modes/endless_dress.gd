extends RefCounted
## Endless's seams dressed the way the cities are (owner 2026-11-24, of version 2's seams: "fix the
## seams first then release": they read as the old bare corridor). A port of the city generator's art
## pass, its numbers unchanged (tools/procgen/city_build.py dress(), tools/procgen/arch.py's roof
## furniture), run on the buildings a seam's data lists (endless_gen.gd: a segment's "dress"):
##   faces   a plinth just over the fog floor with its capping course, then the building's style:
##           ribs (pilasters every ~4 m and a cornice), fins (deep precast fins at the window rhythm),
##           bands (a string course every storey) or plain (one deep cornice); up to 0.5 m under the
##           roof, 4.5 m under any point of the line within 5 m of that face; a face the line runs on
##           (a ledge's, a wall-run's) is never dressed
##   roofs   furniture (tanks on legs, plant rooms, vents, condensers, masts) on roofs nobody runs
##           on, 1 m inside their edges, apart from each other
##   lips    every surface the line lands on gets the lighter coping strip along its edges, flush
##           with its top
## Data only: MapBuilder.deco_node draws it (and makes what stands on a roof solid, as in a city).
## Built when the seam is, from the segment's seed: the same for everyone, never checked by the
## generator's sweep (nothing of it is near the line).

const STEEL := 0.42
const FLOOR := 3.4  ## arch.FLOOR
const BAY := 1.9  ## arch.BAY
## city_build.py STYLES: window cell and window size per pattern (black only)
const WIN := {"punched": [[BAY * 1.4, FLOOR], [1.4, 1.5]], "slot": [[1.6, FLOOR], [0.5, 2.3]],
	"ribbon": [[1.3, FLOOR], [1.16, 1.05]], "sparse": [[3.9, FLOOR * 1.5], [0.85, 1.7]]}
## city_build.py ZONE_STYLES / STYLE (a seam's buildings are drawn as a city's three zones)
const ZONES := [["slot", "slot", "punched"], ["ribbon", "ribbon", "sparse"], ["punched", "sparse", "slot"]]
const FACES := [["fins", "ribs"], ["bands", "ribs"], ["ribs", "bands", "plain"]]
const FOG := 0.0  ## the fog floor (Endless's every chunk sits by it)

var out: Array = []
var rng := RandomNumberGenerator.new()
var _n := 0
var _tag := ""


## The dressing of a segment: {deco: [MapBuilder deco dicts]}.
## In parts (a seam's streamed build makes one a frame): part k of n dresses every n-th building
## from the k-th (and part 0 the coping).
static func of_segment(s: Dictionary, sd: int, part := 0, parts := 1) -> Array:
	var d = new()
	d.rng.seed = hash([sd, int(s["i"]), "dress", part])
	d._tag = "sd%d_%d_" % [int(s["i"]), part]
	var pts := []
	for q in s.get("line", []):
		pts.append(Vector3(float(q[0]), float(q[1]), float(q[2])))
	# (the line every metre: the jumps' arcs between hosts too)
	var line := []
	for k in range(1, pts.size()):
		var n := maxi(1, int(pts[k - 1].distance_to(pts[k])))
		for j in n:
			line.append(pts[k - 1].lerp(pts[k], float(j) / float(n)))
	if not pts.is_empty():
		line.append(pts[-1])
	var bs: Array = s.get("dress", [])
	for k in range(part, bs.size(), parts):
		d._building(bs[k], line)
	if part == 0:
		for l in s.get("lips", []):
			d._lip(l)
	return d.out


func _deco(pos: Vector3, size: Vector3, tone: float, yaw := 0.0, pitch := 0.0, shape := "box") -> void:
	_n += 1
	out.append({"id": _tag + str(_n), "kind": "deco", "pos": [pos.x, pos.y, pos.z], "size": [size.x, size.y, size.z],
		"rot": [pitch, yaw, 0.0], "shape": shape, "tone": tone})


## b: {x: [x0, x1], z: [z1, z0] (z1 < z0), top, tone, zone, roof (furniture on it), skip: [faces not
## to dress: "+x", "-x", "+z", "-z"]}
func _building(b: Dictionary, line: Array) -> void:
	var x0 := float(b["x"][0])
	var x1 := float(b["x"][1])
	var z1 := float(b["z"][0])
	var z0 := float(b["z"][1])
	var top := float(b["top"])
	var tone := float(b["tone"])
	var zone := int(b.get("zone", 2))
	var style: String = FACES[zone][rng.randi() % (FACES[zone] as Array).size()]
	var fog := FOG
	var foot := fog - 3.0
	var skip: Array = b.get("skip", [])
	# faces: (name, axis, sign, fixed coordinate, a0, a1)
	for f in [["-x", "x", -1, x0, z1, z0], ["+x", "x", 1, x1, z1, z0], ["-z", "z", -1, z1, x0, x1], ["+z", "z", 1, z0, x0, x1]]:
		if String(f[0]) in skip:
			continue
		var ax: String = f[1]
		var sg: int = f[2]
		var fc: float = f[3]
		var a0: float = f[4]
		var a1: float = f[5]
		var ftop := top - 0.5
		for q in line:
			var u: float = q.z if ax == "x" else q.x
			var v: float = q.x if ax == "x" else q.z
			if u >= a0 - 5.0 and u <= a1 + 5.0 and absf(v - fc) <= 5.0:
				ftop = minf(ftop, q.y - 4.5)
		if ftop - fog < 1.5 or a1 - a0 < 4.0:
			continue
		var pt := minf(ftop, fog + rng.randf_range(2.0, 4.0))
		_face_box(ax, sg, fc, a0 - 0.6, a1 + 0.6, foot, pt, 0.6, tone * 0.72)
		_face_box(ax, sg, fc, a0 - 0.75, a1 + 0.75, pt - 0.3, pt, 0.8, tone * 0.9)
		if ftop - pt < 2.0:
			continue
		var span := a1 - a0
		match style:
			"ribs":
				var n := maxi(2, int(span / 4.0))
				for k in n + 1:
					var u := a0 + 0.4 + (span - 0.8) * k / n
					_face_box(ax, sg, fc, u - 0.3, u + 0.3, pt, ftop - 0.6, 0.38, tone * 0.95)
				_face_box(ax, sg, fc, a0 - 0.2, a1 + 0.2, ftop - 0.6, ftop, 0.55, tone * 1.05)
			"fins":
				var n := maxi(2, int(span / 2.66))
				for k in n + 1:
					var u := a0 + 0.3 + (span - 0.6) * k / n
					_face_box(ax, sg, fc, u - 0.11, u + 0.11, pt, ftop, 0.75, tone * 1.02)
			"bands":
				var y := pt + 3.4
				while y < ftop - 0.2:
					_face_box(ax, sg, fc, a0 - 0.15, a1 + 0.15, y - 0.28, y, 0.35, tone * 1.04)
					y += 3.4
			_:
				_face_box(ax, sg, fc, a0 - 0.3, a1 + 0.3, ftop - 0.9, ftop, 0.7, tone * 0.98)
	if bool(b.get("roof", false)):
		_roofscape(x0, x1, z1, z0, top, tone, line)


func _face_box(ax: String, sg: int, f: float, a0: float, a1: float, y0: float, y1: float, o: float, tone: float) -> void:
	if a1 - a0 < 0.05 or y1 - y0 < 0.05 or o <= 0.0:
		return
	var c := f + sg * o * 0.5
	if ax == "x":
		_deco(Vector3(c, (y0 + y1) * 0.5, (a0 + a1) * 0.5), Vector3(o, y1 - y0, a1 - a0), tone)
	else:
		_deco(Vector3((a0 + a1) * 0.5, (y0 + y1) * 0.5, c), Vector3(a1 - a0, y1 - y0, o), tone)


## city_build.py's roofs: 1 + w*d/260 items from the menu, 1 m inside the edges, apart.
func _roofscape(x0: float, x1: float, z1: float, z0: float, y: float, tone: float, line: Array) -> void:
	var w := x1 - x0
	var d := z0 - z1
	if w < 7.0 or d < 7.0:
		return
	var n := 1 + int(w * d / 260.0)
	var menu := ["tank", "plant", "vents", "hvac", "hvac", "mast", "tank", "vents"]
	for i in range(menu.size() - 1, 0, -1):
		var j := rng.randi_range(0, i)
		var t = menu[i]
		menu[i] = menu[j]
		menu[j] = t
	var placed := []
	for kind in menu.slice(0, mini(n + 1, menu.size())):
		for _try in 14:
			var r0 := 2.9 if kind in ["plant", "tank"] else 1.7
			if x1 - x0 < 2.0 * r0 + 2.0 or z0 - z1 < 2.0 * r0 + 2.0:
				break
			var px := rng.randf_range(x0 + r0 + 1.0, x1 - r0 - 1.0)
			var pz := rng.randf_range(z1 + r0 + 1.0, z0 - r0 - 1.0)
			if placed.any(func(q): return Vector2(px, pz).distance_to(q[0]) < r0 + float(q[1]) + 0.8):
				continue
			# (4.5 m clear of the line, as a city's roofs are of its routes)
			if line.any(func(q): return Vector2(q.x - px, q.z - pz).length() < 4.5 + r0 and q.y > y - 4.0 and q.y < y + 16.0):
				continue
			match kind:
				"tank": _tank(px, y, pz, tone * 0.9)
				"plant": _plant(px, y, pz, tone, [0.0, 90.0][rng.randi() % 2])
				"vents": _vents(px, y, pz, tone * 0.9)
				"hvac": _hvac(px, y, pz, tone * 0.9, [0.0, 90.0][rng.randi() % 2])
				"mast": _mast(px, y, pz, tone * 0.9)
			placed.append([Vector2(px, pz), r0])
			break


## A water tank on four legs, tied by beams, a hooped drum with a shallow cap.
func _tank(x: float, y: float, z: float, tone: float) -> void:
	var lh := rng.randf_range(2.4, 3.8)
	var r := rng.randf_range(1.3, 1.7)
	var o := r * 0.72
	for sx in [-1, 1]:
		for sz in [-1, 1]:
			_deco(Vector3(x + sx * o, y + lh / 2, z + sz * o), Vector3(0.28, lh, 0.28), STEEL)
	for yy in [lh * 0.45, lh - 0.12]:
		for sx in [-1, 1]:
			_deco(Vector3(x + sx * o, y + yy, z), Vector3(0.18, 0.24, 2 * o + 0.28), STEEL)
			_deco(Vector3(x, y + yy, z + sx * o), Vector3(2 * o + 0.28, 0.24, 0.18), STEEL)
	var th := rng.randf_range(2.6, 3.6)
	_deco(Vector3(x, y + lh + th / 2, z), Vector3(2 * r, th, 2 * r), tone, 0.0, 0.0, "cyl")
	for k in [0.3, 0.7]:
		_deco(Vector3(x, y + lh + th * k, z), Vector3(2 * r + 0.08, 0.12, 2 * r + 0.08), tone * 0.7, 0.0, 0.0, "cyl")
	_deco(Vector3(x, y + lh + th + 0.12, z), Vector3(2 * r + 0.25, 0.24, 2 * r + 0.25), tone * 1.1, 0.0, 0.0, "cyl")


## A plant room: a concrete box on a low plinth, a dark louvre panel, an overhanging lid.
func _plant(x: float, y: float, z: float, tone: float, yaw: float) -> void:
	var w := rng.randf_range(3.2, 5.2)
	var d := rng.randf_range(2.4, 3.4)
	var h := rng.randf_range(2.4, 3.2)
	_deco(Vector3(x, y + 0.15, z), Vector3(w + 0.3, 0.3, d + 0.3), tone * 0.8, yaw)
	_deco(Vector3(x, y + 0.3 + h / 2, z), Vector3(w, h, d), tone, yaw)
	_deco(Vector3(x, y + 0.3 + h + 0.12, z), Vector3(w + 0.4, 0.24, d + 0.4), tone * 1.08, yaw)
	var a := deg_to_rad(yaw)
	_deco(Vector3(x + sin(a) * (d / 2 + 0.03), y + 0.3 + h * 0.55, z + cos(a) * (d / 2 + 0.03)), Vector3(w * 0.55, h * 0.45, 0.06), 0.22, yaw)


## Two or three vent stacks on a shared plinth, each capped.
func _vents(x: float, y: float, z: float, tone: float) -> void:
	_deco(Vector3(x, y + 0.2, z), Vector3(1.9, 0.4, 1.1), tone * 0.85)
	var n := rng.randi_range(2, 3)
	for k in n:
		var dx := -0.6 + 1.2 * k / maxi(1, n - 1)
		var dia := rng.randf_range(0.4, 0.7)
		var h := rng.randf_range(1.6, 3.4)
		_deco(Vector3(x + dx, y + 0.4 + h / 2, z), Vector3(dia, h, dia), STEEL + 0.1, 0.0, 0.0, "cyl")
		_deco(Vector3(x + dx, y + 0.4 + h + 0.08, z), Vector3(dia + 0.2, 0.16, dia + 0.2), STEEL, 0.0, 0.0, "cyl")


## An antenna mast on a concrete pad: a steel stick with a few crossarms, three struts.
func _mast(x: float, y: float, z: float, tone: float) -> void:
	var hh := rng.randf_range(7.0, 13.0)
	_deco(Vector3(x, y + 0.3, z), Vector3(1.3, 0.6, 1.3), tone)
	_deco(Vector3(x, y + 0.6 + hh / 2, z), Vector3(0.22, hh, 0.22), STEEL)
	for k in rng.randi_range(2, 3):
		_deco(Vector3(x, y + 0.6 + hh * (0.72 + 0.1 * k), z), Vector3(1.6 - 0.35 * k, 0.1, 0.1), STEEL, [0.0, 90.0][rng.randi() % 2])
	for k in 3:
		var a := k * TAU / 3.0
		_deco(Vector3(x + cos(a) * 0.28, y + 0.6 + 1.1, z + sin(a) * 0.28), Vector3(0.08, Vector2(0.55, 2.2).length(), 0.08), STEEL,
			-rad_to_deg(a) + 90.0, rad_to_deg(atan2(0.55, 2.2)))


## A condenser on two sleepers, two dark fan discs on its lid.
func _hvac(x: float, y: float, z: float, tone: float, yaw: float) -> void:
	var w := rng.randf_range(1.8, 2.6)
	var d := rng.randf_range(1.2, 1.6)
	var h := rng.randf_range(1.0, 1.4)
	var a := deg_to_rad(yaw)
	var ax := cos(a)
	var az := -sin(a)
	for s in [-1, 1]:
		_deco(Vector3(x + ax * s * w * 0.35, y + 0.12, z + az * s * w * 0.35), Vector3(0.22, 0.24, d + 0.3), STEEL, yaw)
	_deco(Vector3(x, y + 0.24 + h / 2, z), Vector3(w, h, d), tone, yaw)
	for s in [-1, 1]:
		_deco(Vector3(x + ax * s * w * 0.24, y + 0.24 + h + 0.04, z + az * s * w * 0.24), Vector3(d * 0.62, 0.08, d * 0.62), 0.2, 0.0, 0.0, "cyl")


## The coping along a landed-on surface's edges: lighter, flush with its top (l: {x, z, h}).
func _lip(l: Dictionary) -> void:
	var x0 := float(l["x"][0])
	var x1 := float(l["x"][1])
	var z1 := float(l["z"][0])
	var z0 := float(l["z"][1])
	var h := float(l["h"])
	var y0 := h - 0.32
	var y1 := h + 0.012
	var t := 1.3
	_deco(Vector3((x0 + x1) * 0.5, (y0 + y1) * 0.5, z1 + 0.13), Vector3(x1 - x0 + 0.04, y1 - y0, 0.3), t)
	_deco(Vector3((x0 + x1) * 0.5, (y0 + y1) * 0.5, z0 - 0.13), Vector3(x1 - x0 + 0.04, y1 - y0, 0.3), t)
	_deco(Vector3(x0 + 0.13, (y0 + y1) * 0.5, (z0 + z1) * 0.5), Vector3(0.3, y1 - y0, z0 - z1 - 0.5), t)
	_deco(Vector3(x1 - 0.13, (y0 + y1) * 0.5, (z0 + z1) * 0.5), Vector3(0.3, y1 - y0, z0 - z1 - 0.5), t)
