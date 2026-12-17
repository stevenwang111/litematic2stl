"""Smart model cutting: storey floor parts and ceiling-hung decorations.

The viewer treats a schematic as a grid of opaque blocks.  This module works
on that same block grid (``CellModel``) and splits it into printable parts:

* **floor parts** - horizontal bands cut at detected floor plates.  A cut is
  scored from the flat exposed plate just above it, the exposed top below it
  and how narrow the vertical connection across the plane is; cutting right
  below a floor slab gives the upper storey a solid flat base.
* **ceiling decorations** - clusters of blocks that hang below a ceiling and
  touch nothing except from above (lanterns, chandeliers, hanging garlands,
  vines ...).  They are found with a directed flood fill: blocks reachable
  from the base layer using only lateral and upward steps are structure;
  whatever is left over can only be attached from above.

Every part is rebuilt from its own subset of cells with in-piece face culling
(neighbours outside the part count as air), so cut faces appear automatically
and each part is a closed union of block solids - no boolean or mesh repair
needed.  Parts partition the cells: their union is the model and they never
overlap.
"""
import hashlib
import io
import json
import threading
import zipfile
from array import array
from collections import OrderedDict, deque

import config_store
import render_service
import support_check
import threemf
from block_geometry import block_family, is_blocked_block, parse_blocked_blocks

# 6-neighbourhood used for cluster grouping and reachability helpers.
NEIGH6 = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
_AIR = frozenset(('minecraft:air', 'minecraft:cave_air', 'minecraft:void_air'))

# --- floor detection knobs -------------------------------------------------
# A floor plate has to cover at least this fraction of the model footprint
# (with a small absolute floor for tiny models) to count as significant.
FLOOR_PLATE_FRACTION = 0.10
FLOOR_PLATE_MIN_AREA = 8.0
# Minimum accepted score of an automatic cut (max possible score is ~1.84).
MIN_CUT_SCORE = 0.50
# Reject automatic cuts closer than this many layers to a better one.
CUT_MIN_GAP = 3
# Never auto-produce more parts than this (user can still export all).
MAX_AUTO_CUTS = 12
# Both sides of a cut need at least this many cells.
MIN_SIDE_CELLS = 16
# A hanging cluster bigger than this gets a warning (probably structural).
DECOR_LARGE_CELLS = 64
# Non-cube (stairs / slab / trapdoor / carpet) ratio that marks the top part
# as a roof instead of a plain storey.
ROOF_SLOPED_RATIO = 0.18

_CUT_UP = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 0, -1))


# ---------------------------------------------------------------------------
# cell model
# ---------------------------------------------------------------------------

class StateInfo:
    """One distinct (block id + blockstate) found in the schematic."""
    __slots__ = ('bid', 'family', 'props')

    def __init__(self, bid, family, props):
        self.bid = bid
        self.family = family
        self.props = props


class CellModel:
    """Block cells of a schematic with their block states.

    ``cells`` maps ``(x, y, z)`` to an index into ``states``.  ``by_layer``
    buckets the same cells by Y so horizontal bands can be collected without
    rescanning the whole model.
    """
    __slots__ = ('cells', 'states', 'by_layer', 'min_x', 'max_x', 'min_y',
                 'max_y', 'min_z', 'max_z', 'footprint', 'hanging', 'metrics')

    def __init__(self, cells, states, by_layer, bbox, footprint):
        self.cells = cells
        self.states = states
        self.by_layer = by_layer
        self.min_x, self.min_y, self.min_z, self.max_x, self.max_y, self.max_z = bbox
        self.footprint = footprint
        self.hanging = None
        self.metrics = None

    def state_of(self, cell):
        return self.states[self.cells[cell]]

    @property
    def block_count(self):
        return len(self.cells)

    def bounds(self):
        """Exclusive upper bounds: cells fill [min, max] in block units."""
        return (self.min_x, self.min_y, self.min_z,
                self.max_x + 1, self.max_y + 1, self.max_z + 1)


