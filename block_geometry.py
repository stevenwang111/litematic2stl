"""Block geometry classification for litematic2stl.

Auto-derived from the official Minecraft client jar
(assets/minecraft/blockstates/*.json + assets/minecraft/models/block/*.json,
Minecraft 1.21.11).  Every vanilla block id is mapped to one geometry family:

    cube        full 1x1x1 block
    slab        half-height slab (state property `type`: bottom/top/double)
    stairs      stair block (state properties facing/half/shape)
    wall        wall: centre post plus optional side panels
    fence       fence: centre post plus optional arms
    fence_gate  fence gate: a thin closed frame
    pane        thin post/panel (glass panes, iron bars, chain)
    carpet      1/16-high layer
    door        door leaf
    trapdoor    horizontal door leaf
    none        not printable (air, torches, plants, signs, ...)

`cube` covers blocks whose *visual* model is decomposed (barrel, stripped
logs, grass block) but whose collision shape is still a full cube, because
that is what you want when 3D printing.
"""

FAMILIES = (
    'cube', 'slab', 'stairs', 'wall', 'fence', 'fence_gate',
    'pane', 'carpet', 'door', 'trapdoor', 'none',
)

_RAW = {
    'cube': (
        'acacia_leaves', 'acacia_log', 'acacia_planks', 'acacia_pressure_plate',
        'acacia_shelf', 'acacia_wood', 'amethyst_block', 'ancient_debris', 'andesite', 'anvil',
        'azalea', 'azalea_leaves', 'bamboo_block', 'bamboo_mosaic', 'bamboo_planks',
        'bamboo_pressure_plate', 'bamboo_shelf', 'barrel', 'basalt', 'beacon', 'bedrock',
        'bee_nest', 'beehive', 'big_dripleaf', 'big_dripleaf_stem', 'birch_leaves',
        'birch_log', 'birch_planks', 'birch_pressure_plate', 'birch_shelf', 'birch_wood',
        'black_candle', 'black_concrete', 'black_concrete_powder', 'black_glazed_terracotta',
        'black_stained_glass', 'black_terracotta', 'black_wool', 'blackstone', 'blast_furnace',
        'blue_candle', 'blue_concrete', 'blue_concrete_powder', 'blue_glazed_terracotta',
        'blue_ice', 'blue_stained_glass', 'blue_terracotta', 'blue_wool', 'bone_block',
        'bookshelf', 'brain_coral_block', 'bricks', 'brown_candle', 'brown_concrete',
        'brown_mushroom_block',
        'brown_concrete_powder', 'brown_glazed_terracotta', 'brown_stained_glass',
        'brown_terracotta', 'brown_wool', 'bubble_coral_block', 'budding_amethyst', 'cactus',
        'calcite', 'calibrated_sculk_sensor', 'campfire', 'candle', 'cartography_table',
        'carved_pumpkin', 'chain_command_block', 'cherry_leaves', 'cherry_log',
        'cherry_planks', 'cherry_pressure_plate', 'cherry_shelf', 'cherry_wood',
        'chipped_anvil', 'chiseled_bookshelf', 'chiseled_copper', 'chiseled_deepslate',
        'chiseled_nether_bricks', 'chiseled_polished_blackstone', 'chiseled_quartz_block',
        'chiseled_red_sandstone', 'chiseled_resin_bricks', 'chiseled_sandstone',
        'chiseled_stone_bricks', 'chiseled_tuff', 'chiseled_tuff_bricks', 'chorus_flower',
        'clay', 'coal_block', 'coal_ore', 'coarse_dirt', 'cobbled_deepslate', 'cobblestone',
        'command_block', 'composter', 'copper_block', 'copper_bulb', 'copper_chain',
        'copper_grate', 'copper_lantern', 'copper_ore', 'cracked_deepslate_bricks',
        'cracked_deepslate_tiles', 'cracked_nether_bricks',
        'cracked_polished_blackstone_bricks', 'cracked_stone_bricks', 'crafter',
        'crafting_table', 'creaking_heart', 'crimson_hyphae', 'crimson_nylium',
        'crimson_planks', 'crimson_pressure_plate', 'crimson_shelf', 'crimson_stem',
        'crying_obsidian', 'cut_copper', 'cut_red_sandstone', 'cut_sandstone', 'cyan_candle',
        'cyan_concrete', 'cyan_concrete_powder', 'cyan_glazed_terracotta',
        'cyan_stained_glass', 'cyan_terracotta', 'cyan_wool', 'damaged_anvil',
        'dark_oak_leaves', 'dark_oak_log', 'dark_oak_planks', 'dark_oak_pressure_plate',
        'dark_oak_shelf', 'dark_oak_wood', 'dark_prismarine', 'daylight_detector',
        'dead_brain_coral_block', 'dead_bubble_coral_block', 'dead_fire_coral_block',
        'dead_horn_coral_block', 'dead_tube_coral_block', 'deepslate', 'deepslate_bricks',
        'deepslate_coal_ore', 'deepslate_copper_ore', 'deepslate_diamond_ore',
        'deepslate_emerald_ore', 'deepslate_gold_ore', 'deepslate_iron_ore',
        'deepslate_lapis_ore', 'deepslate_redstone_ore', 'deepslate_tiles', 'diamond_block',
        'diamond_ore', 'diorite', 'dirt', 'dirt_path', 'dispenser', 'dragon_egg',
        'dried_ghast', 'dried_kelp_block', 'dripstone_block', 'dropper', 'emerald_block',
        'emerald_ore', 'enchanting_table', 'end_portal_frame', 'end_rod', 'end_stone',
        'end_stone_bricks', 'exposed_chiseled_copper', 'exposed_copper', 'exposed_copper_bulb',
        'exposed_copper_chain', 'exposed_copper_grate', 'exposed_copper_lantern',
        'exposed_cut_copper', 'exposed_lightning_rod', 'farmland', 'fire_coral_block',
        'fletching_table', 'flowering_azalea', 'flowering_azalea_leaves', 'frosted_ice',
        'furnace', 'gilded_blackstone', 'glass', 'glowstone', 'gold_block', 'gold_ore',
        'granite', 'grass_block', 'gravel', 'gray_candle', 'gray_concrete',
        'gray_concrete_powder', 'gray_glazed_terracotta', 'gray_stained_glass',
        'gray_terracotta', 'gray_wool', 'green_candle', 'green_concrete',
        'green_concrete_powder', 'green_glazed_terracotta', 'green_stained_glass',
        'green_terracotta', 'green_wool', 'grindstone', 'hay_block',
        'heavy_weighted_pressure_plate', 'honey_block', 'honeycomb_block', 'horn_coral_block',
        'ice', 'infested_chiseled_stone_bricks', 'infested_cobblestone',
        'infested_cracked_stone_bricks', 'infested_deepslate', 'infested_mossy_stone_bricks',
        'infested_stone', 'infested_stone_bricks', 'iron_block', 'iron_chain', 'iron_ore',
        'jack_o_lantern', 'jigsaw', 'jukebox', 'jungle_leaves', 'jungle_log', 'jungle_planks',
        'jungle_pressure_plate', 'jungle_shelf', 'jungle_wood', 'lantern', 'lapis_block',
        'lapis_ore', 'lectern', 'light_blue_candle', 'light_blue_concrete',
        'light_blue_concrete_powder', 'light_blue_glazed_terracotta',
        'light_blue_stained_glass', 'light_blue_terracotta', 'light_blue_wool',
        'light_gray_candle', 'light_gray_concrete', 'light_gray_concrete_powder',
        'light_gray_glazed_terracotta', 'light_gray_stained_glass', 'light_gray_terracotta',
        'light_gray_wool', 'light_weighted_pressure_plate', 'lightning_rod', 'lime_candle',
        'lime_concrete', 'lime_concrete_powder', 'lime_glazed_terracotta',
        'lime_stained_glass', 'lime_terracotta', 'lime_wool', 'lodestone', 'loom',
        'magenta_candle', 'magenta_concrete', 'magenta_concrete_powder',
        'magenta_glazed_terracotta', 'magenta_stained_glass', 'magenta_terracotta',
        'magenta_wool', 'magma_block', 'mangrove_leaves', 'mangrove_log', 'mangrove_planks',
        'mangrove_pressure_plate', 'mangrove_propagule', 'mangrove_roots', 'mangrove_shelf',
        'mangrove_wood', 'melon', 'moss_block', 'mossy_cobblestone', 'mossy_stone_bricks',
        'mud', 'mud_bricks', 'muddy_mangrove_roots', 'mushroom_stem', 'mycelium', 'nether_bricks',
        'nether_gold_ore', 'nether_quartz_ore', 'nether_wart_block', 'netherite_block',
        'netherrack', 'note_block', 'oak_leaves', 'oak_log', 'oak_planks',
        'oak_pressure_plate', 'oak_shelf', 'oak_wood', 'observer', 'obsidian',
        'ochre_froglight', 'orange_candle', 'orange_concrete', 'orange_concrete_powder',
        'orange_glazed_terracotta', 'orange_stained_glass', 'orange_terracotta', 'orange_wool',
        'oxidized_chiseled_copper', 'oxidized_copper', 'oxidized_copper_bulb',
        'oxidized_copper_chain', 'oxidized_copper_grate', 'oxidized_copper_lantern',
        'oxidized_cut_copper', 'oxidized_lightning_rod', 'packed_ice', 'packed_mud',
        'pale_moss_block', 'pale_oak_leaves', 'pale_oak_log', 'pale_oak_planks',
        'pale_oak_pressure_plate', 'pale_oak_shelf', 'pale_oak_wood', 'pearlescent_froglight',
        'pink_candle', 'pink_concrete', 'pink_concrete_powder', 'pink_glazed_terracotta',
        'pink_stained_glass', 'pink_terracotta', 'pink_wool', 'podzol', 'polished_andesite',
        'polished_basalt', 'polished_blackstone', 'polished_blackstone_bricks',
        'polished_blackstone_pressure_plate', 'polished_deepslate', 'polished_diorite',
        'polished_granite', 'polished_tuff', 'potted_azalea_bush',
        'potted_flowering_azalea_bush', 'powder_snow', 'prismarine', 'prismarine_bricks',
        'pumpkin', 'purple_candle', 'purple_concrete', 'purple_concrete_powder',
        'purple_glazed_terracotta', 'purple_stained_glass', 'purple_terracotta', 'purple_wool',
        'purpur_block', 'purpur_pillar', 'quartz_block', 'quartz_bricks', 'quartz_pillar',
        'raw_copper_block', 'raw_gold_block', 'raw_iron_block', 'red_candle', 'red_concrete',
        'red_concrete_powder', 'red_glazed_terracotta', 'red_nether_bricks', 'red_sand',
        'red_mushroom_block', 'red_sandstone', 'red_stained_glass', 'red_terracotta', 'red_wool', 'redstone_block',
        'redstone_lamp', 'redstone_ore', 'reinforced_deepslate', 'repeating_command_block',
        'resin_block', 'resin_bricks', 'respawn_anchor', 'rooted_dirt', 'sand', 'sandstone',
        'scaffolding', 'sculk', 'sculk_catalyst', 'sculk_sensor', 'sculk_shrieker',
        'sea_lantern', 'sea_pickle', 'seagrass', 'shroomlight', 'slime_block',
        'small_dripleaf', 'smithing_table', 'smoker', 'smooth_basalt', 'smooth_quartz',
        'smooth_red_sandstone', 'smooth_sandstone', 'smooth_stone', 'snow', 'snow_block',
        'soul_campfire', 'soul_lantern', 'soul_sand', 'soul_soil', 'spawner', 'sponge',
        'spore_blossom', 'spruce_leaves', 'spruce_log', 'spruce_planks',
        'spruce_pressure_plate', 'spruce_shelf', 'spruce_wood', 'stone', 'stone_bricks',
        'stone_pressure_plate', 'stonecutter', 'stripped_acacia_log', 'stripped_acacia_wood',
        'stripped_bamboo_block', 'stripped_birch_log', 'stripped_birch_wood',
        'stripped_cherry_log', 'stripped_cherry_wood', 'stripped_crimson_hyphae',
        'stripped_crimson_stem', 'stripped_dark_oak_log', 'stripped_dark_oak_wood',
        'stripped_jungle_log', 'stripped_jungle_wood', 'stripped_mangrove_log',
        'stripped_mangrove_wood', 'stripped_oak_log', 'stripped_oak_wood',
        'stripped_pale_oak_log', 'stripped_pale_oak_wood', 'stripped_spruce_log',
        'stripped_spruce_wood', 'stripped_warped_hyphae', 'stripped_warped_stem',
        'structure_block', 'suspicious_gravel', 'suspicious_sand', 'tall_seagrass', 'target',
        'terracotta', 'test_block', 'test_instance_block', 'tinted_glass', 'tnt',
        'trial_spawner', 'tube_coral_block', 'tuff', 'tuff_bricks', 'turtle_egg', 'vault',
        'verdant_froglight', 'warped_hyphae', 'warped_nylium', 'warped_planks',
        'warped_pressure_plate', 'warped_shelf', 'warped_stem', 'warped_wart_block',
        'waxed_chiseled_copper', 'waxed_copper_block', 'waxed_copper_bulb',
        'waxed_copper_chain', 'waxed_copper_grate', 'waxed_copper_lantern', 'waxed_cut_copper',
        'waxed_exposed_chiseled_copper', 'waxed_exposed_copper', 'waxed_exposed_copper_bulb',
        'waxed_exposed_copper_chain', 'waxed_exposed_copper_grate',
        'waxed_exposed_copper_lantern', 'waxed_exposed_cut_copper',
        'waxed_exposed_lightning_rod', 'waxed_lightning_rod', 'waxed_oxidized_chiseled_copper',
        'waxed_oxidized_copper', 'waxed_oxidized_copper_bulb', 'waxed_oxidized_copper_chain',
        'waxed_oxidized_copper_grate', 'waxed_oxidized_copper_lantern',
        'waxed_oxidized_cut_copper', 'waxed_oxidized_lightning_rod',
        'waxed_weathered_chiseled_copper', 'waxed_weathered_copper',
        'waxed_weathered_copper_bulb', 'waxed_weathered_copper_chain',
        'waxed_weathered_copper_grate', 'waxed_weathered_copper_lantern',
        'waxed_weathered_cut_copper', 'waxed_weathered_lightning_rod',
        'weathered_chiseled_copper', 'weathered_copper', 'weathered_copper_bulb',
        'weathered_copper_chain', 'weathered_copper_grate', 'weathered_copper_lantern',
        'weathered_cut_copper', 'weathered_lightning_rod', 'wet_sponge', 'white_candle',
        'white_concrete', 'white_concrete_powder', 'white_glazed_terracotta',
        'white_stained_glass', 'white_terracotta', 'white_wool', 'yellow_candle',
        'yellow_concrete', 'yellow_concrete_powder', 'yellow_glazed_terracotta',
        'yellow_stained_glass', 'yellow_terracotta', 'yellow_wool'
    ),
    'slab': (
        'acacia_slab', 'andesite_slab', 'bamboo_mosaic_slab', 'bamboo_slab', 'birch_slab',
        'black_candle_cake', 'blackstone_slab', 'blue_candle_cake', 'brick_slab',
        'brown_candle_cake', 'cake', 'candle_cake', 'cherry_slab', 'cobbled_deepslate_slab',
        'cobblestone_slab', 'crimson_slab', 'cut_copper_slab', 'cut_red_sandstone_slab',
        'cut_sandstone_slab', 'cyan_candle_cake', 'dark_oak_slab', 'dark_prismarine_slab',
        'deepslate_brick_slab', 'deepslate_tile_slab', 'diorite_slab', 'end_stone_brick_slab',
        'exposed_cut_copper_slab', 'granite_slab', 'gray_candle_cake', 'green_candle_cake',
        'heavy_core', 'jungle_slab', 'light_blue_candle_cake', 'light_gray_candle_cake',
        'lime_candle_cake', 'magenta_candle_cake', 'mangrove_slab', 'mossy_cobblestone_slab',
        'mossy_stone_brick_slab', 'mud_brick_slab', 'nether_brick_slab', 'oak_slab',
        'orange_candle_cake', 'oxidized_cut_copper_slab', 'pale_oak_slab',
        'petrified_oak_slab', 'pink_candle_cake', 'polished_andesite_slab',
        'polished_blackstone_brick_slab', 'polished_blackstone_slab',
        'polished_deepslate_slab', 'polished_diorite_slab', 'polished_granite_slab',
        'polished_tuff_slab', 'prismarine_brick_slab', 'prismarine_slab', 'purple_candle_cake',
        'purpur_slab', 'quartz_slab', 'red_candle_cake', 'red_nether_brick_slab',
        'red_sandstone_slab', 'resin_brick_slab', 'sandstone_slab', 'smooth_quartz_slab',
        'smooth_red_sandstone_slab', 'smooth_sandstone_slab', 'smooth_stone_slab',
        'spruce_slab', 'stone_brick_slab', 'stone_slab', 'sunflower', 'tuff_brick_slab',
        'tuff_slab', 'warped_slab', 'waxed_cut_copper_slab', 'waxed_exposed_cut_copper_slab',
        'waxed_oxidized_cut_copper_slab', 'waxed_weathered_cut_copper_slab',
        'weathered_cut_copper_slab', 'white_candle_cake', 'yellow_candle_cake'
    ),
    'stairs': (
        'acacia_stairs', 'andesite_stairs', 'bamboo_mosaic_stairs', 'bamboo_stairs',
        'birch_stairs', 'blackstone_stairs', 'brick_stairs', 'cherry_stairs',
        'cobbled_deepslate_stairs', 'cobblestone_stairs', 'crimson_stairs',
        'cut_copper_stairs', 'dark_oak_stairs', 'dark_prismarine_stairs',
        'deepslate_brick_stairs', 'deepslate_tile_stairs', 'diorite_stairs',
        'end_stone_brick_stairs', 'exposed_cut_copper_stairs', 'granite_stairs',
        'jungle_stairs', 'mangrove_stairs', 'mossy_cobblestone_stairs',
        'mossy_stone_brick_stairs', 'mud_brick_stairs', 'nether_brick_stairs', 'oak_stairs',
        'oxidized_cut_copper_stairs', 'pale_oak_stairs', 'polished_andesite_stairs',
        'polished_blackstone_brick_stairs', 'polished_blackstone_stairs',
        'polished_deepslate_stairs', 'polished_diorite_stairs', 'polished_granite_stairs',
        'polished_tuff_stairs', 'prismarine_brick_stairs', 'prismarine_stairs',
        'purpur_stairs', 'quartz_stairs', 'red_nether_brick_stairs', 'red_sandstone_stairs',
        'resin_brick_stairs', 'sandstone_stairs', 'smooth_quartz_stairs',
        'smooth_red_sandstone_stairs', 'smooth_sandstone_stairs', 'spruce_stairs',
        'stone_brick_stairs', 'stone_stairs', 'tuff_brick_stairs', 'tuff_stairs',
        'warped_stairs', 'waxed_cut_copper_stairs', 'waxed_exposed_cut_copper_stairs',
        'waxed_oxidized_cut_copper_stairs', 'waxed_weathered_cut_copper_stairs',
        'weathered_cut_copper_stairs'
    ),
    'wall': (
        'andesite_wall', 'blackstone_wall', 'brick_wall', 'cobbled_deepslate_wall',
        'cobblestone_wall', 'deepslate_brick_wall', 'deepslate_tile_wall', 'diorite_wall',
        'end_stone_brick_wall', 'granite_wall', 'mossy_cobblestone_wall',
        'mossy_stone_brick_wall', 'mud_brick_wall', 'nether_brick_wall',
        'polished_blackstone_brick_wall', 'polished_blackstone_wall',
        'polished_deepslate_wall', 'polished_tuff_wall', 'prismarine_wall',
        'red_nether_brick_wall', 'red_sandstone_wall', 'resin_brick_wall', 'sandstone_wall',
        'stone_brick_wall', 'tuff_brick_wall', 'tuff_wall'
    ),
    'fence': (
        'acacia_fence', 'bamboo', 'bamboo_fence', 'bell', 'birch_fence', 'brewing_stand',
        'cherry_fence', 'crimson_fence', 'dark_oak_fence', 'jungle_fence', 'mangrove_fence',
        'nether_brick_fence', 'oak_fence', 'pale_oak_fence', 'potted_bamboo', 'spruce_fence',
        'warped_fence'
    ),
    'pane': (
        'black_stained_glass_pane', 'blue_stained_glass_pane', 'brown_stained_glass_pane',
        'copper_bars', 'copper_torch', 'copper_wall_torch', 'cyan_stained_glass_pane',
        'exposed_copper_bars', 'glass_pane', 'glow_item_frame', 'gray_stained_glass_pane',
        'green_stained_glass_pane', 'iron_bars', 'item_frame', 'lever',
        'light_blue_stained_glass_pane', 'light_gray_stained_glass_pane',
        'lime_stained_glass_pane', 'magenta_stained_glass_pane', 'orange_stained_glass_pane',
        'oxidized_copper_bars', 'pink_stained_glass_pane', 'potted_mangrove_propagule',
        'purple_stained_glass_pane', 'red_stained_glass_pane', 'redstone_torch',
        'redstone_wall_torch', 'soul_torch', 'soul_wall_torch', 'torch', 'wall_torch',
        'waxed_copper_bars', 'waxed_exposed_copper_bars', 'waxed_oxidized_copper_bars',
        'waxed_weathered_copper_bars', 'weathered_copper_bars', 'white_stained_glass_pane',
        'yellow_stained_glass_pane'
    ),
    'carpet': (
        'black_carpet', 'blue_carpet', 'brown_carpet', 'cauldron', 'cyan_carpet',
        'gray_carpet', 'green_carpet', 'hopper', 'lava_cauldron', 'light_blue_carpet',
        'light_gray_carpet', 'lime_carpet', 'magenta_carpet', 'moss_carpet', 'orange_carpet',
        'pale_moss_carpet', 'pink_carpet', 'pink_petals', 'powder_snow_cauldron',
        'purple_carpet', 'red_carpet', 'water_cauldron', 'white_carpet', 'wildflowers',
        'yellow_carpet'
    ),
    'door': (
        'acacia_door', 'bamboo_door', 'birch_door', 'cherry_door', 'copper_door', 'crimson_door', 'dark_oak_door', 'exposed_copper_door', 'iron_door', 'jungle_door', 'mangrove_door', 'oak_door', 'oxidized_copper_door', 'pale_oak_door', 'spruce_door', 'warped_door', 'waxed_copper_door', 'waxed_exposed_copper_door', 'waxed_oxidized_copper_door', 'waxed_weathered_copper_door', 'weathered_copper_door',
    ),
    'trapdoor': (
        'acacia_trapdoor', 'bamboo_trapdoor', 'birch_trapdoor', 'cherry_trapdoor', 'copper_trapdoor', 'crimson_trapdoor', 'dark_oak_trapdoor', 'exposed_copper_trapdoor', 'iron_trapdoor', 'jungle_trapdoor', 'mangrove_trapdoor', 'oak_trapdoor', 'oxidized_copper_trapdoor', 'pale_oak_trapdoor', 'spruce_trapdoor', 'warped_trapdoor', 'waxed_copper_trapdoor', 'waxed_exposed_copper_trapdoor', 'waxed_oxidized_copper_trapdoor', 'waxed_weathered_copper_trapdoor', 'weathered_copper_trapdoor',
    ),
    'fence_gate': (
        'acacia_fence_gate', 'bamboo_fence_gate', 'birch_fence_gate', 'cherry_fence_gate', 'crimson_fence_gate', 'dark_oak_fence_gate', 'jungle_fence_gate', 'mangrove_fence_gate', 'oak_fence_gate', 'pale_oak_fence_gate', 'spruce_fence_gate', 'warped_fence_gate',
    ),
}

