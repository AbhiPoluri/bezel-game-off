extends Node
## Art hook guard (docs/ART_HOOK.md): a map with "art" must collide exactly like the same map
## without it. Builds both, lists every collision shape (world transform, type, size) on every
## physics body and CSG solid, and compares the sorted lists.
##   godot --headless --path . res://tests/art_collision_check.tscn -- --a=city_8148_gear --b=city_8148_noir
## Prints ARTCOLL OK / ARTCOLL DIFF and exits 0 / 1.


func _ready() -> void:
	var a := "city_8148_gear"
	var b := "city_8148_noir"
	for s in OS.get_cmdline_user_args():
		if s.begins_with("--a="):
			a = s.substr(4)
		elif s.begins_with("--b="):
			b = s.substr(4)
	var la := _shapes(a)
	var lb := _shapes(b)
	var sa := {}
	for k in la:
		sa[k] = int(sa.get(k, 0)) + 1
	var diff := 0
	for k in lb:
		if int(sa.get(k, 0)) > 0:
			sa[k] = int(sa[k]) - 1
		else:
			diff += 1
			if diff <= 8:
				print("  only in %s: %s" % [b, k])
	var left := 0
	for k in sa:
		if int(sa[k]) > 0:
			left += int(sa[k])
			if left <= 8:
				print("  only in %s: %s" % [a, k])
	print("ARTCOLL %s  %s %d shapes, %s %d shapes, %d only in b, %d only in a" % ["OK" if diff == 0 and left == 0 else "DIFF", a, la.size(), b, lb.size(), diff, left])
	get_tree().quit(0 if diff == 0 and left == 0 else 1)


func _shapes(map_name: String) -> Array:
	var m = JSON.parse_string(FileAccess.get_file_as_string("res://data/maps/%s.json" % map_name))
	var lv := MapBuilder.build(m)
	var out := []
	_walk(lv, Transform3D.IDENTITY, out)
	lv.free()
	return out


func _walk(n: Node, xf: Transform3D, out: Array) -> void:
	var t := xf
	if n is Node3D:
		t = xf * (n as Node3D).transform
	if n is CollisionShape3D and (n as CollisionShape3D).shape:
		var sh := (n as CollisionShape3D).shape
		var sz := ""
		if sh is BoxShape3D:
			sz = str((sh as BoxShape3D).size.snappedf(0.001))
		elif sh is CylinderShape3D:
			sz = "r%.3f h%.3f" % [(sh as CylinderShape3D).radius, (sh as CylinderShape3D).height]
		else:
			sz = sh.get_class()
		out.append("%s %s %s %s" % [sh.get_class(), sz, str(t.origin.snappedf(0.001)), str(t.basis.get_euler().snappedf(0.001))])
	elif n is CollisionObject3D:
		var co := n as CollisionObject3D
		for oid in co.get_shape_owners():
			if co.shape_owner_get_owner(oid) != co:
				continue
			var ot := t * co.shape_owner_get_transform(oid)
			for si in co.shape_owner_get_shape_count(oid):
				var sh := co.shape_owner_get_shape(oid, si)
				var sz := ""
				if sh is BoxShape3D:
					sz = str((sh as BoxShape3D).size.snappedf(0.001))
				elif sh is CylinderShape3D:
					sz = "r%.3f h%.3f" % [(sh as CylinderShape3D).radius, (sh as CylinderShape3D).height]
				else:
					sz = sh.get_class()
				out.append("%s %s %s %s" % [sh.get_class(), sz, str(ot.origin.snappedf(0.001)), str(ot.basis.get_euler().snappedf(0.001))])
	elif n is CSGShape3D and (n.get_parent() == null or not (n.get_parent() is CSGShape3D)):
		# a CSG root collides as its own mesh (the layer turns use_collision on): its kind, place, size
		var sz := ""
		if n is CSGBox3D:
			sz = str((n as CSGBox3D).size.snappedf(0.001))
		out.append("CSG %s %s %s %s %d" % [n.get_class(), sz, str(t.origin.snappedf(0.001)), str(t.basis.get_euler().snappedf(0.001)), n.get_child_count()])
	for c in n.get_children():
		_walk(c, t, out)
