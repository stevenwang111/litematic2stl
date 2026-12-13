# Auto-derived from the official Minecraft client models.
# Source: assets/minecraft/blockstates/oak_stairs.json + models/block/{stairs,inner_stairs,outer_stairs}.json
# (Minecraft 1.21.11 client jar). Coordinates are in block units.

STAIR_BASE_MODELS = {
    'stairs': [
        (0, 0, 0, 1, 0.5, 1),
        (0.5, 0.5, 0, 1, 1, 1),
    ],
    'inner_stairs': [
        (0, 0, 0, 1, 0.5, 1),
        (0.5, 0.5, 0, 1, 1, 1),
        (0, 0.5, 0.5, 0.5, 1, 1),
    ],
    'outer_stairs': [
        (0, 0, 0, 1, 0.5, 1),
        (0.5, 0.5, 0.5, 1, 1, 1),
    ],
}

STAIR_VARIANTS = {
    ('north', 'bottom', 'straight'): ('stairs', 0, 270),
    ('north', 'bottom', 'inner_left'): ('inner_stairs', 0, 180),
    ('north', 'bottom', 'inner_right'): ('inner_stairs', 0, 270),
    ('north', 'bottom', 'outer_left'): ('outer_stairs', 0, 180),
    ('north', 'bottom', 'outer_right'): ('outer_stairs', 0, 270),
    ('north', 'top', 'straight'): ('stairs', 180, 270),
    ('north', 'top', 'inner_left'): ('inner_stairs', 180, 270),
    ('north', 'top', 'inner_right'): ('inner_stairs', 180, 0),
    ('north', 'top', 'outer_left'): ('outer_stairs', 180, 270),
    ('north', 'top', 'outer_right'): ('outer_stairs', 180, 0),
    ('south', 'bottom', 'straight'): ('stairs', 0, 90),
    ('south', 'bottom', 'inner_left'): ('inner_stairs', 0, 0),
    ('south', 'bottom', 'inner_right'): ('inner_stairs', 0, 90),
    ('south', 'bottom', 'outer_left'): ('outer_stairs', 0, 0),
    ('south', 'bottom', 'outer_right'): ('outer_stairs', 0, 90),
    ('south', 'top', 'straight'): ('stairs', 180, 90),
    ('south', 'top', 'inner_left'): ('inner_stairs', 180, 90),
    ('south', 'top', 'inner_right'): ('inner_stairs', 180, 180),
    ('south', 'top', 'outer_left'): ('outer_stairs', 180, 90),
    ('south', 'top', 'outer_right'): ('outer_stairs', 180, 180),
    ('east', 'bottom', 'straight'): ('stairs', 0, 0),
    ('east', 'bottom', 'inner_left'): ('inner_stairs', 0, 270),
    ('east', 'bottom', 'inner_right'): ('inner_stairs', 0, 0),
    ('east', 'bottom', 'outer_left'): ('outer_stairs', 0, 270),
    ('east', 'bottom', 'outer_right'): ('outer_stairs', 0, 0),
    ('east', 'top', 'straight'): ('stairs', 180, 0),
    ('east', 'top', 'inner_left'): ('inner_stairs', 180, 0),
    ('east', 'top', 'inner_right'): ('inner_stairs', 180, 90),
    ('east', 'top', 'outer_left'): ('outer_stairs', 180, 0),
    ('east', 'top', 'outer_right'): ('outer_stairs', 180, 90),
    ('west', 'bottom', 'straight'): ('stairs', 0, 180),
    ('west', 'bottom', 'inner_left'): ('inner_stairs', 0, 90),
    ('west', 'bottom', 'inner_right'): ('inner_stairs', 0, 180),
    ('west', 'bottom', 'outer_left'): ('outer_stairs', 0, 90),
    ('west', 'bottom', 'outer_right'): ('outer_stairs', 0, 180),
    ('west', 'top', 'straight'): ('stairs', 180, 180),
    ('west', 'top', 'inner_left'): ('inner_stairs', 180, 180),
    ('west', 'top', 'inner_right'): ('inner_stairs', 180, 270),
    ('west', 'top', 'outer_left'): ('outer_stairs', 180, 180),
    ('west', 'top', 'outer_right'): ('outer_stairs', 180, 270),
}