def _scan_cells(filepath, blocked, y_min, y_max):
    """Read a schematic into a CellModel (skip air, blocked and unprintable)."""
    from schematic_io import load_schematic

    schem = load_schematic(filepath, y_min=y_min, y_max=y_max)
    states = []
    state_index = {}
    cells = {}
    by_layer = {}
    regions = list(schem.regions.values())
    for region in regions:
        yr = region.range_y()
        xs = list(region.range_x())
        zs = list(region.range_z())
        for y in yr:
            if y_min is not None and y < y_min:
                continue
            if y_max is not None and y > y_max:
                continue
            layer = by_layer.setdefault(y, [])
            for x in xs:
                for z in zs:
                    block = region[x, y, z]
                    bid = block.id
                    if not bid or bid in _AIR:
                        continue
                    if is_blocked_block(bid, blocked):
                        continue
                    family = block_family(bid)
                    if family == 'none':
                        continue
                    props = render_service._block_props(block)
                    key = (bid, tuple(sorted(props.items())))
                    sid = state_index.get(key)
                    if sid is None:
                        sid = len(states)
                        state_index[key] = sid
                        states.append(StateInfo(bid, family, props))
                    coord = (x, y, z)
                    if coord in cells:
                        continue
                    cells[coord] = sid
                    layer.append(coord)
    if not cells:
        raise ValueError('empty_model')
    xs_all = [c[0] for c in cells]
    ys_all = [c[1] for c in cells]
    zs_all = [c[2] for c in cells]
    bbox = (min(xs_all), min(ys_all), min(zs_all),
            max(xs_all), max(ys_all), max(zs_all))
    footprint = len({(c[0], c[2]) for c in cells})
    return CellModel(cells, states, by_layer, bbox, footprint)


_cells_cache = OrderedDict()
_cells_lock = threading.RLock()
_CELL_CACHE_MAX = 2


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_cells(filepath, blocked=None, y_min=None, y_max=None, cache=True):
    """Load cells, caching the last few parsed models by content hash.

    Planning, previewing and exporting the same upload hit the same cache
    entry instead of re-reading the NBT each time.  Only a couple of models
    are kept (a 500k-block garden costs a fair amount of memory).
    """
    blocked_set = frozenset(parse_blocked_blocks(blocked))
    if not cache:
        return _scan_cells(filepath, blocked_set, y_min, y_max)
    key = (_sha256_file(filepath), blocked_set, y_min, y_max)
    with _cells_lock:
        hit = _cells_cache.get(key)
        if hit is not None:
            _cells_cache.move_to_end(key)
            return hit
    model = _scan_cells(filepath, blocked_set, y_min, y_max)
    with _cells_lock:
        _cells_cache[key] = model
        _cells_cache.move_to_end(key)
        while len(_cells_cache) > _CELL_CACHE_MAX:
            _cells_cache.popitem(last=False)
    return model


def clear_cache():
    """Drop cached cell models (used by tests)."""
    with _cells_lock:
        _cells_cache.clear()


# ---------------------------------------------------------------------------
# ceiling-hung decorations
# ---------------------------------------------------------------------------

def _reachable_from_base(model):
    """Cells that can be reached from the base layer by lateral + up steps.

    Anything not reached cannot be supported from below or the side: its only
    possible attachment is a block directly above it.
    """
    cells = model.cells
    reached = set()
    queue = deque()
    for c in model.by_layer.get(model.min_y, ()):
        reached.add(c)
        queue.append(c)
    while queue:
        x, y, z = queue.popleft()
        for n in ((x + 1, y, z), (x - 1, y, z), (x, y + 1, z),
                  (x, y, z + 1), (x, y, z - 1)):
            if n in cells and n not in reached:
                reached.add(n)
                queue.append(n)
    return reached


def _cluster_info(model, comp, contacts):
    xs = [c[0] for c in comp]
    ys = [c[1] for c in comp]
    zs = [c[2] for c in comp]
    anchor = min(contacts) if contacts else None
    return {
        'cells': sorted(comp),
        'anchor': list(anchor) if anchor else None,
        'contactCount': len(contacts),
        'bbox': [min(xs), min(ys), min(zs), max(xs) + 1, max(ys) + 1, max(zs) + 1],
        'layers': [min(ys), max(ys)],
        'cellCount': len(comp),
    }


def analyze_hanging(model):
    """Split non-structural cells into ceiling-hung clusters and floaters.

    Returns ``(decor, floating)`` lists of cluster dicts.  ``decor`` clusters
    have at least one occupied block directly above them (their ceiling
    anchor); ``floating`` clusters touch nothing above and are reported as a
    warning only.
    """
    if model.hanging is not None:
        return model.hanging
    reached = _reachable_from_base(model)
    leftover = set(model.cells) - reached
    seen = set()
    decor = []
    floating = []
    for start in leftover:
        if start in seen:
            continue
        seen.add(start)
        stack = [start]
        comp = []
        while stack:
            c = stack.pop()
            comp.append(c)
            x, y, z = c
            for dx, dy, dz in NEIGH6:
                n = (x + dx, y + dy, z + dz)
                if n in leftover and n not in seen:
                    seen.add(n)
                    stack.append(n)
        contacts = set()
        for x, y, z in comp:
            n = (x, y + 1, z)
            if n in reached:
                contacts.add(n)
        info = _cluster_info(model, comp, contacts)
        if contacts:
            decor.append(info)
        else:
            floating.append(info)
    decor.sort(key=lambda cl: (cl['anchor'][1], cl['anchor'][0], cl['anchor'][2],
                               cl['bbox'][0], cl['bbox'][2]))
    floating.sort(key=lambda cl: (cl['layers'][0], cl['bbox'][0], cl['bbox'][2]))
    model.hanging = (decor, floating)
    return model.hanging


