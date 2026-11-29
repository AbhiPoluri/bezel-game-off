class_name MapData
extends RefCounted
## A Bezel map: plain JSON in data/maps/<name>.json, so the owner places everything in the map
## editor (scripts/maps/map_editor.gd) and Claude can open the same file and edit it by hand; the
## editor reloads it when it changes on disk. MapBuilder turns one into a real level.
##
## {
##   "name": "route2", "look": "sublevel" | "city" | "day", "story": "res://data/story/x.json",
##   "kill_y": -50.0 (optional: 18 m under the lowest piece),
##   "spawn": {"pos": [x, y, z], "yaw": deg},
##   "next_id": 12,
##   "pieces": [ {"id": "p3", "kind": ..., "pos": [x, y, z], ...}, ... ]
## }
##
## Piece kinds (all have id, kind, pos; rot is [x, y, z] degrees where it applies):
##   block    a solid box: size, rot, band (-1 common, 0 Still .. 3 Redline), surface
##            ("concrete", "tiles", "steel", "plates")
##   carve    a room or tunnel cut out of solid rock: size, rot. Any carve turns the map into a
##            block of rock with every carve subtracted (sealed, like route 2).
##   prop     a kit prop: prop (assets/props/city/<prop>.glb), rot, scale, collide
##   lamp     a light fitting: size, color [r, g, b], light (energy, 0 = just the glowing panel)
##   hazard   a yellow and black stripe: size
##   pipe     a pipe run: pts [[x, y, z]...] (relative to pos), r, color
##   trigger  trigger ("checkpoint", "goal", "hint", "secret", "start", "key"), name (story
##            line key, or tip_<id> for a tutorial card), size, band, aim [x, y, z] or null
##   train    a line of trains (scripts/props/train.gd): path [[x, y, z]...] (relative to pos),
##            branches [[[x, y, z]...]...], switch_map [4 ints], band (licence), speed, period,
##            offset, cars, bore, signals [[x, y, z]...]
##   depot    a Cadence depot of still Pacers: rot, number, inside [x, y, z], barred, rows, cols
##   water    standing water that slows you to a wade: size [x, depth, z] (pos = its floor)
##   shutter  a roller shutter: rot, width, height, role ("alarm": open, slams shut when you
##            reach a checkpoint named alarm...)
##   track    ballast and rails down a line: pts [[x, 0, z]...] (relative to pos; pos.y = the bed)
##   (train)  doors [[x, y, z]...]: blast doors where the line enters and leaves the rock

const DIR := "res://data/maps/"
const BANDS := ["Common", "Still", "Drift", "Rush", "Redline"]  ## index = band + 1
const SURFACES := ["concrete", "tiles", "steel", "plates", "ballast"]
const TRIGGERS := ["checkpoint", "goal", "hint", "secret", "start", "key"]
const LOOKS := ["sublevel", "city", "day"]


