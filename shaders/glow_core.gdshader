shader_type spatial;
render_mode unshaded, blend_add, cull_back, depth_draw_never, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A big light source seen through haze: a hot core and a wide soft halo (a sphere, brightest
// where it faces you).
uniform vec4 color : source_color = vec4(0.85, 1.0, 0.4, 1.0);
uniform float energy = 2.5;

void fragment() {
	float f = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	ALBEDO = BZ_IN4(color).rgb * (pow(f, 6.0) * energy + pow(f, 1.5) * 0.25);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
