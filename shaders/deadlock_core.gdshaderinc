// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Deadlock-style NPR shading, ported from the "Deadlock" node group in
// https://github.com/Elagrimm/BLENDER-Deadlock-Shader (GPL-3.0; this file is a derivative and
// is under GPL-3.0 too). Owner: "can u adapt this blender shader to godot".
//
// What the node group does, and what this does the same way:
//   * Lit side: base colour x light.
//   * Shadow side ("Shadow Fresnel"): the colour is multiplied by itself plus a little light,
//     col * (col + L * s), so shadows go deeper and more saturated instead of grey. How much
//     depends on how unlit the point is and on a view-space fresnel term (5 facing you, 0 at
//     grazing edges pointing away).
//   * A global tint ("Shadow Tint") over everything, then x light.
//   * Rimlight: a hard fresnel step (push / smoothness, clamped to Max) on up-facing surfaces,
//     70% coloured by the base colour, tinted, scaled by the light.
// Not ported: the raycast edge detector (Blender's Raycast node; Godot has no equivalent),
// ORM textures (AO / metal / specular; our assets have none), and the alpha mix.
//
// How it's wired in Godot: the engine multiplies DIFFUSE_LIGHT by ALBEDO, and the shadow term
// is not linear in the light, so the including shader sets ALBEDO = 1, keeps the real colour
// in the varying `dl_albedo`, disables engine ambient, and lets this file do ambient
// (EMISSION) and each light (DIFFUSE_LIGHT) itself. With one main light (our sun) that is
// exact. Godot only lets fragment() itself write varyings, so the including shader does:
//   dl_albedo = c; dl_fres = dl_fresnel_view(NORMAL); dl_up = dl_up_of(NORMAL, INV_VIEW_MATRIX);
//   EMISSION = dl_ambient_term(NORMAL, VIEW, dl_albedo, dl_fres, dl_up);
// and in light():
//   DIFFUSE_LIGHT += dl_light_term(NORMAL, LIGHT, VIEW, LIGHT_COLOR, ATTENUATION, dl_albedo, dl_fres, dl_up);

global uniform vec4 dl_ambient;  // ambient light colour x energy, set by level.gd per dimension

uniform vec4 shadow_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float shadow_fresnel_strength = 1.0;
uniform vec4 rim_tint : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float rim_strength = 1.0;
uniform float rim_push = 0.6;
uniform float rim_smoothness = 0.04;   // the Blender default is 0 (a hard step); a hair of softness stops it shimmering
uniform float rim_max = 1.0;
uniform float light_scale = 0.75;      // Blender and Godot light units differ: our sun (energy 1.35) lands near 1, the node group's lit value

varying vec3 dl_albedo;
varying float dl_fres;   // the shadow-fresnel term F
varying float dl_up;     // world-up facing, 0..1 (the rim only lights up-facing surfaces)

// The node group's "Smooth Greater or Equal": a step at push, softened over softness.
float dl_smooth_ge(float v, float push, float softness) {
	if (softness <= 0.0) {
		return v >= push ? 1.0 : 0.0;
	}
	return clamp((v - push) / softness, 0.0, 1.0);
}

// F: view-space normal against a vector pointing away from the camera and a little up, mapped
// 0.3..1 -> 5..0 (5 for anything facing you, falling to 0 at edges turned away).
float dl_fresnel_view(vec3 view_normal) {
	float x = dot(normalize(view_normal), normalize(vec3(0.0, 0.3, -1.0)));
	return clamp(mix(5.0, 0.0, (x - 0.3) / 0.7), 0.0, 5.0);
}

float dl_up_of(vec3 view_normal, mat4 inv_view) {
	return clamp((inv_view * vec4(view_normal, 0.0)).y, 0.0, 1.0);
}

float dl_luma(vec3 c) {
	return dot(c, vec3(0.2126, 0.7152, 0.0722));
}

// The shaded colour for total light L (before the rim): the shadow-fresnel albedo, tinted, x L.
vec3 dl_shade(vec3 L, vec3 alb, float fres) {
	float lum = clamp(dl_luma(L), 0.0, 1.0);
	float s = fres * (1.0 - lum) * 0.5;
	float f = clamp(s * shadow_fresnel_strength, 0.0, 1.0);
	vec3 col = mix(alb, alb * (alb + L * s), f);
	return col * BZ_IN4(shadow_tint).rgb * L;
}

