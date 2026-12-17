# Litematica to STL

Change language to [Chinese](./README_zh_cn.md)

The author is modify readme.For a better experience, go to [Human_Chinese](./README_zh_cn_human.md)

Convert Minecraft Litematica schematics to 3D-printable STL files with a live 3D preview.

## Features

- **Convert** `.litematic` / `.schematic` / `.schem` files to binary `.stl` format (old WorldEdit blueprints included)
- **Preview** models in an interactive 3D viewer (rotate / zoom / pan)
- **Three display modes** – solid / block colour (one colour per block type) / MC textures (original in-game materials)
- **Coloured export** – export `.3mf` files with per-face colour materials (the de-facto standard for colour 3D printing)
- **Support check** – finds blocks that **float** (not connected to the lowest layer) or **overhang**
  <br>(empty cell below); the highlight sees through the model
- **Smart cut (print in parts)** – cuts storeys at floor plates (floor1 / floor2 / … / roof) and extracts decorations hanging under ceilings (lanterns, chandeliers, garlands …) as separate parts; toggle cuts to merge/split storeys, show/hide single parts, and export a ZIP with per-part STL / 3MF, `manifest.json` (anchors + assembly offsets) and instructions
- **Auto-rotate** – toolbar button orbits the camera around the target with the same spherical-theta step as a left-drag (the grid turns with the model): 2 RPM clockwise seen from above (~30 s per turn), time-based so frame caps do not slow it
- **Block more blocks** – one block ID per line in the settings panel (`minecraft:grass_block` or `grass`; legacy `minecraft:grass` maps to the grass block), stored in a cookie for this browser only; blocked blocks are hidden, not exported, do not occlude neighbours and are ignored by the support check; saving reports how many blocks were hidden, warns when nothing matched, and has a one-click clear
- **Hover block ID** – the top-right of the viewport shows the block ID under the cursor (e.g. `minecraft:oak_leaves`); a "Green outline" checkbox toggles a thin green frame around the hovered block (picks only visible layers when sliced)
- **Layer slicing** – a vertical dual-handle rail on the right sets a closed Y interval and hides everything outside it
- **Export range prompt** – when the viewport shows only part of the model, the toolbar Download STL / 3MF buttons ask whether to export everything or just the previewed layers
- **Hidden-face culling** – faces shared by adjacent full blocks are never emitted; previews, STL and 3MF shrink a lot (garden: 6.23M → 1.07M triangles) while the support check stays untouched
- **FPS readout and frame cap** – bottom-left of the viewport shows current / target FPS; click it to set the target (default 60; 10–120 in 1 FPS steps, coarser exponential steps above 120, unlimited at the right end)
- **Support check toggle** – the toolbar button on the main screen is off by default; click to turn floating / overhang highlights on (the panel checkbox stays in sync)
- **Keyboard-driven sliders** – every slider accepts arrow keys (plus Home / End / PageUp / PageDown); the layer rail remembers the last activated handle and never lets a boundary cross
- **Layer-range export** – export only the layers inside `[a, b]` (STL / 3MF), seated on the bed by default
- **Adjustable export scale** – "size per block (mm)" is set in the panel, stored in `config.ini`, applied to
  both STL and 3MF, with the print size shown live (e.g. 690 × 560 × 570 mm)
- **Render settings panel** – opens as an overlay on the right, never squeezing or resizing the canvas; roughness, metalness, exposure, ambient / key / fill / rim light intensity, shadows, grid, ground and wireframe, all live-adjustable
- **Automatic Minecraft resource detection** – point at a `.minecraft` folder or a client jar and the resource packs and textures are picked up automatically
- **Colour theming** – dark & light mode for the viewer
- **Model info** – face count, vertex count, bounding box size, material count
- **Drag-and-drop** support for `.stl` files directly into the viewer
- **Open existing STL files** – load and inspect any `.stl` file

## How it works

The project consists of two parts:

