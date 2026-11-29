shader_type spatial;
render_mode unshaded, blend_mix, depth_draw_never, cull_disabled, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Soft billboard puffs (scripts/world/ambience.gd): concrete dust kicked up by the runner, steam
// off the roofs. Particle colour and alpha from the emitter's ramp; a soft round shape with a
// little noise in it; gone close to the eye (a plume you run through never fills the screen) and
// soft where it meets geometry.

uniform vec4 tint : source_color = vec4(1.0);
uniform float near_fade = 2.5;
uniform float soft = 1.2;          // m: fades out this close in front of a wall or roof
uniform sampler2D depth_tex : hint_depth_texture, filter_nearest;

varying float v_rot;

void vertex() {
	mat4 w = mat4(normalize(INV_VIEW_MATRIX[0]), normalize(INV_VIEW_MATRIX[1]), normalize(INV_VIEW_MATRIX[2]), MODEL_MATRIX[3]);
	float a = INSTANCE_CUSTOM.x;
	w = w * mat4(vec4(cos(a), -sin(a), 0.0, 0.0), vec4(sin(a), cos(a), 0.0, 0.0), vec4(0.0, 0.0, 1.0, 0.0), vec4(0.0, 0.0, 0.0, 1.0));
	MODELVIEW_MATRIX = VIEW_MATRIX * w;
	MODELVIEW_MATRIX = MODELVIEW_MATRIX * mat4(vec4(length(MODEL_MATRIX[0].xyz), 0.0, 0.0, 0.0), vec4(0.0, length(MODEL_MATRIX[1].xyz), 0.0, 0.0),
		vec4(0.0, 0.0, length(MODEL_MATRIX[2].xyz), 0.0), vec4(0.0, 0.0, 0.0, 1.0));
	MODELVIEW_NORMAL_MATRIX = mat3(MODELVIEW_MATRIX);
	v_rot = INSTANCE_CUSTOM.y;
}

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 x) {
	vec2 i = floor(x);
	vec2 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

void fragment() {
	vec2 q = UV * 2.0 - 1.0;
	float n = vnoise(UV * 4.0 + v_rot * 13.0) * 0.6 + vnoise(UV * 9.0 - v_rot * 7.0) * 0.4;
	float r = 1.0 - smoothstep(0.15, 1.0, length(q) + (n - 0.5) * 0.5);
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
	ALBEDO = COLOR.rgb * BZ_IN4(tint).rgb;
	ALPHA = clamp(r * COLOR.a * BZ_IN4(tint).a * smoothstep(0.3, near_fade, d) * edge, 0.0, 1.0);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
