shader_type spatial;
render_mode unshaded;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Lap hand (owner's pick, 2026-11-14; mockup in DECISIONS.md): one hand, one turn per band.
// 12 o'clock is the top of your band. The ring fills with the band colour as you climb through
// it; past 12 you're bleeding, and the next band's hatch fills on from there. Notches in the
// middle say which licence you're on. The crystal still cracks as you bleed.

uniform vec4 band_col[4] : source_color;
uniform int cur_dim = 0;
uniform float lap = 0.0;    // (speed - band min) / (band max - band min); > 1 while bleeding
uniform float crack = 0.0;
uniform float glow_mul = 0.0;  // a watch's own dial glow (scripts/cosmetics: Neon)

float h2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float crack_lines(vec2 p) {
	// Distance to Voronoi cell edges: reads as a shattered crystal.
	vec2 g = p * 4.0;
	vec2 i = floor(g);
	vec2 f = fract(g);
	float d1 = 8.0, d2 = 8.0;
	for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
		vec2 o = vec2(float(x), float(y));
		vec2 r = o + vec2(h2(i + o), h2(i + o + 17.0)) - f;
		float d = dot(r, r);
		if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) { d2 = d; }
	}
	return sqrt(d2) - sqrt(d1);
}

void fragment() {
	vec2 p = UV * 2.0 - 1.0;
	p.y = -p.y;
	float r = length(p);
	if (r > 1.0) discard;
	float t = fract(atan(p.x, p.y) / TAU + 1.0);  // 0 at 12 o'clock, clockwise
	vec3 bc = BZ_IN4(band_col[cur_dim]).rgb;
	vec3 col = vec3(0.035, 0.038, 0.045);
	float fr = clamp(lap, 0.0, 1.25);

	// Ticks: 40 round the edge, every tenth long.
	float k = t * 40.0;
	float w = abs(fract(k + 0.5) - 0.5) / 40.0 * TAU * r;  // arc distance to the nearest tick
	bool major = abs(mod(round(k), 10.0)) < 0.5;
	if (r > (major ? 0.8 : 0.86) && r < 0.95 && w < (major ? 0.022 : 0.011)) col = vec3(0.47);

	// The band ring: dim all the way round, lit up to the hand.
	if (r > 0.6 && r < 0.72) col = t < min(fr, 1.0) ? bc : bc * 0.18;
	// Past 12: the next band, hatched, on a wider ring.
	if (fr > 1.0 && cur_dim < 3 && t < fr - 1.0 && r > 0.56 && r < 0.78) {
		vec3 nc = BZ_IN4(band_col[min(cur_dim + 1, 3)]).rgb;
		col = fract((p.x + p.y) * 9.0) < 0.45 ? nc : vec3(0.035, 0.038, 0.045);
	}
	// 12 o'clock marker.
	if (abs(p.x) < 0.025 && p.y > 0.8) col = vec3(1.0);

	// Notches: one per licence, above the hub.
	float n = float(cur_dim + 1);
	float x0 = -(n * 0.07 - 0.03) * 0.5;
	float nx = (p.x - x0) / 0.07;
	if (p.y > 0.3 && p.y < 0.44 && nx >= 0.0 && nx < n && fract(nx) < 0.57) col = bc;

	// The hand and its square hub.
	float na = fr * TAU;
	vec2 nd = vec2(sin(na), cos(na));
	float along = dot(p, nd);
	float perp = abs(p.x * nd.y - p.y * nd.x);
	if (along > -0.16 && along < 0.84 && perp < 0.022) col = vec3(1.0);
	if (max(abs(p.x), abs(p.y)) < 0.06) col = vec3(1.0);

	// Glass: faint highlight, then cracks.
	col += vec3(0.05) * smoothstep(0.2, 0.0, abs(p.x + p.y - 0.9));
	float c = crack_lines(p + vec2(0.13, -0.07));
	float show = smoothstep(0.0, 1.0, crack) * smoothstep(1.05 - crack * 1.2, 0.2, r + 0.3);
	if (c < 0.045 * show) col = mix(col, vec3(0.95), 0.8 * show);
	ALBEDO = col * (1.0 + glow_mul * 0.8);  // (unshaded: past 1.0 the glow picks it up)
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
