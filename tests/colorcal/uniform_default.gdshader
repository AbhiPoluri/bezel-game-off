shader_type spatial;
render_mode unshaded, cull_disabled;
uniform vec4 c_src : source_color = vec4(0.5, 0.5, 0.5, 1.0);
uniform vec4 c_plain = vec4(0.5, 0.5, 0.5, 1.0);
uniform int which = 0;
void fragment() { ALBEDO = which == 0 ? c_src.rgb : c_plain.rgb; }