# ---------------------------------------------------------------------------
# floor plate detection
# ---------------------------------------------------------------------------

def _largest_comp_4(points):
    """Size of the largest 4-connected component of (x, z) points."""
    remaining = set(points)
    best = 0
    while remaining:
        start = remaining.pop()
        stack = [start]
        size = 1
        while stack:
            x, z = stack.pop()
            for n in ((x + 1, z), (x - 1, z), (x, z + 1), (x, z - 1)):
                if n in remaining:
                    remaining.remove(n)
                    stack.append(n)
                    size += 1
        if size > best:
            best = size
    return best


def floor_metrics(model):
    """Per-layer plate / connection metrics used to score horizontal cuts."""
    if model.metrics is not None:
        return model.metrics
    cells = model.cells
    by_layer = model.by_layer
    ys = list(range(model.min_y, model.max_y + 1))
    n = {}
    plate_top = {}
    plate_bot = {}
    shared = {}
    prev_cols = None
    prev_y = None
    for y in ys:
        layer = by_layer.get(y, ())
        n[y] = len(layer)
        cols = {(c[0], c[2]) for c in layer}
        if prev_cols is not None:
            shared[prev_y] = len(prev_cols & cols)
        prev_cols = cols
        prev_y = y
        top = {(x, z) for (x, yy, z) in layer if (x, yy + 1, z) not in cells}
        bot = {(x, z) for (x, yy, z) in layer if (x, yy - 1, z) not in cells}
        plate_top[y] = _largest_comp_4(top) if top else 0
        plate_bot[y] = _largest_comp_4(bot) if bot else 0
    prefix = {}
    total = 0
    for y in ys:
        total += n[y]
        prefix[y] = total
    metrics = {
        'n': n, 'plateTop': plate_top, 'plateBot': plate_bot,
        'shared': shared, 'prefix': prefix, 'total': total,
    }
    model.metrics = metrics
    return metrics


def score_cut(model, y):
    """Score a horizontal cut between layer ``y`` and ``y + 1``.

    Returns a dict of metrics (``score`` may be 0) or None when the cut is
    structurally invalid (outside the model or leaving an empty side).
    """
    m = floor_metrics(model)
    if y < model.min_y or y >= model.max_y:
        return None
    n = m['n']
    lo_cells = m['prefix'][y]
    hi_cells = m['total'] - lo_cells
    if lo_cells < MIN_SIDE_CELLS or hi_cells < MIN_SIDE_CELLS:
        return None
    n_lo, n_hi = n[y], n[y + 1]
    if n_lo == 0 or n_hi == 0:
        return None
    ref = max(FLOOR_PLATE_MIN_AREA, FLOOR_PLATE_FRACTION * model.footprint)
    plate_above = m['plateBot'][y + 1]   # flat underside of the upper part
    plate_below = m['plateTop'][y]       # flat top of the lower part
    bot_norm = min(1.0, plate_above / ref)
    top_norm = min(1.0, plate_below / ref)
    neck = m['shared'].get(y, 0) / float(min(n_lo, n_hi))
    score = (bot_norm + 0.6 * top_norm) * (1.15 - 0.45 * min(1.0, neck))
    if bot_norm >= 0.5:
        reason = 'floor_plate'      # slab above the cut becomes the upper base
    elif top_norm >= 0.5:
        reason = 'ceiling_plate'    # slab below the cut is the lower ceiling
    else:
        reason = 'weak'
    return {
        'y': int(y),
        'score': round(score, 4),
        'plateAbove': int(plate_above),
        'plateBelow': int(plate_below),
        'neck': round(neck, 3),
        'belowCells': int(lo_cells),
        'aboveCells': int(hi_cells),
        'layers': [int(y + 1 - model.min_y), int(model.max_y - y)],
        'reason': reason,
    }


def detect_floor_cuts(model, threshold=MIN_CUT_SCORE, min_gap=CUT_MIN_GAP,
                      max_cuts=MAX_AUTO_CUTS):
    """Pick well-separated horizontal cuts below significant floor plates."""
    scored = []
    # The very lowest layer is normally the base plate; cutting it off alone
    # is not a storey split, so start one layer higher.
    for y in range(model.min_y + 1, model.max_y):
        info = score_cut(model, y)
        if info is None:
            continue
        if info['reason'] == 'weak' or info['score'] < threshold:
            continue
        scored.append(info)
    scored.sort(key=lambda d: (-d['score'], d['y']))
    picked = []
    for info in scored:
        if any(abs(info['y'] - p['y']) < min_gap for p in picked):
            continue
        picked.append(info)
        if len(picked) >= max_cuts:
            break
    picked.sort(key=lambda d: d['y'])
    return picked


