shader_type spatial;
render_mode unshaded, blend_mix, cull_back, depth_draw_never;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A band wall's symbol (owner, 2026-11-14: "associate each with a symbol"; set B): one big glyph
// in a square frame on each face of a tall band wall, so a wall reads as a shift wall and says
// which gear it belongs to. Full and glowing when the wall is solid in your gear, faint when it's
// a ghost (you'll pass through it).

#include "res://shaders/band_glyph.gdshaderinc"

uniform vec4 tint : source_color = vec4(0.494, 0.91, 0.863, 1.0);
uniform int band_id = 0;
uniform float alpha = 1.0;

void fragment() {
	vec2 p = vec2(UV.x - 0.5, 0.5 - UV.y);
	float g = band_glyph(p * 1.55, band_id);
	float d = max(abs(p.x), abs(p.y));
	float frame = step(0.44, d) * step(d, 0.48);
	float a = max(g, frame);
	ALBEDO = BZ_IN4(tint).rgb * 1.4;
	ALPHA = a * alpha;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
