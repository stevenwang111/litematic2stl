"""Server-side support for textured / coloured rendering.

Holds the Minecraft resolver (built lazily from the configured path), builds
texture atlases on demand and converts a schematic into a mesh that carries
per-face texture information.
"""
import io
import json
import math
import os
import threading
from array import array

from PIL import Image

import config_store
from mc_textures import (BlockModelResolver, average_color, downscale,
                          find_client_jar, find_resource_packs)
from model_geometry import build_model_geometry
from threemf import build_3mf

_lock = threading.RLock()
_resolver = None
_resolver_key = None
_atlas_cache = {}
# Resolved geometry per block state, shared by full-model meshing and the
# per-piece meshes the smart-cut feature builds.  Keys are
# (block_id, sorted state properties); cleared whenever the resolver rebuilds.
_geom_cache = {}


def get_resolver():
    """Return the shared BlockModelResolver, rebuilding it when the config
    changes."""
    global _resolver, _resolver_key
    cfg = config_store.load_config().get('minecraft', {})
    mc_path = (cfg.get('path') or '').strip()
    pack = (cfg.get('resourcepack') or '').strip()

    jar = find_client_jar(mc_path) if mc_path else None
    if not jar:
        return None

    packs = []
    if pack and os.path.isfile(pack):
        packs.append(pack)
    else:
        for p in find_resource_packs(mc_path):
            packs.append(p)

    key = (jar, tuple(packs))
    with _lock:
        if _resolver is not None and _resolver_key == key:
            return _resolver
        if _resolver is not None:
            _resolver.close()
        _resolver = BlockModelResolver(jar, packs)
        _resolver_key = key
        _atlas_cache.clear()
        _geom_cache.clear()
        return _resolver


def resolver_status():
    """Describe the current Minecraft setup for the UI."""
    cfg = config_store.load_config().get('minecraft', {})
    mc_path = (cfg.get('path') or '').strip()
    pack = (cfg.get('resourcepack') or '').strip()
    info = {
        'path': mc_path,
        'resourcepack': pack,
        'textureSize': config_store.texture_size(),
        'jar': None,
        'packs': [],
        'ready': False,
    }
    if not mc_path:
        return info
    jar = find_client_jar(mc_path)
    info['jar'] = jar
    info['packs'] = find_resource_packs(mc_path)
    if jar:
        info['ready'] = True
    return info


# --------------------------------------------------------------------------
# texture atlas
# --------------------------------------------------------------------------

def build_atlas(texture_refs, size=None):
    """Pack the given textures into a single PNG atlas.

    Returns (png_bytes, {texture_ref: (u0, v0, u1, v1)}) in normalised atlas
    coordinates.  `size` is the pixel size each texture is scaled to; 0 keeps
    the original resolution.
    """
    if size is None:
        size = config_store.texture_size()

    refs = sorted({r for r in texture_refs if r})
    if not refs:
        return None, {}

    key = (tuple(refs), size)
    with _lock:
        if key in _atlas_cache:
            return _atlas_cache[key]

    resolver = get_resolver()
    if resolver is None:
        return None, {}

    tiles = []
    for ref in refs:
        data = resolver.texture_bytes(ref)
        if data is None:
            continue
        try:
            img = Image.open(io.BytesIO(data)).convert('RGBA')
        except Exception:
            continue
        if size and img.size != (size, size):
            img = img.resize((size, size), Image.LANCZOS)
        tint = BIOME_TINT.get(ref)
        if tint is not None:
            img = _apply_tint(img, tint)
        tiles.append((ref, img))
    if not tiles:
        return None, {}

    # Pack the tiles into a roughly square atlas. A single long row would
    # leave the mipmap levels so small that neighbouring tiles bleed into
    # each other, which shows up as diagonal streaks on the model.
    cell = tiles[0][1].size[0]
    count = len(tiles)
    cols = int(math.ceil(math.sqrt(count)))
    rows = int(math.ceil(count / cols))
    # round the dimensions up to a power of two for better GPU behaviour
    def pot(v):
        p = 1
        while p < v:
            p *= 2
        return p
    atlas_w = pot(cols * cell)
    atlas_h = pot(rows * cell)

    atlas = Image.new('RGBA', (atlas_w, atlas_h), (0, 0, 0, 0))
    rects = {}
    for i, (ref, img) in enumerate(tiles):
        col = i % cols
        row = i // cols
        x = col * cell
        y = row * cell
        atlas.paste(img, (x, y))
        # Return the rectangle in GL texture space (v grows upwards), which is
        # what the front end samples with. The PNG stores rows top-down, so
        # the vertical range has to be mirrored here.
        rects[ref] = (x / atlas_w,
                      1.0 - (y + cell) / atlas_h,
                      (x + cell) / atlas_w,
                      1.0 - y / atlas_h)

    out = io.BytesIO()
    atlas.save(out, format='PNG')
    data = out.getvalue()

    with _lock:
        _atlas_cache[key] = (data, rects)
    return data, rects