def normalize_cuts(model, cuts):
    """Normalise a user/API cut list to sorted unique valid boundary layers."""
    if cuts is None:
        return None
    if isinstance(cuts, str):
        text = cuts.strip()
        if not text:
            return []
        try:
            cuts = json.loads(text)
        except (ValueError, TypeError):
            cuts = [part for part in text.split(',') if part.strip()]
    if isinstance(cuts, (int, float)):
        cuts = [cuts]
    result = set()
    for value in cuts or ():
        try:
            y = int(value)
        except (TypeError, ValueError):
            continue
        if model.min_y <= y < model.max_y:
            result.add(y)
    return sorted(result)


def _segments(model, cuts):
    """Split [min_y, max_y] into inclusive bands at the given cuts."""
    bands = []
    low = model.min_y
    for y in cuts:
        if y < low or y >= model.max_y:
            continue
        bands.append((low, y))
        low = y + 1
    bands.append((low, model.max_y))
    return bands


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------

def _part_layer_info(model, low, high, exclude):
    """Count / bbox / family counters of cells in layers [low, high]."""
    count = 0
    x0 = y0 = z0 = None
    x1 = y1 = z1 = None
    fam = {}
    cells = []
    states = model.states
    cell_map = model.cells
    for y in range(low, high + 1):
        for c in model.by_layer.get(y, ()):
            if c in exclude:
                continue
            cells.append(c)
            count += 1
            cx, cy, cz = c
            if x0 is None:
                x0, y0, z0, x1, y1, z1 = cx, cy, cz, cx + 1, cy + 1, cz + 1
            else:
                if cx < x0: x0 = cx
                if cx + 1 > x1: x1 = cx + 1
                if cy < y0: y0 = cy
                if cy + 1 > y1: y1 = cy + 1
                if cz < z0: z0 = cz
                if cz + 1 > z1: z1 = cz + 1
            f = states[cell_map[c]].family
            fam[f] = fam.get(f, 0) + 1
    if count == 0:
        return None
    return {
        'cells': cells,
        'cellCount': count,
        'bbox': [x0, y0, z0, x1, y1, z1],
        'families': fam,
    }


def _is_roof_like(families, count):
    if count <= 0:
        return False
    sloped = sum(families.get(k, 0) for k in
                 ('stairs', 'slab', 'trapdoor', 'carpet'))
    return sloped / float(count) >= ROOF_SLOPED_RATIO


