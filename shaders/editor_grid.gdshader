shader_type spatial;
// The map editor's ground grid at the work height: fine lines every cell, strong every 10.
render_mode unshaded, cull_disabled, depth_draw_never, blend_mix;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform float cell = 1.0;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float lines(vec2 p, float size) {
	vec2 g = abs(fract(p / size - 0.5) - 0.5) / fwidth(p / size);
	return 1.0 - min(min(g.x, g.y), 1.0);
}

void fragment() {
	float fine = lines(wpos.xz, cell);
	float major = lines(wpos.xz, cell * 10.0);
	float fade = 1.0 - smoothstep(60.0, 180.0, length(wpos.xz - CAMERA_POSITION_WORLD.xz));
	ALBEDO = mix(vec3(0.5, 0.55, 0.62), vec3(0.75, 0.8, 0.9), major);
	ALPHA = max(fine * 0.18, major * 0.45) * fade;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
