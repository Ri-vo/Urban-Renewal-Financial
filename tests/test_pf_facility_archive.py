"""#297: ambiguous original aliases stay unresolved; archive work is bounded."""
import io
import hashlib
import zipfile

import pytest

from services.review_ui.opendart import DartError
from services.source_geo import pf_ingest as ingest
from services.source_geo import pf_parser as parser

RECEIPT='20261116000001'
META=[{'report_nm':'분기보고서 (2026.09)','corp_name':'시험회사','rcept_dt':'20261116'}]
MEMBER=RECEIPT+'.xml'


def archive(files, compression=zipfile.ZIP_DEFLATED):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=compression) as z:
        for name,content in files: z.writestr(name,content)
    return buf.getvalue()


def transposed(same_borrower=False):
    return f'''<p>당분기말 (단위: 백만원)</p><table>
    <tr><th></th><th>본PF1</th><th>본PF2</th><th>합계</th></tr>
    <tr><td>채무자</td><td>가조합</td><td>{'가조합' if same_borrower else '나조합'}</td><td></td></tr>
    <tr><td>보증금액</td><td>90</td><td>10</td><td>100</td></tr>
    <tr><td>대출잔액</td><td>80</td><td>20</td><td>100</td></tr>
    <tr><td>대출기간</td><td>25.01~27.06</td><td>24.03~26.12</td><td></td></tr>
    </table>'''


@pytest.mark.parametrize('same_borrower',[False,True])
def test_line_alias_cannot_choose_a_transposed_facility_even_with_same_borrower(same_borrower):
    raw=archive([(MEMBER,transposed(same_borrower))])
    rows=ingest.original_batch(RECEIPT,raw,META,{(RECEIPT,5):'F1'})[4]
    amounts=[r for r in rows if r['field']=='outstanding_amount']
    assert [(r['value'],r['field_source']['column']) for r in amounts]==[(80000000,2),(20000000,3)]
    assert all(r['source_location'].startswith(MEMBER+'#L5:C') for r in amounts)
    assert all(r['reviewed_facility'] is None and r['facility_link_status']=='unresolved' for r in amounts)
    assert all(r['facility_link_reasons']==['ambiguous_legacy_row_alias'] for r in amounts)
    assert all(ingest.facility_identity(r)==(None,None) for r in amounts)


def test_single_record_legacy_alias_and_raw_evidence_are_preserved():
    raw=archive([(MEMBER,'''<p>당분기말 (단위: 천원)</p><table>
      <tr><th>채무자</th><th>보증한도</th><th>대출잔액</th></tr>
      <tr><td>가조합</td><td>90</td><td>80</td></tr></table>''')])
    meta=[{**META[0],'sha256':hashlib.sha256(raw).hexdigest()}]
    rows=ingest.original_batch(RECEIPT,raw,meta,{(RECEIPT,3):'reviewed-single'})[4]
    amount=next(r for r in rows if r['field']=='outstanding_amount')
    assert amount['reviewed_facility']=='reviewed-single'
    assert amount['value']==80000 and amount['original_value']=='80'
    assert ingest.facility_identity(amount)[0]=='reviewed:reviewed-single'


@pytest.mark.parametrize('source_version',['missing','ambiguous'])
def test_single_record_alias_without_matching_source_version_stays_unresolved(source_version):
    raw=archive([(MEMBER,'''<p>당분기말 (단위: 천원)</p><table>
      <tr><th>채무자</th><th>보증한도</th><th>대출잔액</th></tr>
      <tr><td>가조합</td><td>90</td><td>80</td></tr></table>''')])
    meta=META if source_version=='missing' else [
        {**META[0],'sha256':hashlib.sha256(raw).hexdigest()}, {**META[0],'sha256':'a'*64}]
    rows=ingest.original_batch(RECEIPT,raw,meta,{(RECEIPT,3):'reviewed-single'})[4]
    amount=next(r for r in rows if r['field']=='outstanding_amount')
    assert amount['reviewed_facility'] is None
    assert amount['facility_link_reasons']==['legacy_alias_source_version_unverified']
    assert ingest.facility_identity(amount)==(None,None)