def build_plan(model, cuts=None, decor=True, auto_candidates=None):
    """Build the cutting plan (parts + metadata) from a CellModel.

    ``cuts=None`` runs automatic floor detection; a list selects cuts
    explicitly (``[]`` means "one whole-model part").  ``decor`` toggles
    extracting ceiling-hung clusters into their own parts.
    """
    unit = config_store.unit_mm()
    metrics = floor_metrics(model)
    auto = detect_floor_cuts(model) if (cuts is None and auto_candidates is None) \
        else auto_candidates
    if cuts is None:
        if auto is None:
            auto = detect_floor_cuts(model)
        selected = [c['y'] for c in auto]
    else:
        if auto is None:
            auto = detect_floor_cuts(model)
        selected = normalize_cuts(model, cuts)
    auto_by_y = {c['y']: c for c in (auto or [])}

    decor_clusters, floating_clusters = analyze_hanging(model)
    active_clusters = decor_clusters if decor else []
    decor_cells = set()
    for cl in active_clusters:
        decor_cells.update(cl['cells'])

    warnings = []
    parts = []
    floor_no = 0
    bands = _segments(model, selected)
    total_cells = len(model.cells)
    base = model.bounds()

    for idx, (low, high) in enumerate(bands):
        info = _part_layer_info(model, low, high, decor_cells)
        if info is None or info['cellCount'] == 0:
            warnings.append({'code': 'empty_part', 'layers': [low, high]})
            continue
        is_last = idx == len(bands) - 1
        roof = (len(bands) > 1 and is_last and
                _is_roof_like(info['families'], info['cellCount']))
        if roof:
            label = 'roof'
            kind = 'roof'
            floor_no += 1  # keep counting so the roof does not reuse a number
        else:
            floor_no += 1
            label = 'floor_%d' % floor_no
            kind = 'floor'
        cells = info['cells']
        cell_set = set(cells)
        floating, overhang = support_check.analyze(cell_set)
        bbox = info['bbox']
        part = {
            'id': 'p%d' % (len([p for p in parts if p['kind'] != 'decor']) + 1),
            'label': label,
            'kind': kind,
            'layers': [int(low), int(high)],
            'cellCount': int(info['cellCount']),
            'bbox': [int(v) for v in bbox],
            'sizeMm': [round((bbox[3] - bbox[0]) * unit, 2),
                       round((bbox[4] - bbox[1]) * unit, 2),
                       round((bbox[5] - bbox[2]) * unit, 2)],
            'assembledOffsetMm': [round((bbox[0] - base[0]) * unit, 2),
                                  round((bbox[1] - base[1]) * unit, 2),
                                  round((bbox[2] - base[2]) * unit, 2)],
            'stats': {
                'overhang': len(overhang),
                'floating': len(floating),
                'stairs': int(info['families'].get('stairs', 0)),
                'slabs': int(info['families'].get('slab', 0)),
            },
        }
        if roof:
            part['stats']['slopedRatio'] = round(_roof_ratio(info), 3)
        parts.append(part)
        if info['cellCount'] < 16 or high == low:
            warnings.append({'code': 'thin_part', 'part': part['id'],
                             'layers': [int(low), int(high)]})
        if floating:
            warnings.append({'code': 'part_floating', 'part': part['id'],
                             'count': len(floating)})

    floor_parts = list(parts)

    # Ceiling-hung decoration parts.
    large = []
    for j, cl in enumerate(active_clusters):
        bbox = cl['bbox']
        anchor = cl['anchor']
        attach = None
        for p in floor_parts:
            if p['layers'][0] <= anchor[1] <= p['layers'][1]:
                attach = p
                break
        if attach is None:
            # Anchor sits above the top floor band of a cut fragment; attach
            # to the topmost floor part as a safe fallback.
            attach = floor_parts[-1] if floor_parts else None
        if attach is not None:
            pb = attach['bbox']
            glue = [round((bbox[0] - pb[0]) * unit, 2),
                    round((bbox[1] - pb[1]) * unit, 2),
                    round((bbox[2] - pb[2]) * unit, 2)]
            attach_id = attach['id']
        else:
            glue = None
            attach_id = None
        part = {
            'id': 'd%d' % (j + 1),
            'label': 'decor_%d' % (j + 1),
            'kind': 'decor',
            'cells': cl['cells'],
            'layers': [int(cl['layers'][0]), int(cl['layers'][1])],
            'cellCount': int(cl['cellCount']),
            'bbox': [int(v) for v in bbox],
            'sizeMm': [round((bbox[3] - bbox[0]) * unit, 2),
                       round((bbox[4] - bbox[1]) * unit, 2),
                       round((bbox[5] - bbox[2]) * unit, 2)],
            'anchor': [int(v) for v in anchor],
            'contactCount': int(cl['contactCount']),
            'attachTo': attach_id,
            'glueOffsetMm': glue,
            'assembledOffsetMm': [round((bbox[0] - base[0]) * unit, 2),
                                  round((bbox[1] - base[1]) * unit, 2),
                                  round((bbox[2] - base[2]) * unit, 2)],
        }
        parts.append(part)
        if cl['cellCount'] > DECOR_LARGE_CELLS:
            large.append(cl['cellCount'])

    # ---- warnings ---------------------------------------------------------
    if not selected:
        warnings.append({'code': 'no_floor_cut'})
    elif len(selected) >= 6:
        warnings.append({'code': 'many_cuts', 'count': len(selected)})
    if large:
        warnings.append({'code': 'decor_large', 'count': len(large),
                         'maxCells': max(large)})
    if len(active_clusters) > 40:
        warnings.append({'code': 'many_decor', 'count': len(active_clusters)})
    if floating_clusters:
        warnings.append({'code': 'floating_blocks',
                         'clusters': len(floating_clusters),
                         'cells': sum(c['cellCount'] for c in floating_clusters)})

    cuts_out = []
    for y in selected:
        info = auto_by_y.get(y) or score_cut(model, y)
        if info is None:
            info = {'y': y, 'score': 0.0, 'reason': 'manual',
                    'plateAbove': 0, 'plateBelow': 0, 'neck': 0.0}
        cuts_out.append(info)

    plan = {
        'model': {
            'blocks': int(len(model.cells)),
            'bbox': [int(v) for v in base],
            'layerRange': [int(model.min_y), int(model.max_y)],
            'footprint': int(model.footprint),
            'unitMm': unit,
            'sizeMm': [round((base[3] - base[0]) * unit, 2),
                       round((base[4] - base[1]) * unit, 2),
                       round((base[5] - base[2]) * unit, 2)],
        },
        'cuts': cuts_out,
        'candidates': list(auto or []),
        'parts': parts,
        'warnings': warnings,
        'decorEnabled': bool(decor),
        'decorCount': len(active_clusters),
        'floatingClusters': len(floating_clusters),
        'floorCount': len(floor_parts),
        'modelCells': total_cells,
    }
    return plan


