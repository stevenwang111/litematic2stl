"""WorldEdit ``.schematic`` blueprints: classic (pre-1.13) and Sponge.

Two unrelated layouts use the ``.schematic`` extension, so the loader sniffs
the NBT root instead of trusting the file name:

* **classic** (MCEdit / WorldEdit <= 6, Minecraft 1.12 and older):
  ``Blocks`` byte array of numeric ids, a parallel ``Data`` byte array of
  metadata, optionally ``AddBlocks`` high nibbles for ids above 255.
  ``(id, meta)`` is translated to a modern block state through
  :mod:`legacy_blocks`.
* **Sponge** (WorldEdit 7+, FAWE, also ``.schem``): ``Palette`` of modern
  state strings (``minecraft:oak_stairs[facing=east,...]``) plus a varint
  ``BlockData`` stream.  Version 3 nests both inside a ``Blocks`` compound.

Both are gzipped by most tools (raw NBT is accepted too) and both index a cell
as ``x + z * width + y * width * length``.

What the loader hands back is shaped like litemapy's ``Schematic`` --
``.regions`` -> region with ``range_x/y/z()`` and ``region[x, y, z]`` -> block
with ``.id`` and ``.properties()`` -- so the mesh and STL builders do not care
which format a model came from.

Two things the file format does not store are reconstructed here:

* fences, walls and panes: legacy metadata has no connection bits and Sponge
  v2 palettes carry no properties, so neighbouring blocks decide the four
  sides.  (A v3 palette already has explicit sides and is left alone.)
* stairs keep ``shape=straight`` -- the corner/inner/outer shape was computed
  by the game at runtime and never saved in a classic schematic.
"""

import gzip
import re
import struct

import numpy as np

import legacy_blocks
from block_geometry import block_family

# A preview builds every triangle in Python and ships them to a browser tab.
# Past these limits the request is refused up front instead of hanging the
# server for minutes and killing the tab; layer-ranged export passes the same
# check on just the requested slice.
MAX_CELLS = 30_000_000
MAX_BLOCKS = 1_500_000

_AIR_NAMES = frozenset(('minecraft:air', 'minecraft:cave_air',
                        'minecraft:void_air'))


class SchematicTooLarge(Exception):
    """The blueprint exceeds what can be turned into a preview mesh."""

    def __init__(self, cells, blocks=None):
        self.cells = int(cells)
        self.blocks = None if blocks is None else int(blocks)
        super().__init__(
            'schematic too large: %d cells, %s blocks' % (self.cells, self.blocks))


class EmptyRange(ValueError):
    """The requested closed Y interval contains no layers."""


# --------------------------------------------------------------------------
# block lookup
# --------------------------------------------------------------------------

class _Block:
    __slots__ = ('id', '_props')

    def __init__(self, block_id, props):
        self.id = block_id
        self._props = props

    def properties(self):
        return self._props.items()


_AIR = _Block('minecraft:air', {})

_STATE_HEAD = re.compile(r'^([^\[\]]+?)(?:\[(.*)\])?$', re.S)

# Sides in Minecraft's coordinate sense (north = -Z, south = +Z, west = -X,
# east = +X), the same convention the geometry writers in server.py use.
_SIDES = (('north', 0, -1), ('south', 0, 1), ('west', -1, 0), ('east', 1, 0))

_CONNECT_FAMILIES = ('fence', 'pane', 'wall')

# Which neighbour shapes a piece of fence / pane / wall attaches to.  Legacy
# Minecraft attached to any solid full block plus matching thin blocks.
_CONNECTS = {
    'fence': frozenset(('fence', 'fence_gate', 'cube')),
    'pane': frozenset(('pane', 'cube')),
    'wall': frozenset(('wall', 'fence_gate', 'cube')),
}


