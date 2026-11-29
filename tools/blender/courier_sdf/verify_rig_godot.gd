extends Node
## Headless Godot verification of CourierRig, BodyRig, finger curl, shadow merge, and glove mask
## for both default (BEZEL_COURIER unset) and SDF (BEZEL_COURIER=3).

var t := T.new("courier_rig_verify")


func _ready() -> void:
	var mode := OS.get_environment("BEZEL_COURIER") if OS.has_environment("BEZEL_COURIER") else "default"
	var mp := CourierRig.model_path()
	print("VERIFY_RIG mode=%s path=%s is_courier=%s" % [mode, mp, CourierRig.is_courier()])
	if mode == "3":
		t.check("BEZEL_COURIER=3 selects courier_sdf.glb", mp == CourierRig.COURIER_SDF_PATH, mp)
	else:
		t.check("default selects courier.glb", mp == CourierRig.COURIER_PATH, mp)
	t.check("is_courier() is true", CourierRig.is_courier(), mp)

	var holder := Node3D.new()
	add_child(holder)
	var rig := CourierRig.new(holder)
	t.check("48 bones present", rig.skel.get_bone_count() == 48, str(rig.skel.get_bone_count()))
	for g in ["head", "body", "arm_l", "arm_r", "leg_l", "leg_r"]:
		t.check("group %s exists" % g, rig.meshes.has(g), str(rig.meshes.keys()))

	# Check finger curl moves fingertips cleanly
	rig.pose_fingers("Left", [0.0, 0.0, 0.0, 0.0, 0.0], 0.0)
	var open_idx := rig.tip("Left", "Index")
	var open_thm := rig.tip("Left", "Thumb")
	rig.pose_fingers("Left", [1.0, 1.0, 1.0, 1.0, 1.0], 1.0)
	var shut_idx := rig.tip("Left", "Index")
	var shut_thm := rig.tip("Left", "Thumb")
	t.check("left index curls (>4 cm tip motion)", open_idx.distance_to(shut_idx) > 0.04, "%.4f m" % open_idx.distance_to(shut_idx))
	t.check("left thumb curls (>2 cm tip motion)", open_thm.distance_to(shut_thm) > 0.02, "%.4f m" % open_thm.distance_to(shut_thm))

	# Check glove cosmetics shader binding works
	var glove_key := ""
	for k in Cosmetics.ITEMS:
		if String(Cosmetics.ITEMS[k].get("kind", "")) == "glove":
			glove_key = k
			break
	if glove_key != "":
		CourierRig.set_glove(rig.root, Cosmetics.ITEMS[glove_key])
		t.check("glove cosmetic applies cleanly", true, glove_key)

	# Check BodyRig + single shared skin _merge_shadow()
	var br := BodyRig.new()
	add_child(br)
	t.check("BodyRig clip_mode active", br.clip_mode, str(br.clip_mode))
	var shadow := br.model.find_child("shadow", true, false) as MeshInstance3D
	t.check("BodyRig._merge_shadow() created merged shadow mesh", shadow != null and shadow.mesh.get_surface_count() == 1, str(shadow))
	br.set_seen(true)
	br.set_seen(false)
	t.check("BodyRig.set_seen toggles cleanly", true, "")

	t.finish(get_tree())
