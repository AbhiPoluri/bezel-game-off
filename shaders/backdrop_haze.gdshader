shader_type spatial;
render_mode unshaded, fog_disabled, cull_back;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// The city round a district (scripts/city/city_backdrop.gd, "haze" mode): megastructures that
// fade into the level's own haze (global dl_fog, the env's fog colour and density) by distance,
// so they layer into silhouettes in steps instead of standing as black cut-outs against a pale
// sky (the engine's height fog thins above the fog floor, which left tall masses unfogged).
// Under the fog floor they sink into the black abyss (with abyss_depth set), and the abyss floor
// uses this too: black under you, haze again far off toward the horizon.
global uniform vec4 dl_fog;
uniform vec4 base : source_color = vec4(0.07, 0.075, 0.08, 1.0);
uniform float haze_gain = 1.75;      // the env's fog colour reads darker than the fog on screen
uniform float density_scale = 0.85;
uniform float floor_y = -6.0;        // the fog floor
uniform float floor_depth = 30.0;    // no abyss: the haze pools this thick under the floor
uniform float abyss_depth = 0.0;     // > 0: black by this far under the floor instead
uniform float max_haze = 0.9;
uniform float floor_band = 4.2;      // metres per storey: faint dark floor lines give the masses scale
uniform float recess_bands = 0.0;    // > 0: cheap dark recessed window bands on backdrop towers (no parallax, no glow)
uniform sampler2D detail_tex : hint_default_white, filter_linear_mipmap, repeat_enable;

varying vec3 wpos;
varying vec3 wnrm;
varying vec3 org;   // this box's centre (per instance): its own tone and depth in the haze
varying float hgt;  // 0 at the box's foot, 1 at its top

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	org = MODEL_MATRIX[3].xyz;
	hgt = VERTEX.y + 0.5;
}

float h1(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
	vec3 n = abs(wnrm);
	// Each mass its own value and its own depth in the haze, so they layer instead of reading as one
	// cut-out sheet (owner: the far skyline "reads as cardboard" from above).
	float r = h1(floor(org.xz / 9.0));
	vec3 c = BZ_IN4(base).rgb * mix(0.6, 1.45, r);
	float face = n.y > 0.5 ? 1.5 : (n.x > n.z ? 0.8 : 1.0);   // faces read apart by value, tops catch the sky
	c *= face;
	if (n.y < 0.5) {
		// Storeys: faint dark lines, gone once they'd shimmer; each face a touch darker at its foot.
		float fy = wpos.y / floor_band;
		float aa = fwidth(fy);
		float line = (1.0 - smoothstep(0.0, 0.18 + aa, abs(fract(fy) - 0.5) * 2.0 - 0.78)) * (1.0 - smoothstep(0.15, 0.45, aa));
		c *= 1.0 - line * 0.35;
		if (recess_bands > 0.0) {
			// Cheap unlit dark recessed architectural bands (fade cleanly with fwidth -> zero shimmer)
			float along = n.x > n.z ? wpos.z : wpos.x;
			float fx = along / 3.8;
			float aax = fwidth(fx);
			float band_y = 1.0 - smoothstep(0.24, 0.36 + aa, abs(fract(fy) - 0.52));
			float slot_x = 1.0 - smoothstep(0.24, 0.36 + aax, abs(fract(fx) - 0.5));
			float fade_y = (1.0 - smoothstep(0.16, 0.48, aa)) * smoothstep(0.06, 0.22, hgt);
			float fade_x = 1.0 - smoothstep(0.12, 0.36, aax);
			float pat = band_y * mix(0.55, slot_x, fade_x);
			c *= 1.0 - pat * fade_y * 0.62 * recess_bands;
		}
		c *= mix(0.8, 1.0, smoothstep(0.0, 0.6, hgt));
	}
	float seam = 1.0 - smoothstep(0.0, 0.05, abs(fract(wpos.y / 13.6) - 0.5) - 0.45);
	c *= 1.0 - seam * 0.3 * (1.0 - n.y);
	vec2 uv = n.y > 0.5 ? wpos.xz : (n.x > n.z ? wpos.zy : wpos.xy);
	c *= mix(1.0, texture(detail_tex, uv / 30.0).r * 2.0, 0.5);
	vec3 haze = dl_fog.rgb * haze_gain;
	float d = length(wpos - CAMERA_POSITION_WORLD);
	float k = dl_fog.a * density_scale * mix(0.85, 1.25, h1(floor(org.xz / 9.0) + 3.7));
	float f = 1.0 - exp(-d * k);
	if (abyss_depth > 0.0) {
		vec3 col = mix(c, haze, min(f, max_haze));
		float under = clamp((floor_y + 3.0 - wpos.y) / abyss_depth, 0.0, 1.0);
		float far = 1.0 - exp(-d * k * 0.35);
		float band = exp(-pow((wpos.y - floor_y + 2.0) / 6.0, 2.0)) * 0.45;
		col = mix(col, haze, band);
		// The planes survive a little of the haze (aerial perspective keeps light and shade), so a
		// far mass still reads as a volume, not a flat fill.
		col *= mix(1.0, face / 1.1, 0.2) * mix(0.94, 1.06, r);
		// High up the haze thickens toward the sky (and the near giants stop looming as flat sheets).
		col = mix(col, haze, smoothstep(40.0, 260.0, wpos.y) * 0.5 * (1.0 - min(f, max_haze)));
		ALBEDO = mix(col, vec3(0.006, 0.007, 0.008), smoothstep(0.0, 1.0, under) * (1.0 - far));
	} else {
		f = max(f, clamp((floor_y - wpos.y) / floor_depth, 0.0, 1.0));
		ALBEDO = mix(c, haze, min(f, max_haze));
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
