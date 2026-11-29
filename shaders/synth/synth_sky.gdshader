shader_type sky;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave sky (looks.gd "synthwave" swaps it in for shaders/sky_npr.gdshader): an indigo ->
// violet -> magenta gradient, a big banded sun low on the horizon, streaks of cloud across it,
// stars up high and a faint retro grid on the haze below the horizon. It's the sky, so every
// tower draws in front of the sun (the concept frames' sun drew over the towers).
// Uniform names: level.gd sets "synth_<key>" from the preset's "synth_sky" dict.

uniform vec4 synth_top : source_color = vec4(0.05, 0.024, 0.14, 1.0);
uniform vec4 synth_mid : source_color = vec4(0.23, 0.06, 0.33, 1.0);
uniform vec4 synth_hor : source_color = vec4(0.76, 0.16, 0.47, 1.0);
uniform vec4 synth_haze : source_color = vec4(1.0, 0.35, 0.55, 1.0);
uniform vec3 synth_sun_dir = vec3(-0.98, 0.075, 0.18);
uniform float synth_sun_size = 0.2;   // angular radius (rad)
uniform vec4 synth_sun_top : source_color = vec4(1.0, 0.88, 0.48, 1.0);
uniform vec4 synth_sun_bot : source_color = vec4(1.0, 0.16, 0.54, 1.0);
uniform float synth_sun_energy = 2.4;
uniform float synth_stars = 0.5;
uniform float synth_grid = 0.35;
uniform vec4 synth_grid_col : source_color = vec4(1.0, 0.2, 0.8, 1.0);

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
	vec3 g = mix(BZ_IN4(synth_hor).rgb, BZ_IN4(synth_mid).rgb, smoothstep(-0.02, 0.24, d.y));
	g = mix(g, BZ_IN4(synth_top).rgb, smoothstep(0.24, 0.8, d.y));
	// sun
	vec3 sd = normalize(synth_sun_dir);
	vec3 rt = normalize(cross(sd, vec3(0.0, 1.0, 0.0)));
	vec3 up = cross(rt, sd);
	float front = step(0.0, dot(d, sd));
	float sx = dot(d, rt) / synth_sun_size;
	float sy = dot(d, up) / synth_sun_size;
	float r = length(vec2(sx, sy));
	// glow round it, strongest along the horizon
	float halo = exp(-max(r - 1.0, 0.0) * 1.6) * front;
	g += BZ_IN4(synth_haze).rgb * halo * 0.35 + BZ_IN4(synth_haze).rgb * exp(-abs(d.y) * 9.0) * pow(max(dot(normalize(vec3(d.x, 0.0, d.z)), normalize(vec3(sd.x, 0.0, sd.z))), 0.0), 3.0) * 0.4;
	// the disc: horizontal gaps that widen toward its foot, gold at the top to hot pink below
	float disc = (1.0 - smoothstep(0.985, 1.0, r)) * front;
	float yb = -sy;
	// (the bands start high on the disc: the skyline hides its lower half from most of the city)
	float gap = clamp((yb + 0.6) / 1.6, 0.0, 1.0);
	float stripe = step(fract(sy * 5.5 + 0.5), 0.05 + 0.5 * gap) * step(-0.6, yb);
	disc *= 1.0 - stripe;
	vec3 sc = mix(BZ_IN4(synth_sun_bot).rgb, BZ_IN4(synth_sun_top).rgb, smoothstep(-0.95, 0.85, sy)) * synth_sun_energy;
	// cloud streaks: long thin bands low in the sky, dark against the sun, lit at their edges
	vec2 cu = d.xz / (max(d.y, 0.0) + 0.1);
	float cl = vnoise(vec2(cu.x * 0.22 + cu.y * 0.05, cu.y * 2.6)) * 0.6 + vnoise(cu * vec2(0.7, 5.5) + 3.0) * 0.4;
	float band = smoothstep(0.58, 0.8, cl) * smoothstep(0.015, 0.06, d.y) * (1.0 - smoothstep(0.2, 0.42, d.y));
	g = mix(g, sc * 0.6, disc);
	g = mix(g, mix(BZ_IN4(synth_mid).rgb * 0.5, BZ_IN4(synth_haze).rgb * 0.9, halo * 0.8), band * 0.75);
	// stars
	vec2 sp = floor(d.xz / (d.y + 0.35) * 260.0);
	g += vec3(step(0.9968, hash(sp)) * smoothstep(0.25, 0.6, d.y) * synth_stars);
	// retro grid on the haze below the horizon (a floor plane far below, lines in perspective)
	if (d.y < 0.0) {
		vec2 gp = d.xz / max(-d.y, 0.02) * 2.0;
		vec2 gl = abs(fract(gp) - 0.5) / fwidth(gp);
		float line = 1.0 - clamp(min(gl.x, gl.y) * 0.7, 0.0, 1.0);
		float fade = smoothstep(0.0, -0.04, d.y) * (1.0 - smoothstep(-0.25, -0.6, d.y));
		g = mix(BZ_IN4(synth_hor).rgb * (0.55 + 0.45 * exp(d.y * 6.0)), BZ_IN4(synth_hor).rgb * 0.15, smoothstep(0.0, -0.5, d.y));
		g += BZ_IN4(synth_grid_col).rgb * line * fade * synth_grid;
	}
	COLOR = g;
	COLOR = BZ_OUT(COLOR);
}
