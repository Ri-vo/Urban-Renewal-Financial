import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import type { ReviewRequest } from '../src/contracts';
import { Composition, compositionUnavailable } from '../src/features/finance/FinanceAssumptionForm';
import { HousingPrices } from '../src/features/finance/HousingPrices';
import { priceAdoptionFor } from '../src/features/finance/price-adoption';
import { initialPriceRows, priceRowsState } from '../src/features/finance/price-rows';
import { developmentDraft, developmentRequest } from '../src/features/spatial-studio/development-draft';

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const product = (type_id: string, units: number | null, extra: Record<string, unknown> = {}) => ({
  type_id, permit_type_id: type_id, units, private_m2: '60', common_m2: '30', other_common_m2: '0',
  supply_m2: '90', contract_m2: '90', allocation: 'general_sale', ...extra });
const make = (products: unknown[], price_rows: unknown, allocations: unknown = null): ReviewRequest => ({
  contract_version: 'c', model_version: 'm',
  plan: { site_id: 's', plan_id: 'p', version: 1, source_version: 'v', areas: {}, evidence_ids: [], products,
    allocations, total_units: null },
  scenario: { site_id: 's', plan_id: 'p', scenario_id: 'sc', version: 1, plan_version: 1, price_rows },
  budget: { base_evidence: { general_sale: { status: 'observed', note: '' } } },
  finance: {},
}) as unknown as ReviewRequest;
const edit = (request: ReviewRequest, change: (draft: ReturnType<typeof developmentDraft>) => void) => {
  const base = developmentDraft(request); const draft = structuredClone(base);
  change(draft);
  return developmentRequest(request, base, draft);
};

// ---- #300: 합계 -------------------------------------------------------------
test('일부 주택형 세대수가 미확정이면 바뀐 물량의 합계는 미확정(null)이다', () => {
  const request = make([product('A', 100), product('B', null)],
    [{ row_id: 'r-A', type_id: 'A', units: 100, price_krw: 1000, floor: '1층' }],
    { general_sale: 100, member_including_reserved: 10, rental: 5 });
  request.plan.total_units = 115;
  const base = developmentDraft(request);
  assert.equal(base.member, '10');
  // A를 120으로: B가 미확정이라 합계를 확정할 수 없다. 옛 동작은 100/115가 남았다.
  const a120 = edit(request, d => { d.products[0].units = '120'; });
  assert.equal((a120.plan.allocations as any).general_sale, null);
  assert.equal(a120.plan.total_units, null);
  assert.equal((a120.plan.allocations as any).member_including_reserved, 10);
  // B를 50으로 채우면 일반분양 120+50=170, 총 170+10+5=185.
  const filled = edit(request, d => { d.products[0].units = '120'; d.products[1].units = '50'; });
  assert.equal((filled.plan.allocations as any).general_sale, 170);
  assert.equal(filled.plan.total_units, 185);
  // 세대·임대만 바꾸면 출처의 일반분양 총계 100을 유지: 100+20+5=125.
  const member = edit(request, d => { d.member = '20'; });
  assert.equal((member.plan.allocations as any).general_sale, 100);
  assert.equal(member.plan.total_units, 125);
});

// ---- #300: 복수 층 가격 행 ------------------------------------------------------
const floors = () => make([product('A', 100)], [
  { row_id: 'r1', type_id: 'A', units: 40, price_krw: 1000, floor: '1층' },
  { row_id: 'r2', type_id: 'A', units: 60, price_krw: 1200, floor: '2층' }]);
const rowsOf = (request: ReviewRequest) => request.scenario.price_rows as any[];

test('복수 층 가격 행은 한 행으로 합쳐지지 않고 바뀐 값만 미확정이 된다', () => {
  const units = rowsOf(edit(floors(), d => { d.products[0].units = '110'; }));
  assert.deepEqual(units.map(r => [r.row_id, r.floor, r.units, r.price_krw]),
    [['r1', '1층', null, 1000], ['r2', '2층', null, 1200]]);
  const area = rowsOf(edit(floors(), d => { d.products[0].private_m2 = '61'; }));
  assert.deepEqual(area.map(r => [r.row_id, r.floor, r.units, r.price_krw]),
    [['r1', '1층', 40, null], ['r2', '2층', 60, null]]);
  const both = rowsOf(edit(floors(), d => { d.products[0].units = '110'; d.products[0].private_m2 = '61'; }));
  assert.deepEqual(both.map(r => [r.row_id, r.units, r.price_krw]), [['r1', null, null], ['r2', null, null]]);
  assert.deepEqual(rowsOf(edit(floors(), d => { d.products[0].units = '0'; })), []);
});

