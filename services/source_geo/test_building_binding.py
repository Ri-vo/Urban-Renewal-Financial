import json
from contextlib import closing
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

import shapefile
from pyproj import CRS
from tools.index_atlas_buildings import build
from services.source_geo.verify_building_index import verify


class BuildingBindingTests(unittest.TestCase):
    def test_replay_binds_source_and_rejects_changed_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);stem=root/'AL_D010_11_20261109'
            writer=shapefile.Writer(str(stem),shapeType=shapefile.POLYGON)
            for name in ('A1','A2','A8','A9'):writer.field(name,'C',size=32)
            writer.poly([[[200000,500000],[200000,500010],[200010,500010],[200010,500000],[200000,500000]]])
            writer.record('building-1','1111010100100010000','02000','housing');writer.close()
            stem.with_suffix('.prj').write_text(CRS.from_epsg(5186).to_wkt(),encoding='utf8')
            archive=root/'AL_D010_11_20261109.zip'
            with zipfile.ZipFile(archive,'w') as z:
                for ext in ('.shp','.shx','.dbf','.prj'):z.write(stem.with_suffix(ext),stem.name+ext)
            index=root/'index.sqlite';self.assertEqual(build([archive],index), (1,0))
            report=verify(index,[archive]);self.assertEqual((report['source_rows'],report['accepted'],report['invalid']),(1,1,0))
            with closing(sqlite3.connect(index)) as c:
                feature=json.loads(c.execute('select feature from buildings').fetchone()[0])
                feature['properties']['pnu']='1111010100100020000'
                c.execute('update buildings set feature=?',(json.dumps(feature,ensure_ascii=False),));c.commit()
            with self.assertRaisesRegex(ValueError,'index/source mismatch'):verify(index,[archive])


if __name__=='__main__':unittest.main()
