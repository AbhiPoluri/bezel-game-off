class_name DimLayer
extends Node3D
## Parent node for level geometry. dim = -1 means common (solid in every dimension);
## dim = 0..3 means it only exists in that dimension. Put CSG shapes or StaticBodies under it.
## Shown solid when it's the current dimension; every other band shows as an outline ghost
## (owner, 2026-11-14: "all colour platforms outline visible all the time"): solid edge lines
## for bands above, dashed for below, nearer bands stronger, the next one up filling in as you
## bleed toward it. Each band has a symbol (dot, triangle, chevrons, cross) on its tops.

@export_range(-1, 3) var dim := -1
## Lane stencils (lettering) on band pieces; a map can turn them off (city-first: no text anywhere).
var stencils := true

const GHOST_IDLE := 0.10
const GHOST_FULL := 0.30
const HIDDEN_RENDER_LAYER := 1 << 19  ## render layer 20; the player camera never draws it

var _solid: ShaderMaterial
var _ghost: ShaderMaterial
var _ghost_shape: ShaderMaterial  ## the ghost for pieces that aren't boxes: outlined by their silhouette
var _ghost_inst_box: ShaderMaterial
var _ghost_inst_cyl: ShaderMaterial
var _ghost_mats: Array[ShaderMaterial] = []
var _paint_inst_box: ShaderMaterial
var _paint_inst_cyl: ShaderMaterial
var _bodies: Array[Node3D] = []
var _state := ""
var _last_proc_dim := -99
var _last_proc_state := ""
var _last_proc_bleed := -99.0
var _paint := {}  ## band layers: each body's own licence-paint material (its trim follows its size)
var _stencils: Array[Node3D] = []
var _symbols: Array[MeshInstance3D] = []  ## band-wall symbols: bright when solid, faint as a ghost
var _sym_solid: ShaderMaterial
var _sym_ghost: ShaderMaterial  ## licence stencils on big band pieces, shown only when solid


func _ready() -> void:
	_solid = ShaderMaterial.new()
	_solid.shader = preload("res://shaders/world_npr.gdshader")
	if dim < 0:
		# Monochrome concrete (design system 7.3): walls read against floors by value, not hue.
		_solid.set_shader_parameter("base_color", Color("#3a3c40"))
		_solid.set_shader_parameter("line_color", Color("#1b1c1f"))
		_solid.set_shader_parameter("wall_tint_amount", 0.25)
		_solid.set_shader_parameter("floor_shade", 0.82)
	else:
		var c := Tuning.band_color(dim)
		_solid.set_shader_parameter("base_color", c.darkened(0.45))
		_solid.set_shader_parameter("line_color", c.lightened(0.25))
		_solid.set_shader_parameter("emission_strength", 0.18)
		_ghost = ShaderMaterial.new()
		_ghost.shader = preload("res://shaders/ghost.gdshader")
		_ghost.set_shader_parameter("tint", c)
		_ghost.set_shader_parameter("band_id", dim)
		_ghost.render_priority = dim  # a fixed draw order between bands: no sort flicker
		_ghost_shape = _ghost.duplicate()
		_ghost_shape.set_shader_parameter("shape_mode", 1)
		_ghost_mats = [_ghost, _ghost_shape]
	_collect(self)
	for b in _bodies:
		_setup_body(b)
	if dim >= 0:
		var has_inst := false
		for b in _bodies:
			if b is MultiMeshInstance3D:
				has_inst = true
				break
		if has_inst:
			var c2 := Tuning.band_color(dim)
			_paint_inst_box = ShaderMaterial.new()
			_paint_inst_box.shader = preload("res://shaders/licence_paint.gdshader")
			_paint_inst_box.set_shader_parameter("band", c2)
			_paint_inst_box.set_shader_parameter("band_id", dim)
			_paint_inst_box.set_shader_parameter("instanced", true)
			_paint_inst_cyl = _paint_inst_box.duplicate()
			_paint_inst_cyl.set_shader_parameter("shape_mode", 1)
			_ghost_inst_box = _ghost.duplicate()
			_ghost_inst_box.set_shader_parameter("instanced", true)
			_ghost_inst_cyl = _ghost_shape.duplicate()
			_ghost_inst_cyl.set_shader_parameter("instanced", true)
			_ghost_mats.append(_ghost_inst_box)
			_ghost_mats.append(_ghost_inst_cyl)
		for b in _bodies:
			if b is MultiMeshInstance3D:
				_paint[b] = _paint_inst_cyl if b.get_meta("dl_inst", "box") == "cyl" else _paint_inst_box
				continue
			var pm := ShaderMaterial.new()
			pm.shader = preload("res://shaders/licence_paint.gdshader")
			pm.set_shader_parameter("band", Tuning.band_color(dim))
			pm.set_shader_parameter("band_id", dim)
			# The trim runs round a box's edges (from its size); a curved or extruded piece has no box
			# to measure, so it gets no trim and no hatch (just the symbol on its top), not paint
			# everywhere.
			var half := Vector3.ONE * 9999.0
			if b is CSGBox3D:
				half = (b as CSGBox3D).size * 0.5
			else:
				pm.set_shader_parameter("shape_mode", 2 if b.has_meta("loft") else 1)
				pm.set_shader_parameter("top_local", (b as CSGCylinder3D).height * 0.5 if b is CSGCylinder3D else 0.0)
			pm.set_shader_parameter("box_half", half)
			_paint[b] = pm
			if b is CSGBox3D:
				if stencils:
					_add_stencil(b as CSGBox3D)
				_add_symbols(b as CSGBox3D)
		if not _symbols.is_empty():
			_init_sym_mats()
	Dims.shifted.connect(_on_dims_shifted)  # (methods: lambdas on autoload signals outlived the level)
	Dims.reset_to.connect(_on_dims_reset)
	_refresh()
	if dim >= 0:
		_warm_up()


