"""Bounded BuildingHUB observations. No permit-to-project inference or activation."""
import hashlib
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from services.data_adapter.service import rest_items
from services.data_adapter._r3.acquisition.http import classify
import requests

BASE = 'https://apis.data.go.kr/1613000/'
OPS = {
    'register_title': ('BldRgstHubService/getBrTitleInfo','register','building','mgmBldrgstPk'),
    'register_recap': ('BldRgstHubService/getBrRecapTitleInfo','register','site_aggregate','mgmBldrgstPk'),
    'register_floor': ('BldRgstHubService/getBrFlrOulnInfo','register','floor','mgmBldrgstPk'),
    'housing_approval': ('HsPmsHubService/getHpBasisOulnInfo','housing_approval','approval','mgmHsrgstPk'),
    'housing_building': ('HsPmsHubService/getHpDongOulnInfo','housing_approval','building','mgmDongOulnPk'),
    'building_permit': ('ArchPmsHubService/getApBasisOulnInfo','building_permit','permit','mgmPmsrgstPk'),
    'permit_building': ('ArchPmsHubService/getApDongOulnInfo','building_permit','building','mgmDongOulnPk'),
    'housing_plot': ('HsPmsHubService/getHpPlatPlcInfo','housing_approval','plot','mgmHsrgstPk'),
    'permit_plot': ('ArchPmsHubService/getApPlatPlcInfo','building_permit','plot','mgmPlatPlcPk'),
}
AREAS = ('platArea','archArea','vlRatEstmTotArea','totArea','bcRat','vlRat')
DATES = ('crtnDay','pmsDay','archPmsDay','apprvDay','useAprDay','useInsptDay','realStcnsDay','stcnsDay')
FIELDS = set(AREAS + DATES + ('sigunguCd','bjdongCd','platGbCd','bun','ji','mgmBldrgstPk','mgmUpBldrgstPk',
          'mgmHsrgstPk','mgmPmsrgstPk','mgmDongOulnPk','platPlc','mainPurpsCdNm','purpsCdNm','jiyukCdNm',
          'regstrKindCd','flrNo','flrGbCd','flrArea','dongNm','bldNm','mgmPlatPlcPk','reprYn','relJibunNm',
          'grndFlrCnt','ugrndFlrCnt'))
PLAN = (
    ('mm7_vicinity','11260','10100','0069','0014'),
    ('gocheok_dated_lot','11530','10600','0148','0001'),
    ('guwol_dated_lot','28200','10100','1349','0000'),
)

def parcel(row):
    parts = [str(row.get(k,'')).strip() for k in ('sigunguCd','bjdongCd','platGbCd','bun','ji')]
    if not all(re.fullmatch(p,v) for p,v in zip((r'[0-9]{5}',r'[0-9]{5}',r'[01]',r'[0-9]{1,4}',r'[0-9]{1,4}'),parts)):
        return None
    a,b,c,d,e = parts
    if int(d)==0:
        return None
    return a+b+str(int(c)+1)+d.zfill(4)+e.zfill(4)

def parse_page(body,status):
    detail=classify(status,body,'rest')
    code=detail.get('service_code')
    if status==401 or code in ('30','31'):
        return 'authentication_failure',code,None,[]
    if status==403 or code in ('20','29'):
        return 'permission_failure',code,None,[]
    if status==429 or code in ('22','23'):
        return 'quota_failure',code,None,[]
    if detail['outcome'] not in ('success','empty'):
        return detail['outcome'],code,None,[]
    try:
        if body.lstrip().startswith(b'{'):
            data=json.loads(body,parse_float=Decimal)['response']['body']
            pagination=(int(data['pageNo']),int(data['numOfRows']))
            items=data.get('items') or {}
            rows=items.get('item',[])
            rows=[rows] if isinstance(rows,dict) else rows
        else:
            root=ET.fromstring(body)
            pagination=(int(root.findtext('./body/pageNo')),int(root.findtext('./body/numOfRows')))
            rows=rest_items(body)
        if not all(isinstance(row,dict) for row in rows) or len(rows)>pagination[1]:
            raise ValueError()
    except (KeyError,TypeError,ValueError,AttributeError,ET.ParseError):
        return 'invalid_schema',code,None,[]
    return detail['outcome'],code,dict(total=detail['total_count'],page=pagination[0],page_size=pagination[1]),rows

