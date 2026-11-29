shader_type spatial;
render_mode unshaded, cull_disabled, blend_mix, depth_draw_never;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Graphic paint on the world (docs/DESIGN_SYSTEM.md 7.6; owner: the Marathon look, "not washed
// out"): flat fields of colour that carry information, no lettering. A band colour (full value, so
// the grade keeps it loud) or bone, as a solid field, a 45-degree hatch, chevrons pointing along
// +x, or a band's symbol. Two-tone (with ink) for hazard edges.

#include "res://shaders/band_glyph.gdshaderinc"

uniform vec4 color : source_color = vec4(0.902, 0.894, 0.871, 1.0);
uniform vec4 color_b : source_color = vec4(0.02, 0.02, 0.024, 0.0);   // the second tone (alpha 0: none)
uniform int pattern = 0;      // 0 solid, 1 hatch, 2 chevrons, 3 symbol
uniform vec2 size = vec2(4.0, 1.0);   // metres
uniform float pitch = 0.6;    // metres between stripes / chevrons
uniform int band_id = 0;
uniform float alpha = 1.0;
uniform bool flip = false;    // chevrons point -x instead

void fragment() {
	vec2 p = UV * size;
	if (flip) {
		p.x = size.x - p.x;
	}
	float on = 1.0;
	if (pattern == 1) {
		on = step(0.5, fract((p.x + p.y) / pitch));
	} else if (pattern == 2) {
		float u = (p.x + abs(p.y - size.y * 0.5) * 1.1) / pitch;
		on = step(0.55, fract(u));
	} else if (pattern == 3) {
		vec2 q = (UV - 0.5) * vec2(1.0, -1.0) * (size / min(size.x, size.y));
		on = band_glyph(q * 1.15, band_id);
	}
	vec4 c = mix(BZ_IN4(color_b), BZ_IN4(color), on);
	if (c.a < 0.01) {
		discard;
	}
	ALBEDO = c.rgb;
	ALPHA = c.a * alpha;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