## Night-city materials: real textures (shaders/world_surface.gdshader). Each box gets its own
## copy so its edge wear and grime follow its own shape.
const SURF := {
	"concrete": ["res://assets/textures/cc0/Concrete042A", "res://assets/textures/cc0/Road012A", 3.0],
	"steel": ["res://assets/textures/cc0/CorrugatedSteel007C", "res://assets/textures/cc0/Road012A", 2.5],
	"plates": ["res://assets/textures/cc0/MetalPlates013", "res://assets/textures/cc0/MetalPlates013", 2.0],
	"tiles": ["res://assets/textures/cc0/Tiles010", "res://assets/textures/cc0/Concrete042A", 2.0],  # the sublevel's station walls
	"ballast": ["res://assets/textures/cc0/Gravel041", "res://assets/textures/cc0/Gravel041", 1.5],  # track beds
}


static var _facade: ShaderMaterial


## Building masses under the race's rooftops: murky silhouettes, the same near-black the skyline
## is made of, layered by the fog (owner: "get rid of the windows, I prefer the murky silhouettes").
static func _facade_mat() -> ShaderMaterial:
	if _facade == null:
		_facade = ShaderMaterial.new()
		_facade.shader = preload("res://shaders/city_tower.gdshader")
		_facade.set_shader_parameter("detail_tex", preload("res://assets/textures/concrete_panels.png"))
	return _facade


static func surface_material(kind: String, half: Vector3) -> ShaderMaterial:
	var spec: Array = SURF[kind]
	var m := ShaderMaterial.new()
	m.shader = preload("res://shaders/world_surface.gdshader")
	m.set_shader_parameter("wall_col", load(spec[0] + "_color.jpg"))
	m.set_shader_parameter("wall_nrm", load(spec[0] + "_normal.jpg"))
	m.set_shader_parameter("floor_col", load(spec[1] + "_color.jpg"))
	m.set_shader_parameter("floor_nrm", load(spec[1] + "_normal.jpg"))
	m.set_shader_parameter("wall_scale", spec[2])
	m.set_shader_parameter("box_half", half)
	if kind == "ballast":  # rust-stained track gravel (route 2 ref: brown, chunky, iron-stained)
		m.set_shader_parameter("tint", Color(0.74, 0.58, 0.46))
		m.set_shader_parameter("saturation", 0.75)
		m.set_shader_parameter("normal_strength", 1.6)
		m.set_shader_parameter("floor_scale", 2.0)
		m.set_shader_parameter("grime", 0.4)
	return m


## Set-piece paint: caution yellow over the surface's own texture (texture x tint x 2), saturated
## enough that the night grade keeps it loud. Morphs (gear_rules) and a map's "paint": "gear" pieces.
const GEAR_PAINT := Color(1.0, 0.85, 0.14)  ## the set pieces' marking yellow (owner: the amber read orange)


static func paint_gear(m: ShaderMaterial) -> void:
	m.set_shader_parameter("tint", GEAR_PAINT)
	m.set_shader_parameter("saturation", 1.0)
	m.set_shader_parameter("self_glow", 0.35)


