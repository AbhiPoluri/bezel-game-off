shader_type spatial;
// Standing water in the sublevel (route 2's flooded bore): dark, still-ish, catching the lamps.
// A slow ripple in the normal, a fresnel sheen so you read the surface at a glance, a little
// murk. Cheap: no screen reads, no reflections (the Compatibility renderer).
render_mode blend_mix, cull_back, depth_draw_opaque, specular_schlick_ggx;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform vec3 deep : source_color = vec3(0.03, 0.06, 0.07);
uniform vec3 sheen : source_color = vec3(0.35, 0.5, 0.55);
uniform float ripple = 0.35;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float waves(vec2 p, float t) {
	return sin(p.x * 1.7 + t * 0.9) * 0.5 + sin(p.y * 2.3 - t * 0.7) * 0.35 + sin((p.x + p.y) * 3.1 + t * 1.3) * 0.15;
}

void fragment() {
	float t = TIME;
	vec2 p = wpos.xz;
	float e = 0.15;
	float h = waves(p, t);
	vec3 n = normalize(vec3(waves(p + vec2(e, 0.0), t) - h, 1.0 / ripple, waves(p + vec2(0.0, e), t) - h));
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	float fres = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	ALBEDO = mix(BZ_IN3(deep), BZ_IN3(sheen), fres * 0.6);
	ROUGHNESS = 0.06;
	METALLIC = 0.2;
	SPECULAR = 0.9;
	EMISSION = BZ_IN3(sheen) * fres * 0.08;
	ALPHA = 0.88;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
