shader_type spatial;
render_mode unshaded;
uniform float v = 0.5;
void fragment() { ALBEDO = vec3(v); }