def _parse_state(text):
    """``'minecraft:oak_stairs[facing=east,half=top]'`` -> (id, {props})."""
    text = text.strip()
    m = _STATE_HEAD.match(text)
    if not m:
        return 'minecraft:air', {}
    name = m.group(1).strip()
    if ':' not in name:
        name = 'minecraft:' + name
    props = {}
    raw = m.group(2)
    if raw:
        for part in raw.split(','):
            if '=' in part:
                k, v = part.split('=', 1)
                props[k.strip()] = v.strip()
    return name, props


def _describe(state_text, legacy=False):
    """State string -> (block id, props, geometry family, connection kind).

    ``legacy`` marks rows of :mod:`legacy_blocks`: they carry placeholder
    ``east=false, ...`` sides because the old format never stored connections,
    so the sides have to be recomputed from neighbours.  A Sponge v3 palette
    that states its sides explicitly is trusted as written.
    """
    bid, props = _parse_state(state_text)
    fam = block_family(bid)
    ckind = fam if fam in _CONNECT_FAMILIES else None
    if ckind and not legacy and any(side in props for side, _, _ in _SIDES):
        ckind = None
    return bid, props, fam, ckind


# Legacy table, keyed by ``id << 8 | meta``.
_LEGACY_TABLE = {}
for _key, _state in legacy_blocks.LEGACY_BLOCKS.items():
    _id, _meta = _key.split(':')
    _LEGACY_TABLE[(int(_id) << 8) | int(_meta)] = _state

_LEGACY_CACHE = {}


def _legacy_state(code):
    state = _LEGACY_CACHE.get(code)
    if state is None:
        text = _LEGACY_TABLE.get(code)
        state = (_describe(text, legacy=True) if text is not None
                 else (None, {}, 'none', None))
        _LEGACY_CACHE[code] = state
    return state


# --------------------------------------------------------------------------
# region / schematic objects
# --------------------------------------------------------------------------

class _Region:
    """Random access to a sliced block array, shaped like a litemapy Region."""

    __slots__ = ('_w', '_h', '_l', '_y0', '_codes', '_blocks', '_states')

    def __init__(self, width, height, length, y0, codes):
        self._w = width
        self._h = height
        self._l = length
        self._y0 = y0
        self._codes = codes
        self._blocks = {}
        self._states = {}

    def range_x(self):
        return range(0, self._w)

    def range_y(self):
        return range(self._y0, self._y0 + self._h)

    def range_z(self):
        return range(0, self._l)

    def _state(self, code):        # pragma: no cover - overridden
        raise NotImplementedError

    def _state_of(self, code):
        state = self._states.get(code)
        if state is None:
            state = self._state(code)
            self._states[code] = state
        return state

    def __getitem__(self, pos):
        x, y, z = pos
        if not (0 <= x < self._w and 0 <= z < self._l):
            return _AIR
        yy = y - self._y0
        if not (0 <= yy < self._h):
            return _AIR
        code = int(self._codes[((yy * self._l) + z) * self._w + x])
        block = self._blocks.get(code)
        if block is not None:
            return block
        state = self._state_of(code)
        bid = state[0]
        if bid is None or bid in _AIR_NAMES:
            block = _AIR
        elif state[3]:
            # connection sides depend on this position's neighbours, so the
            # block cannot be shared between positions with the same state
            return self._connected(state, x, y, z)
        else:
            block = _Block(bid, state[1])
        self._blocks[code] = block
        return block

    def _connected(self, state, x, y, z):
        allowed = _CONNECTS[state[3]]
        props = dict(state[1])
        for side, dx, dz in _SIDES:
            if self._family_at(x + dx, y, z + dz) in allowed:
                props[side] = 'true'
        return _Block(state[0], props)

    def _family_at(self, x, y, z):
        if not (0 <= x < self._w and 0 <= z < self._l):
            return 'none'
        yy = y - self._y0
        if not (0 <= yy < self._h):
            return 'none'
        code = int(self._codes[((yy * self._l) + z) * self._w + x])
        return self._state_of(code)[2]


class _LegacyRegion(_Region):
    __slots__ = ()

    def _state(self, code):
        return _legacy_state(code)