BLOCK_FAMILY = {}
for _fam, _ids in _RAW.items():
    for _id in _ids:
        BLOCK_FAMILY.setdefault(_id, _fam)


def normalize_block_id(block_id):
    """Normalise a block id typed by the user; namespace defaults to minecraft.

    ``grass`` and ``minecraft:grass`` both become ``minecraft:grass``.  Blank
    lines and ``#`` comments are ignored.
    """
    if not block_id:
        return None
    text = str(block_id).strip().lower()
    if not text or text.startswith('#'):
        return None
    if ':' in text:
        namespace, name = text.split(':', 1)
        namespace, name = namespace.strip(), name.strip()
        if not namespace or not name:
            return None
        norm = namespace + ':' + name
    else:
        norm = 'minecraft:' + text
    # The pre-1.13 id `minecraft:grass` is `minecraft:grass_block` today; the
    # UI example documents `grass`, so accept it as the grass block.
    return 'minecraft:grass_block' if norm == 'minecraft:grass' else norm


def parse_blocked_blocks(raw):
    """Parse the user's blocked block ids (one per line, or a list/set)."""
    if raw is None:
        return set()
    if isinstance(raw, str):
        parts = raw.replace(',', '\n').replace(';', '\n').splitlines()
    else:
        parts = list(raw)
    blocked = set()
    for part in parts:
        norm = normalize_block_id(part)
        if norm:
            blocked.add(norm)
    return blocked


def is_blocked_block(block_id, blocked):
    """True when ``block_id`` is in the normalised ``blocked`` set."""
    if not blocked or not block_id:
        return False
    if block_id in blocked:
        return True
    return normalize_block_id(block_id) in blocked


def block_family(block_id):
    """Return the geometry family for a block id ('none' if unknown)."""
    if not block_id:
        return 'none'
    if block_id in BLOCK_FAMILY:
        return BLOCK_FAMILY[block_id]
    # strip a leading namespace and retry
    if ':' in block_id:
        return BLOCK_FAMILY.get(block_id.split(':', 1)[1], 'none')
    return 'none'
