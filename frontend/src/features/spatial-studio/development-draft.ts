import type { ReviewRequest } from '../../contracts';
import { newPriceRowId } from '../finance/price-rows';

export const areaFields = [
  ['legal_site_area_m2', '대지면적 가정 (㎡)'],
  ['other_residential_far_m2', '기타 주거 용적률 산정 면적 (㎡)'],
  ['commercial_far_m2', '상가 용적률 산정 면적 (㎡)'],
  ['above_grade_excluded_m2', '지상 용적률 제외 면적 (㎡)'],
  ['below_grade_gfa_m2', '지하 연면적 (㎡)'],
  ['assumed_total_gfa_m2', '직접 입력 총연면적 (㎡)'],
  ['construction_basis_area_m2', '별도 공사비 기준면적 (㎡)'],
] as const;
const productFields = ['units', 'private_m2', 'common_m2', 'other_common_m2'] as const;
export const productLabels = ['일반분양 세대수', '전용면적 (㎡/세대)', '주거 공용면적 (㎡/세대)', '기타 공용면적 (㎡/세대)'];
type Product = Record<string, unknown>;
type Price = { row_id: string; type_id: string; units: number | null; price_krw: number | null; floor: string | null };
const input = (value: unknown) => value == null ? '' : String(value);
export const blankProduct = { id: '', units: '', private_m2: '', common_m2: '', other_common_m2: '' };
const value = (text: string) => {
  if (!text) return null;
  if (!/^\d{1,24}(?:\.\d{1,8})?$/.test(text) || text.replace('.', '').length > 24) throw Error('면적과 비율은 0 이상의 숫자로 입력하세요. 소수점은 최대 8자리입니다.');
  return text;
};
const count = (text: string) => {
  if (!/^\d+$/.test(text) || !Number.isSafeInteger(Number(text))) throw Error('세대수는 0 이상의 정수로 입력하세요.');
  return Number(text);
};

export function developmentDraft(request: ReviewRequest) {
  const plan = request.plan;
  const areas = plan.areas as Product;
  const allocation = plan.allocations as Product | null;
  const products = (plan.products as Product[] | null) ?? [];
  const refs = (plan.evidence_ids as string[]) ?? [];
  return {
    references: { parcel: refs.filter(id => id.startsWith('parcel-area|')),
      footprint: refs.filter(id => id.startsWith('planning-footprint|')),
      gfa: refs.filter(id => id.startsWith('planning-gfa|')),
      regionalFar: [] as string[] },
    area: Object.fromEntries(areaFields.map(([key]) => [key, input(key === 'construction_basis_area_m2' ? plan[key] : areas[key])])),
    bcrMode: areas.assumed_bcr_percent != null ? 'ratio' : 'area',
    bcr: input(areas.assumed_bcr_percent ?? areas.building_footprint_m2),
    farMode: areas.assumed_far_percent != null ? 'ratio' : areas.assumed_far_gfa_m2 != null ? 'area' : 'components',
    far: input(areas.assumed_far_percent ?? areas.assumed_far_gfa_m2),
    basis: input(plan.construction_basis),
    partition: input(plan.area_partition),
    scopeType: input(plan.project_scope_type),
    aboveFloors: input(plan.max_above_ground_floors),
    belowFloors: input(plan.max_underground_floors),
    member: input(allocation?.member_including_reserved),
    rental: input(allocation?.rental),
    products: products.map(row => ({ id: input(row.type_id), ...Object.fromEntries(productFields.map(key => [key, input(row[key])])) }) as typeof blankProduct),
  };
}
export type DevelopmentDraft = ReturnType<typeof developmentDraft>;

