shader_type spatial;
render_mode unshaded, fog_disabled, cull_back;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Noir art style: neon tubes, marquee bulbs, lamp glass (assets/art/noir/materials/noir_emit.tres).
// Vertex COLOR rgb = the light's colour, a = what it is: 1 a neon tube, 0.5 a bulb, 0.25 lamp glass.
//  * Tubes: a white-hot core where the tube faces you, the gas colour toward its edges.
//  * A few signs buzz: a flicker per sign (hashed from where it hangs), most burn steady.
//  * Bulbs run: a chase around each marquee, stepped like real sequencer lamps.
// Then the night air (noir_common), so far signs sink into the haze.
#include "res://shaders/noir/noir_common.gdshaderinc"

uniform float energy = 3.2;
uniform float core = 0.65;        // how white the tube's core runs
uniform float flicker_share = 0.18;
uniform float chase_speed = 3.0;  // bulbs per second

varying vec3 wpos;
varying vec4 vcol;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vcol = COLOR;
}

void fragment() {
	vec3 col = vcol.rgb;
	float kind = vcol.a;
	float facing = clamp(dot(NORMAL, VIEW), 0.0, 1.0);
	float e = energy;
	// which sign this is: hashed from a 6 m cell, so one sign flickers as a whole
	float sid = n_hash(floor(wpos / 6.0) + 0.5);
	if (kind > 0.75) {
		vec3 hot = mix(col, vec3(1.0, 0.96, 0.9), core);
		col = mix(col, hot, pow(facing, 3.0));
		e *= 0.55 + 0.45 * facing;
		if (sid < flicker_share) {
			float t = TIME * (7.0 + sid * 40.0);
			float buzz = step(0.15, fract(sin(floor(t) * 12.9898 + sid * 78.2) * 43758.5)) * (0.85 + 0.15 * sin(TIME * 120.0));
			e *= mix(1.0, buzz, 0.85);
		}
	} else if (kind > 0.35) {
		// marquee bulbs: every third lamp lit, the pattern stepping along
		float along = dot(wpos, vec3(1.0, 0.7, 1.0)) / 0.32;
		float step3 = mod(floor(along) + floor(TIME * chase_speed), 3.0);
		e *= step3 < 0.5 ? 1.25 : 0.25;
		col = mix(col, vec3(1.0, 0.95, 0.85), 0.4 * facing);
	} else {
		e *= 0.8;
	}
	vec4 air = noir_air(wpos, CAMERA_POSITION_WORLD);
	ALBEDO = mix(col * e, air.rgb, air.a * 0.85);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
