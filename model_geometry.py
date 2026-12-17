"""Exact per-face geometry, UV and texture taken from the official models.

The plain STL export uses simplified box geometry.  For a textured render we
want the *exact* look of the game, which means using the model elements
themselves: each element carries a box, and each of its faces carries a UV
rectangle and a texture reference.

Model elements can also be rotated (a "rotation" on the element), and the
whole model can be rotated by the blockstate (x/y).  Both are applied here.
"""
import math

from mc_textures import BlockModelResolver


# face name -> (normal, u axis, v axis) in Minecraft's orientation
#   north = -Z, south = +Z, east = +X, west = -X, up = +Y, down = -Y
FACE_INFO = {
    'north': ((0, 0, -1), (1, 0, 0), (0, 1, 0)),
    'south': ((0, 0, 1), (-1, 0, 0), (0, 1, 0)),
    'east':  ((1, 0, 0), (0, 0, -1), (0, 1, 0)),
    'west':  ((-1, 0, 0), (0, 0, 1), (0, 1, 0)),
    'up':    ((0, 1, 0), (1, 0, 0), (0, 0, -1)),
    'down':  ((0, -1, 0), (1, 0, 0), (0, 0, 1)),
}

# order used when emitting a box's faces
BOX_FACE_ORDER = ('south', 'north', 'up', 'down', 'east', 'west')


def _rot_point_about_origin(p, axis, angle, origin):
    """Rotate a point around an axis passing through origin."""
    x, y, z = p
    ox, oy, oz = origin
    x -= ox; y -= oy; z -= oz
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    if axis == 'x':
        y, z = y * c - z * s, y * s + z * c
    elif axis == 'y':
        x, z = x * c + z * s, z * c - x * s
    elif axis == 'z':
        x, y = x * c - y * s, x * s + y * c
    return (x + ox, y + oy, z + oz)


def _element_boxes(element):
    """Return the (possibly rotated) corner points of a model element."""
    f = tuple(v / 16.0 for v in element['from'])
    t = tuple(v / 16.0 for v in element['to'])
    corners = [
        (f[0], f[1], f[2]), (t[0], f[1], f[2]), (t[0], t[1], f[2]), (f[0], t[1], f[2]),
        (f[0], f[1], t[2]), (t[0], f[1], t[2]), (t[0], t[1], t[2]), (f[0], t[1], t[2]),
    ]
    rot = element.get('rotation')
    if rot:
        axis = rot.get('axis', 'y')
        angle = rot.get('angle', 0)
        origin = tuple(v / 16.0 for v in rot.get('origin', [8, 8, 8]))
        corners = [_rot_point_about_origin(c, axis, angle, origin) for c in corners]
    return f, t, corners


def _apply_model_rotation(corners, x_rot, y_rot):
    """Rotate all corners by the blockstate's x/y rotation (about centre)."""
    def rot(p):
        x, y, z = p
        a = x_rot % 360
        if a == 90:
            y, z = 1.0 - z, y
        elif a == 180:
            y, z = 1.0 - y, 1.0 - z
        elif a == 270:
            y, z = z, 1.0 - y
        b = y_rot % 360
        if b == 90:
            x, z = 1.0 - z, x
        elif b == 180:
            x, z = 1.0 - x, 1.0 - z
        elif b == 270:
            x, z = z, 1.0 - x
        return (x, y, z)
    return [rot(c) for c in corners]


def _uv_quad(uv, face, rot_axis=None, rot_angle=None):
    """Return the four UV corners for a face, in the order the quad uses.

    Minecraft UVs are [u1, v1, u2, v2] with v measured downwards.
    """
    u1, v1, u2, v2 = uv
    u1 /= 16.0; v1 /= 16.0; u2 /= 16.0; v2 /= 16.0

    if face == 'north':
        quad = [(u1, v2), (u2, v2), (u2, v1), (u1, v1)]
    elif face == 'south':
        quad = [(u2, v2), (u1, v2), (u1, v1), (u2, v1)]
    elif face == 'east':
        quad = [(u1, v2), (u2, v2), (u2, v1), (u1, v1)]
    elif face == 'west':
        quad = [(u2, v2), (u1, v2), (u1, v1), (u2, v1)]
    elif face == 'up':
        quad = [(u1, v2), (u2, v2), (u2, v1), (u1, v1)]
    else:  # down
        quad = [(u1, v1), (u2, v1), (u2, v2), (u1, v2)]

    if rot_axis and rot_angle:
        # rotate the UV rect around its centre, matching an element rotation
        cu, cv = (u1 + u2) / 2.0, (v1 + v2) / 2.0
        a = math.radians(rot_angle)
        c, s = math.cos(a), math.sin(a)
        out = []
        for u, v in quad:
            du, dv = u - cu, v - cv
            if rot_axis == 'y':
                du, dv = du * c + dv * s, dv * c - du * s
            elif rot_axis == 'z':
                du, dv = du * c - dv * s, du * s + dv * c
            else:
                du, dv = du, dv
            out.append((du + cu, dv + cv))
        quad = out
    return quad


class ModelGeometry:
    """Exact geometry of one block state, ready to be turned into triangles.

    Each entry is:
        (corners, face_name, normal, uv_quad, texture_ref)
    where corners are the four world-space corners of that quad.
    """

    def __init__(self, entries):
        self.entries = entries


BAMBOO_TEXTURE = 'minecraft:block/bamboo_stalk'

# Bamboo is rendered as one plain, slender 2/16 x 1 x 2/16 cuboid carrying the
# stalk texture.  The vanilla blockstate stacks four overlapping multipart
# models (bamboo1..4 plus leaf overlays), which turned each plant into a pile
# of intersecting quads and looked wrong in the atlas.  The UVs below are the
# official single-stalk model's (bamboo1_age0): a 2x16 strip for the four
# sides and the small end caps at (13,0)-(15,2) / (13,4)-(15,6).
_BAMBOO_GEO = None


