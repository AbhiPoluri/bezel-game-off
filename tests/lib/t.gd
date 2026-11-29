class_name T
extends RefCounted
## Tiny test reporter. The runner only passes a test that prints "RAN <n> CHECKS, 0 FAILED"
## with n > 0, so a test that fails to load or crashes can't pass by printing nothing.

var name := ""
var ran := 0
var failed := 0


func _init(test_name: String) -> void:
	name = test_name


func check(label: String, ok: bool, detail := "") -> bool:
	ran += 1
	if ok:
		print("  PASS ", label, ("  " + detail) if detail != "" else "")
	else:
		failed += 1
		print("  FAIL ", label, ("  " + detail) if detail != "" else "")
	return ok


func in_range(label: String, value: float, lo: float, hi: float, unit := "") -> bool:
	return check(label, value >= lo and value <= hi, "%.3f%s (want %.3f..%.3f)" % [value, unit, lo, hi])


func finish(tree: SceneTree) -> void:
	print("RAN %d CHECKS, %d FAILED  [%s]" % [ran, failed, name])
	tree.quit(1 if failed > 0 or ran == 0 else 0)
