"""Minecraft texture extraction for litematic2stl.

Reads block textures out of a Minecraft client jar and/or resource packs at
runtime.  Nothing is bundled with this project - the textures are always
extracted from files the user points at.

The mapping from block id -> texture is derived from the official client
models: each blockstate points at a model, the model (possibly through
parents) declares a `textures` map, and each face references a texture by
`#key`.  Resolving that chain yields the correct texture per face, which is
what a textured render needs.

Only the textures that a given schematic actually uses are loaded, so memory
stays bounded regardless of how large the resource pack is.
"""
import io
import json
import os
import zipfile

from PIL import Image


# --------------------------------------------------------------------------
# locating the game files
# --------------------------------------------------------------------------

def find_client_jar(mc_path):
    """Return the path of the client jar for a .minecraft dir, or the jar itself.

    When several versions are installed the newest *release* wins: version
    folders are compared numerically (1.21.11 > 1.20.1) and the vanilla
    client jar of that version is preferred over modded ones.
    """
    if not mc_path:
        return None
    mc_path = os.path.abspath(mc_path)

    if os.path.isfile(mc_path):
        if mc_path.lower().endswith('.jar'):
            return mc_path
        return None

    # a .minecraft directory: look for versions/<id>/<id>.jar
    versions = os.path.join(mc_path, 'versions')
    if not os.path.isdir(versions):
        return None

    def version_key(entry):
        parts = []
        for chunk in entry.replace('-', '.').split('.'):
            parts.append(int(chunk) if chunk.isdigit() else 0)
        return parts

    candidates = []
    for entry in sorted(os.listdir(versions)):
        vdir = os.path.join(versions, entry)
        if not os.path.isdir(vdir):
            continue
        own = os.path.join(vdir, entry + '.jar')
        # prefer the jar named after the folder: that is the vanilla client
        if os.path.isfile(own):
            candidates.append((version_key(entry), 1, own))
            continue
        for f in os.listdir(vdir):
            if f.lower().endswith('.jar'):
                candidates.append((version_key(entry), 0, os.path.join(vdir, f)))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1]))
    return candidates[-1][2]


def find_resource_packs(mc_path):
    """Return resource pack zips found next to the game, newest first.

    A .minecraft directory may hold packs in `resourcepacks/`; resource packs
    are zip files whose assets/ live at the root.
    """
    if not mc_path:
        return []
    mc_path = os.path.abspath(mc_path)
    found = []
    for sub in ('resourcepacks', 'packs', 'resource_packs'):
        d = os.path.join(mc_path, sub)
        if not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.lower().endswith('.zip'):
                found.append(os.path.join(d, f))
    return found


