extends SceneTree
## Writes the mannequin's skeleton (names, parents, rest transforms) for tools/mb_bake/rig.py.
##   godot --headless --path . -s res://tools/mb_bake/dump_mannequin.gd
func _init():
	var m = (load("res://assets/characters/mannequin.glb") as PackedScene).instantiate()
	var sk: Skeleton3D = m.find_children("*", "Skeleton3D", true, false)[0]
	var out := []
	for i in sk.get_bone_count():
		var r := sk.get_bone_rest(i)
		var g := sk.get_bone_global_rest(i)
		out.append({"name": sk.get_bone_name(i), "parent": sk.get_bone_parent(i),
			"rest_pos": [r.origin.x, r.origin.y, r.origin.z],
			"rest_q": [r.basis.get_rotation_quaternion().x, r.basis.get_rotation_quaternion().y, r.basis.get_rotation_quaternion().z, r.basis.get_rotation_quaternion().w],
			"rest_scale": [r.basis.get_scale().x, r.basis.get_scale().y, r.basis.get_scale().z],
			"g_pos": [g.origin.x, g.origin.y, g.origin.z],
			"g_q": [g.basis.get_rotation_quaternion().x, g.basis.get_rotation_quaternion().y, g.basis.get_rotation_quaternion().z, g.basis.get_rotation_quaternion().w]})
	var f := FileAccess.open("res://tools/mb_bake/mannequin_skel.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(out))
	f.close()
	quit()
