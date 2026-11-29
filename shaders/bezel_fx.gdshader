shader_type canvas_item;
render_mode blend_premul_alpha;
// The bezel overlay (scripts/ui/bezel_fx.gd): a flat field outside the ring, a colour flooding out of
// a point as a growing circle, the ring (one colour, or segments in their own colours), and the glass
// inside it: a window onto the world (transparent) or a colour. Everything in canvas units (UV * size).
// Plain GLSL ES 3.0 maths: works in GL Compatibility (web).

uniform vec2 size = vec2(1280.0, 720.0);
uniform vec2 centre = vec2(640.0, 360.0);
uniform float r_out = 300.0;
uniform float r_in = 250.0;
uniform vec4 field = vec4(0.0);
uniform vec4 flood_col = vec4(0.0);
uniform vec2 flood_c = vec2(0.0);
uniform float flood_r = 0.0;
uniform vec4 ring_col = vec4(0.04, 0.047, 0.063, 1.0);
uniform int seg_n = 0;
uniform vec4 seg_cols[8];
uniform float seg_start = 180.0;  // degrees, screen convention (0 = right, clockwise)
uniform float seg_gap = 1.6;      // degrees each side of a boundary
uniform float seg_mix = 0.0;      // 0: ring_col, 1: the segments
uniform vec4 glass = vec4(0.0);   // inside the ring (alpha 0: the world shows)
uniform vec4 win = vec4(0.0);     // a window cut in the field (x, y, w, h): the world shows through it (Settings)

vec4 pm(vec4 c) {
	return vec4(c.rgb * c.a, c.a);
}

vec4 over(vec4 top, vec4 bot) {  // premultiplied
	return top + bot * (1.0 - top.a);
}

void fragment() {
	vec2 p = UV * size;
	float aa = max(length(fwidth(p)), 0.75);
	float d = length(p - centre);
	// outside: the field, the flood over it
	vec4 bg = pm(field);
	if (flood_r > 0.0) {
		float fm = 1.0 - smoothstep(flood_r - aa, flood_r + aa, length(p - flood_c));
		bg = over(pm(flood_col) * fm, bg);
	}
	// the ring
	vec4 rc = ring_col;
	if (seg_n > 0 && seg_mix > 0.0) {
		float a = degrees(atan(p.y - centre.y, p.x - centre.x));
		float sg = 360.0 / float(seg_n);
		float rel = mod(a - seg_start, 360.0);
		int idx = int(floor(rel / sg));
		idx = clamp(idx, 0, seg_n - 1);
		float within = rel - float(idx) * sg;
		float aad = degrees(aa / max(d, 1.0));
		float g = smoothstep(seg_gap - aad, seg_gap + aad, within) * smoothstep(seg_gap - aad, seg_gap + aad, sg - within);
		vec4 sc = seg_cols[idx];
		sc.a *= g;
		rc = mix(rc, sc, seg_mix);
	}
	float inner = 1.0 - smoothstep(r_in - aa, r_in + aa, d);
	float outer = smoothstep(r_out - aa, r_out + aa, d);
	float ringm = clamp(1.0 - inner - outer, 0.0, 1.0);
	vec4 ring = over(pm(rc), bg);
	COLOR = pm(glass) * inner + ring * ringm + bg * outer;
	if (win.z > 0.0) {
		vec2 q = abs(p - (win.xy + win.zw * 0.5)) - win.zw * 0.5;
		float o = max(q.x, q.y);
		COLOR *= smoothstep(-aa, aa, o);
	}
}