def _roof_ratio(info):
    c = info['cellCount']
    sloped = sum(info['families'].get(k, 0) for k in
                 ('stairs', 'slab', 'trapdoor', 'carpet'))
    return sloped / float(c) if c else 0.0


# ---------------------------------------------------------------------------
# per-part cell lists
# ---------------------------------------------------------------------------

def part_cells(model, plan, part):
    """Return the list of cells belonging to ``part`` (floors: band minus
    decoration cells; decorations: the cluster's own cells).

    Decoration cells are read from the plan's internal ``cells`` key (present
    on decor parts until the plan is serialised).
    """
    if part['kind'] == 'decor':
        return list(part['cells'])
    decor = set()
    for p in plan['parts']:
        if p['kind'] == 'decor':
            decor.update(p['cells'])
    low, high = part['layers']
    out = []
    by_layer = model.by_layer
    for y in range(low, high + 1):
        for c in by_layer.get(y, ()):
            if c in decor:
                continue
            out.append(c)
    return out


def plan_parts_with_cells(model, cuts=None, decor=True):
    """Build a plan that still carries each decor part's cell list."""
    return build_plan(model, cuts=cuts, decor=decor)


def public_plan(plan):
    """Plan copy safe to serialise (strip internal per-cell lists)."""
    out = dict(plan)
    out['parts'] = []
    for p in plan['parts']:
        q = {k: v for k, v in p.items() if k != 'cells'}
        out['parts'].append(q)
    return out


# ---------------------------------------------------------------------------
# piece meshes (coloured / preview / 3MF)
# ---------------------------------------------------------------------------

def _prepare_geo(model, cell_list, resolver):
    """Resolve geometry per state once and find full-cube cells of the piece."""
    geo_by_state = {}
    full = set()
    cells_map = model.cells
    states = model.states
    for c in cell_list:
        sid = cells_map[c]
        info = geo_by_state.get(sid)
        if info is None:
            st = states[sid]
            info = render_service.get_state_geometry(resolver, st.bid, st.props)
            geo_by_state[sid] = info
        if info[1]:
            full.add(c)
    return geo_by_state, full


def _material_factory(resolver, materials, mat_index):
    def material_for(texture_ref):
        idx = mat_index.get(texture_ref)
        if idx is not None:
            return idx
        idx = len(materials)
        mat_index[texture_ref] = idx
        materials.append({
            'name': texture_ref,
            'color': list(render_service.texture_color(texture_ref, resolver)),
            'texture': texture_ref,
        })
        return idx
    return material_for


def build_piece_positions(model, cell_list, resolver, geo=None):
    """Triangles of a piece as a flat float array (9 floats per triangle)."""
    if geo is None:
        geo_by_state, full = _prepare_geo(model, cell_list, resolver)
    else:
        geo_by_state, full = geo
    cells_map = model.cells
    positions = array('f')
    for x, y, z in sorted(cell_list, key=lambda c: (c[1], c[0], c[2])):
        sid = cells_map[(x, y, z)]
        directed, _covers = geo_by_state[sid]
        if not directed:
            continue
        for (quad, _face, _normal, _uv, _tex), direction in directed:
            if direction is not None:
                nx, ny, nz = direction
                if (x + nx, y + ny, z + nz) in full:
                    continue
            for tri in ((0, 1, 2), (0, 2, 3)):
                for k in tri:
                    p = quad[k]
                    positions.extend((p[0] + x, p[1] + y, p[2] + z))
    return positions, geo_by_state, full


def build_piece_mesh(model, cell_list, resolver, with_normals=False,
                     with_uvs=False):
    """Coloured mesh of a piece with in-piece face culling.

    Returns positions / faces / materials and optionally normals and uvs.
    ``faces`` holds one material index per triangle, like
    ``render_service.build_colored_mesh``.
    """
    geo = _prepare_geo(model, cell_list, resolver)
    geo_by_state, full = geo
    positions = array('f')
    normals = array('f') if with_normals else None
    uvs = array('f') if with_uvs else None
    faces = array('I')
    materials = []
    mat_index = {}
    material_for = _material_factory(resolver, materials, mat_index)
    cells_map = model.cells
    for x, y, z in sorted(cell_list, key=lambda c: (c[1], c[0], c[2])):
        sid = cells_map[(x, y, z)]
        directed, _covers = geo_by_state[sid]
        if not directed:
            continue
        for (quad, _face, normal, uv_quad, tex_ref), direction in directed:
            if direction is not None:
                nx, ny, nz = direction
                if (x + nx, y + ny, z + nz) in full:
                    continue
            mi = material_for(tex_ref)
            for tri in ((0, 1, 2), (0, 2, 3)):
                for k in tri:
                    p = quad[k]
                    positions.extend((p[0] + x, p[1] + y, p[2] + z))
                    if with_normals:
                        normals.extend(normal)
                    if with_uvs:
                        uvs.extend(uv_quad[k])
                faces.append(mi)
    return {
        'positions': positions,
        'normals': normals,
        'uvs': uvs,
        'faces': faces,
        'materials': materials,
        'triangleCount': len(faces),
    }


