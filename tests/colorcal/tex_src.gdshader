shader_type spatial;
render_mode unshaded;
uniform sampler2D t : source_color, filter_nearest;
void fragment() { ALBEDO = texture(t, UV).rgb; }
