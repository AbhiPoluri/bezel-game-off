class_name ArtHook
extends RefCounted
## An art style's dressing for a map (docs/ART_HOOK.md). A map with
##   "art": {"style": "<name>", "dir": "res://assets/art/<style>/<map>"}
## loads <dir>/manifest.json: the chunks (.glb, visual only) with their levels of detail, the
## materials they bind by name, the pieces they replace, the look and a few lights. MapBuilder then
## keeps every replaced piece's collision but doesn't draw it, and adds this node instead.
## A missing or broken manifest, or a chunk that won't load, leaves the map drawn as it was.

const HIDDEN_LAYER := DimLayer.HIDDEN_RENDER_LAYER  ## render layer the player camera never draws


## The map's art manifest, or {} (no "art", or a manifest that can't be read: draw the map as is).
static func manifest_for(map: Dictionary) -> Dictionary:
	if OS.has_environment("BEZEL_NOART"):
		return {}
	var art = map.get("art")
	if not (art is Dictionary) or String(art.get("dir", "")) == "":
		return {}
	var path := String(art["dir"]).path_join("manifest.json")
	if not FileAccess.file_exists(path):
		push_warning("art: no manifest at %s, drawing the map's own pieces" % path)
		return {}
	var m = JSON.parse_string(FileAccess.get_file_as_string(path))
	if not (m is Dictionary) or not (m.get("chunks") is Array) or (m["chunks"] as Array).is_empty():
		push_warning("art: unreadable manifest %s" % path)
		return {}
	# every chunk must load, or none is used (half a city drawn twice is worse than the plain one)
	for c in m["chunks"]:
		for lod in ["near", "far"]:
			if c is Dictionary and c.has(lod) and not ResourceLoader.exists(String(c[lod])):
				push_warning("art: missing chunk %s, drawing the map's own pieces" % c[lod])
				return {}
	m["dir"] = String(art["dir"])
	return m


## Whether the art replaces this piece (drawn by the art; the piece keeps only its collision).
## "replaces": {"kinds": [...], "band": -1, "surfaces": [...], "ids": [...], "except_ids": [...]}
static func replaces(man: Dictionary, p: Dictionary) -> bool:
	if man.is_empty():
		return false
	var r: Dictionary = man.get("replaces", {})
	var id := String(p.get("id", ""))
	if (r.get("except_ids", []) as Array).has(id):
		return false
	if (r.get("ids", []) as Array).has(id):
		return true
	var kind := String(p.get("kind", ""))
	if not (r.get("kinds", []) as Array).has(kind):
		return false
	if kind == "block" or kind == "extrude" or kind == "cyl":
		if r.has("band") and int(MapData.get_v(p, "band", -1)) != int(r["band"]):
			return false
		if r.has("surfaces") and not (r["surfaces"] as Array).has(String(MapData.get_v(p, "surface", "concrete"))):
			return false
	return true


## The visual node: every chunk at each level of detail, materials bound by name, the lights.
static func node(man: Dictionary, map: Dictionary) -> Node3D:
	var root := Node3D.new()
	root.name = "Art_" + String(man.get("style", "style")).validate_node_name()
	var mats := {}
	var cc = map.get("concrete", {})
	var abyss: Array = cc.get("abyss", []) if cc is Dictionary else []
	for k in man.get("materials", {}):
		var mt = load(String(man["materials"][k]))
		if mt is ShaderMaterial:
			if abyss.size() == 2:
				(mt as ShaderMaterial).set_shader_parameter("abyss_top", float(abyss[0]))
				(mt as ShaderMaterial).set_shader_parameter("abyss_depth", float(abyss[1]))
			elif (mt as ShaderMaterial).shader.get_shader_uniform_list().any(func(u): return u["name"] == "use_abyss"):
				(mt as ShaderMaterial).set_shader_parameter("use_abyss", false)
		mats[k] = mt
	var lod: Dictionary = man.get("lod", {})
	var near_end := float(lod.get("near_end", 0.0))
	var far_begin := float(lod.get("far_begin", near_end))
	var margin := float(lod.get("margin", 0.0))
	for c in man.get("chunks", []):
		# A visibility range is measured to an instance's AABB centre: give a chunk's near and far
		# meshes one shared AABB (their union), so they swap at the same distance, no gap or overlap.
		var insts := {}
		var box := AABB()
		var have := false
		for which in ["near", "far"]:
			if not c.has(which):
				continue
			var ps = load(String(c[which]))
			if not (ps is PackedScene):
				continue
			var inst: Node3D = (ps as PackedScene).instantiate()
			inst.name = "%s_%d_%d" % [which, int(c["cell"][0]), int(c["cell"][1])]
			insts[which] = inst
			for gi in inst.find_children("*", "GeometryInstance3D", true, false):
				var bb: AABB = _local_xf(gi as Node3D, inst) * (gi as GeometryInstance3D).get_aabb()
				box = bb if not have else box.merge(bb)
				have = true
		for which in insts:
			var inst: Node3D = insts[which]
			for gi in inst.find_children("*", "GeometryInstance3D", true, false):
				var g := gi as GeometryInstance3D
				if have:
					g.custom_aabb = _local_xf(g, inst).affine_inverse() * box
				if which == "near" and near_end > 0.0:
					g.visibility_range_end = near_end
					g.visibility_range_end_margin = margin
				elif which == "far":
					g.visibility_range_begin = far_begin
					g.visibility_range_begin_margin = margin
					g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				if g is MeshInstance3D:
					_bind(g as MeshInstance3D, mats)
			root.add_child(inst)
	for l in man.get("lights", []):
		var o := OmniLight3D.new()
		o.position = MapData.v3(l.get("pos", [0, 0, 0]))
		o.light_color = MapData.color(l.get("color", [1.0, 0.7, 0.4]))
		o.light_energy = float(l.get("energy", 1.0))
		o.omni_range = float(l.get("range", 8.0))
		o.shadow_enabled = false
		o.distance_fade_enabled = true
		o.distance_fade_begin = float(l.get("fade", 90.0 if not bool(l.get("far", false)) else 260.0))
		o.distance_fade_length = 20.0
		root.add_child(o)
	return root


## Stop drawing a piece the art replaces but keep its collision: a render layer no camera draws
## (not .visible: hiding a CSG node can drop its collision) and no shadow.
static func hide(n: Node) -> void:
	if n is GeometryInstance3D:
		(n as GeometryInstance3D).layers = HIDDEN_LAYER
		(n as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


## A node's transform relative to the chunk root (the scene isn't in the tree yet).
static func _local_xf(n: Node3D, root: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = n
	while cur != null and cur != root:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf


static func _bind(mi: MeshInstance3D, mats: Dictionary) -> void:
	var mesh := mi.mesh
	if mesh == null:
		return
	for s in mesh.get_surface_count():
		var sm := mesh.surface_get_material(s)
		var nm := String(sm.resource_name) if sm else ""
		if mats.has(nm):
			mi.set_surface_override_material(s, mats[nm])
