shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// The fog sea (scripts/world/ambience.gd): slow banks rolling through the streets below the
// rooftops, a few stacked sheets of drifting noise. Soft where they meet buildings (depth), gone
// at a distance (the env fog carries on there) and as the eye comes close to a sheet (falling in).

uniform vec4 col : source_color = vec4(0.5, 0.45, 0.4, 1.0);
uniform float density = 0.5;
uniform vec2 wind = vec2(1.2, 0.4);
uniform float scale = 0.012;
uniform float seed = 0.0;
uniform float soft = 6.0;
uniform float far = 420.0;
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 x) {
	vec2 i = floor(x);
	vec2 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
	float a = 0.5;
	float s = 0.0;
	for (int i = 0; i < 4; i++) {
		s += vnoise(p) * a;
		p = p * 2.03 + vec2(17.1, 9.2);
		a *= 0.5;
	}
	return s;
}

void fragment() {
	vec2 p = wpos.xz * scale + wind * TIME * scale + seed;
	float n = fbm(p + 0.35 * vec2(fbm(p * 0.7 + TIME * 0.01), fbm(p * 0.7 - TIME * 0.012)));
	float banks = smoothstep(0.32, 0.78, n);
	float d = -VERTEX.z;
	float sd = texture(depth_tex, SCREEN_UV).r;
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
	vec3 ndc = vec3(SCREEN_UV, sd) * 2.0 - 1.0;
#else
	vec3 ndc = vec3(SCREEN_UV * 2.0 - 1.0, sd);
#endif
	vec4 vp = INV_PROJECTION_MATRIX * vec4(ndc, 1.0);
	float scene = -vp.z / vp.w;
	float edge = clamp((scene - d) / soft, 0.0, 1.0);
	vec3 cam = INV_VIEW_MATRIX[3].xyz;
	float near_sheet = smoothstep(1.0, 6.0, abs(cam.y - wpos.y));
	float dist = length(wpos.xz - cam.xz);
	float fade = 1.0 - smoothstep(far * 0.6, far, dist);
	ALBEDO = BZ_IN4(col).rgb * (0.85 + 0.3 * n);
	ALPHA = banks * density * edge * near_sheet * fade;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