class _PaletteRegion(_Region):
    __slots__ = ('_palette',)

    def __init__(self, width, height, length, y0, codes, palette):
        _Region.__init__(self, width, height, length, y0, codes)
        self._palette = palette

    def _state(self, code):
        if 0 <= code < len(self._palette):
            state = self._palette[code]
            if state is not None:
                return state
        return (None, {}, 'none', None)


class _LoadedSchematic:
    """Minimal litemapy.Schematic stand-in: just ``.regions``."""

    __slots__ = ('regions',)

    def __init__(self, region):
        self.regions = {0: region}


# --------------------------------------------------------------------------
# NBT reading
# --------------------------------------------------------------------------

_FIXED = {1: 1, 2: 2, 3: 4, 4: 8, 5: 4, 6: 8}
_FIXED_FMT = {1: '>b', 2: '>h', 3: '>i', 4: '>q', 5: '>f', 6: '>d'}


def _read_nbt_bytes(path):
    with open(path, 'rb') as fh:
        raw = fh.read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    return raw


def _parse_payload(d, o, t):
    if t in _FIXED:
        return struct.unpack_from(_FIXED_FMT[t], d, o)[0], o + _FIXED[t]
    if t == 7:                              # byte array: zero-copy view
        n = struct.unpack_from('>i', d, o)[0]
        o += 4
        if n < 0:
            n = 0
        return np.frombuffer(d, dtype=np.uint8, count=n, offset=o), o + n
    if t == 8:                              # string
        n = struct.unpack_from('>H', d, o)[0]
        o += 2
        return d[o:o + n].decode('utf-8', 'replace'), o + n
    if t == 9:                              # list
        item = d[o]
        n = struct.unpack_from('>i', d, o + 1)[0]
        o += 5
        out = []
        if n > 0 and item != 0:
            for _ in range(n):
                v, o = _parse_payload(d, o, item)
                out.append(v)
        return out, o
    if t == 10:                             # compound
        out = {}
        while True:
            tt = d[o]
            if tt == 0:
                return out, o + 1
            nl = struct.unpack_from('>H', d, o + 1)[0]
            o += 3
            name = d[o:o + nl].decode('utf-8', 'replace')
            o += nl
            v, o = _parse_payload(d, o, tt)
            out[name] = v
    if t == 11:                             # int array
        n = struct.unpack_from('>i', d, o)[0]
        o += 4
        vals = struct.unpack_from('>%di' % n, d, o) if n > 0 else ()
        return vals, o + 4 * n
    if t == 12:                             # long array (not needed)
        n = struct.unpack_from('>i', d, o)[0]
        return None, o + 4 + 8 * max(n, 0)
    raise ValueError('unsupported NBT tag type %d' % t)


def _parse_root(raw):
    if len(raw) < 3 or raw[0] != 10:
        raise ValueError('not a named-tag NBT file')
    nl = struct.unpack_from('>H', raw, 1)[0]
    return _parse_payload(raw, 3 + nl, 10)[0]


# --------------------------------------------------------------------------
# loaders
# --------------------------------------------------------------------------

def _bounds(height, y_min, y_max):
    low = 0 if y_min is None else max(0, int(y_min))
    high = height - 1 if y_max is None else min(height - 1, int(y_max))
    if low > high:
        raise EmptyRange('empty layer range')
    return low, high


def _load_classic(root, y_min, y_max):
    blocks = root.get('Blocks')
    w = abs(int(root.get('Width') or 0))
    h = abs(int(root.get('Height') or 0))
    l = abs(int(root.get('Length') or 0))
    if not isinstance(blocks, np.ndarray) or w <= 0 or h <= 0 or l <= 0:
        raise ValueError('malformed classic schematic')
    total = w * h * l
    if blocks.size < total:
        raise ValueError('truncated Blocks array')

    low, high = _bounds(h, y_min, y_max)
    cells = w * (high - low + 1) * l
    start = low * l * w
    end = (high + 1) * l * w

    nonair = int(np.count_nonzero(blocks[start:end]))
    if cells > MAX_CELLS or nonair > MAX_BLOCKS:
        raise SchematicTooLarge(cells, nonair)

    meta = root.get('Data')
    if isinstance(meta, np.ndarray) and meta.size >= end:
        m = meta[start:end].astype(np.uint32)
    else:
        m = np.zeros(end - start, dtype=np.uint32)
    codes = (blocks[start:end].astype(np.uint32) << 8) | m

    add = root.get('AddBlocks')
    if isinstance(add, np.ndarray) and add.size:
        idx = np.arange(start, end, dtype=np.int64)
        nib = add[np.minimum(idx >> 1, add.size - 1)].astype(np.uint32)
        hi = np.where((idx & 1) == 0, nib & 0x0F, nib >> 4)
        codes |= hi << 16

    return _LoadedSchematic(_LegacyRegion(w, high - low + 1, l, low, codes))


