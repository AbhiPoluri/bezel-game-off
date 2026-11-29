// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Noir art style: shared bits (shaders/noir/*). Hashes, value noise and the layered night air:
// navy haze with distance (the level's dl_fog colour and density), an amber glow pooled in the
// street canyons (lamps and shop light scattered in the haze), and the black abyss under the city.
// Everything here is a fixed number of operations per pixel: no loops (web build).

global uniform vec4 dl_fog;      // level.gd: haze colour (rgb) and density (a)
global uniform vec4 dl_ambient;  // level.gd: ambient light colour x energy

uniform float abyss_top = -16.5;        // the haze floor (map concrete.abyss[0]; set by the art hook)
uniform float abyss_depth = 38.0;       // black by this far under it
uniform float haze_gain = 1.6;          // the env's fog colour reads darker than the fog on screen
uniform vec4 canyon_col : source_color = vec4(1.0, 0.55, 0.24, 1.0);
uniform float canyon_glow = 0.55;       // the canyon haze's strength at the floor
uniform float canyon_height = 26.0;     // m above the floor it thins out by
uniform float canyon_density = 0.035;   // how thick the canyon haze is per metre of view

float n_hash(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float n_noise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(n_hash(i), n_hash(i + vec3(1, 0, 0)), f.x), mix(n_hash(i + vec3(0, 1, 0)), n_hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(n_hash(i + vec3(0, 0, 1)), n_hash(i + vec3(1, 0, 1)), f.x), mix(n_hash(i + vec3(0, 1, 1)), n_hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

// rgb: the air's colour in front of this point, a: how much of it (0 clear, 1 all air)
vec4 noir_air(vec3 wpos, vec3 cam) {
	float d = length(wpos - cam);
	vec3 navy = dl_fog.rgb * haze_gain;
	float f = 1.0 - exp(-d * dl_fog.a);
	// the canyon layer: thick near the floor, thin above; seen through more of it the lower and
	// further the point is (the view ray's average height decides)
	float hy = ((wpos.y + cam.y) * 0.5 - abyss_top) / canyon_height;
	float layer = exp(-max(hy, 0.0) * 2.2);
	float fc = (1.0 - exp(-d * canyon_density * layer)) * canyon_glow;
	vec3 air = mix(navy, BZ_IN4(canyon_col).rgb * 0.55, clamp(fc / max(f + fc, 1e-3), 0.0, 1.0));
	float a = clamp(f + fc, 0.0, 1.0);
	// the abyss under the floor: black near, haze far
	float under = clamp((abyss_top + 3.0 - wpos.y) / abyss_depth, 0.0, 1.0);
	float dark = smoothstep(0.0, 1.0, under) * exp(-d * dl_fog.a * 0.35);
	air = mix(air, vec3(0.004, 0.004, 0.007), dark);
	return vec4(air, max(a, dark));
}
