shader_type spatial;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Solid world surface with a world-space triplanar grid. The grid is there to sell speed:
// lines streaming past are how a first-person player reads how fast they're going.

uniform vec4 base_color : source_color = vec4(0.78, 0.8, 0.82, 1.0);
uniform vec4 line_color : source_color = vec4(0.2, 0.22, 0.25, 1.0);
uniform float cell = 1.0;
uniform float major_every = 4.0;
uniform float emission_strength = 0.0;

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float grid(vec2 p, float size, float width) {
	vec2 g = p / size;
	vec2 d = abs(fract(g - 0.5) - 0.5) / fwidth(g);
	return 1.0 - clamp(min(d.x, d.y) - width, 0.0, 1.0);
}

void fragment() {
	vec3 n = abs(wnrm);
	vec2 uv = n.y > max(n.x, n.z) ? wpos.xz : (n.x > n.z ? wpos.zy : wpos.xy);
	float minor = grid(uv, cell, 0.2) * 0.45;
	float major = grid(uv, cell * major_every, 0.6);
	float l = max(minor, major);
	vec3 c = mix(BZ_IN4(base_color).rgb, BZ_IN4(line_color).rgb, l);
	ALBEDO = c;
	ROUGHNESS = 0.85;
	EMISSION = BZ_IN4(base_color).rgb * emission_strength + BZ_IN4(line_color).rgb * l * emission_strength * 2.0;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