- **Backend** (`server.py`) – A Flask server that reads Litematica schematics with `litemapy` and WorldEdit blueprints with `schematic_io.py`, converts recognized blocks into triangular mesh geometry, and outputs a binary STL file.
- **Frontend** (`static/`) – A Three.js-based 3D viewer that renders the STL in the browser with full lighting, shadow, and orbit controls.
  Three.js r173 is vendored locally under `static/vendor/three/` (with its MIT `LICENSE`); the page makes no external CDN requests.

### Supported Blocks

Block geometry is aligned with the **official Minecraft client models**
(`blockstates/*.json` + `models/block/*.json`), so every facing, half and
corner combination matches the game exactly.

| Category                     | Geometry                                                        |
|------------------------------|-----------------------------------------------------------------|
| Full blocks (~526)           | Cube (1×1×1)                                                     |
| Slabs (~82)                  | Half slab (bottom / top / double)                                |
| Stairs (~58)                 | Stair geometry with facing, half and corner shape – all 40 combinations |
| Walls (~26)                  | Centre post + panels generated per connected side                |
| Fences (~17)                 | Centre post + arms generated per connected side                  |
| Fence gates (12)             | Gate frame (closed / open)                                       |
| Glass panes / iron bars (38) | Thin post + panels generated per connected side                  |
| Doors (21)                   | Door leaf (left/right hinge, open state)                         |
| Trapdoors (21)               | Horizontal plate (top / bottom / open)                           |
| Carpets (25)                 | 1/16-high layer                                                  |

About 340 decorative blocks (torches, vines, signs, buttons, pistons, …) are
skipped – they have no solid collision shape and are not suitable for 3D
printing.

Exception: `minecraft:bamboo` (the plant) is not built from the four overlapping
vanilla multipart models; it becomes one **2/16 wide × 1 tall cuboid** using the
`bamboo_stalk` texture with the single-stalk UVs (a stalk strip plus small end caps).
The coloured preview / 3MF and the STL export agree on that shape, so it neither
renders as messy intersecting quads nor loses its print-ready thin stalk.

Geometry data:

- `stairs_geometry.py` – stair models and the rotation parameters of all 40 variants
- `block_geometry.py` – mapping from block id to geometry category

Both are auto-generated from the official Minecraft 1.21.11 client jar.

### WorldEdit blueprints (`.schematic` / `.schem`)

The upload button also accepts old WorldEdit blueprints in either layout; the
NBT root decides which, the extension is not trusted:

| Layout | Origin | Storage |
|--------|--------|---------|
| classic | MCEdit / WorldEdit <= 6, Minecraft <= 1.12 | `Blocks` numeric-id byte array + `Data` metadata byte array (plus optional `AddBlocks` high nibbles) |
| Sponge v1/v2/v3 | WorldEdit 7+ / FAWE, often saved as `.schem` | `Palette` of state strings + varint `BlockData` stream (v3 nests it in `Blocks`) |

The legacy id table (`legacy_blocks.py`, 1682 rows) comes from WorldEdit's
`legacy.json` (GPL-3.0, the same licence), a republished dump of Minecraft's own
flattening data, so **orientation is not guessed**: stair facing/half, slab
top/bottom, log and quartz-pillar axes, door facing/hinge/open, trapdoor
half/open and wool/terracotta colours all carry over. Two things the old format
never stored are reconstructed here:

- **fence / pane / wall connections**: each of the four sides is decided from
  whether the neighbour is a solid cube or a matching thin block
- **stair corners** stay `shape=straight` (vanilla derived inner/outer shapes
  from neighbouring stairs at runtime and neither classic nor Sponge v2 stores
  them), so quarter-turn stairs look straight

Size guard: a request over **30M cells** or **1.5M non-empty blocks** is
refused with HTTP 413
`{"error":"schematic_too_large","cells":...,"blocks":...,"maxCells":...,"maxBlocks":...}`
and the UI shows a hint instead of hanging the server or killing the tab. When
`layer_min` / `layer_max` are given the limit is applied to that closed range:
classic files decode only the slice (Sponge's varint stream has no random
access, so its check uses the whole file).

### Blueprints produced by converters

