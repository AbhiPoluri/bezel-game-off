extends RefCounted
## The route as a top-down mask for the looks' route accents (shaders/post_ink.gdshader route_*;
## scripts/looks.gd). One texel per metre over the route's bounds:
##   r: how near the route line (1 on it, 0 from REACH metres off),
##   g: the route's floor height there ((y + 60) / 120),
##   b: a pool rhythm along it (0.5 + 0.5 cos of the distance run, a pool every POOL metres).
## Source: the map's own "route_line" ([[x, y, z], ...]) if it has one, else the bot's routes
## (res://tests/<map>_routes.json, every route's waypoints). Preview only for maps without either.

const REACH := 7.0
const POOL := 16.0
const PAD := 12.0


## [ImageTexture, Vector4 rect (x0, z0, size x, size z)], or [] when there's no route to draw.
static func build(m: Dictionary, map_file: String) -> Array:
	var lines := []
	if m.get("route_line") is Array:
		lines.append(m["route_line"])
	elif map_file != "":
		var p := "res://tests/%s_routes.json" % map_file.get_file().get_basename()
		if FileAccess.file_exists(p):
			var rj = JSON.parse_string(FileAccess.get_file_as_string(p))
			if rj is Dictionary:
				# (the main line and the safe line; the bots' variants mostly repeat them)
				for k in ["r1", "r_safe"]:
					if rj.get(k) is Array:
						lines.append(rj[k])
	if lines.is_empty():
		return []
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for ln in lines:
		for w in ln:
			lo = Vector2(minf(lo.x, float(w[0])), minf(lo.y, float(w[2])))
			hi = Vector2(maxf(hi.x, float(w[0])), maxf(hi.y, float(w[2])))
	lo -= Vector2.ONE * PAD
	hi += Vector2.ONE * PAD
	var sz := Vector2i(clampi(int(ceil(hi.x - lo.x)), 8, 1024), clampi(int(ceil(hi.y - lo.y)), 8, 1024))
	var mpt := Vector2((hi.x - lo.x) / sz.x, (hi.y - lo.y) / sz.y)  # metres per texel
	var px := PackedByteArray()
	px.resize(sz.x * sz.y * 4)
	px.fill(0)
	var rad := int(ceil(REACH / minf(mpt.x, mpt.y)))
	for ln in lines:
		var run := 0.0
		for i in range(ln.size() - 1):
			var a := Vector3(float(ln[i][0]), float(ln[i][1]), float(ln[i][2]))
			var b := Vector3(float(ln[i + 1][0]), float(ln[i + 1][1]), float(ln[i + 1][2]))
			var seg := Vector2(b.x - a.x, b.z - a.z).length()
			var steps := maxi(1, int(seg / 1.0))
			for s in steps + 1:
				var f := float(s) / steps
				var p3 := a.lerp(b, f)
				var along := run + seg * f
				var ph := int(clampf(0.5 + 0.5 * cos(TAU * along / POOL), 0.0, 1.0) * 255.0)
				var hy := int(clampf((p3.y + 60.0) / 120.0, 0.0, 1.0) * 255.0)
				var cx := int((p3.x - lo.x) / mpt.x)
				var cz := int((p3.z - lo.y) / mpt.y)
				for dz in range(-rad, rad + 1):
					var zz := cz + dz
					if zz < 0 or zz >= sz.y:
						continue
					for dx in range(-rad, rad + 1):
						var xx := cx + dx
						if xx < 0 or xx >= sz.x:
							continue
						var dist := Vector2(dx * mpt.x, dz * mpt.y).length()
						if dist > REACH:
							continue
						var near := int((1.0 - dist / REACH) * 255.0)
						var o := (zz * sz.x + xx) * 4
						if near > px[o]:
							px[o] = near
							px[o + 1] = hy
							px[o + 2] = ph
							px[o + 3] = 255
			run += seg
	var img := Image.create_from_data(sz.x, sz.y, false, Image.FORMAT_RGBA8, px)
	return [ImageTexture.create_from_image(img), Vector4(lo.x, lo.y, hi.x - lo.x, hi.y - lo.y)]