vec3 dl_rim(vec3 L, vec3 normal, vec3 view, vec3 alb, float up) {
	float fr = 1.0 - clamp(dot(normalize(normal), normalize(view)), 0.0, 1.0);
	float r = min(dl_smooth_ge(fr, rim_push, rim_smoothness), rim_max) * up * rim_strength;
	return mix(vec3(r), vec3(r) * alb, 0.7) * BZ_IN4(rim_tint).rgb * L;
}

// Ambient part, for EMISSION in fragment().
vec3 dl_ambient_term(vec3 normal, vec3 view, vec3 alb, float fres, float up) {
	vec3 a = dl_ambient.rgb;
	return dl_shade(a, alb, fres) + dl_rim(a, normal, view, alb, up);
}

// One light's part, for DIFFUSE_LIGHT in light(): the difference its light makes on top of
// ambient, so the shadow side's colour responds to how lit the point is.
// A softer moon (a look's "moon_soft", level.gd): x wraps the light round the form (0: hard
// terminator), y lifts the shadows (that share of the light still reaches what's shadowed).

vec3 dl_light_term(vec3 normal, vec3 light_dir, vec3 view, vec3 light_color, float attenuation, vec3 alb, float fres, float up) {
	vec3 a = dl_ambient.rgb;
	float ndl = dot(normal, light_dir);
	float w = bz_moon_soft.x;
	ndl = w > 0.0 ? clamp((ndl + w) / (1.0 + w), 0.0, 1.0) : max(ndl, 0.0);
	float att = mix(attenuation, 1.0, bz_moon_soft.y);
	vec3 Ld = ndl * att * light_color / PI * light_scale;  // LIGHT_COLOR carries a factor of pi
	vec3 L = a + Ld;
	return (dl_shade(L, alb, fres) + dl_rim(L, normal, view, alb, up)) - (dl_shade(a, alb, fres) + dl_rim(a, normal, view, alb, up));
}

// The city's lamps (scripts/world/ambience.gd, the nearest 16 to the camera): a 16 x 3 float
// texture, per lamp (x) row 0 position + range, row 1 aim + the cosine of its cone's edge (< -1:
// all round), row 2 colour + intensity. bz_lights_n.x: how many. Each lights the surfaces near it
// with a soft falloff and a soft-edged cone, wrapping a little round the form.
global uniform sampler2D bz_lights : filter_nearest, repeat_disable;
global uniform vec4 bz_lights_n;
// The flood round every lamp (owner 2026-11-29: "lights don't flood really"): x its strength, y
// its reach as a multiple of the lamp's own: a wide soft wash on everything near, whichever way
// the lamp points, under the lamp's own pool.
global uniform vec4 bz_lamp_flood;

vec3 bz_lamps(vec3 p, vec3 nrm) {
	vec3 acc = vec3(0.0);
	vec3 flood = vec3(0.0);
	float fr = max(bz_lamp_flood.y, 1.0);
	int cnt = int(bz_lights_n.x);
	for (int i = 0; i < 16; i++) {
		if (i >= cnt) {
			break;
		}
		vec4 a = texelFetch(bz_lights, ivec2(i, 0), 0);
		vec3 L = a.xyz - p;
		float d = length(L);
		if (d > a.w * fr) {
			continue;
		}
		vec4 b = texelFetch(bz_lights, ivec2(i, 1), 0);
		vec4 c = texelFetch(bz_lights, ivec2(i, 2), 0);
		vec3 l = L / max(d, 0.001);
		float fx = d / (a.w * fr);
		flood += c.rgb * c.a * (1.0 - smoothstep(0.0, 1.0, fx)) * (1.0 - fx) * clamp(dot(nrm, l) * 0.35 + 0.65, 0.0, 1.0);
		if (d > a.w) {
			continue;
		}
		// a broad, flat-topped pool with a long gentle tail (no hot spot under the lamp)
		float x = d / a.w;
		float f = (1.0 - smoothstep(0.0, 1.0, x)) * (1.0 - x * x * 0.35);
		// a soft-edged cone that bleeds a little past its edge
		float cone = b.w < -1.0 ? 1.0 : mix(0.12, 1.0, smoothstep(b.w - 0.25, mix(b.w, 1.0, 0.65), dot(-l, b.xyz)));
		float lam = clamp(dot(nrm, l) * 0.6 + 0.4, 0.0, 1.0);
		acc += c.rgb * c.a * f * cone * lam;
	}
	acc += flood * bz_lamp_flood.x;
	// stacked pools and a wall right by a lamp roll off instead of burning out
	return acc / (1.0 + max(max(acc.r, acc.g), acc.b) * 0.45);
}
