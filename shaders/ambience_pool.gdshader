shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A floodlight's pool on a wall (scripts/world/ambience.gd): a soft wash spreading down from the
// fixture (UV.y = 0 at the fixture), brightest just under it, widening and fading with distance.

uniform vec4 color : source_color = vec4(1.0, 0.86, 0.66, 1.0);
uniform float strength = 0.5;

void fragment() {
	float d = UV.y;
	float w = abs(UV.x - 0.5) * 2.0 / mix(0.25, 1.0, d);
	float a = (1.0 - smoothstep(0.0, 1.0, d)) * (1.0 - smoothstep(0.55, 1.0, w)) * smoothstep(0.0, 0.06, d);
	ALBEDO = BZ_IN4(color).rgb * a * strength * smoothstep(1.0, 6.0, -VERTEX.z);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