def _bamboo_geometry():
    global _BAMBOO_GEO
    if _BAMBOO_GEO is not None:
        return ModelGeometry(_BAMBOO_GEO)
    x0 = 7.0 / 16.0
    x1 = 9.0 / 16.0
    z0 = 7.0 / 16.0
    z1 = 9.0 / 16.0
    corners = [
        (x0, 0.0, z0), (x1, 0.0, z0), (x1, 1.0, z0), (x0, 1.0, z0),
        (x0, 0.0, z1), (x1, 0.0, z1), (x1, 1.0, z1), (x0, 1.0, z1),
    ]
    face_uvs = (
        ('north', [0, 0, 2, 16]),
        ('south', [0, 0, 2, 16]),
        ('east', [0, 0, 2, 16]),
        ('west', [0, 0, 2, 16]),
        ('up', [13, 0, 15, 2]),
        ('down', [13, 4, 15, 6]),
    )
    entries = []
    for face_name, uv in face_uvs:
        normal, _, _ = FACE_INFO[face_name]
        quad = _face_corners(corners, face_name, normal)
        uv_quad = _uv_quad(uv, face_name)
        entries.append((quad, face_name, normal, uv_quad, BAMBOO_TEXTURE))
    _BAMBOO_GEO = entries
    return ModelGeometry(entries)


def build_model_geometry(resolver, block_id, state):
    """Build the exact per-face geometry for a block in a given state."""
    if block_id == 'minecraft:bamboo':
        return _bamboo_geometry()
    bs = resolver._blockstate(block_id)
    if not bs:
        return ModelGeometry([])

    variants = bs.get('variants')
    if variants:
        model_name, x_rot, y_rot = resolver._pick_variant(variants, state or {})
        model = resolver._model(model_name)
        entries = _entries_from_model(resolver, model, x_rot, y_rot)
        if entries:
            return ModelGeometry(entries)

    multipart = bs.get('multipart')
    if multipart:
        entries = []
        for part in multipart:
            when = part.get('when') or {}
            if not _matches(when, state or {}):
                continue
            apply = part.get('apply')
            applies = apply if isinstance(apply, list) else [apply]
            for a in applies:
                if not isinstance(a, dict) or not a.get('model'):
                    continue
                model = resolver._model(a['model'])
                entries.extend(_entries_from_model(resolver, model,
                                                  a.get('x', 0), a.get('y', 0)))
        return ModelGeometry(entries)
    return ModelGeometry([])


def _matches(when, state):
    for key, value in when.items():
        if key in state and state[key] != value:
            return False
    return True


def _entries_from_model(resolver, model, x_rot, y_rot):
    textures = model.get('textures') or {}
    entries = []
    for element in model.get('elements') or []:
        f, t, corners = _element_boxes(element)
        rot = element.get('rotation')
        rot_axis = rot.get('axis') if rot else None
        rot_angle = rot.get('angle') if rot else None

        # rotate the whole element by the blockstate rotation
        if x_rot or y_rot:
            corners = _apply_model_rotation(corners, x_rot, y_rot)

        for face_name, face in (element.get('faces') or {}).items():
            if face_name not in FACE_INFO:
                continue
            tex_ref = resolver._resolve_texture(face.get('texture'), textures)
            if tex_ref is None:
                continue
            # Overlay textures (e.g. grass_block_side_overlay) are a second
            # translucent layer drawn on top of the base face. Rendering them
            # as solid geometry would hide the base texture entirely.
            if _is_overlay(tex_ref):
                continue
            normal, u_axis, v_axis = FACE_INFO[face_name]
            # rotate the normal with the element
            if x_rot or y_rot:
                normal = _rot_dir(normal, x_rot, y_rot)

            uv = face.get('uv')
            if uv is None:
                uv = [0, 0, 16, 16]
            uv_quad = _uv_quad(uv, face_name, rot_axis, rot_angle)

            # pick the four corners of this face
            quad = _face_corners(corners, face_name, normal)

            entries.append((quad, face_name, normal, uv_quad, tex_ref))
    return entries


def _is_overlay(tex_ref):
    """True for Minecraft's second-layer translucent overlay textures."""
    return '_overlay' in (tex_ref or '')


def _rot_dir(d, x_rot, y_rot):
    x, y, z = d
    a = x_rot % 360
    if a == 90:
        y, z = -z, y
    elif a == 180:
        y, z = -y, -z
    elif a == 270:
        y, z = z, -y
    b = y_rot % 360
    if b == 90:
        x, z = z, -x
    elif b == 180:
        x, z = -x, -z
    elif b == 270:
        x, z = -z, x
    return (x, y, z)


def _face_corners(corners, face_name, normal):
    """Select the four corners of a box face, ordered counter-clockwise
    when seen from outside."""
    # corners order: 0-3 bottom (z0), 4-7 top (z1)
    #   0:(x0,y0,z0) 1:(x1,y0,z0) 2:(x1,y1,z0) 3:(x0,y1,z0)
    #   4:(x0,y0,z1) 5:(x1,y0,z1) 6:(x1,y1,z1) 7:(x0,y1,z1)
    nx, ny, nz = normal
    if ny > 0:      # up
        idx = (7, 6, 2, 3)
    elif ny < 0:    # down
        idx = (0, 1, 5, 4)
    elif nz > 0:    # south
        idx = (4, 5, 6, 7)
    elif nz < 0:    # north
        idx = (1, 0, 3, 2)
    elif nx > 0:    # east
        idx = (5, 1, 2, 6)
    else:           # west
        idx = (0, 4, 7, 3)
    return [corners[i] for i in idx]