## Turn a world_surface material into its abyss variant (shaders/world_surface_abyss.gdshader).
static func abyss(sm: ShaderMaterial, a: Array) -> void:
	var keep := {}
	for u in sm.shader.get_shader_uniform_list():
		keep[u["name"]] = sm.get_shader_parameter(u["name"])
	sm.shader = preload("res://shaders/world_surface_abyss.gdshader")  # (a new shader drops the old values)
	for k in keep:
		if keep[k] != null:
			sm.set_shader_parameter(k, keep[k])
	sm.set_shader_parameter("abyss_top", float(a[0]))
	sm.set_shader_parameter("abyss_depth", float(a[1]))


func city_palette() -> void:
	if dim >= 0:
		return
	# (one material per distinct kind / size / tone, not one per piece: a city's 900 extrudes
	# share a handful; perf 2026-11-20)
	var made := {}
	for b in _bodies:
		var half := Vector3.ZERO
		if b is CSGBox3D:
			half = (b as CSGBox3D).size * 0.5
		var nm := String(b.name)
		if nm.begins_with("fac_"):
			# A building facade with lit windows (the race's city, scripts/procgen/course_gen.gd).
			(b as GeometryInstance3D).material_override = _facade_mat()
			continue
		var kind := "tiles" if nm.begins_with("sub_") else "ballast" if nm.begins_with("bal_") else "steel" if (nm.begins_with("tunnel") or nm.begins_with("hall_wall")) else "concrete"
		var painted := b.has_meta("paint")
		var key := "%s|%s|%s|%s" % [kind, half, b.get_meta("tone", -1.0), painted]
		if made.has(key):
			(b as GeometryInstance3D).material_override = made[key]
			continue
		var sm := surface_material(kind, half)
		if painted:
			paint_gear(sm)
		made[key] = sm
		# A map's concrete dressing (map "concrete", piece "tone"): each building its own value,
		# precast panel joints on the walls.
		if b.has_meta("tone"):
			sm.set_shader_parameter("tone", float(b.get_meta("tone")))
		var lv := get_parent()
		if kind == "concrete" and lv and lv.has_meta("concrete"):
			var cc: Dictionary = lv.get_meta("concrete")
			sm.set_shader_parameter("panels", float(cc.get("panels", 0.0)))
			if cc.get("panel_size") is Array:
				sm.set_shader_parameter("panel_size", Vector2(float(cc["panel_size"][0]), float(cc["panel_size"][1])))
			MapBuilder._apply_concrete_overrides(sm, cc)
			if cc.get("abyss") is Array:  # [fog floor y, depth to black]: the black foggy abyss under the city
				abyss(sm, cc["abyss"])
		(b as GeometryInstance3D).material_override = sm


## Lane licence stencil (design system 7.6): "DRIFT LANE" in Inter 800, band colour, laid on
## the top of a walkable band platform (or the inner face of a band wall), with its code under it
## in mono. Unshaded and saturated, so the grade's keep-loud rule leaves it at full value.
func _add_stencil(box: CSGBox3D) -> void:
	var sz := box.size
	var band_name := String(Tuning.bands()[dim]["name"]).to_upper()
	var code := "L%d · %s–%s m/s" % [dim + 1, _num(Tuning.band_min(dim)), _num(Tuning.band_max(dim))]
	var holder := Node3D.new()
	if sz.x >= 3.0 and sz.z >= 5.0 and sz.y <= 2.0:
		holder.position = Vector3(0, sz.y * 0.5 + 0.03, 0)
		holder.rotation_degrees = Vector3(-90, 0, 0)  # flat, reading as you run toward -z
		_stencil_text(holder, band_name + " LANE", code, minf(sz.x * 0.8, 7.0))
	elif sz.y >= 4.0 and sz.z >= 6.0 and sz.x <= 1.5:
		holder.position = Vector3(-sz.x * 0.5 - 0.03, 0.6, 0)
		holder.rotation_degrees = Vector3(0, -90, 0)  # on the face toward -x
		_stencil_text(holder, band_name, code, minf(sz.z * 0.6, 8.0))
	else:
		holder.free()
		return
	box.add_child(holder)
	_stencils.append(holder)


func _init_sym_mats() -> void:
	if _sym_solid != null:
		return
	_sym_solid = ShaderMaterial.new()
	_sym_solid.shader = preload("res://shaders/band_symbol.gdshader")
	_sym_solid.set_shader_parameter("tint", Tuning.band_color(dim))
	_sym_solid.set_shader_parameter("band_id", dim)
	_sym_solid.set_shader_parameter("alpha", 1.0)
	_sym_ghost = _sym_solid.duplicate()
	_sym_ghost.set_shader_parameter("alpha", 0.38)
	_sym_ghost.render_priority = dim + 4


