"""Offline, explicit IFC -> GLB conversion; never called by the application/CI.

pip install ifcopenshell==0.9.0.post1 trimesh==5.2.1
python tools/building-viewer/convert_sample.py SOURCE.ifc OUTPUT_DIRECTORY
"""
import hashlib
import json
import sys
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element
import numpy as np
import trimesh

source, output = map(Path, sys.argv[1:3])
output.mkdir(parents=True, exist_ok=True)
model = ifcopenshell.open(str(source))
settings = ifcopenshell.geom.settings()
settings.set(settings.USE_WORLD_COORDS, True)
scene = trimesh.Scene()
storeys = sorted(model.by_type('IfcBuildingStorey'), key=lambda s: s.Elevation or 0)
floor_names = {s.id(): str(s.Name) for s in storeys}
counts = {}
skipped = []
colors = {'IfcWindow': [131, 178, 192, 120], 'IfcDoor': [159, 111, 67, 255],
          'IfcRoof': [73, 85, 91, 255], 'IfcStair': [175, 168, 152, 255],
          'IfcRailing': [74, 87, 90, 255], 'IfcSlab': [204, 196, 180, 255],
          'IfcFurnishingElement': [158, 150, 134, 255]}
for element in model.by_type('IfcProduct'):
    if not element.Representation or element.is_a('IfcSpace') or element.is_a('IfcOpeningElement'):
        continue
    try:
        shape = ifcopenshell.geom.create_shape(settings, element)
        vertices = np.array(shape.geometry.verts).reshape(-1, 3)
        # IFC Z-up -> glTF Y-up. Preserve metres, no fabricated dimensions.
        vertices = vertices[:, [0, 2, 1]] * [1, 1, -1]
        faces = np.array(shape.geometry.faces).reshape(-1, 3)
        container = ifcopenshell.util.element.get_container(element)
        storey = floor_names.get(container.id(), '') if container else ''
        kind = element.is_a()
        mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
        rgba = colors.get(kind, [234, 230, 218, 255])
        mesh.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            baseColorFactor=rgba, roughnessFactor=.8, metallicFactor=0,
            alphaMode='BLEND' if kind == 'IfcWindow' else 'OPAQUE', doubleSided=True))
        mesh.metadata = {'ifcType': kind, 'storey': storey, 'ifcGuid': element.GlobalId}
        scene.add_geometry(mesh, node_name=element.GlobalId, geom_name=element.GlobalId)
        counts[kind] = counts.get(kind, 0) + 1
    except Exception as error:
        skipped.append({'id': element.GlobalId, 'type': element.is_a(), 'reason': str(error)[:120]})
asset = output / 'duplex.glb'
asset.write_bytes(scene.export(file_type='glb'))
metadata = {'id': 'bsi-duplex-20110907', 'title': 'Duplex Apartment', 'units': 'metres',
            'sourceSha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'glbSha256': hashlib.sha256(asset.read_bytes()).hexdigest(),
            'storeys': [{'id': str(s.id()), 'name': str(s.Name), 'elevation': s.Elevation or 0} for s in storeys],
            'elements': counts, 'skipped': skipped,
            'bounds': scene.bounds.tolist()}
(output / 'metadata.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
print(json.dumps(metadata, indent=2))
