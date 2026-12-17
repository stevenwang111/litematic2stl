import os
import io
import sys
import json
import struct
import tempfile
import threading
from array import array
from flask import Flask, request, send_file, jsonify, make_response
from schematic_io import (MAX_BLOCKS, MAX_CELLS, SchematicTooLarge,
                          load_schematic)
from stairs_geometry import STAIR_BASE_MODELS, STAIR_VARIANTS
from block_geometry import (block_family, is_blocked_block,
                            parse_blocked_blocks)
import config_store
import cut_service
import render_service

app = Flask(__name__, static_folder='static')

WOOL_COLORS = {
    'minecraft:white_wool': (233, 236, 239),
    'minecraft:orange_wool': (241, 148, 84),
    'minecraft:magenta_wool': (199, 78, 189),
    'minecraft:light_blue_wool': (118, 175, 219),
    'minecraft:yellow_wool': (253, 221, 36),
    'minecraft:lime_wool': (113, 191, 48),
    'minecraft:pink_wool': (243, 139, 170),
    'minecraft:gray_wool': (84, 84, 84),
    'minecraft:light_gray_wool': (159, 159, 159),
    'minecraft:cyan_wool': (41, 127, 163),
    'minecraft:purple_wool': (137, 50, 184),
    'minecraft:blue_wool': (53, 78, 169),
    'minecraft:brown_wool': (112, 69, 41),
    'minecraft:green_wool': (71, 109, 30),
    'minecraft:red_wool': (176, 46, 38),
    'minecraft:black_wool': (30, 27, 26),
}

WOOL_IDS = set(WOOL_COLORS.keys())

# Millimetres per Minecraft block. STL carries no unit field, so slicers
# interpret the coordinates as millimetres; scaling here makes the printed
# model come out at real-world size.
UNIT_SCALE = 1.0

def set_unit_scale(value):
    """Set the millimetres-per-block factor used when writing STL."""
    global UNIT_SCALE
    try:
        UNIT_SCALE = max(float(value), 0.001)
    except (TypeError, ValueError):
        UNIT_SCALE = 1.0
    return UNIT_SCALE

# Vertical shift applied to every vertex, in blocks.  Exporting a middle layer
# range would otherwise leave the part hanging in the air at its original Y and
# slicers reject it as "not on the plate"; dropping the lowest exported layer
# onto Y = 0 makes each export a printable part.
Y_OFFSET = 0.0

def set_y_offset(value):
    global Y_OFFSET
    try:
        Y_OFFSET = float(value)
    except (TypeError, ValueError):
        Y_OFFSET = 0.0
    return Y_OFFSET

# Per-thread (scale, y_offset) used while writing an STL.  The module-level
# UNIT_SCALE / Y_OFFSET globals remain for the single-request route, but the
# smart-cut exporter writes many parts for different unit sizes in concurrent
# requests, so each write runs with its own explicit context.
_stl_ctx = threading.local()


def write_triangle(buf, normal, v0, v1, v2):
    cfg = getattr(_stl_ctx, 'cfg', None)
    if cfg is not None:
        s, dy = cfg
    else:
        s = UNIT_SCALE
        dy = Y_OFFSET
    for f in normal:
        buf.write(struct.pack('<f', float(f)))
    for v in (v0, v1, v2):
        buf.write(struct.pack('<3f', float(v[0]) * s, (float(v[1]) + dy) * s,
                              float(v[2]) * s))
    buf.write(struct.pack('<H', 0))

