"""Bind a retained AL_D010 SQLite index to its source ZIPs by full row replay."""
import argparse
import json
import time
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

import shapefile
from pyproj import CRS, Transformer
from shapely.geometry import shape
from shapely.ops import transform
from tools.index_atlas_buildings import field, header
from services.review_ui.atlas_buildings import category
from services.source_geo.ingest import file_hash, read_index


def verify(index, archives, max_rows=None):
    start=time.monotonic();before=file_hash(index); result={'index_sha256':before,'archives':[], 'shards':[]}
    processed=accepted=invalid=deleted=0
    with closing(read_index(index)) as db:
        metadata=dict(db.execute('SELECT key,value FROM metadata'))
        if metadata.get('schema')!='al_d010_v1' or metadata.get('complete')!='true':raise ValueError('expected complete AL_D010 index')
        indexed=iter(db.execute('SELECT id,feature FROM buildings ORDER BY id'));current=next(indexed,None)
        actual_stems=[]
        for archive in archives:
            digest=file_hash(archive)
            with ZipFile(archive) as z:
                result['archives'].append({'name':archive.name,'sha256':digest})
                for dbfname in sorted(x for x in z.namelist() if x.lower().endswith('.dbf')):
                    stem=dbfname[:-4];actual_stems.append(stem);stats={'shard':stem,'source':0,'accepted':0,'invalid':0,'deleted':0}
                    crs=CRS.from_wkt(z.read(stem+'.prj').decode('utf8'))
                    if crs.to_json_dict().get('id') != {'authority':'EPSG','code':5186}:raise ValueError('source CRS is not EPSG:5186')
                    project=Transformer.from_crs(crs,4326,always_xy=True)
                    with z.open(dbfname) as dbf,z.open(stem+'.shp') as shp,z.open(stem+'.shx') as shx:
                        count,size,fields=header(dbf);reader=shapefile.Reader(shp=shp,shx=shx)
                        if len(reader.shx_reader.offsets)!=count or not {'A1','A2','A8','A9'}<=fields.keys():raise ValueError('SHP/DBF metadata mismatch')
                        for i in range(count):
                            row=dbf.read(size);stats['source']+=1;processed+=1
                            if len(row)!=size:raise ValueError('truncated DBF')
                            if row[:1]!=b' ':stats['deleted']+=1;deleted+=1;continue
                            try:
                                raw=shape(reader.shape(i).__geo_interface__)
                                if raw.geom_type not in ('Polygon','MultiPolygon') or raw.is_empty or not raw.is_valid:raise ValueError('invalid source geometry')
                                geom=transform(project.transform,raw)
                                if geom.is_empty or not geom.is_valid:raise ValueError('invalid projected geometry')
                                code,name=field(row,fields,'A8'),field(row,fields,'A9')
                                props={'building_id':f'{stem}:{i}','source_id':field(row,fields,'A1'),'pnu':field(row,fields,'A2'),
                                       'a8':code,'a9':name,'category':category(code,name),'source_edition':stem}
                            except (ValueError,TypeError,UnicodeError,shapefile.ShapefileException):
                                invalid+=1;stats['invalid']+=1
                            else:
                                if current is None:raise ValueError('source contains extra accepted row')
                                index_id,payload=current; data=json.loads(payload)
                                if index_id!=accepted+1 or data['properties']!=props or not geom.equals_exact(shape(data['geometry']),1e-9):
                                    raise ValueError(f'index/source mismatch at {stem}:{i}')
                                accepted+=1;stats['accepted']+=1;current=next(indexed,None)
                            if processed%100000==0:print(f'checked={processed} accepted={accepted} invalid={invalid}',flush=True)
                            if max_rows and processed>=max_rows:
                                return {'partial':True,'processed':processed,'accepted':accepted,'invalid':invalid}
                    result['shards'].append(stats)
        if current is not None:raise ValueError('index has additional records')
        if actual_stems!=json.loads(metadata['source_editions']):raise ValueError('index edition list differs from source archives')
        if invalid!=int(metadata['invalid_count']):raise ValueError('invalid record count differs from index metadata')
    if file_hash(index)!=before:raise ValueError('index changed during validation')
    result.update(source_rows=processed,accepted=accepted,invalid=invalid,deleted=deleted,elapsed_seconds=round(time.monotonic()-start,2),partial=False)
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--index',type=Path,required=True);p.add_argument('--archive',type=Path,action='append',required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--max-rows',type=int)
    args=p.parse_args();result=verify(args.index,args.archive,args.max_rows)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