test('한 행 유형·새 유형·변경 없는 유형의 기존 동작은 그대로다', () => {
  const single = make([product('A', 100), product('C', 30)], [
    { row_id: 'r-A', type_id: 'A', units: 100, price_krw: 1000, floor: '1층' },
    { row_id: 'r-C', type_id: 'C', units: 30, price_krw: 500, floor: '1층' }]);
  const units = rowsOf(edit(single, d => { d.products[0].units = '110'; }));
  // A: 행 ID·가격 유지, 세대수 110(한 행 유형의 기존 동작). C: 변경 없음.
  assert.deepEqual(units.map(r => [r.row_id, r.units, r.price_krw]), [['r-A', 110, 1000], ['r-C', 30, 500]]);
  const area = rowsOf(edit(single, d => { d.products[0].private_m2 = '61'; }));
  // 면적이 바뀌면 (기존 동작) 한 행 유형은 새 행 ID studio-0, 가격 미입력이 된다.
  assert.deepEqual(area.map(r => [r.row_id, r.units, r.price_krw]), [['studio-0', 100, null], ['r-C', 30, 500]]);
  const added = rowsOf(edit(single, d => { d.products.push({ id: 'D', units: '20', private_m2: '70', common_m2: '30', other_common_m2: '0' }); }));
  assert.deepEqual(added.slice(2).map(r => [r.row_id, r.type_id, r.units, r.price_krw, r.floor]), [['studio-2', 'D', 20, null, '미지정']]);
});

// ---- #301: 상태 구분 --------------------------------------------------------------
test('priceRowsState는 정상 미입력과 형식 오류를 구분한다', () => {
  const products = [product('A', 100)];
  assert.deepEqual(priceRowsState(make(products, null)), { kind: 'empty', canCreate: true });
  assert.deepEqual(priceRowsState(make(products, [])), { kind: 'empty', canCreate: true });
  assert.deepEqual(priceRowsState(make([], null)), { kind: 'empty', canCreate: false });
  const good = { row_id: 'r', type_id: 'A', units: 100, price_krw: null, floor: '1층' };
  assert.equal(priceRowsState(make(products, [good])).kind, 'rows');
  const negative = priceRowsState(make(products, [good, { ...good, row_id: 'r2', price_krw: -1 }]));
  assert.deepEqual(negative, { kind: 'invalid', problems: ['행 #2(row_id=r2): price_krw — 0 이상의 정수이거나 미입력(null)이어야 합니다'] });
  assert.deepEqual(priceRowsState(make(products, 'x')), { kind: 'invalid', problems: ['price_rows — 배열이 아니라 다른 형식입니다'] });
  const many = priceRowsState(make(products, Array.from({ length: 7 }, (_, i) => ({ ...good, row_id: `r${i}`, price_krw: 1.5 }))));
  assert.equal(many.kind === 'invalid' && many.problems.length, 6);
  assert.equal(many.kind === 'invalid' && many.problems[5], '그 밖에 2건');
});

test('initialPriceRows는 일반분양·양의 세대수 주택형만 가격 없이 만든다', () => {
  const request = make([product('M', 10, { allocation: 'member' }), product('A', 100), product('B', null),
    product('Z', 0), product('C', 30)], null);
  // 인덱스 1(A)·4(C)만 해당: studio-1, studio-4
  assert.deepEqual(initialPriceRows(request), [
    { row_id: 'studio-1', type_id: 'A', units: 100, price_krw: null, floor: '미지정' },
    { row_id: 'studio-4', type_id: 'C', units: 30, price_krw: null, floor: '미지정' }]);
});

// ---- #299: 행별 근거 조회 ------------------------------------------------------------
test('priceAdoptionFor는 행별 매핑을 우선하고 단수 키는 같은 행일 때만 쓴다', () => {
  const a = { row_id: 'r-A', price_krw: 1 }; const b = { row_id: 'r-B', price_krw: 2 };
  const request = { ...make([], null), p32_price_adoptions: { 'r-A': a, 'r-B': b }, p32_price_adoption: b } as ReviewRequest;
  assert.equal(priceAdoptionFor(request, 'r-A'), a);
  assert.equal(priceAdoptionFor(request, 'r-B'), b);
  assert.equal(priceAdoptionFor(request, 'constructor'), undefined);
  const legacy = { ...make([], null), p32_price_adoption: a } as ReviewRequest;
  assert.equal(priceAdoptionFor(legacy, 'r-A'), a);
  assert.equal(priceAdoptionFor(legacy, 'r-B'), undefined);
  assert.equal(priceAdoptionFor(legacy, undefined), undefined);
});