static func new_map(name: String) -> Dictionary:
	return {
		"name": name, "look": "sublevel", "story": "",
		"spawn": {"pos": [0.0, 0.05, 0.0], "yaw": 0.0},
		"next_id": 2,
		"pieces": [{"id": "p1", "kind": "block", "pos": [0.0, -0.5, -10.0], "size": [12.0, 1.0, 30.0], "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}],
	}


## Defaults per kind, so a piece missing a field still builds (and hand edits can be short).
static var _DEFAULTS: Dictionary = {}


static func defaults(kind: String) -> Dictionary:
	if _DEFAULTS.has(kind):
		return _DEFAULTS[kind]
	var d: Dictionary
	match kind:
		"block":
			d = {"size": [4.0, 1.0, 4.0], "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}
		"carve":
			d = {"size": [12.0, 7.0, 20.0], "rot": [0.0, 0.0, 0.0]}
		"prop":
			d = {"prop": "container", "rot": [0.0, 0.0, 0.0], "scale": 1.0, "collide": false}
		"lamp":
			d = {"size": [2.4, 0.08, 0.5], "color": [0.75, 0.85, 1.0], "light": 1.8, "rot": [0.0, 0.0, 0.0]}
		"hazard":
			d = {"size": [4.0, 0.06, 0.4], "rot": [0.0, 0.0, 0.0]}
		"pipe":
			d = {"pts": [[0.0, 0.0, 0.0], [0.0, 0.0, -10.0]], "r": 0.15, "color": [0.3, 0.32, 0.36]}
		"trigger":
			d = {"trigger": "checkpoint", "name": "", "size": [6.0, 3.0, 3.0], "band": -1, "aim": null}
		"train":
			d = {"path": [[0.0, 0.0, 0.0], [0.0, 0.0, -100.0]], "branches": [], "switch_map": [0, 0, 1, 1], "band": -1,
				"speed": 15.0, "period": 10.0, "offset": 0.0, "cars": 2, "bore": 3.2, "signals": [], "doors": []}
		"depot":
			d = {"rot": [0.0, 0.0, 0.0], "number": 12, "inside": [12.0, 6.0, 14.0], "barred": true, "rows": 3, "cols": 4}
		"water":
			d = {"size": [6.0, 0.6, 20.0]}
		"track":
			d = {"pts": [[0.0, 0.0, 0.0], [0.0, 0.0, -20.0]]}
		"shutter":
			d = {"rot": [0.0, 0.0, 0.0], "width": 6.0, "height": 4.5, "role": "alarm"}
		"sweep":
			d = {"pts": [[0.0, 0.0, 0.0], [4.0, 0.0, -10.0], [0.0, 0.0, -20.0]], "smooth": true,
				"profile": [[-1.0, 0.0], [1.0, 0.0], [1.0, -1.0], [-1.0, -1.0]], "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}
		"extrude":
			d = {"profile": [[-2.0, 0.0], [2.0, 0.0], [2.0, 1.0], [-2.0, 1.0]], "depth": 2.0, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}
		"cyl":
			d = {"radius": 1.5, "height": 1.0, "rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}
		"decal":
			d = {"size": [4.0, 1.0], "pattern": "chevrons", "band": -1, "ink": false, "pitch": 0.6, "rot": [0.0, 0.0, 0.0]}
		"shaft":
			d = {"size": [0.3, 3.0, 2.0], "color": [0.9, 0.89, 0.87], "strength": 0.35, "rot": [0.0, 0.0, 0.0]}
		"loft":
			d = {"pts": [[0.0, 0.0, 0.0], [3.0, 0.0, -10.0], [0.0, 0.0, -20.0]], "w": [6.0, 2.0, 2.0], "h": 1.0, "round": 0.25,
				"rot": [0.0, 0.0, 0.0], "band": -1, "surface": "concrete"}
		_:
			d = {}
	_DEFAULTS[kind] = d
	return d


static func get_v(p: Dictionary, key: String, fallback = null):
	if p.has(key) and p[key] != null:
		return p[key]
	var d := defaults(String(p.get("kind", "")))
	return d.get(key, fallback)


static func v3(a, fallback := Vector3.ZERO) -> Vector3:
	if a is Array and a.size() >= 3:
		return Vector3(float(a[0]), float(a[1]), float(a[2]))
	if a is Vector3:
		return a
	return fallback


static func arr(v: Vector3) -> Array:
	return [snappedf(v.x, 0.001), snappedf(v.y, 0.001), snappedf(v.z, 0.001)]


static func color(a, fallback := Color.WHITE) -> Color:
	if a is Array and a.size() >= 3:
		return Color(float(a[0]), float(a[1]), float(a[2]))
	return fallback


## The props in the kit (assets/props/city/*.glb).
static func prop_names() -> PackedStringArray:
	var out := PackedStringArray()
	var d := DirAccess.open("res://assets/props/city/")
	if d:
		for f in d.get_files():
			var n := f.trim_suffix(".remap").trim_suffix(".import")
			if n.ends_with(".glb") and not out.has(n.get_basename()):
				out.append(n.get_basename())
	if out.is_empty():
		out = PackedStringArray(["container", "hvac_unit", "generator", "subway_car", "turnstile", "relay_cabinet", "workbench", "tunnel_lamp", "floodlight", "pipe_rack", "barrier", "water_tank", "vent_stack"])
	out.sort()
	return out


## Lowest point of the map's pieces (for a default kill_y).
static func lowest(map: Dictionary) -> float:
	var lo := 0.0
	for p in map.get("pieces", []):
		var pos := v3(p.get("pos"))
		var size := v3(get_v(p, "size", [0, 0, 0]))
		lo = minf(lo, pos.y - size.y * 0.5)
	return lo
