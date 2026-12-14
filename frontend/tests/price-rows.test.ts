import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { act, create } from 'react-test-renderer';
import type { ReviewRequest } from '../src/contracts';
import { HousingPrices } from '../src/features/finance/HousingPrices';
import { priceAdoptionFor, priceAdoptionNote } from '../src/features/finance/price-adoption';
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

test('면적만 바꾸면 세대수 구성이 그대로이므로 출처의 일반분양 총계를 유지한다', () => {
  const request = make([product('A', 100), product('B', null)], null,
    { general_sale: 150, member_including_reserved: 10, rental: 5 });
  request.plan.total_units = 165;
  // 면적(전용 60→61)만 변경: 세대수 구성 불변 → 150 유지, 총 150+10+5=165.
  const area = edit(request, d => { d.products[0].private_m2 = '61'; });
  assert.equal((area.plan.allocations as any).general_sale, 150);
  assert.equal(area.plan.total_units, 165);
  // 세대수를 바꾸면(100→120) B가 미확정이라 합계는 null.
  const units = edit(request, d => { d.products[0].units = '120'; });
  assert.equal((units.plan.allocations as any).general_sale, null);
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
  // 면적이 바뀌면 행 ID·층은 유지하고 가격만 미입력(null)으로 재검증한다.
  assert.deepEqual(area.map(r => [r.row_id, r.units, r.price_krw]), [['r-A', 100, null], ['r-C', 30, 500]]);
  const added = rowsOf(edit(single, d => { d.products.push({ id: 'D', units: '20', private_m2: '70', common_m2: '30', other_common_m2: '0' }); }));
  assert.deepEqual(added.slice(2).map(r => [r.row_id, r.type_id, r.units, r.price_krw, r.floor]), [['studio-2', 'D', 20, null, '미지정']]);
});

