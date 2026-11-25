"""Build research evidence and fixtures without modifying frozen versions."""
import csv
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib
from urllib.parse import quote
from zipfile import ZipFile

from bs4 import BeautifulSoup
from lxml import etree
from pypdf import PdfReader
import olefile

HERE = Path(__file__).resolve().parent
RAW = HERE.parents[3] / 'tmp/p33-targeted-p0'

def read(path):
    return json.loads(path.read_bytes())

def dump(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode())

def sha(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n') if path.suffix=='.json' else path.read_bytes()).hexdigest()

def document(name):
    return RAW/(name+'.bin')

def hwp_text(name):
    with olefile.OleFileIO(document(name)) as hwp:
        flags = int.from_bytes(hwp.openstream('FileHeader').read()[36:40],'little')
        content = hwp.openstream('BodyText/Section0').read()
    body = zlib.decompress(content,-15) if flags&1 else content
    position = 0
    while position+4<=len(body):
        header, = struct.unpack_from('<I',body,position)
        position += 4
        size = header>>20
        if size==4095:
            size, = struct.unpack_from('<I',body,position)
            position += 4
        if header&1023==67:
            yield position, body[position:position+size].decode('utf-16le')
        position += size

def dart(receipt):
    with ZipFile(document('DART_'+receipt)) as archive:
        raw = archive.read(receipt+'.xml')
    root = etree.fromstring(raw, etree.XMLParser(recover=True, no_network=True, resolve_entities=False))
    rows = []
    for node in root.iter():
        if isinstance(node.tag,str) and node.tag.lower()=='tr':
            cells = [' '.join(''.join(child.itertext()).split()) for child in node]
            text = ' '.join(cells)
            if text and len(text)<900:
                rows.append((text,root.getroottree().getpath(node)))
    return rows

def main():
    log = {r['id']:r for n in ('acquisition_p0.json','acquisition_p0_links.json','acquisition_p0_attachments.json') for r in read(HERE/n)}
    g1 = BeautifulSoup(document('G1').read_bytes(),'html.parser')
    lines = [''.join(t.stripped_strings) for t in g1.select('p')]
    changes = []
    def add(site, source, label, value, unit, locator, scope, path='', mapped=False, original=None, publication='', reference='', version=''):
        changes.append(dict(site_id=site,dev1_path=path, original_label=label,source_value=value if original is None else original,
            normalized_value=value,unit=unit,source_url=source.get('link',source['endpoint']),document_id=source['id'],
            publication_date=publication,acquired_utc=source.get('acquired_utc',''),source_sha256=source.get('sha256',''),
            locator=locator,coverage_scope=scope,classification='observed',missing_or_conflict='' if mapped else 'See targeted reconciliation',
            transform='Direct DEV1 observation' if mapped else 'External reference or assumption anchor',
            independent_validation=f'Reference {reference or publication}, version {version or source["id"]}'))
    for label, numeral, value, loc, scope in (
        ('총사업비','6,454',645400000000,'2)','Approximate total under amended management/disposal plan'),
        ('이주비 조달금액','200',20000000000,'3)','Separate relocation financing tender, excluded from project facility'),
        ('사업비 PF 조달금액','2,200',220000000000,'4)','Refinancing tender amount, scenario ceiling proxy'),
        ('기표','1,702',170200000000,'4)','Approximate September cumulative booking, scenario draw-size proxy')):
        assert any(numeral+'억원' in re.sub(r'\s+', '', line) for line in lines)
        assert any(numeral+'억원' in line for _,line in hwp_text('G1_attachment'))
        add('gocheok4',log['G1']|{'id':'968091','link':log['G1']['endpoint']+'?othbcListSn=968091'},label,value,'KRW',
            '입찰참가자격 '+loc,scope, original=numeral+'억원',publication='2025-09-16',reference='2025-09' if label=='기표' else '')
    page = PdfReader(document('G2')).pages[31].extract_text()
    assert all(t in page for t in ('고척4구역','447만원','713만원','24.3.22','24.7.30'))
    g2 = log['G2']|{'id':'32086338/F0000107999160',
        'link': log['G2']['endpoint']+'?nid=32086338&rid=F0000107999160'}
    for label, value in [('기존 공사비',4470000),('변경 공사비',7130000)]:
        add('gocheok4',g2,label,value,'KRW/pyeong','인쇄 p28 (PDF p32) 표 9','Signed amendment unit rate; denominator unverified', 'scenario.construction_rate_krw_m2',
            original=f'{value//10000}만원/평',publication='2024-10-30',reference='2024-07-30')
    with olefile.OleFileIO(document('G3_attachment')) as hwp:
        preview = hwp.openstream('PrvText').read().decode('utf-16le')
    for label, value in [('구역면적','42,207.90'),('대지면적','33,672.8'),('연면적','147,239.5269')]:
        assert value in preview
        add('gocheok4',log['G3_attachment']|{'id':'구로구 2024-161','link':log['G3']['endpoint']+'?nttNo=44280&bbsNo=663&key=1791'},
            label,value.replace(',',''),'m2','HWP §5가','Design area; no link to contract denominator',publication='2024-08-29',reference='2024-08-26')
    for label,numeral in [('수입','754,988,581'),('지출','645,414,444'),('종전자산','102,604,884')]:
        offset, = [i for i,line in hwp_text('G3_attachment') if numeral in line]
        add('gocheok4',log['G3_attachment']|{'id':'구로구 2024-161',
            'link':log['G3']['endpoint']+'?nttNo=44280&bbsNo=663&key=1791'},label,
            int(numeral.replace(',',''))*1000,'KRW',f'HWP §5마, Section0 offset {offset}',
            'Approved plan formula estimate, not realized and cost components undisclosed',
            original=numeral+'천원',publication='2024-08-29',reference='2024-08-26')
        changes[-1]['classification']='approved_estimate'
    for name,label,token,value,unit in [('S6_design','건축연면적','230,468.5', '230468.5','m2'),
                ('S6_918880','입찰보증금','250억원',25000000000,'KRW'),
                ('S6_921820','입찰보증금','250억원',25000000000,'KRW')]:
        soup=BeautifulSoup(document(name).read_bytes(),'html.parser')
        assert token in ''.join(soup.stripped_strings)
        add('sindang10',log[name],label,value,unit,'입찰 공고 본문',
            'Historical 2024 design before 2026 plan' if name=='S6_design' else 'Bid deposit; neither project cost nor borrowing',
            original=token)

    contract_amounts = []
    for receipt, value, share in [('20251223800423',314572080000,51),('20251223800465',302235920000,49),('20251223800488',302235920000,49)]:
        rows = dart(receipt)
        all_text = '\n'.join(t for t,_ in rows)
        for token in (f'{value:,}',f'{share}%','42개월','2025-12-23','분양수입금','신당10구역 주택재개발정비사업조합'):
            assert token.replace(' ','') in re.sub(r'\s+','',all_text), (receipt,token)
        assert '부가세제외' in all_text.replace(' ','') or 'VAT별도' in all_text.replace(' ','')
        amount_row, = [loc for t,loc in rows if f'{value:,}' in t and '계약금액' in t]
        source = log['DART_'+receipt]|{'id':receipt,'link':'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+receipt}
        add('sindang10',source,'계약금액',value,'KRW',amount_row,
            'Parent duplicate confirmation' if receipt.endswith('488') else f'Contractor share {share}%, VAT excluded',
            'scenario.construction_rate_krw_m2',publication='2025-12-23')
        if not receipt.endswith('488'):
            contract_amounts.append(value)
    total = sum(contract_amounts)
    assert total==616808000000 and contract_amounts[0]*100==total*51 and contract_amounts[1]*100==total*49
    for receipt in ('20260318001249','20260515001249'):
        hits = [(text,loc) for text,loc in dart(receipt) if '50,880' in text and '신당10' in text and '입찰' in text]
        assert hits
        add('sindang10',log['DART_'+receipt]|{'id':receipt,'link':'https://dart.fss.or.kr/dsaf001/main.do?rcpNo='+receipt},
            '입찰 지급보증',50880000000,'KRW',hits[-1][1], 'Aggregate multi-project bid guarantee',original='50,880 백만원')

    url = 'https://urban.seoul.go.kr/UpisArchive/DATA/PM/pdf/11140TTC202606040007/'+quote('신당10 정비계획 변경 고시문(서울시보 26.05.28.).pdf')
    # Gazette tables use outlines without a text layer. Values are transcribed from
    # the official rendered pages identified below and locked to the raw PDF.
    assert len(PdfReader(document('S4_gazette')).pages)==36
    for label, value, unit in [('총세대수',1426,'units'),('분양',1165,'units'),('임대',261,'units'),
            ('60㎡이하',803,'units'),('60㎡~85㎡이하',453,'units'),('85㎡초과',170,'units'),
            ('용적률', '276.37','percent'),('구역면적','63893.4','m2'),('획지 합계','47795.1','m2'),
            ('획지1','42193.4','m2'),('획지2','5304.4','m2'),('획지3','285.1','m2'),
            ('획지4','12.2','m2'),('정비기반시설','16098.3','m2')]:
        add('sindang10',log['S4_gazette']|dict(id='중구 2026-21',endpoint=url),
            label,value,unit,'서울시보 4152호 정비계획 변경 표', '2026 planning edition, sale designation includes members',
            'plan.total_units' if label=='총세대수' else 'plan.allocations.rental' if label=='임대' else '',
            label in ('총세대수','임대'),publication='2026-05-28')

    controls = []
    for op, expected, count in [('getAPTLttotPblancDetail','2025000164',1),
            ('getAPTLttotPblancMdl','2025000164',7),
            ('getRemndrLttotPblancDetail','2025910101',1),
            ('getRemndrLttotPblancMdl','2025910101',4)]:
        response = read(document('apply_'+op))
        assert response['matchCount']==response['currentCount']==len(response['data'])==count
        assert response['page']==1 and response['perPage']>=count
        assert all(row['HOUSE_MANAGE_NO']==row['PBLANC_NO']==expected for row in response['data'])
        controls.append(dict(operation=op,identifier=expected,records=count))
    search = []
    for op in ('getAPTLttotPblancDetail','getRemndrLttotPblancDetail'):
        pages = sorted((r for r in log.values() if r['id'].startswith('search_'+op+'_')),key=lambda r:r['page'])
        data = [item for r in pages for item in read(document(r['id']))['data']]
        assert sum(r['count'] for r in pages)==len(data)==pages[0]['matchCount']
        assert all(r['matchCount']==len(data) for r in pages)
        assert len({(r['HOUSE_MANAGE_NO'],r['PBLANC_NO']) for r in data})==len(data)
        tokens = re.compile(r'신당(?:제)?10|신당동236[-－]?100|다산로33라길32[-－]?7')
        matches = [item['PBLANC_NO'] for item in data if any(tokens.search(re.sub(r'\s+','',str(item.get(k,''))))
                   for k in ('HOUSE_NM','BSNS_MBY_NM','HSSPLY_ADRES'))]
        search.append(dict(operation=op,pages=len(pages),matches=matches,records=len(data),
                    latest=max(item['RCRIT_PBLANC_DE'] for item in data)))

    matrix = HERE/'field_evidence_matrix.csv'
    with matrix.open(encoding='utf8',newline='') as stream:
        reader=csv.DictReader(stream)
        keys=reader.fieldnames
        rows=[r for r in reader if not r['independent_validation'].startswith('Reference ')]
    with matrix.open('w',encoding='utf8',newline='') as stream:
        writer=csv.DictWriter(stream,keys,lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows+changes)
    dump(HERE/'site_crosswalk_p0.json',dict(
        source_baseline='site_crosswalk.json', applyhome_positive_controls=controls,
        gocheok4=dict(cost_and_finance_ref='968091',
            bid_windows={'PF':['2025-11-30','2028-11-30'],'relocation':['2025-11-28','2028-11-30']},
            amendment={'resolution':'2024-03-22','executed':'2024-07-30','krw_per_pyeong':[4470000,7130000]}),
        sindang10=dict(planning_id='2026-21',sale_designated=1165,total=1426,rental=261,
            area_conflict={'gazette':63893.4,'cleanup':6389.34},
            original_contract=dict(date='2025-12-23',total_ex_vat=total,shares=[51,49],
                months_from_commencement=42,advance_payment=False,progress_basis='분양수입금',
                parent_receipt_is_duplicate=True,planned_units_at_contract=1423),search=search),
        evidence_records=changes))

if __name__=='__main__':
    main()
