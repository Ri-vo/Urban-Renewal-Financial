import unittest,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import validate as v
class ContractTests(unittest.TestCase):
 def test_snapshot(self):
  manifest=json.loads((v.ROOT/'source_manifest.json').read_text(encoding='utf8'))
  for x in manifest:self.assertEqual(v.sha(v.ROOT/'raw'/x['file']),x['sha256'])
 def test_full_parse(self):
  r,f=v.parse((v.ROOT/'raw/molit.csv').read_bytes()); self.assertEqual((len(r),len(f)),(1566,0)); self.assertEqual(r[0]['raw']['구역명칭'],'속초중앙동')
 def test_independent_observed_totals(self):
  r,_=v.parse((v.ROOT/'raw/molit.csv').read_bytes()); q=v.measure(r)
  self.assertEqual(q['province']['서울특별시']['numerator'],644)
  self.assertEqual(q['missing']['공급 예정 세대수']['numerator'],68)
  self.assertEqual(q['zero_households']['numerator'],364)
 def test_header_drift(self):
  with self.assertRaises(ValueError):v.parse(b'wrong\n')
 def test_bad_encoding(self):
  with self.assertRaises(UnicodeDecodeError):v.parse(b'\xff')
 def test_bad_width(self):
  r,f=v.parse((','.join(v.FIELDS)+'\na,b\n').encode('cp949')); self.assertEqual(len(f),1);self.assertFalse(r)
 def test_zero_is_not_missing(self):
  r={'source_row':2,'raw':dict(zip(v.FIELDS,['서울특별시','중구','동일명','-','-','-','0']))}
  q=v.measure([r]);self.assertEqual(q['missing'][v.FIELDS[6]]['numerator'],0);self.assertEqual(q['zero_households']['numerator'],1)
 def test_jurisdiction_and_ambiguity(self):
  r={'source_row':2,'raw':dict(zip(v.FIELDS,['서울특별시','중구','동일명','','','','']))}
  other={'district':'종로구','site_name':'동일명','source_code':'1','source_row':5,'stage':None}
  self.assertEqual(v.crosswalk([r],[other])[0]['status'],'unverified')
  other['district']='중구';self.assertEqual(v.crosswalk([r],[other,other])[0]['status'],'ambiguous')
 def test_no_unsafe_inference(self):
  row=v.catalog_row({'source_row':2,'raw':{}},{'sha256':'abc'})
  for f in ['pnu','geometry','investment_availability','financial_feasibility']:self.assertIsNone(row[f])
 def test_regional_evidence(self):
  t=(v.ROOT/'raw/chungbuk.html').read_bytes().decode('euc-kr')
  self.assertIn('사직1구역',t);self.assertIn('청주시',t);self.assertIn('2016-12',t)
  t=(v.ROOT/'raw/gyeonggi.html').read_text(encoding='utf8')
  self.assertIn('115-10',t);self.assertIn('113-6',t);self.assertIn('영통2',t)
 def test_review_registry_traceability_and_fail_closed(self):
  r,_=v.parse((v.ROOT/'raw/molit.csv').read_bytes())
  review=v.load_review_registry(r)
  self.assertEqual(len(review),11)
  self.assertEqual(sum(x['status']=='confirmed_identity_only' for x in review.values()),7)
  self.assertEqual(sum(x['status']=='ambiguous' for x in review.values()),4)
  original=json.loads((v.ROOT/'review_evidence.json').read_text(encoding='utf8'))
  broken=json.loads(json.dumps(original))
  broken['reviews'][0]['raw_identity']['구역명칭']='wrong project'
  with self.assertRaises(ValueError):v.load_review_registry(r,registry=broken)
  broken=json.loads(json.dumps(original))
  broken['snapshot_sha256']='stale'
  with self.assertRaises(ValueError):v.load_review_registry(r,registry=broken)
  broken=json.loads(json.dumps(original))
  broken['reviews'][-1]['peer_row']=999999
  with self.assertRaises(ValueError):v.load_review_registry(r,registry=broken)
if __name__=='__main__':unittest.main()
