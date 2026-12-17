"""Tests for the smart-cut planner and piece exporters.

Run from the repository root with the project virtualenv::

    ../.venv/Scripts/python.exe test_smart_cut.py

No Minecraft client is needed: the analysis works on block cells and the STL
path writes simplified geometry from the cell states directly.
"""
import struct
import unittest

import cut_service
import server
from cut_service import CellModel, StateInfo


def _stone(family='cube', **props):
    return ('minecraft:stone_bricks', family, {k: str(v) for k, v in props.items()})


def _slab():
    return ('minecraft:stone_brick_slab', 'slab', {'type': 'bottom'})


def _lantern():
    return ('minecraft:lantern', 'cube', {})


def _fence():
    return ('minecraft:oak_fence', 'fence', {'north': 'false', 'south': 'false',
                                              'west': 'false', 'east': 'false'})


def _make_model(blocks):
    """Build a CellModel from {(x, y, z): (bid, family, props)}."""
    states = []
    state_index = {}
    cells = {}
    by_layer = {}
    for coord, (bid, family, props) in blocks.items():
        key = (bid, tuple(sorted(props.items())))
        sid = state_index.get(key)
        if sid is None:
            sid = len(states)
            state_index[key] = sid
            states.append(StateInfo(bid, family, dict(props)))
        cells[coord] = sid
        by_layer.setdefault(coord[1], []).append(coord)
    xs = [c[0] for c in cells]
    ys = [c[1] for c in cells]
    zs = [c[2] for c in cells]
    bbox = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    footprint = len({(c[0], c[2]) for c in cells})
    return CellModel(cells, states, by_layer, bbox, footprint)


def two_storey_house():
    """8x6 two-storey shell (ground y0-4, floor2 y5-9) with a slab roof,
    a chandelier of lantern + fence, a wall-mounted lantern and a floating
    block."""
    b = {}
    # base plate y=0 and floor-2 slab y=5 (full footprint)
    for x in range(8):
        for z in range(6):
            b[(x, 0, z)] = _stone()
            b[(x, 5, z)] = _stone()
    # perimeter walls of both storeys
    for y in list(range(1, 5)) + list(range(6, 10)):
        for x in range(8):
            for z in (0, 5):
                b[(x, y, z)] = _stone()
        for z in range(6):
            for x in (0, 7):
                b[(x, y, z)] = _stone()
    # roof: eave slab ring (overhangs the walls) then three shrinking rings
    roof_layers = [
        (10, range(-1, 9), range(-1, 7)),
        (11, range(0, 8), range(0, 6)),
        (12, range(1, 7), range(1, 5)),
        (13, range(2, 6), range(2, 4)),
    ]
    for y, xr, zr in roof_layers:
        for x in xr:
            for z in zr:
                b[(x, y, z)] = _slab()
    # ceiling-hung lantern at (3, 4, 2) under the floor-2 slab (3, 5, 2)
    b[(3, 4, 2)] = _lantern()
    # two-cell chandelier: lantern (5,3,2) + fence (5,4,2), anchored at (5,5,2)
    b[(5, 4, 2)] = _fence()
    b[(5, 3, 2)] = _lantern()
    # wall-mounted lantern (touches the west wall) - must NOT be extracted
    b[(1, 3, 1)] = _lantern()
    # floating block in the upper room - no contact above, must NOT be decor
    b[(3, 7, 2)] = ('minecraft:glowstone', 'cube', {})
    return _make_model(b)


def stl_tri_count(raw):
    return struct.unpack('<I', raw[80:84])[0]


def stl_y_bounds(raw):
    n = stl_tri_count(raw)
    ys = []
    for i in range(n):
        off = 84 + 50 * i + 12
        for k in range(3):
            ys.append(struct.unpack_from('<3f', raw, off + k * 12)[1])
    return min(ys), max(ys)