Many builders do not have the original `.litematic` any more – they only have an
old WorldEdit `.schematic` and convert it with a third-party tool (MCSTools,
WorldEdit, a web converter) before uploading. Those files are *legally* valid
litematic files, but they leave out region lists the writer considered empty
(usually `PendingBlockTicks` and `PendingFluidTicks`), and `litemapy` reads
those keys without checking::

    for block_ticks in nbt["PendingBlockTicks"]:

so the load dies with ``KeyError: 'PendingBlockTicks'`` before a single block is
parsed.

`litematic_compat.py` fills the missing lists in (an absent list of pending
ticks really does mean "none") and rewrites block names the converter copied
verbatim from a pre-1.13 blueprint (``grass_path`` → ``dirt_path``; the old
spelling has no model in a modern client jar and the block would be dropped
silently).

One limitation is worth knowing: a conversion only carries block ids, so the
**orientation stored in legacy metadata is lost** – stairs, fences, walls and
doors from such a blueprint all fall back to their default facing (every stair
faces north, no fence connects). Export `.litematic` straight from Litematica if
orientation matters.

### Very large blueprints and hidden-face culling

Only visible surfaces are meshed. A face shared by two adjacent full blocks is
dropped, and the decision is geometric: the quad must lie on the cell boundary
and the neighbour must truly cover all six faces of a 1×1×1 cube. That is measured
from the resolved model geometry rather than the `cube` family (which also contains
pressure plates, candles, anvils and other partial shapes), so visible faces are
never removed; partial blocks (slabs, stairs, fences ...) still act as occluders
and have their own boundary faces culled when they meet a full cube.

- **Support analysis is unaffected** – occupancy still records every non-empty block,
  so floating / overhang results are identical to before; the overlay is built from
  that block list, not from the mesh
- **Layer-range exports keep their cut faces** – only blocks inside the requested Y
  interval count as occluders, so the top and bottom of a slice stay closed
- **Measured** – 497k-block garden: 6.23M → 1.07M triangles, build 30 s → ~7 s;
  19547: 366k → 188k; tea house: 128k → 93k (many stairs/slabs, smaller gain).
  STL and 3MF exports shrink by the same factor. Each distinct block state is
  resolved once.

Two further trade-offs for big models:

- triangles are accumulated in `array('f')` and written out as raw bytes, which
  drops peak build memory for 500k blocks from ~5 GB to under 700 MB (a Python
  `list` of floats costs 32 bytes per value, four times the payload)
- the plain STL is only pre-fetched when the model is ≤2M triangles; larger ones
  build it when "Download STL" is clicked, so loading does not double and the
  browser does not hold hundreds of megabytes of Blob it may never use

### About Colors

The STL format stores geometry only and carries no color, so coloured export goes
through **3MF**, which supports per-triangle colour materials:

- **MC texture mode** – original textures are extracted at runtime from the Minecraft
  client jar / resource packs, and the official per-face UVs reproduce the in-game
  look exactly. Nothing is bundled with the repository; everything is read on demand.
- **Block colour mode** – each block type gets the average colour of its texture
  (biome-tinted blocks such as grass and leaves use a representative tint rather
  than the average of their greyscale mask).
- **Solid mode** – the whole model uses a single colour.

Texture resolution defaults to 16×16; the settings panel also offers 32×32 and
"no scaling" (keep the original resolution).

> **Slicer compatibility**: the 3MF is written with the standard
> `basematerials` resource plus per-triangle `pid`/`p1`. PrusaSlicer and
> OrcaSlicer split the object by material; **Bambu Studio ignores the per-face
> materials**, so the model lands as a single object on filament 1 (the colours
> stay in the file but have to be assigned by hand). The geometry itself slices
> fine — verified by producing G-code from Bambu Studio's CLI.

## Requirements

- Python 3.8+
- Flask
- litemapy
- Pillow (texture handling, optional)

## Installation

```bash
pip install flask litemapy pillow
```

## Usage

```bash
python server.py
```

Open your browser and navigate to `http://localhost:8080`.

- Click **Upload Litematic** to select a `.litematic` file – it will be converted and displayed in the viewer.
- Click **Open STL** to load an existing `.stl` file for preview.
- Click **Download STL** / **Download 3MF** to save the converted file.
- Click **Render settings** to open the settings panel, switch display modes and tune lighting and material parameters.
- Drag and drop `.stl` files directly onto the canvas.

