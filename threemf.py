"""3MF export with per-face colours.

3MF is the format slicers expect for multi-colour prints: it carries real
material definitions and assigns them per triangle.  One material group holds
every colour and each triangle references its entry through ``pid``/``p1``.

Two things decide whether the file survives contact with a slicer:

Package layout
--------------
::

    [Content_Types].xml
    _rels/.rels                     <- OPC relationships namespace!
    3D/3dmodel.model

``_rels/.rels`` must use the *OPC* relationship namespace
(``.../package/2006/relationships``) with an absolute ``/3D/3dmodel.model``
target.  A 3MF-specific namespace there leaves the reader unable to resolve the
relationship set, so the file looks like it contains no geometry at all --
which is exactly the "does not contain any geometry data" error.

Element namespaces
------------------
Every element is written with the *default* namespace.  ElementTree switches to
an ``ns0:`` prefix as soon as a second namespace is registered, and some
loaders (Bambu Studio) match on the plain element names, so ``ns0:Types`` or
``ns0:Relationship`` makes the whole package unreadable even though the XML is
perfectly valid.  Both package parts are therefore emitted as literal strings.

One object, not one object per colour
-------------------------------------
Splitting the mesh into an object per material was tried and rejected: the
material regions are open surface patches (only the visible faces of a block
carry that texture), and slicers refuse open shells, so every plate failed with
"Failed slicing the model".  A single closed mesh with per-triangle properties
slices fine.
"""
import io
import zipfile
import xml.etree.ElementTree as ET

CORE_NS = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
CONTENT_TYPES_NS = 'http://schemas.openxmlformats.org/package/2006/content-types'
OPC_REL_NS = 'http://schemas.openxmlformats.org/package/2006/relationships'
REL_TYPE_MODEL = 'http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel'

# `basematerials` is part of the 3MF *core* specification, not of the materials
# extension (that one only adds colorgroup / texture2dgroup / multiproperties).
# Emitting it as `m:basematerials` makes readers skip the colours entirely.
ET.register_namespace('', CORE_NS)

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="%s">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
    '</Types>' % CONTENT_TYPES_NS)

_PACKAGE_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="%s">'
    '<Relationship Id="rel0" Target="/3D/3dmodel.model" Type="%s"/>'
    '</Relationships>' % (OPC_REL_NS, REL_TYPE_MODEL))


def _hex(color):
    r, g, b = (max(0, min(255, int(c))) for c in color)
    return '#%02X%02X%02X' % (r, g, b)


def build_3mf(positions, uvs, faces, materials, name='model', scale=10.0,
              stats=None):
    """Return the bytes of a 3MF file.

    positions : flat list of floats, 3 per vertex
    uvs       : flat list of floats, 2 per vertex (unused by 3MF, kept for
                symmetry with the mesh builder)
    faces     : list of material indices, one per triangle
    materials : list of dicts with 'name' and 'color' (r, g, b)
    scale     : millimetres per block (the file declares millimeter units)
    stats     : optional dict filled with the written vertex/triangle counts
    """
    scale = float(scale)

    # De-duplicate vertices: a box shares its corners between the two triangles
    # of every quad, so this is what keeps the file from tripling in size.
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
        # Skip degenerate triangles (collapsed quads, zero-area faces): some
        # slicers mark a mesh containing them as invalid.
        if len(set(idx)) == 3:
            triangles.append((idx[0], idx[1], idx[2], faces[t]))

    if not triangles:
        raise ValueError('nothing to export: the mesh has no triangles')
    if stats is not None:
        stats['vertexCount'] = len(unique)
        stats['triangleCount'] = len(triangles)

    root = ET.Element('{%s}model' % CORE_NS)
    root.set('unit', 'millimeter')
    root.set('{http://www.w3.org/XML/1998/namespace}lang', 'en-US')
    ET.SubElement(root, '{%s}metadata' % CORE_NS,
                  name='Application').text = 'litematic2stl'
    ET.SubElement(root, '{%s}metadata' % CORE_NS,
                  name='Title').text = str(name)

    resources = ET.SubElement(root, '{%s}resources' % CORE_NS)

    # One group, one entry per material.  Triangles select an entry through
    # pid (group id) + p1 (index *inside* the group).  Putting the group id into
    # p1 -- the classic mistake -- makes readers reject the property reference.
    group_id = 1
    group = ET.SubElement(resources, '{%s}basematerials' % CORE_NS,
                          id=str(group_id))
    for i, mat in enumerate(materials):
        ET.SubElement(group, '{%s}base' % CORE_NS,
                      name=str(mat.get('name', 'material_%d' % i))[:255],
                      displaycolor=_hex(mat.get('color', (128, 128, 128))))
    n_colors = len(materials)

    obj_id = group_id + 1
    obj = ET.SubElement(resources, '{%s}object' % CORE_NS, id=str(obj_id),
                        type='model', name=str(name))
    mesh = ET.SubElement(obj, '{%s}mesh' % CORE_NS)

    vertices = ET.SubElement(mesh, '{%s}vertices' % CORE_NS)
    for x, y, z in unique:
        ET.SubElement(vertices, '{%s}vertex' % CORE_NS, x='%.4f' % x,
                      y='%.4f' % y, z='%.4f' % z)

    triangles_el = ET.SubElement(mesh, '{%s}triangles' % CORE_NS)
    for a, b, c, mat_idx in triangles:
        if 0 <= mat_idx < n_colors:
            ET.SubElement(triangles_el, '{%s}triangle' % CORE_NS,
                          v1=str(a), v2=str(b), v3=str(c),
                          pid=str(group_id), p1=str(mat_idx))
        else:
            ET.SubElement(triangles_el, '{%s}triangle' % CORE_NS,
                          v1=str(a), v2=str(b), v3=str(c))

    build = ET.SubElement(root, '{%s}build' % CORE_NS)
    ET.SubElement(build, '{%s}item' % CORE_NS, objectid=str(obj_id))

    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', _CONTENT_TYPES)
        z.writestr('_rels/.rels', _PACKAGE_RELS)
        z.writestr('3D/3dmodel.model',
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   + ET.tostring(root, encoding='unicode'))
    return out.getvalue()
