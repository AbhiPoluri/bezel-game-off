shader_type spatial;
render_mode unshaded;
uniform vec4 c : source_color = vec4(0.5, 0.5, 0.5, 1.0);
void fragment() { ALBEDO = c.rgb; }