### Configuring Minecraft Resources

In the **Minecraft resources** section of the settings panel, enter your
`.minecraft` folder (e.g. `D:\minecraft\.minecraft`) or the path to a client
jar, then click **Save**. The configuration is written to `config.ini` in the
project root so it can be reused next time.

The panel lists the resource packs found in that folder and lets you choose the
texture resolution (16×16 / 32×32 / no scaling).

### Export Units (export scale)

Both STL and 3MF are written in **millimetres**. `export.unit_mm` in
`config.ini` ("size per block (mm)" under *Export* in the settings panel)
controls how many millimetres one Minecraft block maps to; the default is 10 mm
(one block ≈ one metre in the world, i.e. 1:100).

After editing, hit **Apply and re-export**: the config is written and the STL is
regenerated, so "Download STL" hands out a file at the new scale instead of the
cached one. The panel shows the resulting print size live.

### Support Check

Hollow builds, tree canopies and the inside of a roof are all air underneath, so
they cannot be printed as-is. The *Support check* section offers:

- **Floating** (red) – blocks not connected to the lowest layer; the printer
  cannot start them from anywhere
- **Overhang** (orange) – connected to the ground, but the cell below is empty;
  needs support material or a bridge

The highlight is drawn with `depthTest: false`, so it is visible **through** the
model. Overhangs only draw their exposed underside (the surface that actually
needs support), floating blocks draw the whole cube. Detection runs in the same
server-side pass as the mesh (`support_check.py`) and travels in a binary tail
appended to `mesh.bin`.

### Smart Cut (storey floors + ceiling-hung decorations)

Minecraft buildings are mostly hollow shells, so printing one piece needs
supports everywhere and often exceeds the build volume. The **Smart cut**
toolbar button opens a side panel (`cut_service.py`) that plans, previews and
exports printable parts:

- **Floor cuts (floor1 / floor2 / … / roof)** – per layer the planner measures the
  largest connected exposed top / underside plate and the vertical neck width,
  then scores every horizontal plane (complete underside of the slab above plus
  the slab top below, adjusted by the neck width). Cuts scoring ≥ 0.5, at least
  3 layers apart and leaving enough cells on both sides are kept. Cuts sit right
  *below* a floor slab, so each upper part starts with a solid flat base. If the
  top band is ≥ 18% stairs / slabs / trapdoors / carpets it is labelled `roof`
  (roof / top storey), otherwise `floor_N`. The panel lists every candidate cut:
  unchecking one merges the two bands, checking it again splits them, and the
  preview is rebuilt each time.
- **Ceiling-hung decoration extraction** – a flood fill from the base layer that
  may only step laterally or *up* marks every block reachable from below/side as
  structure. Whatever is left can only be attached from above; 6-neighbour
  clusters with a contact block above become separate `decor_N` parts,
  annotated with the ceiling `anchor` cell, the host floor part (`attachTo`) and
  a glue offset (`glueOffsetMm`). Leftover clusters with no contact at all are
  fully floating and only produce a warning. Overhangs, balconies and eaves stay
  connected downward to the base, and wall-mounted lanterns connect laterally,
  so neither is extracted. The *Extract as separate parts* toggle disables it.
- **Part rebuild** – every part is meshed again from its own cell subset with
  in-part face culling (cells outside the part count as air). Cut faces appear
  automatically and each part is a closed union of block solids – no boolean or
  mesh repair is needed. Parts are pairwise disjoint and their union is the whole
  model (the `blocked` list applies here too). STL uses the simplified box
  writer, 3MF the coloured pipeline.
- **Preview** – `/api/cut/preview` returns a compact binary (`L2SC` magic + plan
  JSON + positions-only float32). The viewer builds one mesh per part, colours
  floor parts from a palette and decorations pink, and toggles visibility per
  part. While cutting, the main mesh and slice rail are hidden; closing the
  panel (or Esc) restores them, and hover picking is paused.