## A tall band wall gets its band's symbol, big, on both faces (owner: shift walls must read as
## shift walls, with the symbol). Works for walls running either way.
func _add_symbols(box: CSGBox3D) -> void:
	var sz := box.size
	var thin_x := sz.x <= 1.5 and sz.z >= 2.5
	var thin_z := sz.z <= 1.5 and sz.x >= 2.5
	if sz.y < 2.5 or not (thin_x or thin_z):
		return
	_init_sym_mats()
	var long := sz.z if thin_x else sz.x
	var g := minf(minf(sz.y, long) * 0.62, 3.2)
	for sd in [-1.0, 1.0]:
		var q := MeshInstance3D.new()
		var qm := QuadMesh.new()
		qm.size = Vector2(g, g)
		q.mesh = qm
		q.material_override = _sym_solid
		q.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if thin_x:
			q.position = Vector3(sd * (sz.x * 0.5 + 0.03), 0, 0)
			q.rotation_degrees = Vector3(0, 90.0 * sd, 0)
		else:
			q.position = Vector3(0, 0, sd * (sz.z * 0.5 + 0.03))
			q.rotation_degrees = Vector3(0, 0.0 if sd > 0 else 180.0, 0)
		box.add_child(q)
		_symbols.append(q)


static func _num(v: float) -> String:
	return str(snappedf(v, 0.1)).trim_suffix(".0")


func _stencil_text(holder: Node3D, title: String, code: String, width: float) -> void:
	var big := Label3D.new()
	big.text = title
	big.font = Fonts.ui(800)
	big.font_size = 128
	big.outline_size = 0
	big.modulate = Tuning.band_color(dim)
	big.shaded = false
	big.double_sided = false
	# Fit the width: Inter 800 caps run about 0.68 em per character.
	big.pixel_size = width / (title.length() * 0.68 * 128.0)
	holder.add_child(big)
	var small := Label3D.new()
	small.text = code
	small.font = Fonts.mono(500)
	small.font_size = 64
	small.outline_size = 0
	small.modulate = Color(0.902, 0.894, 0.871, 0.6)
	small.shaded = false
	small.pixel_size = big.pixel_size * 0.9
	small.position = Vector3(0, -big.pixel_size * 128.0 * 0.85, 0)
	holder.add_child(small)


## A gear-only building's windows (map_builder): their own material in this gear, a faint ghost
## of the gear's colour in the others, so the building reads whole either way.
var _windows: Array = []   ## [MeshInstance3D, its own material]
var _win_ghost: StandardMaterial3D


func _collect(n: Node) -> void:
	for c in n.get_children():
		if c.has_meta("dl_windows"):
			var wm := c as MeshInstance3D
			_windows.append([wm, wm.material_override])
			continue
		if c.has_meta("dl_symbols"):
			_symbols.append(c as MeshInstance3D)
			continue
		if c.has_meta("dl_collision_only"):
			# Colliding band block whose visual is drawn by the batched MultiMesh: keep its CSG
			# collider untouched and hidden so physics stays bit-identical and shifts never touch it.
			var csg := c as CSGShape3D
			if csg:
				csg.use_collision = true
				csg.collision_layer = Dims.COMMON_LAYER_BIT if dim < 0 else Dims.layer_bit(dim)
				csg.collision_mask = 0
				csg.layers = HIDDEN_RENDER_LAYER
				csg.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			continue
		if c is CSGShape3D or c is MeshInstance3D or c is MultiMeshInstance3D:
			_bodies.append(c)
		# A CSG combiner (route 2's rock, tunnels carved out of it) is one body: its children
		# are its operands, not separate pieces.
		if not (c is CSGCombiner3D):
			_collect(c)


func _setup_body(b: Node3D) -> void:
	var layer := Dims.COMMON_LAYER_BIT if dim < 0 else Dims.layer_bit(dim)
	if b is CSGShape3D:
		b.use_collision = not b.has_meta("no_collide")  # (a gear tower's dressing: drawn only)
		b.collision_layer = layer
		b.collision_mask = 0
		b.material_override = _solid
	elif b is MeshInstance3D or b is MultiMeshInstance3D:
		(b as GeometryInstance3D).material_override = _solid
		for c in b.get_children():
			if c is StaticBody3D:
				c.collision_layer = layer
				c.collision_mask = 0


