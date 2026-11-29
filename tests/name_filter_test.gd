extends SceneTree
## NameFilter against the same names as the server's (server/leaderboard/lib/names.js):
##   godot --headless --path . -s res://tests/name_filter_test.gd
func _init() -> void:
	var bad := ["fuck", "FuCk", "f.u.c.k", "fuuuuck", "xXfuckXx", "sh1t", "N1gger", "BigDick", "dick", "ass", "a$$", "rape", "Hitler88", "k k k", "nazi", "sexy", "Cock", "pedo", "b1tch", "c u n t", "fück"]
	var good := ["Sprite", "Kestrel", "blue", "adi", "Bob", "Kai", "class", "title", "grape", "torpedo", "Assassin", "Dickens", "Peacock", "Scunthorpe", "Nigeria", "spicy", "raccoon", "crisis", "lolipop", "canal", "Manuscript", "hello", "cucumber", "Courier", "Longername_twelve", "Shiitake", "Matsushita", "Penistone", "Sussex", "Analyst", "Therapist", "Cockburn", "Hancock", "Mo", "Wren", "Tess", "Q", "Zed", "Ana", "Rin", "Juno", "Abhi", "Kyshawn", "Japan", "skunk", "basement", "Butterscotch"]
	var fail := 0
	for n in bad:
		if not NameFilter.blocked(n):
			print("MISSED ", n)
			fail += 1
	for n in good:
		if NameFilter.blocked(n):
			print("FALSE ", n)
			fail += 1
	print("NAMEFILTER fail=%d shown=%s %s" % [fail, NameFilter.shown("fuck#ab12"), NameFilter.shown("Sprite#zz11")])
	quit(1 if fail else 0)