def write_box(buf, x0, y0, z0, x1, y1, z1):
    """Write 12 triangles for an axis-aligned box.

    Vertex order is counter-clockwise when viewed from outside, so the
    winding-derived normal always matches the stored normal. This keeps the
    mesh consistently oriented, which is what makes the divergence-theorem
    volume computation (and slicer import) correct.
    """
    v = [
        (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
        (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
    ]
    faces = [
        ((0, 0, 1), v[4], v[5], v[6], v[7]),
        ((0, 0, -1), v[1], v[0], v[3], v[2]),
        ((0, 1, 0), v[7], v[6], v[2], v[3]),
        ((0, -1, 0), v[0], v[1], v[5], v[4]),
        ((1, 0, 0), v[5], v[1], v[2], v[6]),
        ((-1, 0, 0), v[0], v[4], v[7], v[3]),
    ]
    for normal, v0, v1, v2, v3 in faces:
        write_triangle(buf, normal, v0, v1, v2)
        write_triangle(buf, normal, v0, v2, v3)

def write_cube(buf, x, y, z):
    write_box(buf, x, y, z, x + 1, y + 1, z + 1)

# Neighbour offsets for the six faces of a cube, matching the face order in
# write_box: +Z, -Z, +Y, -Y, +X, -X.
_CUBE_FACE_DELTAS = ((0, 0, 1), (0, 0, -1), (0, 1, 0),
                     (0, -1, 0), (1, 0, 0), (-1, 0, 0))

def cube_exposed_faces(x, y, z, solid):
    """Number of cube faces that touch air (not another full solid cube)."""
    return sum(1 for dx, dy, dz in _CUBE_FACE_DELTAS
               if (x + dx, y + dy, z + dz) not in solid)

def write_cube_culled(buf, x, y, z, solid):
    """Write a cube, skipping faces shared with another solid cube.

    In this STL simplification every `cube` family block and every double slab
    is a full 1x1x1 box, so a face against one of those is never visible (and
    would otherwise be an internal wall the slicer has to deal with).
    """
    v = [
        (x, y, z), (x + 1, y, z), (x + 1, y + 1, z), (x, y + 1, z),
        (x, y, z + 1), (x + 1, y, z + 1), (x + 1, y + 1, z + 1), (x, y + 1, z + 1),
    ]
    faces = [
        ((x, y, z + 1), (0, 0, 1), v[4], v[5], v[6], v[7]),
        ((x, y, z - 1), (0, 0, -1), v[1], v[0], v[3], v[2]),
        ((x, y + 1, z), (0, 1, 0), v[7], v[6], v[2], v[3]),
        ((x, y - 1, z), (0, -1, 0), v[0], v[1], v[5], v[4]),
        ((x + 1, y, z), (1, 0, 0), v[5], v[1], v[2], v[6]),
        ((x - 1, y, z), (-1, 0, 0), v[0], v[4], v[7], v[3]),
    ]
    for neighbor, normal, v0, v1, v2, v3 in faces:
        if neighbor in solid:
            continue
        write_triangle(buf, normal, v0, v1, v2)
        write_triangle(buf, normal, v0, v2, v3)

def write_bamboo(buf, x, y, z):
    """Bamboo plant: a slender 2/16 x 1 x 2/16 cuboid (rough print shape)."""
    x0 = x + 7 / 16
    x1 = x + 9 / 16
    z0 = z + 7 / 16
    z1 = z + 9 / 16
    write_box(buf, x0, y, z0, x1, y + 1, z1)

def write_slab(buf, x, y, z, slab_type):
    """bottom: y 0-0.5, top: y 0.5-1, double: full."""
    if slab_type == 'top':
        write_box(buf, x, y + 0.5, z, x + 1, y + 1, z + 1)
    elif slab_type == 'double':
        write_cube(buf, x, y, z)
    else:
        write_box(buf, x, y, z, x + 1, y + 0.5, z + 1)

def write_carpet(buf, x, y, z):
    """Carpet is a 1/16-high layer sitting on the block floor."""
    write_box(buf, x, y, z, x + 1, y + 1 / 16, z + 1)

# --- wall / fence / pane geometry -------------------------------------------
# Official model dimensions (Minecraft 1.21.11 client):
#   wall post      x/z 0.25..0.75,  y 0..1
#   wall side      x 0.3125..0.6875, y 0..0.875, z 0..0.5
#   wall side tall x 0.3125..0.6875, y 0..1,     z 0..0.5
#   fence post     x/z 0.375..0.625, y 0..1
#   fence side     x 0.375..0.625,   y 0.375..0.9375, z 0..0.5 (arm)
#   pane post      x/z 0.4375..0.5625, y 0..1
#   pane side      x 0.4375..0.5625,   y 0..1, z 0..0.4375
WALL_POST = (0.25, 0.0, 0.25, 0.75, 1.0, 0.75)
WALL_SIDE = (0.3125, 0.0, 0.0, 0.6875, 0.875, 0.5)
WALL_SIDE_TALL = (0.3125, 0.0, 0.0, 0.6875, 1.0, 0.5)
FENCE_POST = (0.375, 0.0, 0.375, 0.625, 1.0, 0.625)
FENCE_SIDE = (0.375, 0.375, 0.0, 0.625, 0.9375, 0.5)
PANE_POST = (0.4375, 0.0, 0.4375, 0.5625, 1.0, 0.5625)
PANE_SIDE = (0.4375, 0.0, 0.0, 0.5625, 1.0, 0.4375)

# Direction helpers: north = -Z, south = +Z, west = -X, east = +X
_DIRS = ('north', 'south', 'west', 'east')

def _rot_box(box, quarter_turns):
    """Rotate a box around the block's vertical axis by 90*quarter_turns.

    Quarter turns are applied so that the box's 'depth' axis points toward
    the requested direction.
    """
    x0, y0, z0, x1, y1, z1 = box
    for _ in range(quarter_turns % 4):
        # rotate 90 deg about Y: (x, z) -> (1 - z, x)
        x0, z0, x1, z1 = 1 - z1, x0, 1 - z0, x1
    return (x0, y0, z0, x1, y1, z1)

def _dir_quarter_turns(direction):
    """Quarter turns needed to point the model's -Z face at `direction`."""
    return {'north': 0, 'west': 1, 'south': 2, 'east': 3}[direction]

def write_wall(buf, x, y, z, state):
    """Wall: centre post plus a side panel for each connected neighbour."""
    write_box(buf, x + WALL_POST[0], y + WALL_POST[1], z + WALL_POST[2],
              x + WALL_POST[3], y + WALL_POST[4], z + WALL_POST[5])
    for d in _DIRS:
        if state.get(d) not in ('low', 'tall'):
            continue
        side = WALL_SIDE_TALL if state[d] == 'tall' else WALL_SIDE
        turns = _dir_quarter_turns(d)
        bx0, by0, bz0, bx1, by1, bz1 = _rot_box(side, turns)
        write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

def write_fence(buf, x, y, z, state):
    """Fence: centre post plus arms towards connected neighbours."""
    write_box(buf, x + FENCE_POST[0], y + FENCE_POST[1], z + FENCE_POST[2],
              x + FENCE_POST[3], y + FENCE_POST[4], z + FENCE_POST[5])
    for d in _DIRS:
        if state.get(d) != 'true':
            continue
        turns = _dir_quarter_turns(d)
        bx0, by0, bz0, bx1, by1, bz1 = _rot_box(FENCE_SIDE, turns)
        write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

def write_pane(buf, x, y, z, state):
    """Glass pane / iron bars: centre post plus side panels."""
    write_box(buf, x + PANE_POST[0], y + PANE_POST[1], z + PANE_POST[2],
              x + PANE_POST[3], y + PANE_POST[4], z + PANE_POST[5])
    for d in _DIRS:
        if state.get(d) != 'true':
            continue
        turns = _dir_quarter_turns(d)
        bx0, by0, bz0, bx1, by1, bz1 = _rot_box(PANE_SIDE, turns)
        write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

def write_fence_gate(buf, x, y, z, state):
    """Fence gate: a thin closed frame in the plane of its facing."""
    facing = state.get('facing', 'north')
    open_ = state.get('open', 'false') == 'true'
    in_wall = state.get('in_wall', 'false') == 'true'
    turns = _dir_quarter_turns(facing)
    parts = [
        (0.0, 0.312, 0.4375, 0.125, 1.0, 0.5625),
        (0.875, 0.312, 0.4375, 1.0, 1.0, 0.5625),
        (0.375, 0.375, 0.4375, 0.5, 0.9375, 0.5625),
        (0.5, 0.375, 0.4375, 0.625, 0.9375, 0.5625),
        (0.125, 0.375, 0.4375, 0.375, 0.5625, 0.5625),
        (0.125, 0.75, 0.4375, 0.375, 0.9375, 0.5625),
        (0.625, 0.375, 0.4375, 0.875, 0.5625, 0.5625),
        (0.625, 0.75, 0.4375, 0.875, 0.9375, 0.5625),
    ]
    if open_:
        # an open gate swings out of the block
        parts = [
            (0.0, 0.0, 0.4375, 0.125, 1.0, 0.5625),
            (0.0, 0.375, 0.4375, 0.125, 0.9375, 1.0),
            (0.0, 0.375, 0.8125, 0.125, 0.5625, 1.0),
            (0.0, 0.75, 0.4375, 0.125, 0.9375, 1.0),
        ]
    if in_wall:
        parts = [(p[0] + 0.1875, p[1], p[2], p[3] + 0.1875, p[4], p[5]) for p in parts]
    for p in parts:
        bx0, by0, bz0, bx1, by1, bz1 = _rot_box(p, turns)
        write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

# Official door / trapdoor dimensions (Minecraft 1.21.11 client):
#   door leaf      x 0..0.1875, y 0..1 (per half), z 0..1
#   trapdoor       full 1x1 plate, height 0.1875
DOOR_LEAF = (0.0, 0.0, 0.0, 0.1875, 1.0, 1.0)
TRAPDOOR_BOTTOM = (0.0, 0.0, 0.0, 1.0, 0.1875, 1.0)
TRAPDOOR_TOP = (0.0, 0.8125, 0.0, 1.0, 1.0, 1.0)
TRAPDOOR_OPEN = (0.0, 0.0, 0.8125, 1.0, 1.0, 1.0)

def write_door(buf, x, y, z, state):
    """Door: a thin leaf filling the block, hinged on the left or right."""
    facing = state.get('facing', 'north')
    hinge = state.get('hinge', 'left')
    half = state.get('half', 'lower')
    open_ = state.get('open', 'false') == 'true'
    turns = _dir_quarter_turns(facing)
    if hinge == 'right':
        turns = (turns + 2) % 4
    if open_:
        # an open door lies flat against the neighbouring block
        leaf = (0.0, 0.0, 0.0, 1.0, 1.0, 0.1875)
    else:
        leaf = DOOR_LEAF
    bx0, by0, bz0, bx1, by1, bz1 = _rot_box(leaf, turns)
    if half == 'lower':
        by0, by1 = by0, by1
    else:
        by0, by1 = by0, by1
    write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

def write_trapdoor(buf, x, y, z, state):
    """Trapdoor: a horizontal plate covering the whole block footprint."""
    half = state.get('half', 'bottom')
    open_ = state.get('open', 'false') == 'true'
    if open_:
        plate = TRAPDOOR_OPEN
    elif half == 'top':
        plate = TRAPDOOR_TOP
    else:
        plate = TRAPDOOR_BOTTOM
    write_box(buf, x + plate[0], y + plate[1], z + plate[2],
              x + plate[3], y + plate[4], z + plate[5])

def _rotate_box(box, x_rot, y_rot):
    """Apply Minecraft model rotations (x then y) around the block centre."""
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
    """Return the list of boxes (x0,y0,z0,x1,y1,z1) making up a stair block.

    Geometry is derived from the official Minecraft client models, so all
    40 facing/half/shape combinations are exact.
    """
    key = (facing, half, shape)
    if key not in STAIR_VARIANTS:
        key = (facing, half, 'straight')
    model, x_rot, y_rot = STAIR_VARIANTS[key]
    return [_rotate_box(b, x_rot, y_rot) for b in STAIR_BASE_MODELS[model]]

def write_stair(buf, x, y, z, facing, half, shape):
    for bx0, by0, bz0, bx1, by1, bz1 in stair_boxes(facing, half, shape):
        write_box(buf, x + bx0, y + by0, z + bz0, x + bx1, y + by1, z + bz1)

def _state_props(block):
    """Extract the blockstate properties of a litemapy BlockState as a dict.

    litemapy exposes `properties` as a *method* returning dict_items, so it
    has to be called before iterating.
    """
    props = {}
    try:
        items = block.properties()
    except (AttributeError, TypeError):
        return props
    try:
        for k, v in items:
            props[k] = str(v)
    except (TypeError, ValueError):
        return {}
    return props

def entry_triangles(entry):
    kind = entry[0]
    if kind == 'cube':
        return 12
    elif kind == 'slab':
        return 12
    elif kind == 'carpet':
        return 12
    elif kind == 'stair':
        facing, half, shape = entry[4], entry[5], entry[6]
        return len(stair_boxes(facing, half, shape)) * 12
    elif kind == 'wall':
        # post + one panel per connected side
        st = entry[4]
        return 12 * (1 + sum(1 for d in _DIRS if st.get(d) in ('low', 'tall')))
    elif kind == 'fence':
        st = entry[4]
        return 12 * (1 + sum(1 for d in _DIRS if st.get(d) == 'true'))
    elif kind == 'pane':
        st = entry[4]
        return 12 * (1 + sum(1 for d in _DIRS if st.get(d) == 'true'))
    elif kind == 'fence_gate':
        st = entry[4]
        if st.get('open', 'false') == 'true':
            return 12 * 4
        return 12 * 8
    elif kind == 'door':
        return 12
    elif kind == 'trapdoor':
        return 12
    elif kind == 'bamboo':
        return 12
    return 0

def _stl_bytes(entries, unit_scale, seat=True):
    """Serialise STL entries to a binary STL, culling shared cube faces.

    The scale and the seating shift run in a thread-local context so
    concurrent piece exports never share state.
    """
    # Full 1x1x1 solids in this STL writer's simplified geometry: the `cube`
    # family and double slabs.  Anything else stays a partial shape and never
    # hides a neighbour's face.
    solid = set()
    for e in entries:
        if e[0] == 'cube' or (e[0] == 'slab' and e[4] == 'double'):
            solid.add((e[1], e[2], e[3]))

    def emitted_triangles(e):
        kind = e[0]
        if kind == 'cube' or (kind == 'slab' and e[4] == 'double'):
            return cube_exposed_faces(e[1], e[2], e[3], solid) * 2
        return entry_triangles(e)

    tri_count = sum(emitted_triangles(e) for e in entries)
    if tri_count == 0:
        raise ValueError('empty_layer_range')

    lowest = min((e[2] for e in entries), default=0)

    buf = io.BytesIO()
    buf.write(b'\x00' * 80)
    buf.write(struct.pack('<I', tri_count))

    prev = getattr(_stl_ctx, 'cfg', None)
    _stl_ctx.cfg = (float(unit_scale), (-lowest if seat else 0.0))
    try:
        for e in entries:
            kind = e[0]
            if kind == 'cube':
                write_cube_culled(buf, e[1], e[2], e[3], solid)
            elif kind == 'slab':
                if e[4] == 'double':
                    write_cube_culled(buf, e[1], e[2], e[3], solid)
                else:
                    write_slab(buf, e[1], e[2], e[3], e[4])
            elif kind == 'carpet':
                write_carpet(buf, e[1], e[2], e[3])
            elif kind == 'stair':
                write_stair(buf, e[1], e[2], e[3], e[4], e[5], e[6])
            elif kind == 'wall':
                write_wall(buf, e[1], e[2], e[3], e[4])
            elif kind == 'fence':
                write_fence(buf, e[1], e[2], e[3], e[4])
            elif kind == 'pane':
                write_pane(buf, e[1], e[2], e[3], e[4])
            elif kind == 'fence_gate':
                write_fence_gate(buf, e[1], e[2], e[3], e[4])
            elif kind == 'door':
                write_door(buf, e[1], e[2], e[3], e[4])
            elif kind == 'trapdoor':
                write_trapdoor(buf, e[1], e[2], e[3], e[4])
            elif kind == 'bamboo':
                write_bamboo(buf, e[1], e[2], e[3])
    finally:
        _stl_ctx.cfg = prev
    return buf.getvalue()


def _entry_for_state(x, y, z, st):
    """One STL entry tuple for a block state (same kinds as litematic_to_stl)."""
    bid = st.bid
    if bid == 'minecraft:bamboo':
        return ('bamboo', x, y, z)
    family = st.family
    props = st.props or {}
    if family == 'cube':
        return ('cube', x, y, z)
    if family == 'slab':
        return ('slab', x, y, z, props.get('type', 'bottom'))
    if family == 'carpet':
        return ('carpet', x, y, z)
    if family == 'stairs':
        return ('stair', x, y, z, props.get('facing', 'north'),
                props.get('half', 'bottom'), props.get('shape', 'straight'))
    if family in ('wall', 'fence', 'pane', 'fence_gate', 'door', 'trapdoor'):
        return (family, x, y, z, props)
    return None


def cells_to_stl_entries(model, cell_list):
    """Build STL entries for a subset of a CellModel's cells."""
    states = model.states
    cells = model.cells
    entries = []
    for x, y, z in sorted(cell_list, key=lambda c: (c[1], c[0], c[2])):
        st = states[cells[(x, y, z)]]
        entry = _entry_for_state(x, y, z, st)
        if entry is not None:
            entries.append(entry)
    return entries


def build_piece_stl(model, cell_list, seat=True, unit_scale=None):
    """Binary STL bytes for one smart-cut part (simplified box geometry)."""
    if unit_scale is None:
        unit_scale = UNIT_SCALE
    entries = cells_to_stl_entries(model, cell_list)
    return _stl_bytes(entries, unit_scale, seat)


def litematic_to_stl(filepath, y_min=None, y_max=None, seat=True,
                     blocked=None):
    """Write a binary STL.  ``y_min``/``y_max`` bound the layers inclusively.

    ``seat`` drops the lowest exported layer onto Y = 0 so the part prints on
    the plate instead of hovering at its schematic height.  ``blocked`` lists
    extra user block ids that are skipped entirely (neither printed nor used
    as occluders).
    """
    schem = load_schematic(filepath, y_min=y_min, y_max=y_max)
    blocked = parse_blocked_blocks(blocked)

    entries = []
    skipped = {}
    for region in schem.regions.values():
        for x in region.range_x():
            for y in region.range_y():
                if y_min is not None and y < y_min:
                    continue
                if y_max is not None and y > y_max:
                    continue
                for z in range(region.range_z().start, region.range_z().stop):
                    block = region[x, y, z]
                    bid = block.id
                    if not bid or bid == 'minecraft:air':
                        continue
                    if is_blocked_block(bid, blocked):
                        continue
                    if bid == 'minecraft:bamboo':
                        entries.append(('bamboo', x, y, z))
                        continue
                    family = block_family(bid)
                    if family == 'none':
                        skipped[bid] = skipped.get(bid, 0) + 1
                        continue
                    props = _state_props(block)
                    if family == 'cube':
                        entries.append(('cube', x, y, z))
                    elif family == 'slab':
                        entries.append(('slab', x, y, z, props.get('type', 'bottom')))
                    elif family == 'carpet':
                        entries.append(('carpet', x, y, z))
                    elif family == 'stairs':
                        entries.append(('stair', x, y, z,
                                        props.get('facing', 'north'),
                                        props.get('half', 'bottom'),
                                        props.get('shape', 'straight')))
                    elif family == 'wall':
                        entries.append(('wall', x, y, z, props))
                    elif family == 'fence':
                        entries.append(('fence', x, y, z, props))
                    elif family == 'pane':
                        entries.append(('pane', x, y, z, props))
                    elif family == 'fence_gate':
                        entries.append(('fence_gate', x, y, z, props))
                    elif family == 'door':
                        entries.append(('door', x, y, z, props))
                    elif family == 'trapdoor':
                        entries.append(('trapdoor', x, y, z, props))

    data = _stl_bytes(entries, UNIT_SCALE, seat)
    lowest = min((e[2] for e in entries), default=0)
    set_y_offset(-lowest if seat else 0.0)
    return data

@app.route('/')
def index():
    return app.send_static_file('index.html')

@app.route('/api/config', methods=['GET'])
def api_config_get():
    cfg = config_store.load_config()
    cfg['status'] = render_service.resolver_status()
    return jsonify(cfg)

@app.route('/api/config', methods=['POST'])
def api_config_set():
    data = request.get_json(silent=True) or {}
    values = {}
    for section in ('minecraft', 'render', 'export'):
        if isinstance(data.get(section), dict):
            values[section] = data[section]
    cfg = config_store.save_config(values)
    cfg['status'] = render_service.resolver_status()
    return jsonify(cfg)

@app.route('/api/atlas', methods=['POST'])
def api_atlas():
    """Return a texture atlas PNG for the given texture references."""
    data = request.get_json(silent=True) or {}
    refs = data.get('textures') or []
    size = data.get('size')
    if size is not None:
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = None
    png, rects = render_service.build_atlas(refs, size)
    if png is None:
        return jsonify({'error': 'no textures'}), 404
    resp = jsonify({
        'rects': {k: list(v) for k, v in rects.items()},
        'width': 0,
    })
    resp.headers['X-Atlas-Rects'] = ''
    return _atlas_response(png, rects)

def _atlas_response(png, rects):
    """Atlas PNG plus its rect map, delivered as one multipart-ish payload."""
    resp = make_response(png)
    resp.mimetype = 'image/png'
    resp.headers['X-Atlas-Rects'] = json.dumps(
        {k: list(v) for k, v in rects.items()}, separators=(',', ':'))
    return resp

def _floats_to_bytes(values):
    """Little-endian float32 bytes for a mesh buffer.

    ``build_colored_mesh`` returns ``array('f')``, whose buffer already is what
    the client parses, so it is written straight out.  Packing with
    ``struct.pack(..., *values)`` instead would build a temporary tuple with one
    element per float -- tens of millions of them for a large blueprint.
    """
    if isinstance(values, array) and sys.byteorder == 'little':
        return values.tobytes()
    return struct.pack('<%df' % len(values), *values)


def _too_large_response(exc):
    """413 for a blueprint beyond what the mesh pipeline can preview."""
    return jsonify({
        'error': 'schematic_too_large',
        'cells': exc.cells,
        'blocks': exc.blocks,
        'maxCells': MAX_CELLS,
        'maxBlocks': MAX_BLOCKS,
    }), 413


def _uints_to_bytes(values):
    """Little-endian uint32 bytes; see :func:`_floats_to_bytes`."""
    if isinstance(values, array) and sys.byteorder == 'little':
        return values.tobytes()
    return struct.pack('<%dI' % len(values), *values)


def _array_to_bytes(values):
    """Little-endian bytes for any typed array (e.g. 'H' or 'i')."""
    if not isinstance(values, array):
        return values.tobytes() if hasattr(values, 'tobytes') else bytes(values)
    if sys.byteorder == 'little':
        return values.tobytes()
    copy = array(values.typecode, values)
    copy.byteswap()
    return copy.tobytes()


@app.route('/api/mesh', methods=['POST'])
def api_mesh():
    """Convert a schematic into a textured mesh blob."""
    if 'file' not in request.files:
        return 'No file uploaded', 400
    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400

    if render_service.get_resolver() is None:
        return jsonify({'error': 'minecraft_not_configured'}), 503

    blocked = blocked_params()
    temp_path = os.path.join(tempfile.gettempdir(), 'litematic_mesh_' + file.filename)
    file.save(temp_path)
    try:
        try:
            data = render_service.build_colored_mesh(
                temp_path, with_support=True, blocked=blocked,
                with_block_info=True)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
        if data is None:
            return jsonify({'error': 'conversion_failed'}), 500
        positions = data['positions']
        normals = data['normals']
        uvs = data['uvs']
        faces = data['faces']
        materials = data['materials']
        support = data.get('support') or {}
    finally:
        os.remove(temp_path)
    if not faces:
        return jsonify({'error': 'empty_model'}), 400

    refs = [m['texture'] for m in materials if m.get('texture')]
    png, rects = render_service.build_atlas(refs)
    for m in materials:
        if m.get('texture') in rects:
            m['uv'] = list(rects[m['texture']])

    floating = support.get('floating') or []
    overhang = support.get('overhang') or []
    header = {
        'vertexCount': len(positions) // 3,
        'triangleCount': len(faces),
        'materials': materials,
        'atlas': 'atlas.png' if png else None,
        'support': {'floating': len(floating), 'overhang': len(overhang)},
        'blockedCount': data.get('blockedCount', 0),
        'blockPalette': data.get('blockPalette', []),
        # [[y, triangleCount], ...] ascending: the client slices by moving the
        # geometry draw range, which needs the triangles grouped by layer.
        'layers': data['layers'],
        'layerRange': data['layerRange'],
    }
    head = json.dumps(header, ensure_ascii=False).encode('utf-8')
    body = io.BytesIO()
    body.write(b'L2SM')
    body.write(struct.pack('<I', len(head)))
    body.write(head)
    body.write(_floats_to_bytes(positions))
    body.write(_floats_to_bytes(normals))
    body.write(_floats_to_bytes(uvs))
    body.write(_uints_to_bytes(faces))
    # support flags: one <4i> per block, (x, y, z, kind), kind 0 = floating,
    # 1 = overhang.  Sent as binary so a schematic with thousands of problem
    # blocks does not bloat the JSON header.
    issues = [(x, y, z, 0) for x, y, z in floating]
    issues += [(x, y, z, 1) for x, y, z in overhang]
    body.write(struct.pack('<I', len(issues)))
    for x, y, z, kind in issues:
        body.write(struct.pack('<4i', x, y, z, kind))
    # Pick table for hover labels / block outline:
    #   uint32 recordCount
    #   int32  cells[recordCount * 3]      (x, y, z per block record)
    #   uint16 paletteIdx[recordCount]
    #   uint32 triangleBlockCount          (== triangleCount)
    #   uint32 blockRecord[triangleBlockCount]
    if data.get('blockPalette') is not None:
        cells = data['blockCells']
        pal = data['blockPaletteIdx']
        tri_blocks = data['triangleBlocks']
        body.write(struct.pack('<I', len(pal)))
        body.write(_array_to_bytes(cells))
        body.write(_array_to_bytes(pal))
        body.write(struct.pack('<I', len(tri_blocks)))
        body.write(_array_to_bytes(tri_blocks))
    mesh_bytes = body.getvalue()

    if png is None:
        return send_file(io.BytesIO(mesh_bytes), mimetype='application/octet-stream')

    # pack the mesh and the atlas into a zip so the client gets both at once
    import zipfile
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('mesh.bin', mesh_bytes)
        z.writestr('atlas.png', png)
    return send_file(io.BytesIO(zip_buf.getvalue()), mimetype='application/zip')

def layer_params():
    """Read the optional closed layer interval from the multipart form.

    Both bounds are inclusive Minecraft Y levels; missing/blank means "open".
    Returns (None, None) when the request asks for the whole model.
    """
    def _bound(name):
        raw = request.form.get(name)
        if raw is None or str(raw).strip() == '':
            return None
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            return None

    low, high = _bound('layer_min'), _bound('layer_max')
    if low is not None and high is not None and low > high:
        low, high = high, low
    return low, high


def layer_suffix(low, high):
    if low is None and high is None:
        return ''
    return '_y%s-%s' % ('?' if low is None else low, '?' if high is None else high)


def seat_flag():
    """Whether to drop the exported part onto Y = 0 (default yes)."""
    raw = request.form.get('seat')
    if raw is None:
        return True
    return str(raw).strip().lower() not in ('0', 'false', 'off', 'no', '')


def blocked_params():
    """Extra user-blocked block ids sent with the multipart form."""
    return parse_blocked_blocks(request.form.get('blocked') or '')


@app.route('/api/export/3mf', methods=['POST'])
def api_export_3mf():
    if 'file' not in request.files:
        return 'No file uploaded', 400
    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400
    if render_service.get_resolver() is None:
        return jsonify({'error': 'minecraft_not_configured'}), 503

    low, high = layer_params()
    seat = seat_flag()
    blocked = blocked_params()
    temp_path = os.path.join(tempfile.gettempdir(), 'litematic_3mf_' + file.filename)
    file.save(temp_path)
    try:
        try:
            data = render_service.export_3mf(temp_path, low, high, seat=seat,
                                             blocked=blocked)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
    finally:
        os.remove(temp_path)
    if data is None:
        return jsonify({'error': 'empty_layer_range'}), 400

    stem = os.path.splitext(file.filename)[0]
    return send_file(
        io.BytesIO(data),
        mimetype='model/3mf',
        as_attachment=True,
        download_name=stem + layer_suffix(low, high) + '.3mf'
    )

@app.route('/convert', methods=['POST'])
def convert():
    if 'file' not in request.files:
        return 'No file uploaded', 400

    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400

    low, high = layer_params()
    seat = seat_flag()
    blocked = blocked_params()
    temp_path = os.path.join(tempfile.gettempdir(), 'litematica_' + file.filename)
    file.save(temp_path)

    try:
        set_unit_scale(config_store.unit_mm())
        try:
            stl_data = litematic_to_stl(temp_path, low, high, seat=seat,
                                        blocked=blocked)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
        except ValueError:
            return jsonify({'error': 'empty_layer_range'}), 400
        stem = os.path.splitext(file.filename)[0]
        return send_file(
            io.BytesIO(stl_data),
            mimetype='application/octet-stream',
            as_attachment=True,
            download_name=stem + layer_suffix(low, high) + '.stl'
        )
    finally:
        os.remove(temp_path)

# ---------------------------------------------------------------------------
# smart cutting: plan / preview / export
# ---------------------------------------------------------------------------

def _cut_temp_path(file):
    temp_path = os.path.join(tempfile.gettempdir(),
                             'litematic_cut_' + os.path.basename(file.filename))
    file.save(temp_path)
    return temp_path


def _form_flag(name, default=True):
    raw = request.form.get(name)
    if raw is None:
        return default
    return str(raw).strip().lower() not in ('0', 'false', 'off', 'no', '')


def _cuts_from_form(model):
    """None means auto-detect; a present field is the user's cut selection.

    ``cuts=[]`` disables floor cuts entirely (one whole-model part).
    """
    if 'cuts' not in request.form:
        return None
    return cut_service.normalize_cuts(model, request.form.get('cuts') or '')


def _load_cut_model(temp_path, blocked):
    return cut_service.load_cells(temp_path, blocked=blocked)


@app.route('/api/cut/plan', methods=['POST'])
def api_cut_plan():
    """Return the smart-cut plan as JSON (no meshes built)."""
    if 'file' not in request.files:
        return 'No file uploaded', 400
    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400
    blocked = blocked_params()
    decor = _form_flag('decor', True)
    temp_path = _cut_temp_path(file)
    try:
        try:
            model = _load_cut_model(temp_path, blocked)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
        except ValueError:
            return jsonify({'error': 'empty_model'}), 400
        cuts = _cuts_from_form(model)
        plan = cut_service.build_plan(model, cuts=cuts, decor=decor)
        return jsonify(cut_service.public_plan(plan))
    finally:
        os.remove(temp_path)


@app.route('/api/cut/preview', methods=['POST'])
def api_cut_preview():
    """Per-part preview geometry: header plan + block-space positions."""
    if 'file' not in request.files:
        return 'No file uploaded', 400
    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400
    resolver = render_service.get_resolver()
    if resolver is None:
        return jsonify({'error': 'minecraft_not_configured'}), 503
    blocked = blocked_params()
    decor = _form_flag('decor', True)
    temp_path = _cut_temp_path(file)
    try:
        try:
            model = _load_cut_model(temp_path, blocked)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
        except ValueError:
            return jsonify({'error': 'empty_model'}), 400
        cuts = _cuts_from_form(model)
        plan = cut_service.build_plan(model, cuts=cuts, decor=decor)
        try:
            data = cut_service.build_preview(model, plan, resolver)
        except ValueError:
            return jsonify({'error': 'empty_model'}), 400
        return send_file(io.BytesIO(data), mimetype='application/octet-stream')
    finally:
        os.remove(temp_path)


@app.route('/api/cut/export', methods=['POST'])
def api_cut_export():
    """Export every part as STL / 3MF inside a zip with manifest + readme."""
    if 'file' not in request.files:
        return 'No file uploaded', 400
    file = request.files['file']
    if file.filename == '':
        return 'No file selected', 400
    fmt = (request.form.get('format') or 'stl').strip().lower()
    if fmt not in ('stl', '3mf', 'both'):
        fmt = 'stl'
    resolver = None
    if fmt in ('3mf', 'both'):
        resolver = render_service.get_resolver()
        if resolver is None:
            return jsonify({'error': 'minecraft_not_configured'}), 503
    blocked = blocked_params()
    decor = _form_flag('decor', True)
    seat = seat_flag()
    unit = config_store.unit_mm()
    stem = os.path.splitext(file.filename)[0]
    temp_path = _cut_temp_path(file)
    try:
        try:
            model = _load_cut_model(temp_path, blocked)
        except SchematicTooLarge as exc:
            return _too_large_response(exc)
        except ValueError:
            return jsonify({'error': 'empty_model'}), 400
        cuts = _cuts_from_form(model)
        plan = cut_service.build_plan(model, cuts=cuts, decor=decor)
        try:
            data = cut_service.build_export_zip(
                model, plan, fmt, seat, unit, resolver, stem,
                build_piece_stl, name=stem)
        except ValueError as exc:
            return jsonify({'error': str(exc) or 'empty_model'}), 400
        except RuntimeError as exc:
            return jsonify({'error': str(exc) or 'minecraft_not_configured'}), 503
        return send_file(
            io.BytesIO(data),
            mimetype='application/zip',
            as_attachment=True,
            download_name=stem + '_parts.zip'
        )
    finally:
        os.remove(temp_path)


if __name__ == '__main__':
    app.run(host='localhost', port=8081, debug=True)