// ---- #301: 화면 문구 -------------------------------------------------------------------
const texts = (node: any): string => node == null ? '' : typeof node === 'string' ? node
  : Array.isArray(node) ? node.map(texts).join('') : texts(node.children);
const render = async (element: React.ReactElement) => { let r: any; await act(async () => { r = create(element); }); return r; };
const housing = (request: ReviewRequest, locked = false, onApply: (r: ReviewRequest) => Promise<void> = async () => {}) =>
  React.createElement(HousingPrices, { request, locked, onDirty: () => {}, onApply });

test('HousingPrices: 가격 행이 없으면 안내와 행 만들기 버튼, 형식 오류면 원인과 복구 경로', async () => {
  const applied: ReviewRequest[] = [];
  const request = make([product('A', 100)], null);
  const r = await render(housing(request, false, async next => { applied.push(next); }));
  assert.match(texts(r.toJSON()), /주택형은 있으나 가격 행이 아직 없습니다\(정상 미입력\)/);
  assert.equal(r.root.findAllByProps({ role: 'status' }).length > 0, true);
  const button = r.root.findAllByType('button').find((b: any) => texts(b.children) === '주택형으로 가격 행 만들기');
  await act(async () => { await button.props.onClick(); });
  assert.deepEqual(applied[0].scenario.price_rows, initialPriceRows(request));
  assert.equal(applied[0].budget, request.budget);
  const locked = await render(housing(request, true));
  assert.equal(locked.root.findAllByType('button').find((b: any) => texts(b.children) === '주택형으로 가격 행 만들기').props.disabled, true);

  const none = await render(housing(make([], [])));
  assert.match(texts(none.toJSON()), /일반분양 주택형이 아직 없습니다\. 공간 스튜디오에서 주택형·세대수를 입력하면 가격 입력란이 생깁니다/);
  assert.equal(none.root.findAllByType('button').length, 0);

  const bad = await render(housing(make([product('A', 100)], [{ row_id: 'r', type_id: 'A', units: 100, price_krw: -5 }])));
  const alert = bad.root.findAllByProps({ role: 'alert' });
  assert.ok(alert.length > 0);
  assert.match(texts(bad.toJSON()), /행 #1\(row_id=r\): price_krw — /);
  assert.match(texts(bad.toJSON()), /저장된 값은 바꾸거나 지우지 않았습니다/);
  assert.equal(bad.root.findAllByType('form').length, 0);

  const ok = await render(housing(make([product('A', 100)], [{ row_id: 'r', type_id: 'A', units: 100, price_krw: null, floor: '1층' }])));
  assert.equal(ok.root.findAllByType('form').length, 1);
});

const composition = (request: ReviewRequest) => React.createElement(Composition, {
  session: { session_id: 's', event_version: 1, view: { request } } as any, busy: false, footprint: '',
  onFootprint: () => {}, onEdit: () => {}, onUndo: () => {} });

test('Composition: 이유별 문구, 그 밖은 기존 형식 미지원 문구', async () => {
  const empty = await render(composition(make([product('A', 100)], null)));
  assert.equal(texts(empty.toJSON()), '일반분양 가격 행이 아직 없습니다 · 미산정. ‘사업비·자금수지 계획’의 ‘일반분양 주택형별 가격’에서 행을 만들고 가격을 입력하세요.');
  const withBase = (price_rows: unknown) => {
    const request = make([product('A', 100)], price_rows) as any;
    request.plan.areas = { building_footprint_m2: '1000' };
    request.scenario.construction_rate_krw_m2 = '1';
    request.finance = { loan: { annual_rate_bps: { value: 500 } } };
    return request as ReviewRequest;
  };
  const unpriced = withBase([{ row_id: 'r', type_id: 'A', units: 100, price_krw: null }]);
  assert.equal(compositionUnavailable(unpriced).text, '첫 일반분양 가격이 아직 입력되지 않았습니다 · 미산정. ‘일반분양 주택형별 가격’에서 입력하세요.');
  assert.equal(texts((await render(composition(unpriced))).toJSON()), compositionUnavailable(unpriced).text);
  // 가격 외에 다른 필수 값도 없으면 입력 안내로 오해하지 않는다.
  const other = withBase([{ row_id: 'r', type_id: 'A', units: 100, price_krw: null }]) as any;
  other.finance = {};
  assert.equal(compositionUnavailable(other).text, '조건 입력 형식 미지원 · 미산정');
  const negative = withBase([{ row_id: 'r', type_id: 'A', units: 100, price_krw: -1 }]);
  assert.equal(texts((await render(composition(negative))).toJSON()), '조건 입력 형식 미지원 · 미산정');
});
