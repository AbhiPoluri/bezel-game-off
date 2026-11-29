shader_type canvas_item;
// A soft dark ellipse behind HUD text that has to read over anything (the move feed).
uniform float strength = 0.42;
void fragment() {
	// Centred in the rect so it fades to nothing at every edge (no hard cut by the crosshair).
	vec2 d = (UV - vec2(0.5)) / vec2(0.5);
	COLOR = vec4(0.024, 0.031, 0.047, strength * (1.0 - smoothstep(0.15, 1.0, length(d))));
}
