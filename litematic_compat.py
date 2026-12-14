"""Tolerant ``.litematic`` loader.

Files handed to this app are often not straight Litematica output: people
convert old WorldEdit ``.schematic`` blueprints with third-party tools
(MCSTools, WorldEdit, web converters) and the result is *technically* a valid
litematic, but it leaves out region keys the writers consider optional.
litemapy reads two of them without a guard::

    for block_ticks in nbt["PendingBlockTicks"]:

so a legal file dies with ``KeyError: 'PendingBlockTicks'`` before a single
block is parsed.

``load_schematic`` fills in the missing lists (empty really does mean "no
pending ticks") and normalises a few block ids that converters copy verbatim
from pre-1.13 blueprints but that no longer exist in a modern resource pack.
Parsing itself stays in litemapy rather than patching site-packages.
"""

import nbtlib
from litemapy import Schematic

# Region keys litemapy reads without a guard.  A missing one is filled with an
# empty list, which is exactly what "no pending ticks / entities" means.
_REGION_LISTS = ('Entities', 'TileEntities',
                 'PendingBlockTicks', 'PendingFluidTicks')

# Ids that were renamed in vanilla but kept the same look.  Converters that
# read legacy numeric ids emit the old spelling, which has no blockstate (so no
# texture) in a modern client jar and would silently drop the block.
BLOCK_RENAMES = {
    'minecraft:grass_path': 'minecraft:dirt_path',
    'minecraft:grass': 'minecraft:short_grass',
}


def _fill_region_defaults(region_nbt):
    """Add empty list tags for the region lists litemapy requires."""
    for key in _REGION_LISTS:
        if key not in region_nbt:
            region_nbt[key] = nbtlib.List[nbtlib.Compound]([])


def _rename_palette(region_nbt):
    """Rewrite legacy block names in a region's palette, in place."""
    palette = region_nbt.get('BlockStatePalette')
    if not palette:
        return
    for entry in palette:
        name = entry.get('Name')
        new = BLOCK_RENAMES.get(str(name))
        if new:
            entry['Name'] = nbtlib.String(new)


def _read_nbt(path):
    """Read an NBT file, accepting both gzipped and raw litematic files."""
    try:
        return nbtlib.File.load(path, gzipped=True)
    except Exception:
        return nbtlib.File.load(path, gzipped=False)


def load_schematic(path):
    """Load a litematic file, tolerating missing optional region lists.

    Raises the underlying error for files that really cannot be parsed.
    """
    nbt = _read_nbt(path)
    root = nbt.get('') if '' in nbt else nbt
    regions = root.get('Regions')
    if regions:
        for region in regions.values():
            _fill_region_defaults(region)
            _rename_palette(region)
    return Schematic.from_nbt(nbt)
