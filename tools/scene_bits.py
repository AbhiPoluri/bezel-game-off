"""Shared bits for the level generators."""

NOTICE_EXT = '[ext_resource type="Script" path="res://scripts/signage/recall_notice.gd" id="9_rn"]'


def notice_nodes(notices):
    """Cadence recall notices (scripts/signage/recall_notice.gd): [(pos, rot_y_deg)] or
    [(pos, rot_y_deg, (w, h))] for a billboard. A notice faces +z at rot 0; put it 3 cm proud of
    a wall face."""
    out = []
    for i, n in enumerate(notices):
        pos, rot = n[0], n[1]
        out += [f'[node name="RecallNotice{i}" type="Node3D" parent="."]',
                "transform = Transform3D(%s)" % _xf(pos, rot),
                'script = ExtResource("9_rn")']
        if len(n) > 2:
            out.append("size = Vector2(%s, %s)" % (n[2][0], n[2][1]))
        out.append("")
    return out


def _xf(pos, rot_deg):
    import math
    c, s = math.cos(math.radians(rot_deg)), math.sin(math.radians(rot_deg))
    # rotation about Y (checked in game: rot 90 faces +x)
    vals = [c, 0, s, 0, 1, 0, -s, 0, c, pos[0], pos[1], pos[2]]
    return ", ".join(f"{v:.4f}".rstrip("0").rstrip(".") if v != 0 else "0" for v in vals)
