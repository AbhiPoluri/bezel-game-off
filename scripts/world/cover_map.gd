class_name CoverMap
extends RefCounted
## What's open to the sky (owner 2026-11-23: rain "hitting the roof and non covered areas"; "extra
## rain and snow pops into existence when leaving cover"; snow piling up under a roof): a top-down
## map of the highest solid top over each spot of a city, built once from its pieces when it loads.
## The weather's drops vanish where they reach a top (shaders/weather_drop.gdshaderinc), and snow and
## wet only settle on a surface that is that top (shaders/cover.gdshaderinc). Globals bz_cover (the
## heights, a float texture) and bz_cover_rect (x0, z0, 1 / width m, 1 / depth m; zero: no map).

const RES := 1.0  ## m a texel
const MAX_TEX := 1024
const THIN := 0.5  ## m: dressing thinner than this (rods, wires, rails) doesn't keep rain off


## {"img": Image (FORMAT_RF heights), "rect": Vector4} for a map's pieces, or {} with none.
static func build(pieces: Array) -> Dictionary:
	var boxes := []
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for p in pieces:
		var kind := String(p.get("kind", ""))
		if kind != "block" and kind != "deco":
			continue
		var sz := MapData.v3(MapData.get_v(p, "size", [1, 1, 1]))
		if kind == "deco" and minf(sz.x, minf(sz.y, sz.z)) < THIN:
			continue
		var c := MapData.v3(p.get("pos"))
		var rot := MapData.v3(MapData.get_v(p, "rot", [0, 0, 0]))
		var b := Basis.from_euler(rot * (PI / 180.0))
		var h := sz * 0.5
		# (the box's footprint and top, rotation and all: its corners' extent)
		var ex := absf(b.x.x) * h.x + absf(b.y.x) * h.y + absf(b.z.x) * h.z
		var ey := absf(b.x.y) * h.x + absf(b.y.y) * h.y + absf(b.z.y) * h.z
		var ez := absf(b.x.z) * h.x + absf(b.y.z) * h.y + absf(b.z.z) * h.z
		boxes.append([c.x - ex, c.z - ez, c.x + ex, c.z + ez, c.y + ey])
		lo = Vector2(minf(lo.x, c.x - ex), minf(lo.y, c.z - ez))
		hi = Vector2(maxf(hi.x, c.x + ex), maxf(hi.y, c.z + ez))
	if boxes.is_empty():
		return {}
	lo -= Vector2(4, 4)
	hi += Vector2(4, 4)
	var res := maxf(RES, maxf(hi.x - lo.x, hi.y - lo.y) / MAX_TEX)
	var w := maxi(ceili((hi.x - lo.x) / res), 1)
	var d := maxi(ceili((hi.y - lo.y) / res), 1)
	var img := Image.create(w, d, false, Image.FORMAT_RF)
	img.fill(Color(-10000.0, 0, 0))
	# (lowest first, so a taller one over the same spot wins: the highest top)
	boxes.sort_custom(func(a, b): return float(a[4]) < float(b[4]))
	for bx in boxes:
		var x0 := clampi(floori((float(bx[0]) - lo.x) / res), 0, w - 1)
		var z0 := clampi(floori((float(bx[1]) - lo.y) / res), 0, d - 1)
		var x1 := clampi(ceili((float(bx[2]) - lo.x) / res), x0 + 1, w)
		var z1 := clampi(ceili((float(bx[3]) - lo.y) / res), z0 + 1, d)
		img.fill_rect(Rect2i(x0, z0, x1 - x0, z1 - z0), Color(float(bx[4]), 0, 0))
	return {"img": img, "rect": Vector4(lo.x, lo.y, 1.0 / (w * res), 1.0 / (d * res))}


static var _tex: ImageTexture  ## the texture the global points at: kept alive here (a global holds only its RID)


## Hand a map to the shaders (or {}: none, nothing counts as covered). The texture stays referenced
## here till the next map's replaces it: a freed one under a global sampler is a use-after-free in
## the renderer (Windows crashes, owner 2026-11-23).
static func apply(m: Dictionary) -> void:
	if m.is_empty():
		RenderingServer.global_shader_parameter_set("bz_cover_rect", Vector4.ZERO)
		return
	var t := ImageTexture.create_from_image(m["img"])
	RenderingServer.global_shader_parameter_set("bz_cover", t)
	_tex = t
	RenderingServer.global_shader_parameter_set("bz_cover_rect", m["rect"])


## The highest top over a spot (for scripts; -INF where nothing's over it or off the map).
static func top_at(m: Dictionary, x: float, z: float) -> float:
	if m.is_empty():
		return -INF
	var r: Vector4 = m["rect"]
	var img: Image = m["img"]
	var u := (x - r.x) * r.z
	var v := (z - r.y) * r.w
	if u < 0.0 or v < 0.0 or u >= 1.0 or v >= 1.0:
		return -INF
	return img.get_pixel(int(u * img.get_width()), int(v * img.get_height())).r