export function developmentRequest(request: ReviewRequest, base: DevelopmentDraft, draft: DevelopmentDraft): ReviewRequest {
  const plan: ReviewRequest['plan'] = { ...request.plan, evidence_status: 'assumed' };
  plan.evidence_ids = [
    ...((request.plan.evidence_ids as string[]) ?? []).filter(id =>
      !/^(parcel-area|planning-footprint|planning-gfa)\|/.test(id) && !base.references.regionalFar.includes(id)),
    ...Object.values(draft.references).flat(),
  ];
  const planningEditions = new Set([...draft.references.footprint, ...draft.references.gfa]
    .map(id => id.split('|').slice(1, 3).join('|')));
  if (planningEditions.size > 1) throw Error('서로 다른 인가 판본의 건축면적과 총연면적을 함께 적용할 수 없습니다.');
  const areas = { ...plan.areas as Product };
  const changed = (a: unknown, b: unknown) => JSON.stringify(a) !== JSON.stringify(b);
  for (const [key] of areaFields) {
    if (base.area[key] === draft.area[key]) continue;
    if (key === 'construction_basis_area_m2') Object.assign(plan, { [key]: value(draft.area[key]) });
    else areas[key] = value(draft.area[key]);
  }
  if (base.bcrMode !== draft.bcrMode || base.bcr !== draft.bcr) {
    if (draft.bcrMode === 'ratio' && !draft.bcr) throw Error('건폐율 가정을 입력하세요.');
    areas.assumed_bcr_percent = draft.bcrMode === 'ratio' ? value(draft.bcr) : null;
    areas.building_footprint_m2 = draft.bcrMode === 'area' ? value(draft.bcr) : null;
  }
  const farChanged = base.farMode !== draft.farMode || base.far !== draft.far;
  if (draft.farMode === 'ratio' && !areas.legal_site_area_m2) throw Error('용적률 계산에는 대지면적 가정이 필요합니다.');
  if (farChanged) {
    if (draft.farMode !== 'components' && !draft.far) throw Error('용적률 가정 또는 산정 연면적을 입력하세요.');
    areas.assumed_far_percent = draft.farMode === 'ratio' ? value(draft.far) : null;
    areas.assumed_far_gfa_m2 = draft.farMode === 'area' ? value(draft.far) : null;
  }
  const productChanged = changed(base.products, draft.products);
  if (farChanged || productChanged || base.partition !== draft.partition ||
      (draft.farMode === 'ratio' && base.area.legal_site_area_m2 !== draft.area.legal_site_area_m2) ||
      areaFields.slice(1, 6).some(([key]) => base.area[key] !== draft.area[key])) {
    areas.observed_total_gfa_m2 = null;
  }
  plan.areas = areas;
  if (base.partition !== draft.partition) plan.area_partition = draft.partition;
  if (base.basis !== draft.basis) plan.construction_basis = draft.basis || null;
  if (base.scopeType !== draft.scopeType) plan.project_scope_type = draft.scopeType || null;
  if (base.aboveFloors !== draft.aboveFloors) {
    if (!draft.aboveFloors) plan.max_above_ground_floors = null;
    else {
      const parsed = count(draft.aboveFloors);
      if (parsed < 1) throw Error('최고 지상층수는 1 이상의 정수로 입력하세요.');
      plan.max_above_ground_floors = parsed;
    }
  }
  if (base.belowFloors !== draft.belowFloors) {
    plan.max_underground_floors = draft.belowFloors ? count(draft.belowFloors) : null;
  }
  const previous = (request.plan.products as Product[] | null) ?? [];
  let prices = request.scenario.price_rows as Price[] | null;
  if (productChanged) {
    const ids = new Set<string>();
    plan.products = draft.products.map(row => {
      const id = row.id.trim();
      if (!id || ids.has(id)) throw Error('빈 이름이나 중복 주택형을 수정하세요.');
      ids.add(id);
      const old = previous.find(item => item.type_id === id);
      const initial = base.products.find(item => item.id === id);
      if (initial && !changed(initial, row)) return old!;
      const areaChanged = !initial || productFields.slice(1).some(key => initial[key] !== row[key]);
      return { ...old, type_id: id, permit_type_id: old?.permit_type_id ?? id, allocation: 'general_sale', units: count(row.units),
        ...(areaChanged ? { private_m2: value(row.private_m2), common_m2: value(row.common_m2),
          other_common_m2: value(row.other_common_m2), supply_m2: null, contract_m2: null, derive_areas: true } : {}) };
    });
    prices = (plan.products as Product[]).flatMap((row, index) => {
      const old = previous.find(item => item.type_id === row.type_id);
      const matching = (prices ?? []).filter(price => price.type_id === row.type_id);
      if (old && old.units === row.units && productFields.slice(1).every(key => old[key] === row[key]) && matching.length) return matching;
      if (row.units === 0 || row.units == null) return [];
      if (old && matching.length > 1) {
        // 복수 층 행은 하나로 합치지 않는다. 바뀐 값만 미확정(null)으로 두고 층·행 ID는 유지한다(0이나 임의 배분 금지).
        const unitsChanged = old.units !== row.units;
        const areaChanged = !productFields.slice(1).every(key => old[key] === row[key]);
        return matching.map(price => ({ ...price, units: unitsChanged ? null : price.units,
          price_krw: areaChanged ? null : price.price_krw }));
      }
      const reusable = matching.length === 1 && old && productFields.slice(1).every(key => old[key] === row[key]);
      const rowId = newPriceRowId(index, new Set((prices ?? []).map(price => price.row_id)));
      return [{ row_id: reusable ? matching[0].row_id : rowId, type_id: String(row.type_id), units: Number(row.units),
        price_krw: reusable ? matching[0].price_krw : null, floor: reusable ? matching[0].floor : '미지정' }];
    });
  }
  if (productChanged || base.member !== draft.member || base.rental !== draft.rental) {
    const products = plan.products as Product[] | null;
    // 주택형 세대수가 하나라도 미확정이면, 주택형 구성(이름·세대수)이 바뀐 경우 이전 합계를 확정값처럼 남기지 않는다(미확정=null).
    // 면적만 바꾸거나 조합원·임대만 바꾼 경우는 세대수 구성이 그대로이므로 출처의 독립 총계를 그대로 둔다.
    const unitsOf = (rows: Array<{ id: string; units: string }>) => JSON.stringify(rows.map(row => [row.id.trim(), row.units]).sort());
    const quantityChanged = unitsOf(base.products) !== unitsOf(draft.products);
    const sale = products && products.every(row => typeof row.units === 'number')
      ? products.reduce((sum, row) => sum + Number(row.units), 0)
      : quantityChanged ? null : (request.plan.allocations as Product | null)?.general_sale ?? null;
    const member = draft.member === '' ? null : count(draft.member);
    const rental = draft.rental === '' ? null : count(draft.rental);
    plan.allocations = { general_sale: sale, member_including_reserved: member, rental };
    plan.total_units = typeof sale === 'number' && member !== null && rental !== null ? sale + member + rental : null;
    if (typeof plan.total_units === 'number' && !Number.isSafeInteger(plan.total_units)) throw Error('총 세대수가 지원 범위를 초과했습니다.');
  }
  let budget = request.budget;
  if (changed(request.scenario.price_rows, prices)) {
    const evidence = budget.base_evidence as Record<string, Product>;
    budget = { ...budget, base_evidence: { ...evidence, general_sale: {
      ...evidence.general_sale, status: 'assumed', note: '수정안의 주택형별 세대수와 분양 단가를 적용했습니다.',
    } } };
  }
  return { ...request, plan, budget, scenario: { ...request.scenario, price_rows: prices } };
}