def number(value):
    if value is None or not re.fullmatch(r'[0-9]{1,24}(?:\.[0-9]{1,16})?',str(value).strip()):
        return None
    return str(Decimal(str(value).strip()))

def normalize(operation,row,provenance):
    _,kind,level,id_field=OPS[operation]
    fields={k:str(v) for k,v in row.items() if k in FIELDS and v is not None and isinstance(v,(str,int,Decimal))}
    values={k:number(fields.get(k)) for k in AREAS}
    values['platArea']=values['platArea'] if values['platArea'] and Decimal(values['platArea'])>0 else None
    raw_dates={k:fields[k].strip() for k in DATES if k in fields}
    dates={}
    invalid_dates=[]
    for k in DATES:
        if raw_dates.get(k) not in (None,'','0','00000000'):
            try:
                v=raw_dates[k]
                if not re.fullmatch(r'[0-9]{8}',v):
                    raise ValueError()
                dates[k]=date.fromisoformat(v[:4]+'-'+v[4:6]+'-'+v[6:]).isoformat()
            except ValueError:
                invalid_dates.append(k)
    conflict=any(dates.get(a,'')>dates[b] for a,b in [('pmsDay','useAprDay'),('archPmsDay','useAprDay')]
                 if a in dates and b in dates)
    return dict(entity=kind,level=level,operation=operation,record_id=fields.get(id_field),
        identifiers={k:v for k,v in fields.items() if k.startswith('mgm')},pnu=parcel(fields),
        jurisdiction=fields.get('sigunguCd'),address=fields.get('platPlc'),use=fields.get('mainPurpsCdNm') or fields.get('purpsCdNm'),
        reported_zoning=fields.get('jiyukCdNm'),values=values,dates=dates,raw_dates=raw_dates,
        floor_counts={k:int(fields[k]) if re.fullmatch(r'[0-9]{1,4}', fields.get(k,'')) else None
                      for k in ('grndFlrCnt','ugrndFlrCnt')},
        floor_reference={k:fields.get(k) for k in ('flrNo','flrGbCd')},
        floor_area_m2=number(fields.get('flrArea')),
        invalid_dates=invalid_dates,date_conflict=conflict,
        missing={k:'absent_invalid_or_nonpositive_site_area' for k,v in values.items() if v is None},
        provenance={**provenance,'row_sha256':hashlib.sha256(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode()).hexdigest()},
        **({'representative_flag': fields.get('reprYn'), 'related_lot_label': fields.get('relJibunNm')}
           if level=='plot' else {}),
        legal_site_area_m2=None,project_approval_link=None)

def match_parcel(records,pnu):
    """Parcel candidates only, retaining different building/permit IDs and conflicts."""
    found={}
    for row in records:
        if not pnu or row['pnu']!=pnu:
            continue
        key=(row['operation'],row['record_id'],row['provenance']['row_sha256'])
        found[key]=row
    matches=list(found.values())
    ids=[(r['operation'],r['record_id']) for r in matches]
    return dict(scope='parcel_only',state='unresolved' if not matches else
        'ambiguous_version' if len(set(ids))!=len(ids) or any(not k[1] for k in ids) else 'exact_parcel_candidates',
        candidates=matches,project_approval_link=None)

def arithmetic(row,metric):
    if metric not in ('BCR','FAR'):
        raise ValueError('unsupported_metric')
    a,b=('archArea','bcRat') if metric=='BCR' else ('vlRatEstmTotArea','vlRat')
    values=row['values']
    if row['level'] not in ('site_aggregate','building','permit','approval') or row['entity']!='register' and row['level']=='building':
        return dict(state='blocked',reason='area_scope_not_same_record')
    if not row['record_id'] or row['date_conflict'] or row['invalid_dates'] or any(values[k] is None for k in ('platArea',a,b)):
        return dict(state='blocked',reason='missing_or_conflicting_same_record_inputs')
    if Fraction(values[a]) <= 0 or Fraction(values[b]) <= 0:
        return dict(state='blocked',reason='zero_quantities_not_independent_ratio_evidence')
    actual=Fraction(values[a])*100/Fraction(values['platArea'])
    published=Fraction(values[b])
    # Research tolerance, not a legal tolerance; bound the agreement in percentage points.
    delta=abs(actual-published)
    return dict(state='agree' if delta<=Fraction('0.01') else 'disagree',scope='internal_record_consistency',
                metric=metric,numerator_m2=values[a],denominator_m2=values['platArea'],
                calculated_fraction=str(actual),published_percent=values[b],delta_fraction=str(delta),tolerance_pp='0.01')

