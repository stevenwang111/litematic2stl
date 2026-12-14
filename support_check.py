"""Detect blocks that will need support material when printed.

Two categories, both derived purely from block occupancy:

floating
    an island of blocks that is not connected (face to face) to the lowest
    layer of the schematic.  Nothing holds it up, so a printer cannot build it
    at all.

overhang
    connected to the ground, but the cell directly below is empty -- the
    underside is exposed and needs support material (or a bridge).

The classification is deliberately geometric rather than printer specific: it
answers "where is there nothing underneath", which is what the user has to fix
in the schematic, not "how much support will the slicer generate".
"""
from collections import deque

# face neighbours only: a diagonal contact does not hold anything up
NEIGHBOURS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def analyze(occupied):
    """Split the occupied blocks into (floating, overhang) lists.

    `occupied` is an iterable of (x, y, z) integer block coordinates.
    Returned lists are sorted so the output is stable between runs.
    """
    occupied = set(occupied)
    if not occupied:
        return [], []

    floor_y = min(c[1] for c in occupied)

    # Flood fill from every block sitting on the lowest layer: whatever cannot
    # be reached is hanging in the air.
    grounded = set(c for c in occupied if c[1] == floor_y)
    queue = deque(grounded)
    while queue:
        x, y, z = queue.popleft()
        for dx, dy, dz in NEIGHBOURS:
            nxt = (x + dx, y + dy, z + dz)
            if nxt in occupied and nxt not in grounded:
                grounded.add(nxt)
                queue.append(nxt)

    floating = sorted(c for c in occupied if c not in grounded)
    overhang = sorted(
        c for c in grounded
        if c[1] > floor_y and (c[0], c[1] - 1, c[2]) not in occupied
    )
    return floating, overhang
