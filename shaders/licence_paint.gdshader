shader_type spatial;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
#include "res://shaders/band_glyph.gdshaderinc"
// Band-only geometry as licence paint (docs/DESIGN_SYSTEM.md 7.3): graphite boxes with a thin
// full-value band trim on every top edge and a 45-degree hatch band under the lip of walkable
// tops. The loud colour is ~4% of the object, so band geometry reads as marked lanes, not as
// tinted boxes. Works in the box's own space, so ramps and rotated pieces trim correctly.

uniform vec4 base : source_color = vec4(0.165, 0.173, 0.188, 1.0);  // graphite #2a2c30
uniform vec4 band : source_color = vec4(0.494, 0.91, 0.863, 1.0);
uniform vec3 box_half = vec3(1.0);
uniform float trim = 0.13;       // m (owner: "make the symbols and outlines bright and obvious when on")
uniform float hatch_band = 0.6;  // m under the top edge
uniform float hatch_pitch = 0.25;
uniform float glow = 2.0;
uniform int band_id = 0;
// Real band geometry reads as filled: a lighter top than the graphite sides, stamped with the
// band's symbol in ink (owner, 2026-11-14: "filled means real, outline means ghost").
uniform vec4 top_fill : source_color = vec4(0.33, 0.34, 0.36, 1.0);
// Pieces that aren't boxes (lofts, extrusions, cylinders) have no box to trim round: they get
// their colour on their rounded rim (normals between up and sideways) and on their sides just
// under top_local (the top's height in the piece's own space).
uniform int shape_mode = 0;   // 0 box, 1 any other shape, 2 a loft (UV = in from its side, under its top; m)
uniform float top_local = 0.0;
uniform bool instanced = false;  // MultiMesh of unit boxes/cylinders: INSTANCE_CUSTOM = (half xyz, top_local)
// Look polish (scripts/looks.gd "world" band_fill; 0 = off): a gear-only top glows softly in its
// band's colour while it's solid, so the gear's own roofs read from across the city.
global uniform vec4 bz_look;

varying vec3 lpos;
varying vec3 lnrm;
varying vec2 luv;
varying vec3 bh_v;
varying float top_v;

void vertex() {
	if (instanced) {
		bh_v = INSTANCE_CUSTOM.xyz;
		top_v = INSTANCE_CUSTOM.w;
		lpos = VERTEX * bh_v * 2.0;
	} else {
		bh_v = box_half;
		top_v = top_local;
		lpos = VERTEX;
	}
	lnrm = NORMAL;
	luv = UV;
}

void fragment() {
	vec3 n = abs(lnrm);
	float from_top = bh_v.y - lpos.y;
	float paint = 0.0;
	float sym = 0.0;  // the band's symbol on a top: lit in the band's colour
	vec3 surf = BZ_IN4(base).rgb;
	if (shape_mode == 2) {
		// A loft: trim along both sides of its top and round its rim, a band down the sides' tops,
		// the symbol on the top between.
		float in_from_side = luv.x;
		float under_top = luv.y;
		if (lnrm.y > 0.6 && under_top < 0.3) {
			paint = 1.0 - step(trim * 1.4, in_from_side);
			if (paint < 0.5) {
				surf = BZ_IN4(top_fill).rgb;
				sym = band_glyph_tiled(lpos.xz, 1.6, 0.5, band_id);
			}
		} else {
			paint = 1.0 - step(trim * 1.5, under_top);  // the rim and a thin band under it
		}
	} else if (shape_mode == 1) {
		if (lnrm.y > 0.92) {
			float g = band_glyph_tiled(lpos.xz, 1.6, 0.5, band_id);
			surf = BZ_IN4(top_fill).rgb;
			sym = g;
		} else if (lnrm.y > 0.15) {
			paint = 1.0;  // the rounded rim
		} else if (abs(lnrm.y) <= 0.15) {
			paint = 1.0 - step(trim * 1.5, top_v - lpos.y);  // a band down the side's top edge
		}
	} else if (n.y > 0.5) {
		if (lnrm.y > 0.0) {
			// Top face: trim round the edge.
			float edge = min(bh_v.x - abs(lpos.x), bh_v.z - abs(lpos.z));
			paint = 1.0 - step(trim, edge);
			float g = band_glyph_tiled(lpos.xz, 1.6, 0.5, band_id);
			surf = BZ_IN4(top_fill).rgb;
			sym = g;
		}
	} else {
		float along = n.x > n.z ? lpos.z : lpos.x;
		float hatch = step(0.5, fract((along + from_top) / hatch_pitch)) * (1.0 - step(hatch_band, from_top)) * 0.55;
		paint = max(1.0 - step(trim, from_top), hatch);
	}
	float lit = max(paint, sym);
	float fill = clamp(bz_look.w, 0.0, 1.0) * (surf == BZ_IN4(top_fill).rgb ? 1.0 : 0.0);
	surf = mix(surf, BZ_IN4(band).rgb * 0.55, fill * 0.6);
	ALBEDO = mix(surf, BZ_IN4(band).rgb, lit);
	// Glow in a deeper, saturated version of the band colour: the pale ones (Still's teal) clipped
	// to white at full strength (owner: "blue looks white when on").
	vec3 deep = max(BZ_IN4(band).rgb - vec3(min(BZ_IN4(band).r, min(BZ_IN4(band).g, BZ_IN4(band).b))) * 0.75, vec3(0.0));
	EMISSION = deep * (paint * glow + sym * glow * 0.8) * 1.15 + deep * fill * (1.0 - lit) * 0.35;
	ROUGHNESS = 0.85;
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
