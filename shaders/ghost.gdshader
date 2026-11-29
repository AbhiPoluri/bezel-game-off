shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never;
// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Another band's geometry. Owner, 2026-11-14 (band readability): every band shows all the
// time, as an outline only: "filled means real, outline means ghost". Bands above have solid
// edge lines, bands below dashed ones. Top faces carry the band's symbol (shared with the solid
// paint, shaders/band_glyph.gdshaderinc) as a faint tiled pattern, so a ghost reads without
// its colour. The next band up firms up (a light fill) as you bleed toward it. Faces are pushed
// out a hair per band and each band has its own render priority, so overlapping ghosts and
// ghosts flush with real geometry never flicker.

#include "res://shaders/band_glyph.gdshaderinc"

uniform vec4 tint : source_color = vec4(1.0, 0.7, 0.3, 1.0);
uniform int band_id = 0;
uniform float edge_alpha = 0.7;  // outline strength (nearer bands stronger)
uniform float fill = 0.0;        // the next band up fills in as you bleed
uniform float dashed = 0.0;      // 1 = a band below
uniform float glyph_alpha = 0.3;
// Pieces that aren't boxes (lofts, extrusions, cylinders): their UVs don't follow their edges, so
// their outline is their silhouette (surfaces turning away from you) and their rounded rims.
uniform int shape_mode = 0;
uniform bool instanced = false;  // MultiMesh of unit boxes/cylinders: INSTANCE_CUSTOM = (half xyz, _)

varying vec3 lpos;
varying vec3 lnrm;
varying vec3 wpos;

void vertex() {
	float push = 0.012 + float(band_id) * 0.006;
	if (instanced) {
		vec3 sz = max(INSTANCE_CUSTOM.xyz * 2.0, vec3(0.01));
		VERTEX += NORMAL * (push / sz);
		lpos = VERTEX * sz;
	} else {
		VERTEX += NORMAL * push;
		lpos = VERTEX;
	}
	lnrm = NORMAL;
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 e = min(UV, 1.0 - UV) / max(fwidth(UV), vec2(1e-5));
	float edge = 1.0 - smoothstep(0.8, 1.8, min(e.x, e.y));
	if (shape_mode == 1) {
		float facing = abs(dot(normalize(NORMAL), normalize(VIEW)));
		float sil = 1.0 - smoothstep(0.07, 0.16, facing);          // the silhouette (thin)
		float rim = step(0.15, lnrm.y) * step(lnrm.y, 0.92);         // the rounded rim
		edge = max(sil, rim * 0.85);
	}
	if (dashed > 0.5) {
		float along = wpos.x + wpos.y + wpos.z;
		edge *= step(0.45, fract(along / 0.4));
	}
	float glyph = 0.0;
	if (lnrm.y > 0.5) {
		glyph = band_glyph_tiled(lpos.xz, 1.4, 0.42, band_id) * glyph_alpha;
	}
	float a = max(max(edge * edge_alpha, glyph), fill);
	ALBEDO = BZ_IN4(tint).rgb;
	ALPHA = clamp(a, 0.0, 1.0);
#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
	ALBEDO = BZ_OUT(ALBEDO);
	EMISSION = BZ_OUT(EMISSION);
#endif
}
