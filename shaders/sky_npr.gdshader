shader_type sky;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Painted sky for the NPR look: a soft horizon-to-zenith gradient with broad brushy cloud
// bands, tinted per dimension by level.gd (horizon = the fog colour so the world melts into it).

uniform vec4 zenith : source_color = vec4(0.09, 0.14, 0.18, 1.0);
uniform vec4 horizon : source_color = vec4(0.24, 0.39, 0.44, 1.0);
uniform vec4 glow : source_color = vec4(0.7, 0.85, 0.85, 1.0);  // toward the sun
uniform float clouds = 0.35;
uniform float city_glow = 0.0;
uniform vec4 city_col : source_color = vec4(0.0, 0.0, 0.0, 0.0);  // the glow's own colour (alpha 0: the horizon's)
// The cloud deck (scripts/world/ambience.gd): a low ceiling of slow drifting cloud lit from below
// by the city, brightest toward the horizon where the streets' glow reaches it. 0: none.
uniform float deck = 0.0;
uniform vec4 deck_col : source_color = vec4(0.55, 0.32, 0.18, 1.0);
uniform vec2 deck_wind = vec2(1.0, 0.3);

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float vnoise(vec2 x) {
	vec2 i = floor(x);
	vec2 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}

void sky() {
	vec3 d = EYEDIR;
	float up = clamp(d.y, -0.2, 1.0);
	vec3 c = mix(BZ_IN4(horizon).rgb, BZ_IN4(zenith).rgb, smoothstep(0.0, 0.65, up));
	c = mix(c, BZ_IN4(horizon).rgb * 0.85, smoothstep(0.0, -0.2, d.y));  // below the horizon
	// Broad horizontal brush bands: stretched noise in sky-dome coordinates.
	// Project onto a cloud plane overhead (no seam), stretched so bands lie along the horizon.
	vec2 uv = d.xz / (max(d.y, 0.0) + 0.25);
	uv = vec2(uv.x * 0.7, uv.y * 2.4);
	float band = vnoise(uv) * 0.6 + vnoise(uv * vec2(2.6, 1.8) + 7.0) * 0.4;
	band = smoothstep(0.45, 0.85, band) * smoothstep(0.02, 0.18, up) * (1.0 - smoothstep(0.45, 0.8, up));
	c = mix(c, mix(BZ_IN4(horizon).rgb, BZ_IN4(glow).rgb, 0.45), band * clouds);
	if (deck > 0.0 && d.y > 0.0) {
		vec2 cu = d.xz / (d.y + 0.06) * 0.32 + deck_wind * TIME * 0.006;
		float cn = vnoise(cu) * 0.55 + vnoise(cu * 2.3 + 3.1) * 0.3 + vnoise(cu * 5.1 - 1.7) * 0.15;
		float cov = smoothstep(0.38, 0.72, cn);
		float lit = 1.0 - smoothstep(0.0, 0.55, d.y);   // the underside catches the city's glow low down
		vec3 dc = mix(BZ_IN4(zenith).rgb * 0.75, BZ_IN4(deck_col).rgb, 0.25 + 0.75 * lit) * (0.85 + 0.3 * vnoise(cu * 9.0));
		c = mix(c, dc, cov * deck * smoothstep(0.0, 0.06, d.y));
	}
	// A warm bloom where the sun is.
	float sun = pow(max(dot(d, -LIGHT0_DIRECTION), 0.0), 6.0);
	c += BZ_IN4(glow).rgb * sun * 0.25;
	// City glow: light pollution rising from the streets, strongest at and below the horizon.
	c += mix(BZ_IN4(horizon).rgb, BZ_IN4(city_col).rgb, BZ_IN4(city_col).a) * city_glow * (1.0 - smoothstep(-0.25, 0.35, d.y));
	COLOR = c;
	COLOR = BZ_OUT(COLOR);
}