def _is_resource_pack(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
        return any(n.startswith('assets/minecraft/textures/') for n in names)
    except Exception:
        return False


# --------------------------------------------------------------------------
# model resolution: block -> face -> texture
# --------------------------------------------------------------------------

class BlockModelResolver:
    """Resolves a block id + blockstate into per-face texture names."""

    def __init__(self, jar_path=None, packs=None):
        self.jar_path = jar_path
        self.zip = zipfile.ZipFile(jar_path) if jar_path else None
        self.packs = list(packs or [])

        self._blockstates = {}
        self._model_cache = {}
        self._texture_cache = {}
        self._lock = __import__('threading').RLock()

    def close(self):
        if self.zip:
            self.zip.close()
            self.zip = None

    # ---- raw file access -------------------------------------------------
    def _read_json(self, name):
        for src in [self.zip] + self.packs:
            if src is None:
                continue
            try:
                with src.open(name) as f:
                    return json.load(f)
            except KeyError:
                continue
        return None

    def _read_bytes(self, name):
        for src in [self.zip] + self.packs:
            if src is None:
                continue
            try:
                return src.read(name)
            except KeyError:
                continue
        return None

    # ---- blockstate -> model --------------------------------------------
    def _blockstate(self, block_id):
        if block_id in self._blockstates:
            return self._blockstates[block_id]
        # blockstate files are named without the namespace
        short = block_id.split(':')[-1]
        bs = self._read_json('assets/minecraft/blockstates/%s.json' % short)
        self._blockstates[block_id] = bs
        return bs

    def _model(self, model_name):
        """Return the merged model dict (elements + resolved texture vars)."""
        if model_name in self._model_cache:
            return self._model_cache[model_name]
        with self._lock:
            if model_name in self._model_cache:
                return self._model_cache[model_name]
            merged = self._resolve_model(model_name, set())
            self._model_cache[model_name] = merged
            return merged

    def _resolve_model(self, model_name, seen):
        """Merge a model with its parents (parents contribute textures and
        elements; the child wins)."""
        if model_name in seen:
            return {'elements': [], 'textures': {}}
        seen.add(model_name)

        short = model_name.split(':')[-1].split('/')[-1]
        d = self._read_json('assets/minecraft/models/block/%s.json' % short)
        if d is None:
            return {'elements': [], 'textures': {}}

        parent_tex = {}
        parent_elems = []
        parent = d.get('parent')
        if parent:
            p = self._resolve_model(parent, seen)
            parent_tex = p['textures']
            parent_elems = p['elements']

        textures = dict(parent_tex)
        textures.update(d.get('textures') or {})
        elements = d.get('elements')
        if elements is None:
            elements = parent_elems

        return {'elements': elements, 'textures': textures}

    # ---- block -> per-face textures --------------------------------------
    def block_faces(self, block_id, state=None):
        """Return {face_name: texture_path} for a block in a given state.

        face_name is one of down/up/north/south/east/west.
        texture_path is like 'minecraft:block/stone_bricks'.
        """
        bs = self._blockstate(block_id)
        if not bs:
            return {}

        variants = bs.get('variants')
        if variants:
            model_name, x_rot, y_rot = self._pick_variant(variants, state or {})
            model = self._model(model_name)
            faces = self._faces_from_elements(model, x_rot, y_rot)
            if faces:
                return faces

        # multipart (walls, fences, panes): gather every model used
        multipart = bs.get('multipart')
        if multipart:
            merged = {}
            for part in multipart:
                apply = part.get('apply')
                applies = apply if isinstance(apply, list) else [apply]
                for a in applies:
                    if not isinstance(a, dict):
                        continue
                    m = a.get('model')
                    if not m:
                        continue
                    model = self._model(m)
                    for k, v in self._faces_from_elements(model, a.get('x', 0), a.get('y', 0)).items():
                        merged.setdefault(k, v)
            if merged:
                return merged
        return {}

    def _pick_variant(self, variants, state):
        """Choose the blockstate variant matching the given properties."""
        if '' in variants:
            v = variants['']
            if isinstance(v, list):
                v = v[0]
            return v.get('model'), v.get('x', 0), v.get('y', 0)

        # build an index of (property set) -> variant
        best = None
        best_score = -1
        for key, v in variants.items():
            if isinstance(v, list):
                v = v[0]
            props = {}
            for kv in key.split(','):
                if '=' in kv:
                    k, val = kv.split('=', 1)
                    props[k] = val
            score = 0
            ok = True
            for k, val in props.items():
                if k in state and state[k] != val:
                    ok = False
                    break
                if k in state:
                    score += 1
            if ok and score > best_score:
                best_score = score
                best = v
        if best is None:
            key = sorted(variants)[0]
            best = variants[key]
            if isinstance(best, list):
                best = best[0]
        return best.get('model'), best.get('x', 0), best.get('y', 0)

    def _faces_from_elements(self, model, x_rot, y_rot):
        """Map each element face to a texture, honouring model rotations."""
        elements = model.get('elements') or []
        textures = model.get('textures') or {}
        out = {}

        for el in elements:
            for face_name, face in (el.get('faces') or {}).items():
                tex = self._resolve_texture(face.get('texture'), textures)
                if tex is None:
                    continue
                rotated = self._rotate_face(face_name, x_rot, y_rot)
                out.setdefault(rotated, tex)
        return out

    def _resolve_texture(self, ref, textures):
        """Resolve a face's texture reference to a texture path.

        Modern Minecraft versions allow a texture entry to be an object
        rather than a plain string, e.g.
            {"force_translucent": true, "sprite": "minecraft:block/x_top"}
        The `sprite` key then names the actual image.

        The result is always normalised to `<namespace>:<path>` so that
        "block/dirt" and "minecraft:block/dirt" map to one single texture.
        """
        if not ref:
            return None
        if isinstance(ref, dict):
            ref = ref.get('sprite')
            if not ref:
                return None
        if ref.startswith('#'):
            key = ref[1:]
            val = textures.get(key)
            if val is None:
                # follow one level of indirection (#other -> "minecraft:block/x")
                return None
            return self._resolve_texture(val, textures)
        return self._normalise_texture(ref)

    @staticmethod
    def _normalise_texture(ref):
        """Return `<namespace>:<path>` for a texture reference."""
        if not ref:
            return None
        ref = ref.replace('\\', '/')
        if ':' in ref:
            ns, _, path = ref.partition(':')
            ns = ns or 'minecraft'
        else:
            ns, path = 'minecraft', ref
        # strip a leading "block/" duplication: "block/block/x" -> "block/x"
        parts = [p for p in path.split('/') if p]
        if len(parts) > 1 and parts[0] == 'block' and parts[1].startswith('block/'):
            parts = parts[1:]
        return '%s:%s' % (ns, '/'.join(parts))

    @staticmethod
    def _rotate_face(face, x_rot, y_rot):
        """Rotate a face name the same way Minecraft rotates the model."""
        # face -> (x, y, z) direction
        dirs = {
            'down': (0, -1, 0), 'up': (0, 1, 0),
            'north': (0, 0, -1), 'south': (0, 0, 1),
            'west': (-1, 0, 0), 'east': (1, 0, 0),
        }
        rev = {v: k for k, v in dirs.items()}
        x, y, z = dirs[face]

        if x_rot:
            a = x_rot % 360
            if a == 90:
                y, z = -z, y
            elif a == 180:
                y, z = -y, -z
            elif a == 270:
                y, z = z, -y
        if y_rot:
            a = y_rot % 360
            if a == 90:
                x, z = z, -x
            elif a == 180:
                x, z = -x, -z
            elif a == 270:
                x, z = -z, x
        return rev.get((x, y, z), face)

    # ---- texture pixels --------------------------------------------------
    def texture_bytes(self, tex_ref):
        """Return the PNG bytes for a texture reference like
        'minecraft:block/stone_bricks'."""
        if tex_ref in self._texture_cache:
            return self._texture_cache[tex_ref]
        data = None
        ns, _, path = tex_ref.partition(':')
        if not path:
            ns, path = 'minecraft', ns
        name = 'assets/%s/textures/%s.png' % (ns, path)
        data = self._read_bytes(name)
        if data is None:
            # some assets live under textures/block/ vs textures/blocks/
            alt = 'assets/%s/textures/block/%s.png' % (ns, path.split('block/')[-1])
            data = self._read_bytes(alt)
        self._texture_cache[tex_ref] = data
        return data

    def has_texture(self, tex_ref):
        return self.texture_bytes(tex_ref) is not None


def average_color(png_bytes):
    """Average RGB of a texture, used for the flat-colour fallback."""
    try:
        img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    except Exception:
        return (128, 128, 128)
    px = img.getdata()
    r = g = b = n = 0
    for cr, cg, cb, ca in px:
        if ca < 32:
            continue
        r += cr; g += cg; b += cb; n += 1
    if not n:
        return (128, 128, 128)
    return (r // n, g // n, b // n)


def downscale(png_bytes, size):
    """Resize a texture to `size` x `size` (nearest keeps the pixel look)."""
    if not size:
        return png_bytes
    try:
        img = Image.open(io.BytesIO(png_bytes)).convert('RGBA')
    except Exception:
        return png_bytes
    if img.size == (size, size):
        return png_bytes
    img = img.resize((size, size), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, format='PNG')
    return out.getvalue()
