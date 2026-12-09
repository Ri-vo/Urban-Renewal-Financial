import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { renderToStaticMarkup } from 'react-dom/server';
import type { ProjectReview, Session } from '../src/contracts';
import verification from '../../services/review_ui/data/r5/official_pdf_check.json';
import { financeRows, financeValue, initialSaleEvidence, saleGroups } from '../src/features/finance/finance-evidence-model';
import { FinanceEvidenceSurface, InitialSaleDetails } from '../src/features/finance/FinanceEvidenceSurface';

(globalThis as Record<string, unknown>).IS_REACT_ACT_ENVIRONMENT = true;
const row = { label: '최초 공고 분양대금 합계', field: 'general_sale_nominal_total', value: verification.total_krw,
  unit: '원', status: 'derived' as const, applied: true, url: verification.source_url, date: verification.reference_date,
  version: '최초 입주자모집공고', sha256: verification.sha256 };
const project: ProjectReview = { catalog_id: 'recorded', key: 'recorded', official_project_id: null,
  identity_url: null, catalog_date: null, status: 'partial', spatial: [], finance: [row] };

test('C안은 원 단위 자료를 변환하고 5개 기존 지표를 정렬하며 추가·동일명 기록도 보존한다', () => {
  assert.deepEqual(financeValue(row), { value: '5,849.94', unit: '억원' });
  assert.deepEqual(financeValue({ value: '7130000', unit: '원/평' }), { value: '713', unit: '만원/평' });
  assert.deepEqual(financeValue({ value: 0, unit: '원' }), { value: '0', unit: '억원' });
  assert.equal(financeValue({ value: '2028-08', unit: '' }).value, '2028.08');
  const labels = ['추가 참고', '지출', '변경 공사비', '사업비 PF 조달금액', '공고상 입주 예정'];
  const rows = [ ...labels.map(label => ({ ...row, field: undefined, label })), row, { ...row, version: '다른 판본' } ];
  assert.deepEqual(financeRows(rows).map(item => item.label), [row.label,row.label,'공고상 입주 예정','사업비 PF 조달금액','변경 공사비','지출','추가 참고']);
  assert.equal(rows[0].label, '추가 참고');
});

test('공고 원본은 세션 편집·재로드와 독립적이며 33개 공급가격행·모든 주택형·개별 조건을 보존한다', () => {
  const session = { view: { request: { scenario: { price_rows: [] }, budget: { base_evidence: { general_sale: { status: 'assumed' } } } } } } as unknown as Session;
  const initial = initialSaleEvidence(project, session);
  assert.equal(initial.original, true);
  assert.equal(initial.rows.length, 33);
  assert.equal(initial.rows.reduce((sum, item) => sum + item.units!, 0), 576);
  assert.equal(initial.rows.reduce((sum, item) => sum + item.units! * item.price_krw!, 0), 584993500000);
  assert.ok(initial.rows.some(item => item.floor === '2(107동4호)'));
  assert.equal(new Set(initial.rows.map(item => item.row_id)).size, 33);
  assert.equal(saleGroups(initial.rows).flatMap(group => group.prices).length, 33);
  const other = initialSaleEvidence({ ...project, finance: [{ ...row, sha256: 'other-edition' }] }, session);
  assert.equal(other.original, false);
  assert.deepEqual(other.rows, []);
});

test('미확인 가격·세대수를 0으로 합산하거나 원본으로 표시하지 않는다', () => {
  const rows = [{ row_id:'unknown', type_id:'84A', floor:'2(101동1호)', units:null, price_krw:null }];
  const session = { view: { request: { scenario: { price_rows: rows }, budget: { base_evidence: {} } } } } as unknown as Session;
  const value = initialSaleEvidence({ ...project, finance: [] }, session);
  assert.equal(value.original, false);
  assert.deepEqual(value.rows, rows);
  assert.equal(saleGroups(value.rows)[0].units, null);
  assert.equal(saleGroups(value.rows)[0].min, null);
});