# Blocks whose texture is a greyscale mask that Minecraft tints at runtime
# using the biome colour. The average of such a texture is useless (grey),
# so the flat-colour mode uses a representative tint instead.
BIOME_TINT = {
    'minecraft:block/grass_block_top': (106, 170, 64),
    'minecraft:block/grass_block_side_overlay': (106, 170, 64),
    'minecraft:block/leaves': (60, 140, 40),
    'minecraft:block/oak_leaves': (60, 140, 40),
    'minecraft:block/birch_leaves': (110, 160, 80),
    'minecraft:block/jungle_leaves': (50, 160, 45),
    'minecraft:block/spruce_leaves': (60, 110, 50),
    'minecraft:block/dark_oak_leaves': (40, 110, 35),
    'minecraft:block/acacia_leaves': (110, 155, 60),
    'minecraft:block/vine': (60, 120, 45),
    'minecraft:block/lily_pad': (60, 140, 50),
    'minecraft:block/water_still': (60, 100, 200),
    'minecraft:block/water_flow': (60, 100, 200),
    'minecraft:block/water_overlay': (60, 100, 200),
    'minecraft:block/tall_grass': (100, 160, 70),
    'minecraft:block/short_grass': (100, 160, 70),
    'minecraft:block/grass': (100, 160, 70),
    'minecraft:block/fern': (90, 150, 65),
    'minecraft:block/large_fern': (90, 150, 65),
    'minecraft:block/dead_bush': (140, 110, 50),
    'minecraft:block/leaf_litter': (120, 100, 55),
    'minecraft:block/seagrass': (70, 140, 90),
    'minecraft:block/tall_seagrass': (70, 140, 90),
}


def _apply_tint(img, tint):
    """Multiply a greyscale texture by a tint colour, like Minecraft does.

    Minecraft stores biome-tinted blocks as a white/grey mask and multiplies
    it by the biome colour at render time. The mask's own brightness is kept
    and the hue comes from the tint.
    """
    r, g, b = tint
    # normalise the tint so its luminance matches the original grey mask
    lum = max(1.0, (0.299 * r + 0.587 * g + 0.114 * b))
    tr = int(round(r / lum * 128))
    tg = int(round(g / lum * 128))
    tb = int(round(b / lum * 128))
    grey = img.convert('L')
    base = Image.new('RGBA', img.size, (tr, tg, tb, 255))
    from PIL import ImageChops
    merged = ImageChops.multiply(base, grey.convert('RGBA'))
    # restore the original alpha
    merged.putalpha(img.getchannel('A'))
    return merged


def texture_color(texture_ref, resolver=None):
    """Average colour of a texture, used for the flat-colour fallback."""
    resolver = resolver or get_resolver()
    if resolver is None:
        return (128, 128, 128)
    tint = BIOME_TINT.get(texture_ref)
    if tint is not None:
        return tint
    data = resolver.texture_bytes(texture_ref)
    if data is None:
        return (128, 128, 128)
    return average_color(data)


