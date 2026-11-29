// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Shared bits of the synthwave shaders (shaders/synth/*): hashes, value noise, the sky gradient
// (for fake reflections) and the neon colour field (a top-down bake of where the neon is, by
// tools/blender/art_synth/build_city.py) that metal and wet surfaces pick their glow up from.
// Everything is a fixed handful of samples: no per-pixel loops (web build, gl_compatibility).

float s_hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float s_hash3(vec3 p) {
	return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453);
}

float s_noise(vec2 x) {
	vec2 i = floor(x);
	vec2 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(s_hash(i), s_hash(i + vec2(1.0, 0.0)), f.x), mix(s_hash(i + vec2(0.0, 1.0)), s_hash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float s_fbm2(vec2 x) {
	return s_noise(x) * 0.65 + s_noise(x * 2.7 + 13.1) * 0.35;
}

// The sky as the reflections see it: horizon magenta -> violet -> indigo, the sun's glow.
vec3 s_sky(vec3 d, vec3 sun_dir) {
	vec3 hor = vec3(0.55, 0.06, 0.2);
	vec3 mid = vec3(0.04, 0.008, 0.09);
	vec3 top = vec3(0.004, 0.002, 0.018);
	vec3 c = mix(hor, mid, smoothstep(-0.02, 0.22, d.y));
	c = mix(c, top, smoothstep(0.22, 0.75, d.y));
	c = mix(c, hor * 0.4, smoothstep(0.0, -0.2, d.y));
	float s = max(dot(d, normalize(sun_dir)), 0.0);
	c += vec3(1.0, 0.45, 0.35) * pow(s, 24.0) * 1.5 + vec3(1.0, 0.2, 0.5) * pow(s, 4.0) * 0.25;
	return c;
}

// Neon colour field: rgb = the neon's light around this spot (premultiplied), a = its height
// (field_y.x + a * field_y.y); it falls off with height difference.
vec3 s_neon_field(sampler2D field, vec4 rect, vec2 field_y, vec3 wp) {
	vec2 uv = (wp.xz - rect.xy) / rect.zw;
	vec4 f = texture(field, uv);
	float h = field_y.x + f.a * field_y.y;
	float att = exp(-abs(wp.y - h) * 0.09);
	float inside = step(0.0, uv.x) * step(uv.x, 1.0) * step(0.0, uv.y) * step(uv.y, 1.0);
	return f.rgb * f.rgb * att * inside;  // stored sqrt-encoded: square back to linear-ish
}