## Performance: the Compatibility renderer compiles a material's shader the first time it's drawn,
## which hitched the first shift into each band. Draw every band piece once as real (licence paint)
## and once as a ghost while the level loads (behind the title), then settle to the real state.
func _warm_up() -> void:
	for st in ["solid", "ghost"]:
		for b in _bodies:
			if b is CSGShape3D or b is MeshInstance3D or b is MultiMeshInstance3D:
				(b as VisualInstance3D).layers = 1
				(b as GeometryInstance3D).material_override = _paint.get(b, _solid) if st == "solid" else _ghost_for(b)
		await get_tree().process_frame
		await get_tree().process_frame
	_state = ""
	_refresh()


func _refresh() -> void:
	if dim < 0:
		return
	var cur := Dims.dim()
	var st := "solid" if dim == cur else ("ghost" if dim > cur else "below")
	if st == _state:
		return
	_state = st
	if not _windows.is_empty():
		if _win_ghost == null:
			# lit and translucent, so the window frames keep their 3D form in the ghost (owner: "u
			# added windows but not the 3d details"); a little of the gear's colour glows through
			_win_ghost = StandardMaterial3D.new()
			_win_ghost.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			_win_ghost.cull_mode = BaseMaterial3D.CULL_BACK
			_win_ghost.albedo_color = Color(Tuning.band_color(dim).lightened(0.1), 0.42)
			_win_ghost.roughness = 0.6
			_win_ghost.emission_enabled = true
			_win_ghost.emission = Tuning.band_color(dim)
			_win_ghost.emission_energy_multiplier = 0.25
			_win_ghost.rim_enabled = true
			_win_ghost.rim = 0.6
		for w in _windows:
			# (out of its gear, the window frames draw as the building's ghost does: edge skeletons,
			# owner: "the detail blocks should be in the outline skeletons")
			(w[0] as MeshInstance3D).material_override = w[1] if st == "solid" else _ghost
			(w[0] as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var is_solid := st == "solid"
	for sn in _stencils:
		sn.visible = is_solid
	var sym_mat := _sym_solid if is_solid else _sym_ghost
	for sy in _symbols:
		sy.material_override = sym_mat
	var shd := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if is_solid else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for b in _bodies:
		# Hide via render layer, not .visible: hiding a CSG node can drop its collision.
		(b as VisualInstance3D).layers = HIDDEN_RENDER_LAYER if st == "hidden" else 1
		var mat: Material = (_paint.get(b, _solid) if is_solid else _ghost_for(b))
		if b is CSGShape3D or b is MeshInstance3D or b is MultiMeshInstance3D:
			var gi := b as GeometryInstance3D
			gi.material_override = mat
			gi.cast_shadow = shd


func _ghost_for(b: Node) -> ShaderMaterial:
	if b is MultiMeshInstance3D:
		return _ghost_inst_cyl if b.get_meta("dl_inst", "box") == "cyl" else _ghost_inst_box
	return _ghost if b is CSGBox3D else _ghost_shape


func _process(_dt: float) -> void:
	if _state != "ghost" and _state != "below":
		return
	var cur := Dims.dim()
	var gap := absi(dim - cur)  # 1 = neighbour, 2-3 = further away
	var near := gap == 1
	var bl := Dims.bleed() if (_state == "ghost" and near) else -1.0
	if cur == _last_proc_dim and _state == _last_proc_state and is_equal_approx(bl, _last_proc_bleed):
		return
	_last_proc_dim = cur
	_last_proc_state = _state
	_last_proc_bleed = bl
	if _state == "ghost":
		var ea := 0.75 if near else 0.4
		var fl := GHOST_FULL * 0.5 * bl if near else 0.0
		var ga := 0.32 if near else 0.18
		for g in _ghost_mats:
			g.set_shader_parameter("edge_alpha", ea)
			g.set_shader_parameter("fill", fl)
			g.set_shader_parameter("dashed", 0.0)
			g.set_shader_parameter("glyph_alpha", ga)
	else:
		var ea := 0.6 if near else 0.32
		var ga := 0.32 if near else 0.18
		for g in _ghost_mats:
			g.set_shader_parameter("edge_alpha", ea)
			g.set_shader_parameter("fill", 0.0)
			g.set_shader_parameter("dashed", 1.0)
			g.set_shader_parameter("glyph_alpha", ga)


func _on_dims_shifted(_d: int, _p: int, _e: int) -> void:
	_refresh()


func _on_dims_reset(_d: int) -> void:
	_refresh()
