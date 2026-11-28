"""Compare representative AL_D002 source SHP/DBF records to retained SQLite."""
import argparse
import json
from contextlib import ExitStack, closing
from pathlib import Path
from zipfile import ZipFile

import shapefile
from shapely import from_wkb
from tools.parse_gocheok_cadastral import parcel_geometry
from tools.import_atlas_parcels import repair_polygon
from services.source_geo.ingest import file_hash, read_index


def verify(index,archive,ids):
    with closing(read_index(index)) as sq:
        region,edition,digest,_=sq.execute('SELECT region,edition,digest,report FROM edition').fetchone()
        if digest!=file_hash(archive):raise ValueError('parcel archive hash mismatch')
        rows=[]
        for source_id in ids:
            row=sq.execute('SELECT pnu,geometry,shard,source_row FROM parcel WHERE id=?',(source_id,)).fetchone()
            if row is None:raise ValueError('sample index ID absent')
            rows.append((source_id,*row))
    with ZipFile(archive) as z:
        for index_id,pnu,wkb,shard,source_row in rows:
            stem=shard[:-4] if shard.lower().endswith('.shp') else shard
            with ExitStack() as stack:
                reader=shapefile.Reader(shp=stack.enter_context(z.open(stem+'.shp')),
                    shx=stack.enter_context(z.open(stem+'.shx')),dbf=stack.enter_context(z.open(stem+'.dbf')),encoding='euc-kr')
                geom=parcel_geometry(reader.shape(source_row),allow_invalid_rings=True)
                if not geom.is_valid:geom=repair_polygon(geom)
                if reader.record(source_row).as_dict().get('A1')!=pnu or not geom.equals(from_wkb(bytes(wkb))):
                    raise ValueError(f'source geometry or PNU mismatch at {stem}:{source_row}')
    return {'region':region,'edition':edition,'archive_sha256':digest,'source_samples_matched':len(rows),'shards_checked':len({x[3] for x in rows})}


def main():
    p=argparse.ArgumentParser();p.add_argument('--index',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--id',type=int,action='append',required=True);a=p.parse_args()
    print(json.dumps(verify(a.index,a.archive,a.id)))


if __name__=='__main__':main()
