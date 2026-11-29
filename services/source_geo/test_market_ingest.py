import json
import tempfile
import unittest
from pathlib import Path

from services.source_geo.market_ingest import (dart_summaries,dataset_sources,file_hash,generated,model_values,normalize_transaction_row,
                                                notice_values,read_checkpoint,write_checkpoint)


def transaction():
    return {'aptSeq':'11110-90','dealYear':'2024','dealMonth':'11','dealDay':'10','excluUseAr':'60',
            'dealAmount':'93,000','buildYear':'2000','cdealType':'','cdealDay':'','sggCd':'11110'}


class MarketIngestionTests(unittest.TestCase):
    def test_identical_transactions_keep_distinct_page_ordinals(self):
        raw=transaction();source={'pages':[('11110','202411',1,{},None,[raw,dict(raw)])]}
        rows=list(generated('transactions',source,'snapshot'))
        self.assertEqual(len(rows),2);self.assertEqual([x[2] for x in rows],[1,2]);self.assertEqual(rows[0][6],930000000)
        self.assertIs(rows[0][7],False);self.assertEqual(rows[0][-1],'unknown')

    def test_cancel_and_unusable_values_preserve_unknown(self):
        raw=transaction();raw['cdealType']='O';self.assertIs(normalize_transaction_row(raw)[4],True)
        raw=transaction();del raw['cdealDay'];raw['dealAmount']='bad'
        result=normalize_transaction_row(raw);self.assertIsNone(result[4]);self.assertEqual(result[5],'observed_unusable')

    def test_housing_model_keeps_zero_prefix_and_exclusive_area(self):
        raw={'주택관리번호':'2025000164','공고번호':'2025000164','모델번호':'01','주택형':'055.0000A ',
             '일반공급세대수':'0','특별공급세대수':'164','주택공급면적':'80.4047','공급금액_분양최고금액':'46134'}
        n=model_values(raw);self.assertEqual(n['key'][-1],'01');self.assertEqual(str(n['exclusive_m2']),'55.0000')
        self.assertEqual(n['general_units'],0);self.assertEqual(n['max_advertised_price_krw'],461340000)

    def test_missing_occupancy_month_stays_null(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'occupancy.csv';p.write_text('입주예정월,지역,사업유형,주소,아파트명,세대수\n2027-00,서울,분양,주소,단지,1\n',encoding='utf-8-sig')
            row=next(generated('occupancy',{'file':p},'s'));self.assertIsNone(row[3])

    def test_checkpoint_and_dart_are_explicitly_derived(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'checkpoint.json';write_checkpoint(path,{'x':{'offset':2}})
            self.assertEqual(read_checkpoint(path)['x']['offset'],2)
            md=Path(tmp)/'report.md';sha='a'*64
            lines=[f'| 회사 [{20250101000000+i}](https://example.test) | 정정 | {sha} | 금액 | 원문 | 결과 | 표기 | null | 미상 | 증거 |' for i in range(16)]
            md.write_text('\n'.join(lines),encoding='utf8');rows=dart_summaries(md)
            self.assertEqual(len(rows),16);self.assertFalse(rows[0]['original_xml_available'])

    def test_month_only_unsold_source_does_not_invent_snapshot_day(self):
        class Args:pass
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);market=root/'market';supply=root/'supply';market.mkdir();supply.mkdir()
            workbook=supply/'unsold.xlsx';workbook.write_bytes(b'workbook');digest=file_hash(workbook)
            (supply/'manifest.json').write_text(json.dumps([{'file':'unsold.xlsx','sha256':digest,
              'retrieved_utc':'2026-11-25T00:00:00Z','metadata':'https://example.test'}]),encoding='utf8')
            (market/'unsold.json').write_text(json.dumps({'region':{'reference_month':'2026-09',
              'provenance':{'sha256':digest}}}),encoding='utf8')
            a=Args();a.market_capture=str(market);a.supply_capture=str(supply);a.competition=str(root/'missing');a.dart_summary=None
            source=dataset_sources(a)['unsold']
            self.assertIsNone(source['reference']);self.assertEqual(source['meta']['reference_month'],'2026-09')

    def test_missing_inputs_are_reported_independently(self):
        class Args:pass
        with tempfile.TemporaryDirectory() as tmp:
            a=Args();a.market_capture=tmp;a.supply_capture=tmp;a.competition=str(Path(tmp)/'missing.json');a.dart_summary=None
            sources=dataset_sources(a)
            self.assertTrue(all(item['file'] is None for item in sources.values()))


if __name__=='__main__':unittest.main()
