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
# schematic -> textured mesh
# --------------------------------------------------------------------------

def build_colored_mesh(filepath, resolver=None, with_support=False):
    """Convert a schematic into (positions, normals, uvs, faces, materials).

    `materials` is a list of dicts: {name, color, texture, uv}.
    `faces` holds one material index per triangle.

    With ``with_support=True`` a sixth element is returned,
    ``{'floating': [...], 'overhang': [...]}`` holding the block coordinates
    The occupancy set is collected in the same pass so the schematic only has to
    be walked once.
    """
    from litemapy import Schematic
    from block_geometry import block_family

    resolver = resolver or get_resolver()
    if resolver is None:
        return None

    schem = Schematic.load(filepath)

    positions = []
    normals = []
    uvs = []
    faces = []
    materials = []
    mat_index = {}
    occupied = set()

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

    for region in schem.regions.values():
        for x in region.range_x():
            for y in region.range_y():
                for z in region.range_z():
                    block = region[x, y, z]
                    bid = block.id
                    if not bid or bid == 'minecraft:air':
                        continue
                    if block_family(bid) == 'none':
                        continue

                    props = {}
                    try:
                        for k, v in block.properties():
                            props[k] = str(v)
                    except (AttributeError, TypeError, ValueError):
                        pass

                    geo = build_model_geometry(resolver, bid, props)
                    if not geo.entries:
                        continue

                    occupied.add((x, y, z))

                    for quad, face_name, normal, uv_quad, tex_ref in geo.entries:
                        mi = material_for(tex_ref)
                        # two triangles per quad
                        for tri in ((0, 1, 2), (0, 2, 3)):
                            for k in tri:
                                p = quad[k]
                                positions.extend((p[0] + x, p[1] + y, p[2] + z))
                                normals.extend(normal)
                                uvs.extend(uv_quad[k])
                            faces.append(mi)

    if with_support:
        from support_check import analyze
        floating, overhang = analyze(occupied)
        return (positions, normals, uvs, faces, materials,
                {'floating': floating, 'overhang': overhang})

    return positions, normals, uvs, faces, materials


def export_3mf(filepath):
    """Build a coloured 3MF file from a schematic."""
    result = build_colored_mesh(filepath)
    if result is None:
        return None
    positions, normals, uvs, faces, materials = result
    return build_3mf(positions, uvs, faces, materials,
                     scale=config_store.unit_mm())