test('A안 모달은 전체·각 주택형 필터·원문·닫기와 모든 공급조건을 제공한다', async () => {
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<InitialSaleDetails project={project} />); });
  const button = (name: string) => renderer.root.findAllByType('button').find(item => item.children.join('').includes(name))!;
  await act(async () => { button('상세 보기').props.onClick(); });
  const groups = saleGroups(initialSaleEvidence(project).rows);
  assert.equal(renderer.root.findAllByProps({className:'pf-sale-group'}).length, groups.length);
  assert.equal(renderer.root.findAllByType('a')[0].props.href, verification.source_url);
  for (const group of groups) {
    await act(async () => { button(group.type).props.onClick(); });
    assert.equal(renderer.root.findAllByProps({className:'pf-sale-group'}).length, 1);
    assert.equal(renderer.root.findAllByType('tbody')[0].findAllByType('tr').length, group.prices.length + 1);
  }
  await act(async () => { button('전체').props.onClick(); });
  assert.ok(JSON.stringify(renderer.toJSON()).includes('2(107동4호)'));
  await act(async () => { button('닫기').props.onClick(); });
  assert.equal(renderer.root.findAllByProps({className:'pf-sale-scroll'}).length, 0);
  await act(async () => { renderer.unmount(); });
});

test('C안 원천 상세는 기존 조회 상태와 메타데이터를 보존하고 PF를 참고로 표시한다', () => {
  const markup = renderToStaticMarkup(<FinanceEvidenceSurface project={{...project,finance:[row,{...row,label:'사업비 PF 조달금액',field:undefined,value:220000000000,status:'observed',applied:false}]}}
    isApplied={item => item === row} sources={<p>공사비·도급 2건 · 금융 8건 · PF 공시 연결 자료 없음 · 관계 후보</p>} />);
  assert.ok(markup.includes('사업비 PF 조달금액'));
  assert.ok(markup.includes('기록 · 참고'));
  assert.ok(markup.includes('공사비·도급 2건 · 금융 8건 · PF 공시 연결 자료 없음 · 관계 후보'));
  assert.ok(markup.includes(verification.sha256));
  assert.ok(!markup.includes('총 금융비용'));
});


test('field 키 이전 저장본도 출처 판본이 일치하면 원본 공고를 연결한다', () => {
  const legacy = { ...project, finance: [{ ...row, field: undefined }] };
  assert.equal(initialSaleEvidence(legacy).original, true);
  assert.equal(initialSaleEvidence(legacy).rows.length, 33);
});

test('금융 자료가 없는 사업지를 0원이나 임의의 공고 가격으로 대체하지 않는다', () => {
  const empty = { ...project, finance: [] };
  assert.deepEqual(initialSaleEvidence(empty).rows, []);
  const markup = renderToStaticMarkup(<FinanceEvidenceSurface project={empty} isApplied={() => false} sources={<p>PF 공시 연결 자료 없음</p>} />);
  assert.ok(markup.includes('연결된 상세 문서 수치가 없습니다.'));
  assert.ok(!markup.includes('5,849.94'));
  assert.ok(!markup.includes('0억원'));
});


test('운영의 field 없는 계약 총액은 동일 출처·기준일 관측으로만 적용 판정하며 상충·다른 판본은 참고다', async () => {
  const { isFinanceEvidenceApplied } = await import('../src/features/site-selection/ProjectReviewEvidence');
  const url = 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20251223800423';
  const contract = { label:'컨소시엄 공사계약액 · 부가세 별도', value:616808000000, unit:'원',
    status:'derived' as const, applied:false, sha256:null, url, date:'2025-12-23', version:'GS 51% 및 HDC 49% 최초 공시 합계' };
  const observation = { kind:'derived', field:'construction_contract', value:contract.value, unit:contract.unit,
    source_url:url, reference_date:contract.date, classification:'initial_consortium_total' };
  const p = {...project, finance:[contract], observations:[observation]} as ProjectReview;
  const session = {view:{source:{project_review:p},request:{scenario:{construction_rate_krw_m2:null},
    p33_construction_total:{value:contract.value,source_ref:url,as_of:contract.date,status:'derived',
      note:JSON.stringify({edition:'20251223800423 + 20251223800465', document_id:'20251223800423 + 20251223800465'})}}}} as unknown as Session;
  assert.equal(isFinanceEvidenceApplied(contract,session,p),true);
  for (const changed of [{date:'2025-12-24'},{url:url+'x'},{value:1},{field:'pf_amount'}]) {
    assert.equal(isFinanceEvidenceApplied({...contract,...changed},session,p),false);
  }
  assert.equal(isFinanceEvidenceApplied(contract,session,{...p,observations:[]}),false);
  assert.equal(isFinanceEvidenceApplied(contract,session,{...p,observations:[observation,{...observation,field:'pf_amount'}]} as ProjectReview),false);
  const otherEdition = structuredClone(session);
  (otherEdition.view.request as any).p33_construction_total.note = JSON.stringify({edition:'other-edition',document_id:'99999999999999'});
  assert.equal(isFinanceEvidenceApplied(contract,otherEdition,p),false);
});
