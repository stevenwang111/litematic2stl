"""3MF export with per-face colours.

3MF is the format slicers expect for multi-colour prints: it carries real
material definitions and assigns them per triangle.  We write one colour
resource per material and reference it from the triangles.
"""
import io
import zipfile
import xml.etree.ElementTree as ET

CT_NS = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
MODEL_NS = 'http://schemas.microsoft.com/3dmanufacturing/material/2015/02'
REL_NS = 'http://schemas.microsoft.com/3dmanufacturing/relationships/2013/01'
CONTENT_TYPES_NS = 'http://schemas.openxmlformats.org/package/2006/content-types'

ET.register_namespace('', CT_NS)
ET.register_namespace('m', MODEL_NS)
ET.register_namespace('r', REL_NS)


def _hex(color):
    r, g, b = (max(0, min(255, int(c))) for c in color)
    return '#%02X%02X%02X' % (r, g, b)


def build_3mf(positions, uvs, faces, materials, name='model', scale=10.0):
    """Return the bytes of a 3MF file.

    positions : flat list of floats, 3 per vertex
    uvs       : flat list of floats, 2 per vertex
    faces     : list of material indices, one per triangle
    materials : list of dicts with 'name' and 'color' (r, g, b)
    scale     : millimetres per block (the file declares millimeter units)
    """
    ct = ET.Element('{%s}Types' % CT_NS)
    ET.SubElement(ct, '{%s}Default' % CT_NS, Extension='.rels',
                  ContentType='application/vnd.openxmlformats-package.relationships+xml')
    ET.SubElement(ct, '{%s}Default' % CT_NS, Extension='.model',
                  ContentType='application/vnd.ms-package.3dmanufacturing-3dmodel+xml')

    rels = ET.Element('{%s}Relationships' % REL_NS)
    ET.SubElement(rels, '{%s}Relationship' % REL_NS, Id='rel-1',
                  Target='/3D/3dmodel.model',
                  Type='http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel')

    root = ET.Element('{%s}model' % CT_NS)
    root.set('unit', 'millimeter')
    root.set('{http://www.w3.org/XML/1998/namespace}lang', 'en-US')

    resources = ET.SubElement(root, '{%s}resources' % CT_NS)
    obj = ET.SubElement(resources, '{%s}object' % CT_NS, id='1',
                        type='model')
    mesh = ET.SubElement(obj, '{%s}mesh' % CT_NS)

    # De-duplicate vertices: a box shares its corners between the two
    # triangles of each quad, so this roughly halves the file size.
    unique = []
    index_map = {}
    triangles = []
    for t in range(len(faces)):
        idx = []
        for k in range(3):
            vi = t * 3 + k
            key = (round(positions[vi * 3] * scale, 4),
                   round(positions[vi * 3 + 1] * scale, 4),
                   round(positions[vi * 3 + 2] * scale, 4))
            got = index_map.get(key)
            if got is None:
                got = len(unique)
                index_map[key] = got
                unique.append(key)
            idx.append(got)
        triangles.append(idx)

    vertices = ET.SubElement(mesh, '{%s}vertices' % CT_NS)
    for x, y, z in unique:
        ET.SubElement(vertices, '{%s}vertex' % CT_NS, x='%.4f' % x,
                      y='%.4f' % y, z='%.4f' % z)

    # one colour resource per material
    base_id = 2
    colour_ids = {}
    for i, mat in enumerate(materials):
        colour = ET.SubElement(resources, '{%s}basematerials' % MODEL_NS,
                               id=str(base_id + i))
        ET.SubElement(colour, '{%s}base' % MODEL_NS,
                      name=str(mat.get('name', 'material_%d' % i)),
                      displaycolor=_hex(mat.get('color', (128, 128, 128))))
        colour_ids[i] = base_id + i

    triangles_el = ET.SubElement(mesh, '{%s}triangles' % CT_NS)
    for t, idx in enumerate(triangles):
        attrs = {
            'v1': str(idx[0]), 'v2': str(idx[1]), 'v3': str(idx[2]),
        }
        mat_idx = faces[t]
        if mat_idx in colour_ids:
            attrs['pid'] = str(colour_ids[mat_idx])
            attrs['p1'] = str(colour_ids[mat_idx])
        ET.SubElement(triangles_el, '{%s}triangle' % CT_NS, **attrs)

    build = ET.SubElement(root, '{%s}build' % CT_NS)
    ET.SubElement(build, '{%s}item' % CT_NS, objectid='1')

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   + ET.tostring(ct, encoding='unicode'))
        z.writestr('_rels/.rels',
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   + ET.tostring(rels, encoding='unicode'))
        z.writestr('3D/3dmodel.model',
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   + ET.tostring(root, encoding='unicode'))
    return out.getvalue()
