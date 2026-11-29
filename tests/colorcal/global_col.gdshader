shader_type spatial;
render_mode unshaded;
global uniform vec4 dl_ambient;
void fragment() { ALBEDO = dl_ambient.rgb; }
