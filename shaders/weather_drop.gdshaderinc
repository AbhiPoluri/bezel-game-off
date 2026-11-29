// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// A rain streak or snowflake (scripts/world/weather.gd): faces the camera (rain: upright along its
// fall; snow: a flat dot), fades close to the lens and with distance, and vanishes once it's under
// the highest top at its spot (shaders/cover.gdshaderinc): rain stops at the roofs and keeps
// falling in the open, with nothing switching on or off as you move (owner 2026-11-23).
#include "res://shaders/cover.gdshaderinc"

uniform vec4 tint : source_color = vec4(1.0);
uniform sampler2D shape : source_color, filter_linear;
uniform float near_fade = 0.6;   // m: closer than this, gone (no fat streaks across the lens)
uniform float far_fade = 70.0;   // m: thinning out to nothing by here

varying float v_alpha;

void vertex() {
	vec3 c = MODEL_MATRIX[3].xyz;  // the drop (CPUParticles: the instance's place in the world)
	float sx = length(MODEL_MATRIX[0].xyz);
	float sy = length(MODEL_MATRIX[1].xyz);
#ifdef FALL_ALIGNED
	// upright along the fall (the particle's Y is its velocity), turned to face the camera
	vec3 up = normalize(MODEL_MATRIX[1].xyz);
	vec3 side = normalize(cross(up, normalize(CAMERA_POSITION_WORLD - c)));
	vec3 wp = c + side * VERTEX.x * sx + up * VERTEX.y * sy;
#else
	vec3 wp = c + (INV_VIEW_MATRIX[0].xyz * VERTEX.x + INV_VIEW_MATRIX[1].xyz * VERTEX.y) * sx;
#endif
	float d = length(CAMERA_POSITION_WORLD - c);
	v_alpha = smoothstep(near_fade * 0.5, near_fade, d) * (1.0 - smoothstep(far_fade * 0.6, far_fade, d)) * COLOR.a;
	if (c.y < bz_cover_top(c.xz)) {
		v_alpha = 0.0;
		wp = c;  // (under a roof: a point, nothing drawn)
	}
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(wp, 1.0);
}

void fragment() {
	vec4 s = BZ_IN4(texture(shape, UV));
	ALBEDO = BZ_IN4(tint).rgb * s.rgb;
	ALPHA = s.a * BZ_IN4(tint).a * v_alpha;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#ifdef FALL_ALIGNED
	BZ_ADD_FIX(ALBEDO, ALPHA)  // (rain: blend_add)
#else
	BZ_MIX_FIX(ALBEDO, ALPHA)  // (snow: blend_mix, premultiplied on Mobile)
#endif
#endif
}