def _decode_varints(data, count):
    """Sponge BlockData: unsigned LEB128 varints, one palette index each."""
    out = np.zeros(count, dtype=np.int32)
    val = 0
    shift = 0
    i = 0
    for b in data.tobytes():
        val |= (b & 0x7F) << shift
        if b & 0x80:
            shift += 7
            continue
        if i < count:
            out[i] = val
        i += 1
        if i >= count:
            break
        val = 0
        shift = 0
    return out


def _load_sponge(root, y_min, y_max):
    container = root.get('Blocks')
    if isinstance(container, dict):
        palette = container.get('Palette')
        data = container.get('Data')
    else:
        palette = root.get('Palette')
        data = root.get('BlockData')
        if data is None:
            data = root.get('Data')
    if not isinstance(palette, dict) or not isinstance(data, np.ndarray):
        raise ValueError('malformed Sponge schematic')

    w = abs(int(root.get('Width') or 0))
    h = abs(int(root.get('Height') or 0))
    l = abs(int(root.get('Length') or 0))
    if w <= 0 or h <= 0 or l <= 0:
        raise ValueError('malformed Sponge schematic size')
    total = w * h * l
    if total > MAX_CELLS:
        # varints have no random access, so a giant stream is refused before
        # decoding even when only a slice was asked for
        raise SchematicTooLarge(total, None)

    low, high = _bounds(h, y_min, y_max)
    codes = _decode_varints(data, total)

    size = max((int(v) for v in palette.values()), default=-1) + 1
    states = [None] * max(size, 1)
    air_codes = []
    for name, idx in palette.items():
        idx = int(idx)
        if idx < 0 or idx >= len(states):
            continue
        if name in _AIR_NAMES or _parse_state(name)[0] in _AIR_NAMES:
            air_codes.append(idx)
            continue
        states[idx] = _describe(name)

    start = low * l * w
    end = (high + 1) * l * w
    sub = codes[start:end]
    nonair = sub.size
    for air in air_codes:
        nonair -= int(np.count_nonzero(sub == air))
    if nonair > MAX_BLOCKS:
        raise SchematicTooLarge(w * (high - low + 1) * l, nonair)

    return _LoadedSchematic(
        _PaletteRegion(w, high - low + 1, l, low, sub, states))


def load_schematic(path, y_min=None, y_max=None):
    """Load a ``.litematic``, classic ``.schematic`` or Sponge ``.schem``.

    ``y_min`` / ``y_max`` bound the layers kept (inclusive); for classic and
    Sponge files only that slice is decoded, which is what lets a huge
    blueprint still be exported a layer range at a time.  ``.litematic`` files
    are handed to :mod:`litematic_compat` unchanged.
    """
    from litematic_compat import load_schematic as load_litematic

    if path.lower().endswith('.litematic'):
        return load_litematic(path)

    raw = _read_nbt_bytes(path)
    root = _parse_root(raw)
    if 'Regions' in root:
        return load_litematic(path)

    blocks = root.get('Blocks')
    if 'Palette' in root or (isinstance(blocks, dict) and 'Palette' in blocks):
        return _load_sponge(root, y_min, y_max)
    if isinstance(blocks, np.ndarray):
        return _load_classic(root, y_min, y_max)
    raise ValueError('unsupported schematic format')
