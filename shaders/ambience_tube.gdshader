shader_type spatial;
render_mode unshaded, cull_back, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A fluorescent tube (scripts/world/ambience.gd): a bright cool phosphor body, a hotter line down
// the side facing you, and the darker ends a real tube gets near its electrodes. level: a failing
// tube's flicker.
uniform vec4 color : source_color = vec4(0.72, 0.9, 1.0, 1.0);
uniform float level = 1.0;

void fragment() {
	float v = UV.y;   // along the tube
	float ends = smoothstep(0.0, 0.035, v) * smoothstep(1.0, 0.965, v);
	float scorch = 1.0 - 0.55 * (1.0 - smoothstep(0.035, 0.06, v)) - 0.55 * (1.0 - smoothstep(0.035, 0.06, 1.0 - v));
	float face = pow(clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0), 0.6);
	vec3 c = mix(BZ_IN4(color).rgb, vec3(1.0), 0.55) * (2.2 + 1.6 * face);
	ALBEDO = mix(vec3(0.25, 0.26, 0.27), c * level, ends) * scorch;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
