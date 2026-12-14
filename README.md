# Litematica to STL

Convert Minecraft Litematica schematics to 3D-printable STL files with a live 3D preview.

## Features

- **Convert** `.litematic` files to binary `.stl` format
- **Preview** models in an interactive 3D viewer (rotate / zoom / pan)
- **Three display modes** – solid / block colour (one colour per block type) / MC textures (original in-game materials)
- **Coloured export** – export `.3mf` files with per-face colour materials (the de-facto standard for colour 3D printing)
- **Render settings panel** – roughness, metalness, exposure, ambient / key / fill / rim light intensity, shadows, grid, ground and wireframe, all live-adjustable
- **Automatic Minecraft resource detection** – point at a `.minecraft` folder or a client jar and the resource packs and textures are picked up automatically
- **Colour theming** – dark & light mode for the viewer
- **Model info** – face count, vertex count, bounding box size, material count
- **Drag-and-drop** support for `.stl` files directly into the viewer
- **Open existing STL files** – load and inspect any `.stl` file

## How it works

The project consists of two parts:

- **Backend** (`server.py`) – A Flask server that reads Litematica schematic files using `litemapy`, converts recognized blocks into triangular mesh geometry, and outputs a binary STL file.
- **Frontend** (`static/`) – A Three.js-based 3D viewer that renders the STL in the browser with full lighting, shadow, and orbit controls.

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

Geometry data:

- `stairs_geometry.py` – stair models and the rotation parameters of all 40 variants
- `block_geometry.py` – mapping from block id to geometry category

Both are auto-generated from the official Minecraft 1.21.11 client jar.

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

### Export Units

Both STL and 3MF are written in **millimetres**. `export.unit_mm` in
`config.ini` ("mm per block" in the settings panel) controls how many
millimetres one Minecraft block maps to; the default is 10 mm (1:1 real scale).

### API Endpoints

**POST** `/convert` – Upload a `.litematic` file and receive a binary `.stl` response.

- Request: `multipart/form-data` with field name `file`
- Response: `application/octet-stream` (binary STL, millimetres)

**POST** `/api/mesh` – Upload a `.litematic` file and receive a zipped textured mesh.

- Request: `multipart/form-data` with field name `file`
- Response: `application/zip` containing `mesh.bin` (positions / normals / UVs / face indices) and `atlas.png`

**POST** `/api/export/3mf` – Upload a `.litematic` file and receive a coloured `.3mf`.

- Request: `multipart/form-data` with field name `file`
- Response: `application/octet-stream` (3MF, millimetres, per-face colour materials)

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
├── server.py              # Flask backend – routes and STL conversion
├── config_store.py        # config.ini reader/writer
├── render_service.py      # texture atlas, textured mesh builder, 3MF export
├── mc_textures.py         # Minecraft model/texture resolver (jar + resource packs)
├── model_geometry.py      # official models → per-face geometry + UVs
├── mesh_builder.py        # mesh binary encoding
├── threemf.py             # coloured 3MF writer
├── block_geometry.py      # block id → geometry family
├── stairs_geometry.py     # stair models and rotation parameters
├── static/
│   ├── index.html         # 3D viewer UI
│   ├── css/style.css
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
- [ ] Embed the textures in the exported file (3MF supports it; currently colour-only materials)

## Credits

- **[Three.js](https://threejs.org/)** by [mrdoob](https://github.com/mrdoob) and contributors  
  Licensed under the MIT License.  
  Copyright © 2010-2026 three.js authors.

- **[litemapy](https://github.com/SmylerMC/litemapy)** by [SmylerMC](https://github.com/SmylerMC) and contributors  
  Licensed under the GPL-3.0 License.  

- **[vue3-mcpixelart](https://github.com/TgkRuobin/vue3-mcpixelart)** by [TgkRuobin](https://github.com/TgkRuobin) 
  - Inspired the web preview page.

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
