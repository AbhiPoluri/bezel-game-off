shader_type canvas_item;
// The first-person arms' grade (owner 2026-11-20: "the player model doesnt react to the lighting
// in the level"). The arms render in their own SubViewport over the world, after the world's
// screen pass (post_ink.gdshader), so they missed the night look's grade. This is that pass's
// grade (luma ramp, split toning, chroma, accent saturation, contrast, black crush), minus the ink
// outlines, grain and vignette; viewmodel.gd copies post_ink's uniforms in each frame.

uniform vec4 ink : source_color = vec4(0.0196, 0.0196, 0.0235, 1.0);
uniform float contrast = 1.0;
uniform vec4 band_col : source_color = vec4(0.494, 0.91, 0.863, 1.0);
uniform vec4 concrete : source_color = vec4(0.541, 0.553, 0.569, 1.0);
uniform vec4 bone : source_color = vec4(0.902, 0.894, 0.871, 1.0);
uniform float ramp_lo = 0.0;
uniform float ramp_hi = 0.5;
uniform float ramp_gamma = 1.7;
uniform float ramp_mid = 0.06;
uniform float dark_grey = 0.24;
uniform float grade_mix = 1.0;
uniform vec4 tint_shadow : source_color = vec4(0.0, 0.0, 0.0, 1.0);
uniform float tint_shadow_amt = 0.0;
uniform vec4 tint_mid : source_color = vec4(0.5, 0.5, 0.5, 1.0);
uniform float tint_mid_amt = 0.0;
uniform vec4 tint_high : source_color = vec4(1.0, 1.0, 1.0, 1.0);
uniform float tint_high_amt = 0.0;
uniform float chroma = 0.0;
uniform float loud_sat = 1.0;
uniform float black_crush = 0.0;
uniform float exposure = 1.0;   // the world environment's tonemap exposure
uniform float arm_grade = 0.85; // how much of the grade the arms take (1 = all of it)
// The arms' own hue back on top of the ramp (gloves, owner 2026-11-24): the grade keeps hue only on
// loud pixels (sat > 0.6, max > 0.65), and a lit red glove's back peaks near 0.55, so every glove
// graded to the concrete ramp's grey-navy. A floor on the grade's chroma, on the arms only: the
// ramp still sets the brightness (a night city's glove reads dimmer), the source adds its hue.
uniform float arm_chroma = 0.9;

void fragment() {
	vec4 s = texture(TEXTURE, UV);
	if (s.a <= 0.001) {
		COLOR = s;
	} else {
		vec3 src = s.rgb * exposure;  // (the SubViewport's texture is straight alpha)
		float y = dot(src, vec3(0.2126, 0.7152, 0.0722));
		float t = pow(clamp((y - ramp_lo) / (ramp_hi - ramp_lo), 0.0, 1.0), ramp_gamma);
		float bl = dot(band_col.rgb, vec3(0.2126, 0.7152, 0.0722));
		vec3 hue = band_col.rgb - vec3(bl);
		hue = hue / max(length(hue), 1e-4);
		vec3 dark = max(vec3(dark_grey) + hue * ramp_mid, vec3(0.0));
		vec3 mid = concrete.rgb + hue * 0.025;
		vec3 graded = t < 0.3 ? mix(ink.rgb, dark, t / 0.3)
				: (t < 0.68 ? mix(dark, mid, (t - 0.3) / 0.38) : mix(mid, bone.rgb, (t - 0.68) / 0.32));
		float gl = dot(graded, vec3(0.2126, 0.7152, 0.0722));
		float w_s = 1.0 - smoothstep(0.0, 0.42, gl);
		float w_h = smoothstep(0.38, 0.85, gl);
		float w_m = clamp(1.0 - w_s - w_h, 0.0, 1.0);
		vec3 ts = tint_shadow.rgb / max(dot(tint_shadow.rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
		vec3 tm = tint_mid.rgb / max(dot(tint_mid.rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
		vec3 th = tint_high.rgb / max(dot(tint_high.rgb, vec3(0.2126, 0.7152, 0.0722)), 0.02) * gl;
		graded = mix(graded, ts, clamp(tint_shadow_amt * w_s, 0.0, 1.0));
		graded = mix(graded, tm, clamp(tint_mid_amt * w_m, 0.0, 1.0));
		graded = mix(graded, th, clamp(tint_high_amt * w_h, 0.0, 1.0));
		graded = max(graded + (src - vec3(y)) * max(chroma, arm_chroma), vec3(0.0));
		vec3 srcl = max(mix(vec3(y), src, loud_sat), vec3(0.0));
		float mx = max(srcl.r, max(srcl.g, srcl.b));
		float sat = mx > 0.001 ? (mx - min(srcl.r, min(srcl.g, srcl.b))) / mx : 0.0;
		float loud = smoothstep(0.5, 0.7, sat) * smoothstep(0.55, 0.75, mx);
		vec3 col = mix(srcl, mix(graded, srcl, loud), grade_mix * arm_grade);
		col = (col - 0.5) * contrast + 0.5;
		col = max(col - vec3(black_crush), vec3(0.0)) / (1.0 - black_crush);
		COLOR = vec4(max(col, vec3(0.0)), s.a);
	}
}