test('표시명 변경·직접 입력 배분/면적 변경 시 불필요한 무효화를 일으키지 않는다', () => {
  const req = make([product('59A', 25)], [
    { row_id: 'r-59a', type_id: '59A', units: 25, price_krw: 900_000_000, floor: '기준층' },
  ], { general_sale: 25, member_including_reserved: 10, rental: 5 });
  req.plan.total_units = 40;
  req.plan.areas = {
    observed_total_gfa_m2: '147240.40',
    assumed_total_gfa_m2: null,
    legal_site_area_m2: '33672.80',
  };

  // 표시명만 바꾸면 허가유형 ID·공급/계약면적·가격행·직접 입력 총연면적은 유지된다.
  const renamed = edit(req, d => { d.products[0].id = '59A-신규'; });
  assert.equal((renamed.plan.products as any)[0].type_id, '59A-신규');
  assert.equal((renamed.plan.products as any)[0].permit_type_id, '59A');
  assert.equal((renamed.plan.products as any)[0].supply_m2, '90');
  assert.equal((renamed.plan.products as any)[0].contract_m2, '90');
  assert.deepEqual(rowsOf(renamed).map(r => [r.row_id, r.type_id, r.price_krw]), [['r-59a', '59A-신규', 900_000_000]]);
  assert.equal((renamed.plan.areas as any).observed_total_gfa_m2, '147240.40');

  // 직접 입력 총연면적 모드에서 조합원·임대 배분을 바꿔도 총연면적은 유지된다.
  const memberChanged = edit(req, d => { d.member = '12'; });
  assert.equal((memberChanged.plan.areas as any).observed_total_gfa_m2, '147240.40');

  // 용적률 기반 모드로 전환하면 직접 입력 총연면적은 명시적으로 비운다.
  const farSwitched = edit(req, d => {
    d.gfaMode = 'far';
    d.farMode = 'ratio';
    d.far = '250';
  });
  assert.equal((farSwitched.plan.areas as any).observed_total_gfa_m2, null);
  assert.equal((farSwitched.plan.areas as any).assumed_far_percent, '250');

  // R3-B: 조합원·임대 배분이 미확인(null)이어도 주택형 표시명·면적만 변경 시 기존 총 세대수를 보존한다.
  const partialReq = make([product('59A', 25)], [
    { row_id: 'r-59a', type_id: '59A', units: 25, price_krw: 900_000_000, floor: '기준층' },
  ], { general_sale: 25, member_including_reserved: null, rental: null });
  partialReq.plan.total_units = 983;
  const renamedPartial = edit(partialReq, d => { d.products[0].id = '59A-변경'; });
  assert.equal(renamedPartial.plan.total_units, 983);
  assert.equal((renamedPartial.plan.allocations as any).general_sale, 25);

  // R3-C: 마지막 주택형 행 삭제 시 합계 유지(products=null)와 일반분양 0세대 확정(products=[])을 명확히 구분한다.
  const deletedKeepAggregate = edit(req, d => {
    d.products = [];
    d.productsMode = 'null';
    d.generalSale = '25';
  });
  assert.equal(deletedKeepAggregate.plan.products, null);
  assert.equal((deletedKeepAggregate.plan.allocations as any).general_sale, 25);
  assert.equal(deletedKeepAggregate.scenario.price_rows, null);

  const deletedConfirmZero = edit(req, d => {
    d.products = [];
    d.productsMode = 'empty';
    d.generalSale = '0';
  });
  assert.deepEqual(deletedConfirmZero.plan.products, []);
  assert.equal((deletedConfirmZero.plan.allocations as any).general_sale, 0);
  assert.deepEqual(deletedConfirmZero.scenario.price_rows, []);
  assert.equal(deletedConfirmZero.plan.total_units, 15);

  // R5: 구성 면적 합계(documented_partition)에서 직접 입력·용적률 기반으로 전환 시 비활성 분할/가정을 정리한다.
  const componentReq = make([product('59A', 25)], null, { general_sale: 25, member_including_reserved: 10, rental: 5 });
  componentReq.plan.area_partition = 'documented_partition';
  componentReq.plan.areas = {
    legal_site_area_m2: '10000',
    other_residential_far_m2: '5000',
    commercial_far_m2: '2000',
    above_grade_excluded_m2: '3000',
    below_grade_gfa_m2: '10000',
  };
  const switchedToDirect = edit(componentReq, d => {
    d.gfaMode = 'direct';
    d.farMode = 'components';
    d.area.assumed_total_gfa_m2 = '20000';
  });
  assert.equal(switchedToDirect.plan.area_partition, 'unknown');
  assert.equal((switchedToDirect.plan.areas as any).assumed_total_gfa_m2, '20000');

  const switchedToFar = edit(componentReq, d => {
    d.gfaMode = 'far';
    d.farMode = 'ratio';
    d.far = '250';
  });
  assert.equal(switchedToFar.plan.area_partition, 'unknown');
  assert.equal((switchedToFar.plan.areas as any).assumed_far_percent, '250');
  assert.equal((switchedToFar.plan.areas as any).assumed_total_gfa_m2, null);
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
  // 형식 오류는 상한 없이 모두 알린다.
  assert.equal(many.kind === 'invalid' && many.problems.length, 7);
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
  assert.match(texts(r.toJSON()), /주택형별 예상 분양가는 재산정 시 자동 조회합니다/);
  assert.equal(r.root.findAllByProps({ role: 'status' }).length > 0, true);
  const button = r.root.findAllByType('button').find((b: any) => texts(b.children) === '주택형으로 가격 행 만들기');
  await act(async () => { await button.props.onClick(); });
  assert.deepEqual(applied[0].scenario.price_rows, initialPriceRows(request));
  assert.equal(applied[0].budget, request.budget);
  const locked = await render(housing(request, true));
  assert.equal(locked.root.findAllByType('button').find((b: any) => texts(b.children) === '주택형으로 가격 행 만들기').props.disabled, true);

  const none = await render(housing(make([], [])));
  assert.match(texts(none.toJSON()), /등록된 일반분양 주택형이 없습니다/);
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

// ---- #300 잔여: 복수 층 행 세대수 재확정 입력 ------------------------------------------------
// S60 40세대 = 1층(미확정, 1,000원) + 2층(미확정, 1,100원), S70 20세대 한 행(미확정), S85 50세대 한 행(확정).
const multifloor = () => make([product('S60', 40), product('S70', 20), product('S85', 50)], [
  { row_id: 'S60-1F', type_id: 'S60', floor: '1층', units: null, price_krw: 1000 },
  { row_id: 'S60-2F', type_id: 'S60', floor: '2층', units: null, price_krw: 1100 },
  { row_id: 'S70-1', type_id: 'S70', floor: '전체', units: null, price_krw: 900 },
  { row_id: 'S85-1', type_id: 'S85', floor: '전체', units: 50, price_krw: 1200 },
]);
const openPriceEdit = async (r: any) => {
  const button = r.root.findAllByType('button').find((b: any) => texts(b.children) === '가격 수정');
  if (button) await act(async () => { button.props.onClick(); });
};
const unitInputs = (r: any) => r.root.findAll((node: any) => node.type === 'input' && String(node.props['aria-label'] ?? '').startsWith('세대수'));
const setUnits = async (r: any, values: string[]) => {
  await openPriceEdit(r);
  for (const [index, next] of values.entries()) await act(async () => { unitInputs(r)[index].props.onChange({ target: { value: next }, currentTarget: { value: next } }); });
};
const submit = async (r: any) => { await act(async () => { await r.root.findByType('form').props.onSubmit({ preventDefault() {} }); }); };

test('HousingPrices: 복수 층 미확정 행에만 세대수 입력을 열고 product 세대수는 바꾸지 않는다', async () => {
  const applied: ReviewRequest[] = [];
  const request = multifloor();
  const r = await render(housing(request, false, async next => { applied.push(next); }));
  // 기본 화면에는 입력란이 없고, 편집에서만 복수 층 미확정 행을 입력한다.
  assert.equal(unitInputs(r).length, 0);
  await openPriceEdit(r);
  assert.deepEqual(unitInputs(r).map((node: any) => node.props['aria-label']), ['세대수 S60 1층', '세대수 S60 2층']);
  assert.match(texts(r.toJSON()), /사용자 가정/);
  await setUnits(r, ['10', '30']);
  await submit(r);
  assert.equal(applied.length, 1);
  const rows = applied[0].scenario.price_rows as any[];
  assert.deepEqual(rows.map(row => [row.row_id, row.units, row.price_krw]),
    [['S60-1F', 10, 1000], ['S60-2F', 30, 1100], ['S70-1', null, 900], ['S85-1', 50, 1200]]);
  assert.equal(applied[0].plan, request.plan);
  const sale = (applied[0].budget.base_evidence as any).general_sale;
  assert.equal(sale.status, 'assumed');
  assert.match(sale.note, /층별 세대수/);
});

test('HousingPrices: 빈 세대수는 0이 아닌 미확정으로 두고, 서버 거절은 합 불일치 원인으로 보인다', async () => {
  const applied: ReviewRequest[] = [];
  const r = await render(housing(multifloor(), false, async next => { applied.push(next); }));
  await setUnits(r, ['10', '']);
  await submit(r);
  assert.deepEqual((applied[0].scenario.price_rows as any[]).slice(0, 2).map(row => row.units), [10, null]);

  const rejected = await render(housing(multifloor(), false, async () => { throw new Error('입력 조합을 적용할 수 없습니다.'); }));
  await setUnits(rejected, ['10', '20']);
  await submit(rejected);
  assert.match(texts(rejected.toJSON()), /S60: 층별 세대수 합 30세대 ≠ 주택형 40세대/);

  const invalid = await render(housing(multifloor(), false, async () => { throw new Error('호출되면 안 됨'); }));
  await setUnits(invalid, ['1.5', '30']);
  await submit(invalid);
  assert.match(texts(invalid.toJSON()), /세대수를 0 이상 정수로 입력하세요/);
});

test('HousingPrices: 세대수만 입력해도 미적용 입력으로 알려 전환 보호가 걸린다', async () => {
  const dirty: boolean[] = [];
  const r = await render(React.createElement(HousingPrices, { request: multifloor(), locked: false,
    onDirty: (value: boolean) => { dirty.push(value); }, onApply: async () => {} }));
  assert.equal(dirty.at(-1), false);
  await setUnits(r, ['10']);
  assert.equal(dirty.at(-1), true);
  await setUnits(r, ['']);
  assert.equal(dirty.at(-1), false);
});

// ---- #299: 행별 채택 출처 표시 ----------------------------------------------------------
test('HousingPrices: 채택 출처는 채택한 그 행에만 붙고 단가를 바꾸면 사라진다', async () => {
  const base = multifloor();
  const request = { ...base, p32_price_adoptions: {
    'S60-2F': { row_id: 'S60-2F', price_krw: 1100, approval_ref: 'AP-2' },
    'S70-1': { row_id: 'S70-1', price_krw: 900, method: 'user_assumption_with_market_observation',
      observation: { id: 'obs-9', date: '2026-10-01' } },
    'S85-1': { row_id: 'S85-1', price_krw: 1, approval_ref: 'AP-STALE' },   // 단가가 달라진 행
  } } as unknown as ReviewRequest;
  assert.equal(priceAdoptionNote(request, 'S60-2F', 1100), '채택한 시장 근거 AP-2');
  assert.equal(priceAdoptionNote(request, 'S60-1F', 1000), null);          // 같은 주택형의 다른 층 행
  assert.equal(priceAdoptionNote(request, 'S85-1', 1200), null);           // 채택 후 단가가 바뀐 행
  assert.equal(priceAdoptionNote(request, 'S70-1', 900), '사용자 가정 · 참고 거래 2026-10-01 (obs-9)');
  const r = await render(housing(request));
  await openPriceEdit(r);
  const of = (id: string) => {
    const row = r.root.findAllByType('tr').find((node: any) => node.findAllByType('th').some((th: any) =>
      th.props.title === id.split('-')[0] && (!id.startsWith('S60') || texts(th.children).includes(id === 'S60-1F' ? '1층' : '2층'))));
    return row ? texts(row.children) : '';
  };
  assert.match(of('S60-2F'), /단가 출처 · 채택한 시장 근거 AP-2/);
  assert.match(of('S70-1'), /단가 출처 · 사용자 가정 · 참고 거래 2026-10-01 \(obs-9\)/);
  assert.doesNotMatch(of('S60-1F'), /단가 출처/);
  assert.doesNotMatch(of('S85-1'), /단가 출처/);
});