def build_piece_3mf(model, cell_list, resolver, unit_mm, seat=True,
                    name='piece'):
    """Return (3mf_bytes, triangleCount) for one part."""
    if not cell_list:
        raise ValueError('empty_piece')
    mesh = build_piece_mesh(model, cell_list, resolver)
    if not mesh['faces']:
        raise ValueError('empty_piece')
    positions = mesh['positions']
    if seat:
        lowest = min(c[1] for c in cell_list)
        if lowest:
            for i in range(1, len(positions), 3):
                positions[i] -= lowest
    stats = {}
    data = threemf.build_3mf(positions, array('f'), mesh['faces'],
                             mesh['materials'], name=name, scale=unit_mm,
                             stats=stats)
    return data, stats.get('triangleCount', mesh['triangleCount'])


def build_preview(model, plan, resolver):
    """Build the per-part preview binary (block-space positions only).

    Layout::

        b'L2SC' | uint32 header_len | header JSON (UTF-8) | float32 xyz...

    The header carries the public plan with each part extended by
    ``triangleStart`` / ``triangleCount`` so the viewer can build one mesh per
    part and toggle visibility.  Only positions are shipped: the viewer uses
    flat shading and per-part colours, so normals / UVs / textures would be
    dead weight.
    """
    header_plan = public_plan(plan)
    out_parts = []
    all_positions = array('f')
    tri_total = 0
    for src, dst in zip(plan['parts'], header_plan['parts']):
        cells = part_cells(model, plan, src)
        pos, _g, _f = build_piece_positions(model, cells, resolver)
        tri = len(pos) // 9
        dst['triangleStart'] = tri_total
        dst['triangleCount'] = tri
        tri_total += tri
        all_positions.extend(pos)
        out_parts.append(dst)
    header = {
        'magic': 'L2SC',
        'version': 1,
        'triangleCount': tri_total,
        'plan': header_plan,
    }
    head = json.dumps(header, ensure_ascii=False,
                      separators=(',', ':')).encode('utf-8')
    # Pad the JSON to a 4-byte boundary so the browser can view the float
    # positions straight out of the ArrayBuffer without copying.
    pad = (-len(head)) % 4
    buf = io.BytesIO()
    buf.write(b'L2SC')
    buf.write(len(head).to_bytes(4, 'little'))
    buf.write(head)
    if pad:
        buf.write(b'\x00' * pad)
    buf.write(all_positions.tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------------------
# export archive
# ---------------------------------------------------------------------------

def build_export_zip(model, plan, fmt, seat, unit_mm, resolver, stem,
                     stl_builder, name=None):
    """Build the zip with one file per part plus manifest and readme.

    ``stl_builder(model, cells, seat, unit_mm) -> bytes`` is supplied by the
    STL writer module so both paths share one part partition.
    """
    fmt = (fmt or 'stl').lower()
    want_stl = fmt in ('stl', 'both')
    want_3mf = fmt in ('3mf', 'both')
    if want_3mf and resolver is None:
        raise RuntimeError('minecraft_not_configured')
    if not want_stl and not want_3mf:
        raise ValueError('bad_format')

    unit = float(unit_mm or config_store.unit_mm())
    base = model.bounds()
    manifest_parts = []
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, 'w', zipfile.ZIP_DEFLATED) as zf:
        for part in plan['parts']:
            cells = part_cells(model, plan, part)
            if not cells:
                continue
            files = {}
            counts = {}
            if want_stl:
                data = stl_builder(model, cells, seat, unit)
                fname = '%s_%s.stl' % (part['id'], part['label'])
                zf.writestr(fname, data)
                files['stl'] = fname
                # Binary STL: 80-byte header + uint32 triangle count.
                counts['stl'] = int.from_bytes(data[80:84], 'little')
            if want_3mf:
                data, tris = build_piece_3mf(
                    model, cells, resolver, unit, seat=seat,
                    name='%s %s' % (stem, part['label']))
                fname = '%s_%s.3mf' % (part['id'], part['label'])
                zf.writestr(fname, data)
                files['3mf'] = fname
                counts['3mf'] = int(tris)
            entry = {k: v for k, v in part.items() if k != 'cells'}
            entry['triangleCount'] = counts.get('stl', counts.get('3mf', 0))
            entry['triangleCounts'] = counts
            entry['files'] = files
            manifest_parts.append(entry)

        manifest = {
            'generator': 'litematic2stl',
            'kind': 'smart-cut-parts',
            'name': name or stem,
            'unit': 'mm',
            'unitMm': unit,
            'format': fmt,
            'seated': bool(seat),
            'model': plan['model'],
            'cuts': [c['y'] for c in plan['cuts']],
            'cutDetails': plan['cuts'],
            'decorEnabled': bool(plan.get('decorEnabled')),
            'parts': manifest_parts,
            'warnings': plan.get('warnings', []),
            'notes': {
                'assembledOffsetMm': 'offset of this part from the assembled model bbox min corner (mm)',
                'glueOffsetMm': 'for decor parts: offset of the decor printed bbox min corner from the attachTo part printed bbox min corner (mm); both seated to Y=0',
            },
        }
        zf.writestr('manifest.json', json.dumps(
            manifest, ensure_ascii=False, indent=2))
        zf.writestr('README.txt', _readme_text(plan, manifest_parts, unit,
                                               name or stem, seat))
    return zip_buf.getvalue()


