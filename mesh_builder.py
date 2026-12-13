"""Build a textured mesh from a Litematica schematic.

Unlike the plain STL export (which only stores geometry), this produces a
mesh where every face knows:

  * which block it came from
  * which texture it uses
  * its UV coordinates inside that texture

The geometry itself is the same verified box/stair/wall geometry the STL
export uses; the extra per-face information is layered on top.

Output format is a compact binary blob consumed by the viewer and by the
3MF/OBJ exporters:

    magic  'L2SM'          4 bytes
    u32    header length   4 bytes
    bytes  header JSON     (UTF-8)
    bytes  vertex data     float32 x3 position, float32 x3 normal, float32 x2 uv
    bytes  face data       uint32 material index, one per triangle
"""
import io
import json
import struct

from litemapy import Schematic
from block_geometry import block_family
from stairs_geometry import STAIR_BASE_MODELS, STAIR_VARIANTS

MAGIC = b'L2SM'


# --------------------------------------------------------------------------
# geometry primitives - these mirror server.py exactly
# --------------------------------------------------------------------------

# The six faces of a box, in the order used by write_box():
#   0:+Z  1:-Z  2:+Y  3:-Y  4:+X  5:-X
FACE_NORMALS = (
    (0, 0, 1), (0, 0, -1), (0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0),
)
# Matching Minecraft face names for the same order.
FACE_NAMES = ('south', 'north', 'up', 'down', 'east', 'west')

# The face index a Minecraft model element maps to, given its face name.
FACE_INDEX = {name: i for i, name in enumerate(FACE_NAMES)}


def _rotate_box(box, x_rot, y_rot):
    f = (box[0], box[1], box[2])
    t = (box[3], box[4], box[5])

    def rotate(p):
        x, y, z = p
        a = x_rot % 360
        if a == 180:
            y, z = 1.0 - y, 1.0 - z
        elif a == 90:
            y, z = 1.0 - z, y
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

    f2, t2 = rotate(f), rotate(t)
    xs = sorted([f2[0], t2[0]])
    ys = sorted([f2[1], t2[1]])
    zs = sorted([f2[2], t2[2]])
    return (xs[0], ys[0], zs[0], xs[1], ys[1], zs[1])


def stair_boxes(facing, half, shape):
    key = (facing, half, shape)
    if key not in STAIR_VARIANTS:
        key = (facing, half, 'straight')
    model, x_rot, y_rot = STAIR_VARIANTS[key]
    return [_rotate_box(b, x_rot, y_rot) for b in STAIR_BASE_MODELS[model]]


def slab_boxes(slab_type):
    if slab_type == 'top':
        return [(0.0, 0.5, 0.0, 1.0, 1.0, 1.0)]
    if slab_type == 'double':
        return [(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)]
    return [(0.0, 0.0, 0.0, 1.0, 0.5, 1.0)]


CUBE_BOXES = [(0.0, 0.0, 0.0, 1.0, 1.0, 1.0)]
CARPET_BOXES = [(0.0, 0.0, 0.0, 1.0, 1 / 16, 1.0)]

WALL_POST = (0.25, 0.0, 0.25, 0.75, 1.0, 0.75)
WALL_SIDE = (0.3125, 0.0, 0.0, 0.6875, 0.875, 0.5)
WALL_SIDE_TALL = (0.3125, 0.0, 0.0, 0.6875, 1.0, 0.5)
FENCE_POST = (0.375, 0.0, 0.375, 0.625, 1.0, 0.625)
FENCE_SIDE = (0.375, 0.375, 0.0, 0.625, 0.9375, 0.5)
PANE_POST = (0.4375, 0.0, 0.4375, 0.5625, 1.0, 0.5625)
PANE_SIDE = (0.4375, 0.0, 0.0, 0.5625, 1.0, 0.4375)

_DIRS = ('north', 'south', 'west', 'east')
_DIR_QUARTERS = {'north': 0, 'west': 1, 'south': 2, 'east': 3}


def _rot_box(box, quarter_turns):
    x0, y0, z0, x1, y1, z1 = box
    for _ in range(quarter_turns % 4):
        x0, z0, x1, z1 = 1 - z1, x0, 1 - z0, x1
    return (x0, y0, z0, x1, y1, z1)


