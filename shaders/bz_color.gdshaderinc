// Colour, the same on both renderers (the mobile-renderer branch, 2026-11-30; tests/colorcal measured
// it). The Compatibility renderer takes ALBEDO and EMISSION as sRGB colours (it linearises them
// before lighting) and leaves colour uniforms as set; the Mobile renderer takes ALBEDO and EMISSION
// as linear and linearises colour uniforms (source_color, and any set with a Color) and source_color
// textures on the way in. Every shader here was made on Compatibility, so on Mobile:
//   BZ_IN3 / BZ_IN4: a colour Mobile linearised, back to the number Compatibility had (the shader's
//     maths then runs on the same numbers);
//   BZ_OUT: ALBEDO / EMISSION / a sky's COLOR, from what Compatibility took as sRGB to Mobile's linear.
// On Compatibility they're nothing. tools/port_mobile_colors.py puts them in.
#ifndef BZ_COLOR_INC
#define BZ_COLOR_INC

// The moon (level.gd _moon_pass): x, y a softer moon (deadlock_core), z 1 while it casts shadows,
// w the world environment's exposure (Compatibility scales each pass by it before encoding).
global uniform vec4 bz_moon_soft;

float bz_exposure() {
	return bz_moon_soft.w > 0.0 ? bz_moon_soft.w : 1.0;
}

vec3 bz_to_srgb(vec3 c) {
	c = max(c, vec3(0.0));
	return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}

vec3 bz_from_srgb(vec3 c) {
	c = max(c, vec3(0.0));
	return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}

#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define BZ_IN3(c) (c)
#define BZ_IN4(c) (c)
#define BZ_OUT(c) (c)
#else
#define BZ_IN3(c) bz_to_srgb(c)
#define BZ_IN4(c) vec4(bz_to_srgb((c).rgb), (c).a)
#define BZ_OUT(c) bz_from_srgb(c)
#endif

// A shadowed directional light's share, as Compatibility added it: base b (this point's emitted
// colour, linear) and the light's s, each scaled by the exposure and display-encoded in its own pass,
// summed (in an 8-bit buffer: up to 1), back to linear and unscaled (Mobile applies the exposure later), less b (what the renderer
// adds itself). On Compatibility: s.
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define BZ_PASS_ADD(b, s) (s)
#else
#define BZ_PASS_ADD(b, s) (bz_from_srgb(min(bz_to_srgb((b) * bz_exposure()) + bz_to_srgb((s) * bz_exposure()), vec3(1.0))) / bz_exposure() - (b))
#endif

// Unshaded transparents: Compatibility blends on the screen's display-encoded colours, Mobile in linear,
// so a soft streak or flake (low alpha) came out far brighter on Mobile. After BZ_OUT, on Mobile:
//   blend_add: BZ_ADD_FIX(ALBEDO, ALPHA) writes what Compatibility added (encoded colour x alpha, at the exposure) at
//     alpha 1: exact over black, close over the dark night it's drawn on;
//   blend_mix: render_mode blend_premul_alpha on Mobile and BZ_MIX_FIX(ALBEDO, ALPHA) premultiplies
//     the same way, the background still kept by 1 - alpha.
// On Compatibility nothing.
#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
#define BZ_ADD_FIX(c, a)
#define BZ_MIX_FIX(c, a)
#else
#define BZ_ADD_FIX(c, a) c = bz_from_srgb(bz_to_srgb(c * bz_exposure()) * clamp(a, 0.0, 1.0)) / bz_exposure(); a = 1.0;
#define BZ_MIX_FIX(c, a) c = bz_from_srgb(bz_to_srgb(c * bz_exposure()) * clamp(a, 0.0, 1.0)) / bz_exposure();
#endif

#endif