def _readme_text(plan, parts, unit, name, seat):
    lines = []
    lines.append('litematic2stl 智能切割分件 / Smart-cut parts')
    lines.append('模型 / Model: %s' % name)
    lines.append('比例 / Scale: 1 block = %g mm' % unit)
    lines.append('切面 / Cuts (between Y and Y+1): %s' %
                 (', '.join(str(c['y']) for c in plan['cuts']) or 'none'))
    lines.append('')
    lines.append('文件 / Files:')
    for p in parts:
        files = ', '.join(p['files'].values())
        lines.append('  %-4s %-10s layers Y %d-%d  %d blocks  %d tris  [%s]' % (
            p['id'], p['label'], p['layers'][0], p['layers'][1],
            p['cellCount'], p['triangleCount'], files))
    lines.append('')
    lines.append('装配步骤 / Assembly:')
    step = 1
    floors = [p for p in parts if p['kind'] != 'decor']
    lines.append('  %d. 按文件名编号打印全部部件%s。每个文件已单独吸附热床（最低点 Y=0）。' %
                 (step, '' if seat else '（未吸附，请自行摆放）'))
    lines.append('     Print every part numbered above%s. Each file is seated to Y=0 on its own.' %
                 ('' if seat else ' (seating was disabled)'))
    step += 1
    if len(floors) > 1:
        lines.append('  %d. 从最底层开始自下而上叠放楼层件：把每件的切面与下一件的顶面对齐，' % step)
        lines.append('     按原始方块坐标对齐（下表给出各件在整模中的位置，单位 mm，原点为整模包围盒最小角）。')
        lines.append('     Stack floor parts bottom-up: match each cut face to the top of the')
        lines.append('     part below, aligned by original block coordinates (assembled offsets, mm):')
        for p in floors:
            off = p['assembledOffsetMm']
            lines.append('       %-4s %-10s assembledOffsetMm = (%.1f, %.1f, %.1f)' % (
                p['id'], p['label'], off[0], off[1], off[2]))
        lines.append('     切面处涂少量胶水固定。 / Glue the mating faces lightly.')
        step += 1
    decors = [p for p in parts if p['kind'] == 'decor']
    host_labels = {p['id']: p['label'] for p in parts}
    if decors:
        lines.append('  %d. 打印天花悬垂装饰件（建议加树状支撑），按胶位粘回对应楼层件底面：' % step)
        lines.append('     Print ceiling decorations (tree supports recommended) and glue each')
        lines.append('     under the ceiling of its host part:')
        for p in decors:
            g = p.get('glueOffsetMm') or [0, 0, 0]
            host = p.get('attachTo') or '-'
            anchor = p.get('anchor') or [0, 0, 0]
            lines.append('       %-4s %-10s -> %-4s %-10s  glueOffsetMm = (%.1f, %.1f, %.1f)  anchor = (%d, %d, %d)' % (
                p['id'], p['label'], host, host_labels.get(host, ''),
                g[0], g[1], g[2], anchor[0], anchor[1], anchor[2]))
        lines.append('     glueOffsetMm = 装饰件打印后包围盒最小角，相对所属楼层件打印后包围盒最小角的偏移；')
        lines.append('     若切片软件自动居中，请以两件包围盒最小角为基准量取该偏移后再粘贴。')
        lines.append('     glueOffsetMm = decor printed bbox-min offset from the host part printed')
        lines.append('     bbox-min; both files are already seated on Y=0.')
        step += 1
    lines.append('')
    lines.append('提示 / Tips:')
    lines.append('  - 细长吊饰和悬挑建议使用树状/普通支撑，或降低层高提高强度。')
    lines.append('  - 详细数值（包围盒、尺寸、三角面数、挂点）见 manifest.json。')
    lines.append('  - Use tree supports for thin hanging decorations and overhangs;')
    lines.append('    see manifest.json for bbox, sizes, triangle counts and anchors.')
    return '\r\n'.join(lines) + '\r\n'
