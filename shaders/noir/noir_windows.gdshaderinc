// bz-color-port
#include "res://shaders/bz_color.gdshaderinc"
// Noir windows, drawn on a wall face (no geometry): a bay grid fitted to the face, every opening
// its own room from a cell hash. Lit warm or cool (lamp-lit rooms, blinds, curtains, a figure
// against the light, from the interiors atlas), dark glass, drawn blinds, broken panes, boarded
// up. Per building: bay width, opening width, storey height, twin windows, bricked-up columns,
// how run-down it is. Floors have moods (an office floor still at work, a dark one).
// Needs noir_common.gdshaderinc. The mesh gives UV = (m along the face, m down from the top),
// UV2 = (face width, style): 1 punched, 2 piers + spandrels, 3 ribbon, 4 shopfront.
// build_city.py copies the bay formula (bw) so modelled piers fall between the openings.

uniform sampler2D interiors : source_color, filter_linear_mipmap, repeat_enable;
uniform float atlas_n = 4.0;
uniform vec4 lit_warm : source_color = vec4(1.0, 0.56, 0.22, 1.0);
uniform vec4 lit_cool : source_color = vec4(0.62, 0.86, 1.0, 1.0);
uniform float lit_energy = 2.6;
uniform float lit_share = 0.3;
uniform float cool_share = 0.1;
uniform vec4 glass_col : source_color = vec4(0.02, 0.025, 0.04, 1.0);
uniform vec4 frame_col : source_color = vec4(0.045, 0.04, 0.035, 1.0);
uniform vec4 trim_col : source_color = vec4(0.62, 0.58, 0.5, 1.0);
uniform vec4 spandrel_col : source_color = vec4(0.17, 0.11, 0.07, 1.0);
uniform vec4 board_col : source_color = vec4(0.32, 0.22, 0.14, 1.0);
uniform float floor_h = 3.4;
uniform float top_band = 1.3;
uniform float halo = 0.4;  // warm spill on the wall round a lit window

