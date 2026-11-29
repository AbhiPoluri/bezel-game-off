class_name Fonts
extends RefCounted
## The design system's type (docs/DESIGN_SYSTEM.md §3): Inter for everything read in motion,
## Martian Mono for Wren's channel and tiny codes, Doto for the PC-417 plate and depot boards.
## All SIL OFL 1.1 (assets/fonts/*/OFL.txt). Variations are cached per weight.

const INTER := preload("res://assets/fonts/inter/Inter.ttf")
const MONO := preload("res://assets/fonts/martianmono/MartianMono.ttf")
const DOT := preload("res://assets/fonts/doto/Doto.ttf")

static var _cache := {}


static func _var(base: FontFile, key: String, axes: Dictionary) -> FontVariation:
	if _cache.has(key):
		return _cache[key]
	var fv := FontVariation.new()
	fv.base_font = base
	var tags := {}
	for k in axes:
		tags[TextServerManager.get_primary_interface().name_to_tag(k)] = axes[k]
	fv.variation_opentype = tags
	_cache[key] = fv
	return fv


## Inter at a weight: 300 light, 400, 500, 600, 700, 800 black.
static func ui(weight := 400) -> FontVariation:
	return _var(INTER, "ui%d" % weight, {"wght": weight})


## Martian Mono, slightly condensed: Wren and codes only.
static func mono(weight := 400) -> FontVariation:
	return _var(MONO, "mono%d" % weight, {"wdth": 87, "wght": weight})


## Doto with square dots: the unit plate and depot boards only.
static func dot(weight := 800) -> FontVariation:
	return _var(DOT, "dot%d" % weight, {"ROND": 0, "wght": weight})
