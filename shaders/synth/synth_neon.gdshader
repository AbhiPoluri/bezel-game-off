shader_type spatial;
render_mode unshaded, fog_disabled, cull_back, shadows_disabled;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Synthwave neon tubes (trim lines, sign marks, aviation lights): a white-hot core where the tube
// faces you, the gas colour toward its edges, an HDR level the look's glow blooms. Vertex COLOR
// rgb = the gas colour, a = the tube's seed: a few tubes buzz or flicker, some pulse, some chase
// (a bright band running along them). Fogged by the city's haze (dl_fog), lighter than the
// surfaces, so the neon carries further into it. Wordless: the shapes are the kit's.
global uniform vec4 dl_fog;
uniform float energy = 4.5;
uniform float core = 0.85;
uniform float flicker = 0.05;   // share of tubes that misbehave
uniform float pulse = 0.2;      // share that breathe
uniform float chase = 0.12;     // share with a running band

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

float hsh(float x) {
	return fract(sin(x * 91.345) * 47453.5453);
}

void fragment() {
	float seed = COLOR.a;
	float facing = clamp(dot(normalize(NORMAL), normalize(VIEW)), 0.0, 1.0);
	float c = smoothstep(0.35, 0.95, facing);
	vec3 gas = COLOR.rgb;
	vec3 col = mix(gas * 0.55, mix(gas, vec3(1.0), 0.65), c * core);
	float lvl = 0.6 + 0.6 * c;
	if (seed < flicker) {
		// a dying tube: mostly on, dropping out in bursts, with a mains buzz
		float t = floor(TIME * 18.0);
		float out_ = step(0.82, hsh(t + seed * 1000.0)) * step(0.5, hsh(floor(TIME * 0.7) + seed * 77.0));
		lvl *= (1.0 - 0.85 * out_) * (0.94 + 0.06 * sin(TIME * 314.0));
	} else if (seed < flicker + pulse) {
		lvl *= 0.72 + 0.28 * sin(TIME * (0.8 + seed * 2.0) + seed * 40.0);
	} else if (seed < flicker + pulse + chase) {
		float s = dot(wpos, vec3(0.7, 0.4, 0.6));
		lvl *= 0.55 + 0.9 * smoothstep(0.75, 1.0, fract(s * 0.18 - TIME * 0.6 + seed * 9.0));
	}
	vec3 e = col * lvl * energy;
	float d = length(wpos - CAMERA_POSITION_WORLD);
	float f = clamp(1.0 - exp(-d * dl_fog.a * 0.45), 0.0, 1.0);
	ALBEDO = mix(e, dl_fog.rgb * 1.6, f);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