- **Export ZIP** – downloads `{stem}_parts.zip` with `{id}_{label}.stl` and/or
  `.3mf` per part (`format=stl|3mf|both`, 3MF carries per-face colour
  materials), `manifest.json` (bbox, mm sizes, block and triangle counts, cut
  scores, decoration anchors, `assembledOffsetMm`, `glueOffsetMm`) and a
  bilingual `README.txt` with assembly steps. Every part is seated onto Y = 0
  on its own (`seat=0` disables it).
- **Assembly** – stack floor parts bottom-up, matching each cut face to the top
  of the part below (see `assembledOffsetMm`); glue decorations under their host
  ceiling using `glueOffsetMm`, measured from the printed bounding-box minimum
  corner of both parts. Tree supports are recommended for thin hanging pieces.
- **Limits** – resolution is one block and cuts lie on block boundaries (no
  oblique planes or booleans); fully floating blocks are only warned about;
  floor detection is heuristic and adjustable through the cut checkboxes;
  multi-deck non-building models (e.g. a yacht) may produce many cuts and the
  panel warns about that.

### Layer Slicing and Layer-Range Export

Once a model is loaded a vertical rail appears along the right of the viewport
(Minecraft's Y axis is the vertical axis on screen):

- Two handles set a **closed interval** `[low, high]`, shown as `Y 12 – 45 · 34 layers`
- Drag a handle to move that bound, drag the coloured band to shift the whole
  window, click the bare track to jump the nearest bound, double-click the track
  (or press ⟳) to show everything again
- Once the rail has focus, arrow keys nudge the boundary that was activated last:
  the rail remembers whether the low or high handle was touched, and a boundary
  can never cross the other one or leave the model's layer range
- Layers outside the interval are not drawn; the grid/ground follows the cut
  plane so the slice sits on the platform instead of hovering in mid-air

The backend emits triangles **layer by layer**, so "show layers a–b" is just a
`geometry.setDrawRange()` on a contiguous run -- dragging never rebuilds the mesh
or hits the server. The support overlay records per-layer spans too and is
clipped the same way.

The *Advanced export* section shares that interval (what you see is what you get):

- Type the from/to layer directly; the viewport follows immediately
- **Export range STL / 3MF** writes only the layers inside `[a, b]`, with a
  `_y{a}-{b}` filename suffix
- An interval with no blocks answers `400 {"error":"empty_layer_range"}`

**Drop onto the bed** is on by default: exports move their lowest layer to Y=0.
A middle layer range would otherwise keep its schematic height, and slicers
report the plate as empty (`no object fully inside plate`). Uncheck it to keep the
original coordinates.

### Export range prompt for a partial slice

When the viewport shows only part of the model (the layer rail is not on the full
range), the toolbar **Download STL** and **Download 3MF** buttons first ask:

- **Export all** – ignore the slice and export the whole model (no filename suffix)
- **Preview only** – export only the visible layer interval, with a `_y{low}-{high}` suffix
- **Cancel** – downloads nothing; `Esc` or clicking the backdrop also cancels

The panel's *Export range STL / 3MF* buttons already target an explicit range, so
they never ask. When the slice covers the whole model the toolbar buttons
download directly without a prompt.

### Block more blocks

Type one block ID per line in **Block more blocks** in the settings panel:

- Both `minecraft:oak_leaves` and `oak_leaves` work (the `minecraft:` namespace
  is added automatically); entries are lower-cased, de-duplicated, and blank
  lines or `#` comments are ignored; `grass` / `minecraft:grass` are accepted as
  the legacy id for `minecraft:grass_block`
- The list is stored in the cookie `l2s_blocked_blocks` (one year, this browser
  only), so it survives reloads and is reused on the next visit
- Blocked blocks are not drawn, no longer occlude neighbours' hidden-face
  culling, are skipped by the support check, and are absent from STL / 3MF
  exports; saving or **Clear all** rebuilds the loaded model immediately
- After saving, the status reads `Saved and applied · N blocks hidden`; if no
  block in the current model matched, a yellow warning asks you to check the ID.
  Use the hover block ID at the top-right to discover the exact ID
- The blocks the project already skips (torches, signs, plants, ...) are
  unaffected and need not be listed again

The backend endpoints (`/api/mesh`, `/api/export/3mf`, `/convert`) accept the
same list in the multipart field `blocked`, one ID per line or comma-separated.

### Hover block ID and green outline

A small overlay at the top-right of the viewport reads `Hovered block <id>  ☑ Green outline`:

- Moving over the model shows the ID of the block whose face is under the cursor
  (e.g. `minecraft:oak_leaves`); leaving the canvas or hovering the background
  shows `—`
- **Green outline** is on by default and draws a thin green wire box around the
  hovered block cell (scaled/sliced with the model); turning it off keeps the ID
- With a partial slice only visible layers are picked; changing the slice or
  orbiting clears/refreshes the highlight
- Locally opened `.stl` files and the fallback STL have no block table and show `—`
- Implementation: `/api/mesh` ships a per-triangle → block-record → cell +
  palette-ID table; the client performs GPU picking with a 1×1 off-screen render
  (only the cursor pixel), avoiding CPU raycasts over millions of triangles

### Auto-rotate

The **Auto-rotate** toolbar button orbits the camera around `controls.target`
with the same spherical-theta step as a left-drag (`theta -= angle`):

- **2 RPM**, **clockwise seen from above** (~30 s per turn) — the low setting of
  common motorised jewellery turntables
- Because the camera moves, the **grid and ground turn with the model** exactly
  like a left-drag; holding a drag pauses auto-rotate and releasing resumes it
- Angle accumulates from real time, independent of any target frame-rate cap;
  clicking the button again stops immediately

### FPS readout and target frame rate

A small badge in the bottom-left corner of the viewport shows
`current FPS · target N`. Click it to open a target frame-rate slider:

- Default 60; the slider is not linear in FPS but follows an **exponential value
  table** (`FPS_VALUES`):
  - **10–120**: one value per FPS, for precise adjustment (each arrow key press is exactly ±1)
  - **above 120**: progressively coarser steps (125, 130, 140 ... 1000, 1200 ... 10000)
  - **far right**: `∞` unlimited (render on every `requestAnimationFrame`)
- The display refresh rate is no longer probed; the cap is whatever you choose.
  Below the display rate whole display frames are skipped to hold the target; above
  it the renderer simply runs at the display rate
- Current FPS counts frames actually rendered, updated every 0.5 s; unlimited shows
  as `target ∞`
- Keyboard: arrows move one table entry, Home jumps to 10, End jumps to unlimited

### Keyboard sliders

Every `input[type=range]` slider in the panel (including the target FPS slider) supports:

- `←` / `↓` decrease and `→` / `↑` increase by one step, clamped to min / max
- `PageUp` / `PageDown` move ten steps, `Home` / `End` jump to min / max
- When focus is on the page background (for example right after clicking the
  canvas), arrow keys still drive the slider that was touched last
- For the FPS slider a step is one entry of the exponential table above

### API Endpoints

**POST** `/convert` – Upload a schematic (`.litematic` / `.schematic` / `.schem`) and receive a binary `.stl` response.

- Request: `multipart/form-data` with field name `file`
- Optional: `layer_min` / `layer_max` (closed layer interval), `seat=0` to keep the schematic height (seating is on by default), `blocked` (newline/comma-separated extra block IDs to skip)
- Response: `application/octet-stream` (binary STL, millimetres)

**POST** `/api/mesh` – Upload a schematic and receive a zipped textured mesh.

- Request: `multipart/form-data` with field name `file`; optional `blocked` field (same list format)
- Response: `application/zip` containing `mesh.bin` (positions / normals / UVs / face indices) and `atlas.png`
- The JSON header carries `layers: [[y, triangles], ...]` (ascending),
  `layerRange: [lowest, highest]`, `blockPalette` (block IDs) and
  `blockedCount` (extra blocked blocks skipped this time)
- Optional tail after the support issues: `uint32 recordCount`,
  `int32 cells[recordCount*3]`, `uint16 paletteIdx[recordCount]`,
  `uint32 triCount`, `uint32 blockRecord[triCount]` (hover-pick table)

**POST** `/api/export/3mf` – Upload a schematic and receive a coloured `.3mf`.

- Request: `multipart/form-data` with field name `file`
- Optional: `layer_min` / `layer_max` / `seat=0` / `blocked`, as above
- Response: `application/octet-stream` (3MF, millimetres, per-face colour materials)

**POST** `/api/cut/plan` – smart-cut plan as JSON.

- Request: `multipart/form-data` with `file`; optional `blocked`, `cuts` (JSON array or
  comma-separated cut layers; absent = auto-detect, `[]` = no cuts, one whole part),
  `decor=0` to disable decoration extraction
- Response: `application/json` with `model` (blocks / bbox / layer range / mm size),
  `cuts` (selected cuts with scores), `candidates` (all auto-detected cuts), `parts`
  (floor / roof / decoration entries: layers, cell count, bbox, sizes, support stats,
  `anchor` / `attachTo` / `glueOffsetMm` for decorations) and `warnings`

**POST** `/api/cut/preview` – per-part preview binary (same fields as `/api/cut/plan`).

- Response: `application/octet-stream`: `L2SC` magic + uint32 header length + UTF-8 plan
  JSON (each part extended with `triangleStart` / `triangleCount`) + float32 vertex
  positions (9 floats per triangle, block units; JSON padded to a 4-byte boundary)
- Requires the Minecraft resource resolver; `503 minecraft_not_configured` otherwise

**POST** `/api/cut/export` – per-part ZIP.

- Request: `multipart/form-data` with `file`; optional `blocked`, `cuts`, `decor`,
  `format=stl|3mf|both` (default `stl`), `seat=0`
- Response: `application/zip`, download name `{stem}_parts.zip`, containing
  `{id}_{label}.stl` / `.3mf` per part, `manifest.json` and `README.txt`; formats with
  3MF need the Minecraft resource resolver (503 otherwise)

**GET** `/api/config` – Read the current configuration (`config.ini`).

**POST** `/api/config` – Write the configuration, JSON body:

```json
{
  "minecraft": { "path": "D:/minecraft/.minecraft", "resourcepack": "", "texture_size": "16" },
  "export": { "unit_mm": "10" }
}
```

## Project Structure

```
litematic2stl/
├── server.py              # Flask backend – routes, STL conversion and smart-cut API
├── cut_service.py         # smart cut: cell grid, floor detection, decoration extraction, piece meshing + zip
├── test_smart_cut.py      # smart-cut unit tests (no Minecraft client needed)
├── config_store.py        # config.ini reader/writer
├── render_service.py      # texture atlas, textured mesh builder, 3MF export
├── mc_textures.py         # Minecraft model/texture resolver (jar + resource packs)
├── model_geometry.py      # official models → per-face geometry + UVs
├── mesh_builder.py        # mesh binary encoding
├── litematic_compat.py    # tolerant litematic loader (converter output)
├── schematic_io.py        # WorldEdit blueprint loader (legacy ids / Sponge palette)
├── legacy_blocks.py       # legacy id:meta -> modern block state table (1682 rows)
├── threemf.py             # coloured 3MF writer
├── block_geometry.py      # block id → geometry family
├── stairs_geometry.py     # stair models and rotation parameters
├── static/
│   ├── index.html         # 3D viewer UI
│   ├── css/style.css
│   ├── vendor/three/      # vendored Three.js r173 (MIT, LICENSE included)
│   └── js/
│       ├── app.js         # Three.js viewer application
│       └── i18n.js        # Chinese / English strings
└── config.ini             # runtime configuration (generated)
```

## TODO
- [x] Fix the light and shadow issues (full render settings panel exposed)
- [x] Support more blocks (now covers ~98% of common building blocks)
- [x] Fix volume calculating issues (fixed the cube top-face winding; volume error went from -67% to 0)
- [x] Coloured rendering and coloured export (MC texture / block colour / solid modes, coloured 3MF export)
- [x] Support check (floating / overhang highlight, see-through)
- [x] Export scale (mm per block) configurable in the UI and persisted
- [x] Hidden-face culling (shared faces between full blocks skipped; support check and slice boundaries unaffected)
- [x] Local Three.js, FPS / target frame-rate readout and cap (exponential slider), keyboard slider controls
- [x] Settings panel as an overlay, toolbar support-check button (off by default), simplified slender bamboo cuboid
- [x] Export range prompt for partial slices, cookie-backed extra blocked blocks, auto-rotate (2 RPM clockwise)
- [x] Auto-rotate as a camera orbit (same spherical-theta logic as left-drag; grid turns too), hover block ID + green outline, blocked-count / no-match feedback
- [x] Smart cut: storey floors (floor1…roof), ceiling-hung decoration extraction, per-part preview / visibility, parts ZIP (STL/3MF + manifest + README)
- [ ] Oblique cut planes / boolean connectors (mortise-tenon, pins with clearance); automatic build-volume sub-splitting
- [ ] Embed the textures in the exported file (3MF supports it; currently colour-only materials)
- [ ] Draw translucent blocks (glass, leaves) in a separate pass

## On STEP export (evaluated, not implemented)

Bambu Studio does ship OpenCASCADE (`TKSTEP.dll` / `TKXDESTEP.dll`) and its docs
recommend STEP — for CAD models. For this tool it buys nothing:

- STEP is a B-rep format; the geometry has to be analytic surfaces. A voxel model
  has none, so it can only degrade to `FACETED_BREP` (point list + plane + loop per
  face). At this project's face counts that is **50–90 MB of text** for a model
  whose 3MF is 2.3 MB, and OCC still has to sew and tessellate it on import.
- The point of STEP is editability and boolean work. Sliced into 180k planar
  patches a Minecraft build is neither readable nor editable in CAD.
- What a slicer actually cares about is a clean mesh, not the container. Our 3MF
  imports into Bambu Studio with `edges_fixed=0 / degenerate_facets=0 /
  backwards_edges=0` and slices straight to G-code.

If it is ever wanted, the right shape is one solid per connected component,
gated to small models (<5000 blocks), and it would drag a 100 MB+ native library
into the web service. Not worth it today.


## Credits

- **[Three.js](https://threejs.org/)** by [mrdoob](https://github.com/mrdoob) and contributors  
  Licensed under the MIT License.  
  Copyright © 2010-2026 three.js authors.
  r173 files (`three.module.js`, `three.core.js`, `OrbitControls`, `STLLoader`) are
  vendored under `static/vendor/three/` with the original MIT license in `LICENSE`.

- **[litemapy](https://github.com/SmylerMC/litemapy)** by [SmylerMC](https://github.com/SmylerMC) and contributors  
  Licensed under the GPL-3.0 License.  

- **[vue3-mcpixelart](https://github.com/TgkRuobin/vue3-mcpixelart)** by [TgkRuobin](https://github.com/TgkRuobin) 
  - Inspired the web preview page.

- **Legacy block mapping data** from [WorldEdit](https://github.com/EngineHub/WorldEdit)'s
  `legacy.json` (GPL-3.0), generated from Minecraft's official flattening data.

Special thanks to the open-source community for their invaluable insights.

## Motivation
I’ve always been fascinated by 3D modeling and 3D printing, but professional tools like Blender come with a steep learning curve that can be intimidating. Minecraft, on the other hand, is a game I know well—its block-based building is intuitive, simple, and enjoyable. So I thought: why not use Minecraft as my “modeling software” and then convert those builds into the standard STL format for 3D printing? This tool was born exactly from that idea—it lets me bypass complex modeling software and bring my ideas to life in a way I’m already comfortable with.(Actually, I don't have a 3D printer. If there are any issues with printing the generated model, please adjust it yourself or submit an issue)

## AI Usage Declaration

This project makes extensive use of AI-assisted coding tools.

- **Primary tool**: DeepSeek
- **Scope**: The vast majority of front-end code (HTML, CSS, JavaScript) was initially generated by AI, as I am not a JavaScript expert. Some of the backend python code was generated by AI.
- **Human verification**: All AI-generated code has been manually reviewed, tested, and verified to work correctly in the target environment. 

I believe in transparency and encourage others to do the same. If you use AI to assist your contributions, please disclose it as outlined in our contributing guidelines.

## License

GPL-3.0 license
