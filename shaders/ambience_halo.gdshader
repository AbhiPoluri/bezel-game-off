shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, shadows_disabled, fog_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A lamp's glow in the haze (scripts/world/ambience.gd): a soft round halo facing the eye, bright
// at the core, falling off fast, a touch of a wider veil; dimmer close up so it never fills the view.
uniform vec4 color : source_color = vec4(1.0, 0.8, 0.55, 1.0);
uniform float strength = 0.9;

void vertex() {
	MODELVIEW_MATRIX = VIEW_MATRIX * mat4(INV_VIEW_MATRIX[0], INV_VIEW_MATRIX[1], INV_VIEW_MATRIX[2], MODEL_MATRIX[3]);
}

void fragment() {
	float r = length(UV * 2.0 - 1.0);
	float core = exp(-r * r * 18.0);
	float veil = exp(-r * r * 3.5) * 0.25;
	float a = (core + veil) * (1.0 - smoothstep(0.85, 1.0, r)) * smoothstep(0.8, 5.0, -VERTEX.z);
	ALBEDO = BZ_IN4(color).rgb * a * strength;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
