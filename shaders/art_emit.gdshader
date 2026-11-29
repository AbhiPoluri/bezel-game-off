shader_type spatial;
render_mode unshaded, fog_disabled, cull_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Art-kit light sources (docs/ART_HOOK.md): neon tubes, bulbs, lamp glass. Vertex COLOR is the
// light's colour; it glows past the environment's glow threshold, fogged like everything else.
global uniform vec4 dl_fog;
uniform float energy = 3.0;
uniform float haze_gain = 1.75;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float d = length(wpos - CAMERA_POSITION_WORLD);
	float f = clamp(1.0 - exp(-d * dl_fog.a * 0.6), 0.0, 1.0);
	vec3 c = COLOR.rgb * energy;
	ALBEDO = mix(c, dl_fog.rgb * haze_gain, f);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
