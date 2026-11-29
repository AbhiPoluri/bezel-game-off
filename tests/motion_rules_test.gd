extends "res://tests/motion_test.gd"
## The same movement metrics on the rules model (tag rules-v1), against its own spec, so the
## A/B toggle (F2) keeps both models honest.


func _init() -> void:
	model = "rules"
	spec_path = "res://tests/motion_spec_rules.json"
	suite = "motion_rules"