def test_ambiguous_alias_never_falls_back_to_reviewed_or_structural_identity():
    row={'reviewed_facility':'unsafe','borrower':'B','lender':'L','loan_type':'PF',
         'execution_date':'2026-01-01','facility_link_reasons':['ambiguous_legacy_row_alias']}
    assert ingest.facility_identity(row)==(None,None)


def test_separate_document_budget_accepts_member_larger_than_transport_budget(monkeypatch):
    # Scale budgets down; actual 9/14 MB source acceptance is checked separately.
    monkeypatch.setattr(ingest,'MAX_BYTES',200)
    monkeypatch.setattr(ingest,'MAX_PF_DOCUMENT_BYTES',400)
    content=b'<html><!--'+b'x'*250+b'--></html>'
    raw=archive([('a.xml',content)])
    assert len(raw)<200<len(content)<400
    assert list(ingest.original_members(raw))==[('a.xml',content)]
    assert ingest.original_batch(RECEIPT,raw,META,{})[4]==[]


def test_transport_limit_is_still_enforced_before_parsing(monkeypatch):
    monkeypatch.setattr(ingest,'MAX_BYTES',20)
    with pytest.raises(DartError,match='response_too_large'):
        ingest.original_batch(RECEIPT,archive([('a.xml','<html/>')]),META,{})


def test_individual_document_limit_before_decompression_or_parser(monkeypatch):
    monkeypatch.setattr(ingest,'MAX_PF_DOCUMENT_BYTES',50)
    calls=[]
    monkeypatch.setattr(ingest,'parse_member',lambda *args: calls.append(args) or [])
    with pytest.raises(DartError,match='invalid_pf_archive'):
        ingest.original_batch(RECEIPT,archive([('a.xml','x'*51)]),META,{})
    assert calls==[]


def test_aggregate_budget_is_checked_before_any_member_is_parsed(monkeypatch):
    monkeypatch.setattr(ingest,'MAX_PF_ARCHIVE_BYTES',100)
    calls=[]
    monkeypatch.setattr(ingest,'parse_member',lambda *args: calls.append(args) or [])
    with pytest.raises(DartError,match='invalid_pf_archive'):
        ingest.original_batch(RECEIPT,archive([('a.xml','x'*60),('b.xml','y'*60)]),META,{})
    assert calls==[]


def test_zip_bomb_expansion_ratio_is_rejected(monkeypatch):
    monkeypatch.setattr(ingest,'MAX_PF_COMPRESSION_RATIO',3)
    with pytest.raises(DartError,match='invalid_pf_archive'):
        list(ingest.original_members(archive([('a.xml','x'*1000)])))


def test_many_ignored_entries_cannot_bypass_entry_budget(monkeypatch):
    monkeypatch.setattr(ingest,'MAX_PF_ARCHIVE_ENTRIES',2)
    with pytest.raises(DartError,match='invalid_pf_archive'):
        list(ingest.original_members(archive([('a.xml','<html/>'),('b.bin','x'),('c.bin','x')])))


def test_duplicate_members_and_corrupt_archives_are_rejected():
    with pytest.warns(UserWarning): raw=archive([('a.xml','one'),('a.xml','two')])
    with pytest.raises(DartError,match='duplicate_pf_archive_member'):
        list(ingest.original_members(raw))
    with pytest.raises(DartError,match='invalid_pf_archive'):
        list(ingest.original_members(b'PKinvalid'))


def test_direct_adapter_remains_bounded(monkeypatch):
    monkeypatch.setattr(parser,'MAX_PF_DOCUMENT_BYTES',100)
    with pytest.raises(DartError,match='response_too_large'):
        list(parser.parse_member(b'x'*101,'a.xml',{}))