# --------------------------------------------------------------------------
# hidden-face culling
# --------------------------------------------------------------------------
# A blueprint is a grid of opaque blocks, so almost every face of a block that
# touches another full cube is invisible.  Emitting them costs triangles, bytes
# and browser memory for nothing (a wall of planks is mostly internal faces).
# The rule below is deliberately geometric and conservative: a quad is dropped
# only when all four corners lie on the shared boundary plane of its cell and
# the neighbour across that plane renders as a complete, opaque 1x1x1 cube.
# Nothing about the support analysis changes: that runs on `occupied`, which is
# still collected from every block regardless of how many faces survive.

_CULL_EPS = 1e-5


def _quad_boundary_dir(quad):
    """Direction of the cell boundary a quad lies on, or None.

    Returns a unit tuple such as (0, 0, 1) when the quad is flat on the shared
    plane x/y/z = 1 or 0 of its block cell.  Interior quads (slab tops, stair
    steps, fence arms ...) and non-axis-aligned quads return None and are kept.
    """
    flat = []
    for axis in range(3):
        vals = [p[axis] for p in quad]
        lo = min(vals)
        hi = max(vals)
        if hi - lo <= _CULL_EPS:
            flat.append((axis, (lo + hi) * 0.5))
    if len(flat) != 1:
        return None
    axis, val = flat[0]
    if abs(val) <= _CULL_EPS:
        sign = -1
    elif abs(val - 1.0) <= _CULL_EPS:
        sign = 1
    else:
        return None
    d = [0, 0, 0]
    d[axis] = sign
    return tuple(d)


def _covers_full_cube(entries):
    """True when the entries cover all six faces of the unit cube completely.

    Used to pick neighbours that can hide another block's face.  Derived from
    the actual quad rectangles rather than the geometry family because the
    `cube` family also holds thin blocks (pressure plates, candles, ...).
    """
    areas = {(0, 1): 0.0, (0, -1): 0.0, (1, 1): 0.0,
             (1, -1): 0.0, (2, 1): 0.0, (2, -1): 0.0}
    for entry in entries:
        quad = entry[0]
        d = _quad_boundary_dir(quad)
        if d is None:
            continue
        axis = 0 if d[0] else (1 if d[1] else 2)
        if axis == 0:
            pts = [(p[1], p[2]) for p in quad]
        elif axis == 1:
            pts = [(p[0], p[2]) for p in quad]
        else:
            pts = [(p[0], p[1]) for p in quad]
        area = 0.0
        for i in range(4):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % 4]
            area += x1 * y2 - x2 * y1
        areas[(axis, d[axis])] += abs(area) * 0.5
    return all(v >= 0.999 for v in areas.values())


_GEOM_CACHE_MAX = 60000


def get_state_geometry(resolver, block_id, props):
    """Return ``(directed, covers_full_cube)`` for one block state.

    ``directed`` pairs every quad entry with the cell-boundary direction it
    lies on (or None); the result is cached so splitting a model into many
    pieces resolves each distinct block state only once.
    """
    props = props or {}
    key = (block_id, tuple(sorted(props.items())))
    with _lock:
        hit = _geom_cache.get(key)
    if hit is not None:
        return hit
    geo = build_model_geometry(resolver, block_id, props)
    directed = [(entry, _quad_boundary_dir(entry[0])) for entry in geo.entries]
    info = (directed, _covers_full_cube(geo.entries))
    with _lock:
        if len(_geom_cache) >= _GEOM_CACHE_MAX:
            _geom_cache.clear()
        _geom_cache[key] = info
    return info


def _block_props(block):
    """Read a litemapy block's properties (a *method* returning dict_items)."""
    props = {}
    try:
        for k, v in block.properties():
            props[k] = str(v)
    except (AttributeError, TypeError, ValueError):
        pass
    return props


# --------------------------------------------------------------------------
# schematic -> textured mesh
# --------------------------------------------------------------------------