def probe(operation,region,lot,key,page=1,size=20,*,page_limit=2,lot_type='0'):
    if (not all(re.fullmatch(r'[0-9]{5}',v) for v in region) or len(region)!=2 or
        lot is not None and (len(lot)!=2 or not all(re.fullmatch(r'[0-9]{4}',v) for v in lot)) or
        type(page_limit) is not int or not 1<=page_limit<=100 or lot_type not in ('0','1') or
        type(page) is not int or not 1<=page<=page_limit or type(size) is not int or not 1<=size<=20):
        raise ValueError('invalid_or_unbounded_query')
    path=BASE+OPS[operation][0]
    params=dict(sigunguCd=region[0],bjdongCd=region[1],_type='xml',numOfRows=size,pageNo=page)
    if lot is not None:
        params.update(platGbCd=lot_type,bun=lot[0],ji=lot[1])
    event=dict(operation=operation,endpoint=path,params=params,auth='serviceKey',http_status=None)
    if not key:
        return {**event,'outcome':'missing_credential'},[]
    try:
        r=requests.get(path,params={**params,'serviceKey':unquote(key)},timeout=(5,12),allow_redirects=False)
        retrieved=datetime.now(timezone.utc).isoformat()
        state,code,pagination,rows=parse_page(r.content,r.status_code)
        if pagination and pagination['page']!=page:
            state,rows='pagination_mismatch',[]
        event.update(http_status=r.status_code,code=code,outcome=state,pagination=pagination,
                     returned=len(rows),retrieved_at=retrieved,response_sha256=hashlib.sha256(r.content).hexdigest(),
                     content_type=r.headers.get('Content-Type'))
        return event,[normalize(operation,row,{k:event[k] for k in ('endpoint','response_sha256','retrieved_at')}) for row in rows]
    except requests.RequestException as error:
        return {**event,'outcome':'transport_failure','error_type':type(error).__name__},[]

def identity_lookup(key, *, page_limit=2):
    """Opt-in adapter for discover(..., lookup=...). No calls until invoked."""
    def lookup(operation, pnu):
        if not re.fullmatch(r'[0-9]{10}[12][0-9]{8}', pnu):
            raise ValueError('invalid_pnu')
        region = (pnu[:5], pnu[5:10])
        lot = (pnu[11:15], pnu[15:19])
        options = dict(page_limit=page_limit, lot_type=str(int(pnu[10])-1))
        event, rows = probe(operation, region, lot, key, **options)
        yield dict(event, records=rows)
        if event['outcome'] != 'success':
            return
        paging = event['pagination']
        last = (paging['total'] + paging['page_size'] - 1) // paging['page_size']
        for page in range(2, min(last, page_limit) + 1):
            event, rows = probe(operation, region, lot, key, page=page, **options)
            yield dict(event, records=rows)
    return lookup


def main():
    import argparse
    from pathlib import Path
    from legal_api import credentials
    p=argparse.ArgumentParser()
    p.add_argument('--live',action='store_true',required=True)
    p.add_argument('--env-file',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--plots',action='store_true',help='query only the six approved exact-anchor plot operations')
    args=p.parse_args()
    key=credentials(args.env_file)['B']
    events=[]
    def call(case,op,region,lot,page=1):
        event,rows=probe(op,region,lot,key,page=page)
        events.append(dict(case=case,**event,records=rows))
        print(case,op,event['outcome'],len(rows),event.get('pagination'),flush=True)
    primary=('housing_plot','permit_plot') if args.plots else ('register_title','housing_approval','building_permit')
    for case,a,b,c,d in PLAN:
        for op in primary:
            call(case,op,(a,b),(c,d))
    if not args.plots:
        for op in OPS:
            if OPS[op][2]!='plot':
                call('regional_control',op,('11260','10100'),None)
        call('regional_control','building_permit',('11260','10100'),None,2)
        call('gocheok_children','housing_building',('11530','10600'),('0148','0001'))
        call('gocheok_children','permit_building',('11530','10600'),('0148','0001'))
        call('gocheok_children','housing_building',('11530','10600'),('0148','0001'),2)
        call('gocheok_date_recheck','building_permit',('11530','10600'),('0148','0001'))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(events,ensure_ascii=False,indent=2)+'\n',encoding='utf8')

if __name__=='__main__':
    main()
