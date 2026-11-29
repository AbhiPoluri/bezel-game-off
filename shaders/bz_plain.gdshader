shader_type spatial;
// A plain StandardMaterial3D (colour, metallic, roughness, emission: rails, posts, train and depot
// parts, lamp housings), redone so the moon lights it on the Mobile renderer as Compatibility did
// (the mobile-renderer branch, 2026-11-30): Compatibility draws a shadowed directional light in a
// pass of its own, summed onto the screen's encoded colours (BZ_PASS_ADD, bz_color). light() is
// Godot 4.7.2's own default (Burley diffuse, Schlick-GGX specular: scene_forward_lights_inc.glsl)
// so every other light lands as before. RenderMatch.plain() swaps these in on Mobile only.
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"

uniform vec4 albedo : source_color = vec4(1.0);
uniform float metallic = 0.0;
uniform float roughness = 1.0;
uniform float specular = 0.5;
uniform vec4 emission : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float emission_energy = 1.0;
// the environment's ambient (colour x energy, linear: RenderMatch sets it), for the base the moon's
// pass is summed onto
global uniform vec4 bz_env_ambient;

varying vec3 bz_base;

void fragment() {
	ALBEDO = albedo.rgb;  // (Mobile linearised it, as StandardMaterial3D's albedo is)
	METALLIC = metallic;
	ROUGHNESS = roughness;
	SPECULAR = specular;
	EMISSION = emission.rgb * emission_energy;
	bz_base = bz_env_ambient.rgb * ALBEDO * (1.0 - metallic) + EMISSION;
}

float bz_schlick(float u) {
	float m = 1.0 - u;
	float m2 = m * m;
	return m2 * m2 * m;
}

void light() {
	vec3 N = NORMAL;
	vec3 L = LIGHT;
	vec3 V = VIEW;
	float NdotL = min(dot(N, L), 1.0);
	float cNdotV = max(dot(N, V), 1e-4);
	float cNdotL = max(NdotL, 0.0);
	vec3 H = normalize(V + L);
	float cLdotH = clamp(dot(L, H), 0.0, 1.0);
	float r = ROUGHNESS;
	vec3 dif = vec3(0.0);
	vec3 spe = vec3(0.0);
	if (METALLIC < 1.0) {
		float fd90 = 2.0 * cLdotH * cLdotH * r - 0.5;
		float fdv = 1.0 + fd90 * bz_schlick(cNdotV);
		float fdl = 1.0 + fd90 * bz_schlick(cNdotL);
		dif = LIGHT_COLOR * ((1.0 / PI) * fdv * fdl * cNdotL) * ATTENUATION;
	}
	if (r > 0.0) {
		float cNdotH = clamp(dot(N, H), 0.0, 1.0);
		float a = r * r;
		float an = cNdotH * a;
		float k = a / (1.0 - cNdotH * cNdotH + an * an);
		float D = k * k * (1.0 / PI);
		float G = clamp(0.5 / mix(2.0 * cNdotL * cNdotV, cNdotL + cNdotV, a), 0.0, 1.0);
		vec3 f0 = mix(vec3(0.16 * specular * specular), ALBEDO, METALLIC);
		float f90 = clamp(dot(f0, vec3(50.0 * 0.33)), METALLIC, 1.0);
		vec3 F = f0 + (f90 - f0) * bz_schlick(cLdotH);
		spe = cNdotL * D * F * G * LIGHT_COLOR * ATTENUATION * SPECULAR_AMOUNT;
	}
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	if (LIGHT_IS_DIRECTIONAL && bz_moon_soft.z > 0.5) {
		// the whole of this light's share (diffuse x albedo, and specular) as Compatibility's pass summed it
		SPECULAR_LIGHT += BZ_PASS_ADD(bz_base, dif * ALBEDO * (1.0 - METALLIC) + spe);
	} else {
		DIFFUSE_LIGHT += dif;
		SPECULAR_LIGHT += spe;
	}
#else
	DIFFUSE_LIGHT += dif;
	SPECULAR_LIGHT += spe;
#endif
}