def build_colored_mesh(filepath, resolver=None, with_support=False,
                       y_min=None, y_max=None, blocked=None,
                       with_block_info=False):
    """Convert a schematic into mesh data.

    ``blocked`` is an optional user block list (raw text or set of ids); those
    blocks are treated as air everywhere: not meshed, not occluding neighbours
    and not counted as occupied for the support check.  ``with_block_info``
    also returns the per-triangle -> block-cell table the viewer uses to label
    and outline the block under the cursor.

    Returns a dict::

        {'positions', 'normals', 'uvs', 'faces', 'materials',
         'layers': [[y, triangle_count], ...],     # ascending, non-empty only
         'layerRange': [lowest_y, highest_y],
         'blockCount': int,
         'support': {'floating': [...], 'overhang': [...]}}   # if requested

    `materials` is a list of dicts: {name, color, texture, uv}; `faces` holds
    one material index per triangle.

    Triangles are emitted one Y layer at a time, so a contiguous run of
    triangles always covers a contiguous run of layers.  That is what lets the
    viewer slice by moving ``geometry.setDrawRange`` instead of rebuilding the
    mesh on every slider move, and it makes a layer-ranged export a plain filter
    in the same walk.

    ``y_min`` / ``y_max`` restrict the result to the closed layer interval;
    ``None`` leaves that end open.  Support analysis always runs on whatever was
    kept, which is the full model in practice.
    """
    from schematic_io import EmptyRange, load_schematic
    from block_geometry import block_family, is_blocked_block, parse_blocked_blocks

    resolver = resolver or get_resolver()
    if resolver is None:
        return None
    blocked = parse_blocked_blocks(blocked)

    try:
        schem = load_schematic(filepath, y_min=y_min, y_max=y_max)
    except EmptyRange:
        return None
    regions = list(schem.regions.values())
    if not regions:
        return None

    y_ranges = [region.range_y() for region in regions]
    full_min = min(r.start for r in y_ranges)
    full_max = max(r.stop - 1 for r in y_ranges)

    low = full_min if y_min is None else max(full_min, int(y_min))
    high = full_max if y_max is None else min(full_max, int(y_max))
    if low > high:
        return None

    # `array` instead of lists: a big blueprint reaches tens of millions of
    # floats, and a Python float in a list costs 32 bytes against 4 in a
    # float32 array.  On a 500k-block garden that is 5 GB vs 700 MB of peak
    # memory, and the buffer can be written out as raw bytes without
    # unpacking it into a 50-million-element argument tuple.
    positions = array('f')
    normals = array('f')
    uvs = array('f')
    faces = array('I')
    materials = []
    mat_index = {}
    occupied = set()
    layers = []
    blocked_count = 0
    # Optional pick table: one record per block that actually emits a face,
    # and one record index per triangle (2 triangles per quad).
    block_palette = [] if with_block_info else None
    block_pal_index = {} if with_block_info else None
    block_cells = array('i') if with_block_info else None
    block_pal = array('H') if with_block_info else None
    tri_blocks = array('I') if with_block_info else None

    def material_for(texture_ref):
        if texture_ref in mat_index:
            return mat_index[texture_ref]
        idx = len(materials)
        mat_index[texture_ref] = idx
        materials.append({
            'name': texture_ref,
            'color': list(texture_color(texture_ref, resolver)),
            'texture': texture_ref,
        })
        return idx

    # Pre-pass: resolve each distinct block state once (geometry + whether it
    # is a complete opaque cube), and remember where those full cubes sit so
    # the emit pass can drop hidden faces with a single set lookup.  Only the
    # requested layer range is scanned: a layer-ranged export must keep the
    # faces on its own top/bottom cut, so blocks outside the range never count
    # as occluders.
    state_cache = {}
    full_cube_cells = set()
    for y in range(low, high + 1):
        for region, yr in zip(regions, y_ranges):
            if y < yr.start or y >= yr.stop:
                continue
            for x in region.range_x():
                for z in region.range_z():
                    block = region[x, y, z]
                    bid = block.id
                    if not bid or bid == 'minecraft:air':
                        continue
                    if is_blocked_block(bid, blocked):
                        blocked_count += 1
                        continue
                    if block_family(bid) == 'none':
                        continue

                    props = _block_props(block)
                    key = (bid, tuple(sorted(props.items())))
                    info = state_cache.get(key)
                    if info is None:
                        info = get_state_geometry(resolver, bid, props)
                        state_cache[key] = info
                    if info[1]:
                        full_cube_cells.add((x, y, z))

    for y in range(low, high + 1):
        before = len(faces)
        # y outermost: a layer's triangles end up adjacent in `faces`
        for region, yr in zip(regions, y_ranges):
            if y < yr.start or y >= yr.stop:
                continue
            for x in region.range_x():
                for z in region.range_z():
                    block = region[x, y, z]
                    bid = block.id
                    if not bid or bid == 'minecraft:air':
                        continue
                    if is_blocked_block(bid, blocked):
                        continue
                    if block_family(bid) == 'none':
                        continue

                    props = _block_props(block)
                    key = (bid, tuple(sorted(props.items())))
                    info = state_cache.get(key)
                    if info is None:
                        continue
                    directed = info[0]
                    if not directed:
                        continue

                    # occupancy still includes every non-empty block, so the
                    # support check sees the exact same solid set as before
                    occupied.add((x, y, z))

                    record = -1
                    for (quad, face_name, normal, uv_quad, tex_ref), direction in directed:
                        if direction is not None:
                            nx, ny, nz = direction
                            if (x + nx, y + ny, z + nz) in full_cube_cells:
                                continue
                        if with_block_info and record < 0:
                            pidx = block_pal_index.get(bid)
                            if pidx is None:
                                pidx = len(block_palette)
                                block_pal_index[bid] = pidx
                                block_palette.append(bid)
                            record = len(block_pal)
                            block_cells.extend((x, y, z))
                            block_pal.append(pidx)
                        mi = material_for(tex_ref)
                        # two triangles per quad
                        for tri in ((0, 1, 2), (0, 2, 3)):
                            for k in tri:
                                p = quad[k]
                                positions.extend((p[0] + x, p[1] + y, p[2] + z))
                                normals.extend(normal)
                                uvs.extend(uv_quad[k])
                            faces.append(mi)
                            if with_block_info:
                                tri_blocks.append(record)

        if len(faces) > before:
            layers.append([y, len(faces) - before])

    data = {
        'positions': positions,
        'normals': normals,
        'uvs': uvs,
        'faces': faces,
        'materials': materials,
        'layers': layers,
        'layerRange': [full_min, full_max],
        'blockCount': len(occupied),
        'blockedCount': blocked_count,
    }
    if with_block_info:
        data.update({
            'blockPalette': block_palette,
            'blockCells': block_cells,
            'blockPaletteIdx': block_pal,
            'triangleBlocks': tri_blocks,
        })

    if with_support:
        from support_check import analyze
        floating, overhang = analyze(occupied)
        data['support'] = {'floating': floating, 'overhang': overhang}

    return data


def export_3mf(filepath, y_min=None, y_max=None, name=None, seat=True,
               blocked=None):
    """Build a coloured 3MF file from a schematic (optionally layer-ranged).

    ``seat`` moves the lowest exported layer to Y = 0.  A middle layer range
    otherwise sits at its original height and slicers treat the plate as empty.
    """
    data = build_colored_mesh(filepath, y_min=y_min, y_max=y_max,
                              blocked=blocked)
    if data is None or not data['faces']:
        return None

    if seat and data['layers']:
        lowest = data['layers'][0][0]
        if lowest:
            positions = data['positions']
            for i in range(1, len(positions), 3):
                positions[i] -= lowest

    if name is None:
        name = 'model'
        if y_min is not None or y_max is not None:
            low = data['layers'][0][0] if data['layers'] else y_min
            high = data['layers'][-1][0] if data['layers'] else y_max
            name = 'model_y%s-%s' % (low, high)
    return build_3mf(data['positions'], data['uvs'], data['faces'],
                     data['materials'], name=name,
                     scale=config_store.unit_mm())
