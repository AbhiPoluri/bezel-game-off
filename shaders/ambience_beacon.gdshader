shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A red aviation beacon on a crown (scripts/world/ambience.gd): a slow blink, on long enough to
// bloom, mostly dark.
uniform float phase = 0.0;

void fragment() {
	float t = fract(TIME * 0.45 + phase);
	float on = smoothstep(0.0, 0.05, t) * (1.0 - smoothstep(0.22, 0.34, t));
	ALBEDO = vec3(1.0, 0.08, 0.05) * (0.15 + on * 5.0);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