class SmartCutTests(unittest.TestCase):
    def test_floor_cuts_and_roof(self):
        model = two_storey_house()
        plan = cut_service.build_plan(model)
        cuts = [c['y'] for c in plan['cuts']]
        self.assertIn(4, cuts, 'floor slab below y=5 should be a cut')
        self.assertIn(9, cuts, 'roof eave below y=10 should be a cut')
        floors = [p for p in plan['parts'] if p['kind'] != 'decor']
        self.assertEqual([p['label'] for p in floors], ['floor_1', 'floor_2', 'roof'])
        self.assertEqual([p['kind'] for p in floors], ['floor', 'floor', 'roof'])
        self.assertEqual(floors[0]['layers'], [0, 4])
        self.assertEqual(floors[1]['layers'], [5, 9])
        self.assertEqual(floors[2]['layers'], [10, 13])
        # the first floor's bbox is the full base plate
        self.assertEqual(floors[0]['bbox'], [0, 0, 0, 8, 5, 6])

    def test_hanging_decorations(self):
        model = two_storey_house()
        plan = cut_service.build_plan(model)
        decor = [p for p in plan['parts'] if p['kind'] == 'decor']
        self.assertEqual(len(decor), 2)
        # wall-mounted lantern and floating block are not decorations
        decor_cells = {tuple(c) for p in decor for c in p['cells']}
        self.assertNotIn((1, 3, 1), decor_cells)
        self.assertNotIn((3, 7, 2), decor_cells)
        self.assertIn((3, 4, 2), decor_cells)
        self.assertEqual({(5, 4, 2), (5, 3, 2)}, {c for c in decor_cells if c[0] == 5})
        d1, d2 = decor
        self.assertEqual(d1['anchor'], [3, 5, 2])
        self.assertEqual(d2['anchor'], [5, 5, 2])
        self.assertEqual(d1['attachTo'], 'p2')   # slab y=5 belongs to floor_2
        self.assertEqual(d2['attachTo'], 'p2')
        # decor hangs 1 block below the host's bbox min y (host = slab layer y=5)
        self.assertEqual(d1['glueOffsetMm'], [30.0, -10.0, 20.0])
        # floating cluster is reported as a warning, not a part
        codes = [w['code'] for w in plan['warnings']]
        self.assertIn('floating_blocks', codes)
        fb = [w for w in plan['warnings'] if w['code'] == 'floating_blocks'][0]
        self.assertEqual(fb['clusters'], 1)
        self.assertEqual(fb['cells'], 1)

    def test_partition_is_complete_and_disjoint(self):
        for decor in (True, False):
            model = two_storey_house()
            plan = cut_service.build_plan(model, decor=decor)
            covered = set()
            for p in plan['parts']:
                cells = cut_service.part_cells(model, plan, p)
                self.assertEqual(len(cells), len(set(cells)), p['id'] + ' duplicate cells')
                self.assertFalse(covered & set(cells), p['id'] + ' overlaps')
                covered.update(cells)
                if p['kind'] != 'decor':
                    self.assertEqual(len(cells), p['cellCount'])
            self.assertEqual(covered, set(model.cells))
            if not decor:
                self.assertTrue(all(p['kind'] != 'decor' for p in plan['parts']))
                self.assertEqual(sum(p['cellCount'] for p in plan['parts']), len(model.cells))

    def test_no_cut_single_part_not_roof(self):
        model = two_storey_house()
        plan = cut_service.build_plan(model, cuts=[])
        floors = [p for p in plan['parts'] if p['kind'] != 'decor']
        self.assertEqual(len(floors), 1)
        self.assertEqual(floors[0]['kind'], 'floor')
        self.assertEqual(floors[0]['label'], 'floor_1')
        self.assertEqual(floors[0]['layers'], [0, 13])
        codes = [w['code'] for w in plan['warnings']]
        self.assertIn('no_floor_cut', codes)

    def test_single_slab_model_stays_floor(self):
        model = _make_model({(x, 0, z): _slab() for x in range(3) for z in range(3)})
        plan = cut_service.build_plan(model)
        self.assertEqual(len(plan['parts']), 1)
        self.assertEqual(plan['parts'][0]['kind'], 'floor')
        self.assertEqual(plan['cuts'], [])

    def test_manual_cuts_and_candidates(self):
        model = two_storey_house()
        plan = cut_service.build_plan(model, cuts=[4])
        self.assertEqual([c['y'] for c in plan['cuts']], [4])
        # candidate list still offers the auto-detected cuts for re-enabling
        self.assertIn(9, [c['y'] for c in plan['candidates']])
        labels = [p['label'] for p in plan['parts'] if p['kind'] != 'decor']
        # the upper band still contains the sloped roof, so it is labelled roof
        self.assertEqual(labels, ['floor_1', 'roof'])

    def test_piece_stl_closed_and_seated(self):
        model = two_storey_house()
        plan = cut_service.build_plan(model)
        total_piece_tris = 0
        for p in plan['parts']:
            cells = cut_service.part_cells(model, plan, p)
            raw = server.build_piece_stl(model, cells, seat=True, unit_scale=10)
            n = stl_tri_count(raw)
            self.assertEqual(len(raw), 84 + 50 * n)
            self.assertGreater(n, 0, p['id'])
            lo, hi = stl_y_bounds(raw)
            self.assertAlmostEqual(lo, 0.0, places=4)
            low_y = min(c[1] for c in cells)
            high_y = max(c[1] for c in cells) + 1
            # thin blocks (bottom slabs) make the geometry lower than the cell box
            self.assertLessEqual(hi, (high_y - low_y) * 10.0 + 1e-3)
            self.assertGreater(hi, (high_y - low_y - 1.0) * 10.0)
            total_piece_tris += n
            if p['kind'] == 'decor':
                continue
            raw_unseated = server.build_piece_stl(model, cells, seat=False,
                                                  unit_scale=10)
            lo2, hi2 = stl_y_bounds(raw_unseated)
            self.assertAlmostEqual(lo2, low_y * 10.0, places=3)
            self.assertLessEqual(hi2, high_y * 10.0 + 1e-3)
            self.assertGreater(hi2, (high_y - 1.0) * 10.0)
        # splitting exposes the cut faces: the sum of the parts has more
        # triangles than the same model written as one piece
        whole = server._stl_bytes(
            server.cells_to_stl_entries(model, list(model.cells)), 10, True)
        self.assertGreater(total_piece_tris, stl_tri_count(whole))

    def test_cut_exposes_interface_faces(self):
        model = _make_model({
            (0, 0, 0): _stone(),
            (0, 1, 0): _stone(),
            (0, 0, 1): _stone(),
        })
        plan = cut_service.build_plan(model, cuts=[0], decor=False)
        parts = [p for p in plan['parts'] if p['kind'] != 'decor']
        self.assertEqual(len(parts), 2)
        tris = []
        for p in parts:
            cells = cut_service.part_cells(model, plan, p)
            raw = server.build_piece_stl(model, cells, seat=True, unit_scale=10)
            tris.append(stl_tri_count(raw))
        # 2x1 base = 10 exposed faces (20 tris), 1 cube on top = 6 faces (12)
        self.assertEqual(sorted(tris), [12, 20])

    def test_normalize_cuts(self):
        model = two_storey_house()
        self.assertEqual(cut_service.normalize_cuts(model, '[4, 9, 4, 99, -1]'), [4, 9])
        self.assertEqual(cut_service.normalize_cuts(model, ''), [])
        self.assertEqual(cut_service.normalize_cuts(model, '5,6'), [5, 6])


if __name__ == '__main__':
    unittest.main(verbosity=2)