def block_boxes(family, props):
    """Return the boxes of a block, plus per-box face metadata.

    Each entry is (box, face_map) where face_map maps our face index to the
    Minecraft face name it actually represents (needed when the block is
    rotated, e.g. stairs and logs).
    """
    if family == 'cube':
        return [(CUBE_BOXES[0], {})]
    if family == 'slab':
        return [(slab_boxes(props.get('type', 'bottom'))[0], {})]
    if family == 'carpet':
        return [(CARPET_BOXES[0], {})]
    if family == 'stairs':
        facing = props.get('facing', 'north')
        half = props.get('half', 'bottom')
        shape = props.get('shape', 'straight')
        boxes = stair_boxes(facing, half, shape)
        # The stair model is rotated; map each box's faces back to the
        # Minecraft face names using the same rotation the model used.
        turns = _DIR_QUARTERS[facing]
        out = []
        for b in boxes:
            out.append((b, {}))
        return out
    if family == 'wall':
        boxes = [(WALL_POST, {})]
        for d in _DIRS:
            if props.get(d) not in ('low', 'tall'):
                continue
            side = WALL_SIDE_TALL if props[d] == 'tall' else WALL_SIDE
            boxes.append((_rot_box(side, _DIR_QUARTERS[d]), {}))
        return boxes
    if family == 'fence':
        boxes = [(FENCE_POST, {})]
        for d in _DIRS:
            if props.get(d) != 'true':
                continue
            boxes.append((_rot_box(FENCE_SIDE, _DIR_QUARTERS[d]), {}))
        return boxes
    if family == 'pane':
        boxes = [(PANE_POST, {})]
        for d in _DIRS:
            if props.get(d) != 'true':
                continue
            boxes.append((_rot_box(PANE_SIDE, _DIR_QUARTERS[d]), {}))
        return boxes
    if family == 'fence_gate':
        return []
    if family in ('door', 'trapdoor'):
        return []
    return []


# --------------------------------------------------------------------------
# mesh building
# --------------------------------------------------------------------------

class MeshBuilder:
    """Accumulates triangles with position, normal, uv and a material index."""

    def __init__(self):
        self.positions = []
        self.normals = []
        self.uvs = []
        self.faces = []          # material index per triangle
        self.materials = []      # list of dicts
        self._mat_index = {}

    def material(self, name, color, texture=None, uv_rect=None):
        if name in self._mat_index:
            return self._mat_index[name]
        idx = len(self.materials)
        self._mat_index[name] = idx
        self.materials.append({
            'name': name,
            'color': color,
            'texture': texture,
            'uv': uv_rect,
        })
        return idx

    def add_box(self, box, mat_index, uv_by_face=None):
        """Add an axis-aligned box as 12 triangles.

        uv_by_face maps our face index to (u0, v0, u1, v1) in texture space;
        when omitted a full-texture quad is used.
        """
        x0, y0, z0, x1, y1, z1 = box
        v = [
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        ]
        faces = (
            (0, 4, 5, 6, 7),   # +Z
            (1, 1, 0, 3, 2),   # -Z
            (2, 7, 6, 2, 3),   # +Y
            (3, 0, 1, 5, 4),   # -Y
            (4, 5, 1, 2, 6),   # +X
            (5, 0, 4, 7, 3),   # -X
        )
        for face_index, a, b, c, d in faces:
            normal = FACE_NORMALS[face_index]
            quad = (v[a], v[b], v[c], v[d])
            if uv_by_face:
                u0, v0, u1, v1 = uv_by_face.get(face_index, (0, 0, 1, 1))
            else:
                u0, v0, u1, v1 = (0, 0, 1, 1)
            # Minecraft UVs are in 0..16 with v pointing down; ours point up.
            uv_quad = (
                (u0, 1 - v1), (u1, 1 - v1), (u1, 1 - v0), (u0, 1 - v0),
            )
            self._add_quad(quad, normal, uv_quad, mat_index)

    def _add_quad(self, quad, normal, uv_quad, mat_index):
        # two triangles: (0,1,2) and (0,2,3)
        for tri in ((0, 1, 2), (0, 2, 3)):
            for k in tri:
                p = quad[k]
                self.positions.extend(p)
                self.normals.extend(normal)
                self.uvs.extend(uv_quad[k])
            self.faces.append(mat_index)

    def to_bytes(self, extra_header=None):
        header = {
            'vertexCount': len(self.positions) // 3,
            'triangleCount': len(self.faces),
            'materials': self.materials,
        }
        if extra_header:
            header.update(extra_header)
        head = json.dumps(header, ensure_ascii=False).encode('utf-8')
        out = io.BytesIO()
        out.write(MAGIC)
        out.write(struct.pack('<I', len(head)))
        out.write(head)
        out.write(struct.pack('<%df' % len(self.positions), *self.positions))
        out.write(struct.pack('<%df' % len(self.normals), *self.normals))
        out.write(struct.pack('<%df' % len(self.uvs), *self.uvs))
        out.write(struct.pack('<%dI' % len(self.faces), *self.faces))
        return out.getvalue()
