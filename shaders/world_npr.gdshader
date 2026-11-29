shader_type spatial;
render_mode ambient_light_disabled, specular_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
varying vec3 bz_base;  // (Mobile renderer: the emitted colour, linear, for light()'s pass sum)
// World surfaces in the Deadlock style (shading from deadlock_core.gdshaderinc, a GPL-3.0
// port of Elagrimm's Blender Deadlock shader). The base colour gets painterly value breakup
// and the speed grid (lines streaming past are how a first-person player reads speed),
// painted in at low contrast; walls get a big light-top / dark-base gradient.

#include "res://shaders/deadlock_core.gdshaderinc"

uniform vec4 base_color : source_color = vec4(0.6, 0.62, 0.66, 1.0);
uniform vec4 line_color : source_color = vec4(0.3, 0.32, 0.36, 1.0);
uniform float brush = 0.17;
uniform float cell = 1.0;
uniform float major_every = 4.0;
uniform float grid_strength = 0.55;
uniform float emission_strength = 0.0;
uniform vec4 wall_tint : source_color = vec4(0.72, 0.46, 0.36, 1.0);  // vertical faces: warm, so walls read against floors
uniform float wall_tint_amount = 0.0;  // dim_layer turns this on for common geometry
uniform float floor_shade = 1.0;
// Detail texture (owner: "add some textures"): a greyscale tile around mid grey, projected from
// the three axes in world space so any box gets it without UVs; multiplies the colour.
uniform sampler2D detail_tex : hint_default_white, filter_linear_mipmap, repeat_enable;
uniform float detail_scale = 8.0;  // metres per tile
uniform float detail_strength = 0.0;

#include "res://shaders/cover.gdshaderinc"
global uniform vec4 bz_snow;  // settled snow (level.gd; as world_surface.gdshaderinc): tops whiten
varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float hash(vec3 p) {
	p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
	p *= 17.0;
	return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}

float vnoise(vec3 x) {
	vec3 i = floor(x);
	vec3 f = fract(x);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
		mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}

float grid(vec2 p, float size, float width) {
	vec2 g = p / size;
	vec2 d = abs(fract(g - 0.5) - 0.5) / fwidth(g);
	return 1.0 - clamp(min(d.x, d.y) - width, 0.0, 1.0);
}

void fragment() {
	// No rim on world surfaces: a big floor seen at a glancing angle is all "edge" to a fresnel
	// rim. The node group keeps it to silhouettes with its raycast edge detector; we keep it
	// to characters.
	vec3 n = abs(wnrm);
	vec2 uv = n.y > max(n.x, n.z) ? wpos.xz : (n.x > n.z ? wpos.zy : wpos.xy);
	float patches = vnoise(wpos * 0.35) * 0.6 + vnoise(wpos * 1.1) * 0.4;
	float strokes = vnoise(vec3(uv.x * 0.6, uv.y * 4.0, 0.0) + wpos.yzx * 0.05);
	vec3 base = mix(BZ_IN4(base_color).rgb * floor_shade, BZ_IN4(wall_tint).rgb, wall_tint_amount * smoothstep(0.5, 0.2, n.y));
	vec3 c = base * (1.0 + ((patches - 0.5) * 1.4 + (strokes - 0.5) * 0.6) * brush);
	float minor = grid(uv, cell, 0.15) * 0.4;
	float major = grid(uv, cell * major_every, 0.5);
	float l = max(minor, major) * grid_strength * (0.65 + 0.35 * strokes);
	c = mix(c, BZ_IN4(line_color).rgb, l);
	if (detail_strength > 0.0) {
		vec3 w = pow(n, vec3(4.0));
		w /= w.x + w.y + w.z;
		vec3 p = wpos / detail_scale;
		// Flip v so streaks run down the walls.
		float tx = texture(detail_tex, vec2(p.z, -p.y)).r;
		float ty = texture(detail_tex, p.xz).r;
		float tz = texture(detail_tex, vec2(p.x, -p.y)).r;
		float t = tx * w.x + ty * w.y + tz * w.z;
		c *= mix(1.0, t * 2.0, detail_strength);
	}
	c *= wnrm.y < -0.5 ? 0.8 : 1.0;
	float h = wpos.y - NODE_POSITION_WORLD.y;
	c *= 1.0 + clamp(h * 0.14, -0.28, 0.2) * (1.0 - n.y);
	if (bz_snow.x > 0.0 && wnrm.y > 0.55 && bz_open(wpos)) {
		float drift = vnoise(vec3(wpos.xz * 0.33, 21.0)) * 0.6 + vnoise(vec3(wpos.xz * 1.9, 9.0)) * 0.4;
		float cover = smoothstep(0.55, 0.9, wnrm.y) * smoothstep(0.62, 0.3, drift - bz_snow.x * 0.45) * clamp(bz_snow.x * 1.4, 0.0, 1.0);
		c = mix(c, vec3(0.74, 0.78, 0.86) * (0.92 + 0.08 * vnoise(wpos * 7.0)), cover);
	}
	dl_albedo = clamp(c, 0.0, 1.0);
	dl_fres = dl_fresnel_view(NORMAL);
	dl_up = dl_up_of(NORMAL, INV_VIEW_MATRIX);
	ALBEDO = vec3(1.0);
	ROUGHNESS = 1.0;
	EMISSION = dl_ambient_term(NORMAL, VIEW, dl_albedo, dl_fres, 0.0) + BZ_IN4(base_color).rgb * emission_strength
		+ BZ_IN4(line_color).rgb * l * emission_strength * 2.0;
	if (bz_lights_n.x > 0.0) {
		EMISSION += dl_albedo * bz_lamps(wpos, normalize(wnrm));
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
	bz_base = EMISSION;
#endif
}

void light() {
	vec3 bz_d0 = DIFFUSE_LIGHT;
	DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, ATTENUATION, dl_albedo, dl_fres, 0.0);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5) {  // (Compatibility's shadowed-light pass sum: bz_color)
		DIFFUSE_LIGHT = bz_d0 + BZ_PASS_ADD(bz_base, max(DIFFUSE_LIGHT - bz_d0, vec3(0.0)));
	}
#endif
}