// c: the wall colour (in) / the surface colour (out). emit: light out. rough: roughness (glass is
// smooth). leakw: how much a sill leak streak shows here (0..1, the surface draws the streak).
// sky: a reflection colour for dark glass.
void noir_window(vec2 uv, vec2 face, float seed, vec3 sky, inout vec3 c, inout vec3 emit, inout float rough, inout float leakw) {
	int style = int(face.y + 0.5);
	if (style <= 0) {
		return;
	}
	float w = max(face.x, 0.5);
	float bw = mix(2.6, 3.5, fract(seed * 7.13));
	if (style == 3) {
		bw = 1.6;
	}
	float nb = max(1.0, floor(w / bw));
	bw = w / nb;
	float fh = floor_h * mix(0.92, 1.12, fract(seed * 3.71));
	float u = uv.x;
	float bay = floor(u / bw);
	float fx = (fract(u / bw) - 0.5) * bw;
	float vv = uv.y - top_band;
	if (vv <= 0.0) {
		return;
	}
	float fl = floor(vv / fh);
	float fy = vv - fl * fh;
	float decay = fract(seed * 13.7);
	decay *= decay;
	// opening size by style, varied per building
	float wf = mix(0.36, 0.5, fract(seed * 5.3));
	float ww = style == 2 ? bw * 0.62 : style == 3 ? bw - 0.1 : style == 4 ? bw - 0.5 : clamp(bw * wf, 0.85, 1.6);
	float y0 = style == 2 ? 0.35 : style == 3 ? 0.95 : style == 4 ? 0.3 : mix(0.55, 0.8, fract(seed * 2.3));
	float y1 = style == 2 ? fh - 0.8 : style == 3 ? 2.25 : style == 4 ? fh - 0.5 : fh - mix(0.75, 1.05, fract(seed * 6.1));
	// twin windows (two narrow lights per bay) on some punched buildings
	bool twin = style == 1 && fract(seed * 9.1) < 0.28 && bw > 2.8;
	float fxw = fx;
	float wwi = ww;
	if (twin) {
		wwi = ww * 0.46;
		fxw = abs(fx) - ww * 0.27;
	}
	bool ends = style == 3 && (u < 0.6 || u > w - 0.6);
	// bricked-up columns and blind floors (no uniform grids)
	bool blank = n_hash(vec3(seed * 53.0, bay, 1.7)) < (style == 2 ? 0.02 : 0.08) || n_hash(vec3(seed * 71.0, fl, 2.9)) < 0.04;
	if (ends || blank) {
		return;
	}
	vec3 cell = vec3(seed * 977.0, bay * 2.0 + (twin && fx > 0.0 ? 1.0 : 0.0) + floor(seed * 50.0), fl);
	float r = n_hash(cell);
	float mood = n_hash(vec3(seed * 311.0, fl, 7.0));
	float share = lit_share * (mood > 0.72 ? 2.3 : mood < 0.28 ? 0.2 : 1.0);
	bool lit = r < share;
	vec3 lc = n_hash(cell + 5.7) < cool_share ? BZ_IN4(lit_cool).rgb : BZ_IN4(lit_warm).rgb;
	float inside_x = abs(fxw) - wwi * 0.5;
	bool in_col = inside_x < 0.0;
	if (in_col && fy > y0 && fy < y1) {
		vec2 wl = vec2(fxw / wwi + 0.5, (fy - y0) / (y1 - y0));
		float fr = 0.06;
		bool frame = inside_x > -fr || fy < y0 + fr || fy > y1 - fr || abs(wl.x - 0.5) < 0.012 || abs(wl.y - 0.42) < 0.01;
		if (frame) {
			c = BZ_IN4(frame_col).rgb;
			return;
		}
		rough = 0.12;
		if (lit) {
			float t = floor(n_hash(cell + 3.1) * atlas_n * atlas_n);
			vec2 tile = vec2(mod(t, atlas_n), floor(t / atlas_n));
			vec3 room = BZ_IN4(texture(interiors, (tile + clamp(wl, 0.02, 0.98)) / atlas_n)).rgb;
			float dim = 0.5 + 0.9 * n_hash(cell + 9.3);
			emit += room * lc * lit_energy * dim * smoothstep(0.0, 0.16, fy - y0);  // reveal shadow under the lintel
			c = room * lc * 0.2;
			return;
		}
		float r2 = n_hash(cell + 1.3);
		if (r2 < decay * 0.08) {
			// boarded up: rough planks, nail-dark gaps
			float plank = fract(wl.y * 6.0 + n_hash(cell + 2.2));
			c = BZ_IN4(board_col).rgb * (0.6 + 0.5 * n_noise(vec3(wl * vec2(2.0, 30.0), seed * 9.0))) * (plank < 0.08 ? 0.35 : 1.0);
			rough = 0.9;
		} else if (r2 < decay * 0.08 + 0.035) {
			// broken: a hole and cracks running out of it
			vec2 hp = vec2(n_hash(cell + 4.4), n_hash(cell + 4.8)) * 0.6 + 0.2;
			vec2 dv = (wl - hp) * vec2(wwi, y1 - y0);
			float a = atan(dv.y, dv.x);
			float crack = 1.0 - smoothstep(0.0, 0.05, abs(fract(a * 1.11 + n_hash(cell)) - 0.5) * length(dv));
			c = length(dv) < 0.18 ? vec3(0.004) : BZ_IN4(glass_col).rgb * (1.0 + crack * 3.0) + sky * 0.25;
		} else {
			// dark glass: the night sky's sheen, and drawn blinds now and then
			float sheen = (1.0 - wl.y) * 0.5 + 0.5 * smoothstep(0.6, 0.0, abs(wl.x - wl.y * 0.6 - 0.2));
			c = BZ_IN4(glass_col).rgb + sky * 0.35 * sheen;
			if (n_hash(cell + 6.6) < 0.25) {
				c = mix(c, vec3(0.07, 0.065, 0.055), step(0.45, fract(wl.y * 14.0)) * 0.8);
				rough = 0.8;
			}
		}
		return;
	}
	// around the opening: sills, lintels, spandrels; light spilling onto the wall; leak streaks
	if (style == 1 && abs(fxw) < wwi * 0.5 + 0.1 && fy >= y1 && fy < y1 + 0.13) {
		c = BZ_IN4(trim_col).rgb * (0.75 + 0.35 * n_noise(vec3(u * 3.0, fy, seed)));  // stone sill
	} else if (style == 1 && abs(fxw) < wwi * 0.5 + 0.06 && fy > y0 - 0.16 && fy <= y0) {
		c = BZ_IN4(trim_col).rgb * 0.7;  // lintel
	} else if (style == 2 && abs(fx) < ww * 0.5) {
		c = BZ_IN4(spandrel_col).rgb * (0.7 + 0.5 * n_noise(vec3(u * 2.0, fy * 2.0, seed)));  // recessed spandrel
	}
	if (in_col && fy > y1) {
		leakw = max(leakw, 1.0 - smoothstep(0.0, 2.6, fy - y1));
	}
	if (lit) {
		float dx = max(inside_x, 0.0);
		float dy = max(max(y0 - fy, fy - y1), 0.0);
		emit += c * lc * halo * (1.0 - smoothstep(0.0, 0.9, length(vec2(dx, dy))));
	}
}
