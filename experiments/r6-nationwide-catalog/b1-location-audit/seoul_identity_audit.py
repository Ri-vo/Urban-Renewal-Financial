import csv,json,collections,importlib.util,sys,hashlib
from pathlib import Path
r=Path(__file__).resolve().parents[3]; out=Path(__file__).resolve().parent; sys.path.insert(0,str(r))
from domain.korean_identifiers import canonical_text
from services.data_adapter._r3.processing.normalize import parse_workbook
p=r/'experiments/r6-nationwide-catalog/atlas_addresses.py'
s=importlib.util.spec_from_file_location('address_projection',p); mod=importlib.util.module_from_spec(s);s.loader.exec_module(mod)
manifest,source,records=mod._source_catalog()
wsource=next(x for x in manifest if x['file']=='seoul.xlsx')
wrows,_=parse_workbook(r/'experiments/r6-nationwide-catalog/raw/seoul.xlsx',wsource['reference_date'])
proj=mod.generate(); stored=json.loads((r/'services/review_ui/data/r6_atlas_addresses.json').read_text(encoding='utf8'))
assert proj==stored
cats=[x for x in records if canonical_text(x['raw']['시도'])=='서울특별시']
indexes=[]
for fn in (canonical_text,mod.name_key):
 a=collections.defaultdict(list);b=collections.defaultdict(list)
 for x in cats:a[(canonical_text(x['raw']['시군구']),fn(x['raw']['구역명칭']))].append(x)
 for x in wrows:b[(canonical_text(x['district']),fn(x['site_name']))].append(x)
 indexes.append((a,b))
output=[]
for x in cats:
 raw=x['raw']; d=canonical_text(raw['시군구']); entry={'source_row':x['source_row'],'district':d,'project_name':raw['구역명칭']}
 for label,fn,(a,b) in zip(('literal','package_a'),(canonical_text,mod.name_key),indexes):
  key=(d,fn(raw['구역명칭'])); matches=b.get(key,[]); unique=bool(key[0] and key[1] and len(a[key])==1 and len(matches)==1)
  entry[label+'_workbook_candidates']=len(matches);entry[label+'_unique']=unique
  entry[label+'_usable_address']=bool(unique and mod.address(d,matches[0]['lot_address']))
 entry['already_projected']=str(x['source_row']) in proj['locations']; output.append(entry)
fields=list(output[0])
with (out/'seoul_identity_audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
 writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(output)
summary={'catalog_rows':len(records),'seoul_catalog_rows':len(cats),'workbook_rows':len(wrows),'workbook_lot_nonempty':sum(bool(canonical_text(x['lot_address'])) for x in wrows),'workbook_road_nonempty':sum(bool(canonical_text(x['road_address'])) for x in wrows),'workbook_lot_parser_usable':sum(bool(mod.address(canonical_text(x['district']),x['lot_address'])) for x in wrows),'projection_count':len(proj['locations']),'projection_equals_stored':True}
for label in ('literal','package_a'):
 for field in ('unique','usable_address'):
  summary[label+'_'+field]=sum(x[label+'_'+field] for x in output)
summary['package_a_gained_usable_address']=sum(x['package_a_usable_address'] and not x['literal_usable_address'] for x in output)
summary['package_a_lost_usable_address']=sum(x['literal_usable_address'] and not x['package_a_usable_address'] for x in output)
summary['package_a_no_workbook_candidate']=sum(x['package_a_workbook_candidates']==0 for x in output)
summary['package_a_ambiguous_or_collision']=sum(x['package_a_workbook_candidates']>0 and not x['package_a_unique'] for x in output)
(out/'seoul_identity_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
print(json.dumps(summary,ensure_ascii=False,indent=2))
