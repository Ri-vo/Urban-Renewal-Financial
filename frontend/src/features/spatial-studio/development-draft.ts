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

export type GfaCalculationMethod = 'direct' | 'far' | 'components';
export type ProductsMode = 'null' | 'empty' | 'list';

export type ProductDraft = {
  id: string;
  sourceTypeId?: string;
  units: string;
  private_m2: string;
  common_m2: string;
  other_common_m2: string;
};

export const blankProduct: ProductDraft = {
  id: '',
  sourceTypeId: '',
  units: '',
  private_m2: '',
  common_m2: '',
  other_common_m2: '',
};

const value = (text: string) => {
  if (!text) return null;
  if (!/^\d{1,24}(?:\.\d{1,8})?$/.test(text) || text.replace('.', '').length > 24) {
    throw Error('면적과 비율은 0 이상의 숫자로 입력하세요. 소수점은 최대 8자리입니다.');
  }
  return text;
};

const count = (text: string) => {
  if (!/^\d+$/.test(text) || !Number.isSafeInteger(Number(text))) {
    throw Error('세대수는 0 이상의 정수로 입력하세요.');
  }
  return Number(text);
};

export function developmentDraft(request: ReviewRequest) {
  const plan = request.plan;
  const areas = plan.areas as Product;
  const allocation = plan.allocations as Product | null;
  const products = (plan.products as Product[] | null) ?? [];
  const refs = (plan.evidence_ids as string[]) ?? [];
  const observedGfa = input(areas.observed_total_gfa_m2);
  const assumedGfa = input(areas.assumed_total_gfa_m2);
  const farMode = areas.assumed_far_percent != null ? 'ratio' : areas.assumed_far_gfa_m2 != null ? 'area' : 'components';
  const gfaMode: GfaCalculationMethod =
    farMode !== 'components'
      ? 'far'
      : plan.area_partition === 'synthetic_assumed' ||
          (plan.area_partition === 'documented_partition' && !observedGfa && !assumedGfa)
        ? 'components'
        : 'direct';

  const area = Object.fromEntries(
    areaFields.map(([key]) => [
      key,
      key === 'assumed_total_gfa_m2'
        ? (assumedGfa || observedGfa)
        : input(key === 'construction_basis_area_m2' ? plan[key] : areas[key]),
    ]),
  ) as Record<typeof areaFields[number][0], string>;

  return {
    references: {
      parcel: refs.filter(id => /^(parcel-area|parcel-intersection|reference-boundary-area)\|/.test(id)),
      footprint: refs.filter(id => id.startsWith('planning-footprint|')),
      gfa: refs.filter(id => id.startsWith('planning-gfa|')),
      regionalFar: [] as string[],
    },
    area,
    gfaMode,
    bcrMode: areas.assumed_bcr_percent != null || areas.building_footprint_m2 == null ? 'ratio' : 'area',
    bcr: input(areas.assumed_bcr_percent ?? areas.building_footprint_m2),
    farMode,
    far: input(areas.assumed_far_percent ?? areas.assumed_far_gfa_m2),
    basis: input(plan.construction_basis),
    partition: input(plan.area_partition),
    scopeType: input(plan.project_scope_type),
    aboveFloors: input(plan.max_above_ground_floors),
    belowFloors: input(plan.max_underground_floors),
    productsMode: (plan.products === null ? 'null' : products.length === 0 ? 'empty' : 'list') as ProductsMode,
    generalSale: products.length === 0 ? input(allocation?.general_sale) : '',
    member: input(allocation?.member_including_reserved),
    rental: input(allocation?.rental),
    products: products.map(
      row =>
        ({
          id: input(row.type_id),
          sourceTypeId: input(row.type_id),
          ...Object.fromEntries(productFields.map(key => [key, input(row[key])])),
        }) as ProductDraft,
    ),
  };
}

export type DevelopmentDraft = ReturnType<typeof developmentDraft>;

// Lower-bound planning assumption for manual FAR review only. Preserve unknown
// components as null; use exact scaled integers and round upward only at the
// input contract's eighth decimal place, so C1's conservation check still holds.
export function farSubtotalAssumption(draft: DevelopmentDraft): string | null {
  if (draft.gfaMode !== 'far' || !['ratio', 'area'].includes(draft.farMode) ||
      (draft.area.above_grade_excluded_m2 !== '' && draft.area.below_grade_gfa_m2 !== '')) return null;
  const scale = 100000000n;
  const scaled = (raw: string): bigint | null => {
    if (!/^\d{1,24}(?:\.\d{1,8})?$/.test(raw) || raw.replace('.', '').length > 24) return null;
    const [whole, fraction = ''] = raw.split('.');
    return BigInt(whole) * scale + BigInt(fraction.padEnd(8, '0'));
  };
  const far = scaled(draft.far);
  const excluded = draft.area.above_grade_excluded_m2 === '' ? 0n : scaled(draft.area.above_grade_excluded_m2);
  const below = draft.area.below_grade_gfa_m2 === '' ? 0n : scaled(draft.area.below_grade_gfa_m2);
  if (far === null || far <= 0n || excluded === null || below === null) return null;
  let counted = far;
  if (draft.farMode === 'ratio') {
    const site = scaled(draft.area.legal_site_area_m2);
    if (site === null || site <= 0n) return null;
    const divisor = scale * 100n;
    counted = (site * far + divisor - 1n) / divisor;
  }
  const sum = counted + excluded + below;
  const fraction = String(sum % scale).padStart(8, '0').replace(/0+$/, '');
  const result = String(sum / scale) + (fraction ? '.' + fraction : '');
  return result.replace('.', '').length <= 24 ? result : null;
}

export function withFarSubtotalAssumption(base: DevelopmentDraft, draft: DevelopmentDraft): DevelopmentDraft {
  const subtotal = farSubtotalAssumption(draft);
  if (subtotal === null) return draft;
  const unchanged = base.gfaMode === draft.gfaMode && base.farMode === draft.farMode &&
    base.far === draft.far &&
    (draft.farMode !== 'ratio' || base.area.legal_site_area_m2 === draft.area.legal_site_area_m2) &&
    base.area.above_grade_excluded_m2 === draft.area.above_grade_excluded_m2 &&
    base.area.below_grade_gfa_m2 === draft.area.below_grade_gfa_m2;
  // Do not replace an independently supplied total merely by reopening a plan.
  if (unchanged && base.area.assumed_total_gfa_m2 !== '') return draft;
  return { ...draft, area: { ...draft.area, assumed_total_gfa_m2: subtotal } };
}

// A previously derived total is not independent evidence after its components change.
export function hasIndependentTotal(request: ReviewRequest, provenanceKind?: string): boolean {
  const plan = request.plan;
  if (typeof plan.total_units !== 'number') return false;
  if (provenanceKind === 'official' || provenanceKind === 'catalog') return true;
  if (provenanceKind === 'derived') return false;
  if (plan.evidence_status !== 'assumed') return true;
  const allocation = (plan.allocations ?? {}) as Product;
  const values = [allocation.general_sale, allocation.member_including_reserved, allocation.rental];
  // Legacy assumed totals have no explicit derivation marker. Treat a complete
  // matching allocation without independent source evidence as derived.
  return !(values.every(v => typeof v === 'number') &&
    values.reduce<number>((sum, v) => sum + Number(v), 0) === plan.total_units);
}

export function developmentRequest(request: ReviewRequest, base: DevelopmentDraft, draft: DevelopmentDraft,
  preserveTotal = hasIndependentTotal(request)): ReviewRequest {
  const plan: ReviewRequest['plan'] = { ...request.plan, evidence_status: 'assumed' };
  plan.evidence_ids = [
    ...((request.plan.evidence_ids as string[]) ?? []).filter(
      id => !/^(parcel-area|parcel-intersection|reference-boundary-area|planning-footprint|planning-gfa)\|/.test(id) && !base.references.regionalFar.includes(id),
    ),
    ...draft.references.parcel,
    ...draft.references.footprint,
    ...(draft.gfaMode === 'direct' ? draft.references.gfa : []),
    ...(draft.gfaMode === 'far' && draft.farMode === 'ratio' ? draft.references.regionalFar : []),
  ];
  const planningEditions = new Set(
    [...draft.references.footprint, ...(draft.gfaMode === 'direct' ? draft.references.gfa : [])].map(id => id.split('|').slice(1, 3).join('|')),
  );
  if (planningEditions.size > 1) throw Error('서로 다른 인가 판본의 건축면적과 총연면적을 함께 적용할 수 없습니다.');

  const areas = { ...(plan.areas as Product) };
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

  const gfaModeChanged = base.gfaMode !== draft.gfaMode;
  const farChanged = base.farMode !== draft.farMode || base.far !== draft.far;
  const totalGfaEdited = base.area.assumed_total_gfa_m2 !== draft.area.assumed_total_gfa_m2;
  const componentAreaChanged =
    areaFields.slice(1, 5).some(([key]) => base.area[key] !== draft.area[key]);

  const previous = (request.plan.products as Product[] | null) ?? [];
  const normalizeProduct = (row: ProductDraft) => ({
    id: row.id.trim(),
    sourceTypeId: row.sourceTypeId ?? '',
    units: row.units,
    private_m2: row.private_m2,
    common_m2: row.common_m2,
    other_common_m2: row.other_common_m2,
  });
  const productChanged = changed(base.products.map(normalizeProduct), draft.products.map(normalizeProduct));
  const productAreaEdited =
    base.products.length !== draft.products.length ||
    draft.products.some(row => {
      const initial = row.sourceTypeId
        ? base.products.find(item => item.sourceTypeId === row.sourceTypeId || item.id === row.sourceTypeId)
        : base.products.find(item => item.id === row.id.trim());
      if (!initial) return true;
      return productFields.some(key => initial[key] !== row[key]);
    });

  // Resolve GFA calculation method explicitly without leaving inactive-mode values active.
  const clearSyntheticFarComponents = () => {
    if (base.partition === 'synthetic_assumed' || componentAreaChanged) {
      areas.other_residential_far_m2 = null;
      areas.commercial_far_m2 = null;
    }
  };
  const numOrZero = (v: unknown) => (v == null ? 0 : Number(v) || 0);
  const ensureDirectConservation = (directGfa: number | null) => {
    plan.area_partition = 'unknown';
    if (directGfa === null) return;
    const excl = areas.above_grade_excluded_m2 != null ? Number(areas.above_grade_excluded_m2) : null;
    const below = areas.below_grade_gfa_m2 != null ? Number(areas.below_grade_gfa_m2) : null;
    const obsFar = areas.observed_far_gfa_m2 != null ? Number(areas.observed_far_gfa_m2) : null;
    if (obsFar !== null) {
      const exactTotal = excl !== null && below !== null ? obsFar + excl + below : null;
      if (obsFar > directGfa || (exactTotal !== null && exactTotal !== directGfa)) {
        areas.observed_far_gfa_m2 = null;
      }
    }
    if (numOrZero(excl) + numOrZero(below) > directGfa) {
      areas.above_grade_excluded_m2 = null;
      areas.below_grade_gfa_m2 = null;
    }
  };

  if (gfaModeChanged) {
    if (draft.gfaMode === 'direct') {
      areas.above_grade_excluded_m2 = null;
      areas.below_grade_gfa_m2 = null;
      areas.assumed_far_percent = null;
      areas.assumed_far_gfa_m2 = null;
      areas.observed_far_gfa_m2 = null;
      clearSyntheticFarComponents();
      if (draft.area.assumed_total_gfa_m2 !== '') {
        areas.assumed_total_gfa_m2 = value(draft.area.assumed_total_gfa_m2);
        areas.observed_total_gfa_m2 = null;
      } else {
        areas.assumed_total_gfa_m2 = null;
        areas.observed_total_gfa_m2 = null;
      }
      ensureDirectConservation(areas.assumed_total_gfa_m2 != null ? Number(areas.assumed_total_gfa_m2) : null);
    } else if (draft.gfaMode === 'far') {
      const activeFarMode = draft.farMode === 'components' ? 'ratio' : draft.farMode;
      if (activeFarMode === 'ratio' && !(Number(areas.legal_site_area_m2) > 0)) {
        throw Error('용적률 계산에는 대지면적 가정이 필요합니다.');
      }
      if (!draft.far) throw Error('용적률 가정 또는 산정 연면적을 입력하세요.');
      areas.observed_total_gfa_m2 = null;
      areas.assumed_total_gfa_m2 = null;
      areas.observed_far_gfa_m2 = null;
      areas.assumed_far_percent = activeFarMode === 'ratio' ? value(draft.far) : null;
      areas.assumed_far_gfa_m2 = activeFarMode === 'area' ? value(draft.far) : null;
      plan.area_partition = 'unknown';
      clearSyntheticFarComponents();
    } else {
      // components mode
      areas.observed_total_gfa_m2 = null;
      areas.assumed_total_gfa_m2 = null;
      areas.assumed_far_percent = null;
      areas.assumed_far_gfa_m2 = null;
      areas.observed_far_gfa_m2 = null;
      plan.area_partition =
        base.partition === 'documented_partition' && !componentAreaChanged && !productAreaEdited
          ? 'documented_partition'
          : 'synthetic_assumed';
    }
  } else {
    if (draft.farMode === 'ratio' && !(Number(areas.legal_site_area_m2) > 0)) {
      throw Error('용적률 계산에는 대지면적 가정이 필요합니다.');
    }
    if (farChanged) {
      if (draft.farMode !== 'components' && !draft.far) throw Error('용적률 가정 또는 산정 연면적을 입력하세요.');
      areas.assumed_far_percent = draft.farMode === 'ratio' ? value(draft.far) : null;
      areas.assumed_far_gfa_m2 = draft.farMode === 'area' ? value(draft.far) : null;
      if (draft.farMode !== 'components') {
        areas.observed_far_gfa_m2 = null;
      }
    }
    if (base.partition !== draft.partition) {
      plan.area_partition = draft.partition;
    }
    if (totalGfaEdited) {
      areas.observed_total_gfa_m2 = null;
      areas.assumed_total_gfa_m2 = value(draft.area.assumed_total_gfa_m2);
      if (draft.gfaMode === 'direct') {
        ensureDirectConservation(areas.assumed_total_gfa_m2 != null ? Number(areas.assumed_total_gfa_m2) : null);
      }
    }
    const physicalScaleInvalidatesObservedGfa =
      farChanged ||
      base.partition !== draft.partition ||
      (draft.farMode === 'ratio' && base.area.legal_site_area_m2 !== draft.area.legal_site_area_m2) ||
      (draft.gfaMode !== 'direct' && componentAreaChanged) ||
      // A fixed FAR is independent of the housing mix; only component-derived area depends on it.
      (draft.gfaMode === 'components' && productAreaEdited) ||
      (draft.gfaMode === 'direct' && draft.partition === 'synthetic_assumed' && (componentAreaChanged || productAreaEdited));
    if (physicalScaleInvalidatesObservedGfa) {
      areas.observed_total_gfa_m2 = null;
      if (draft.gfaMode !== 'direct' || draft.farMode !== 'components') {
        areas.assumed_total_gfa_m2 = null;
      }
    }
  }

  // Only the manual editor supplies this explicit lower-bound total; AX and
  // other callers retain their existing unknown-area policy.
  const subtotal = farSubtotalAssumption(draft);
  if (subtotal !== null && draft.area.assumed_total_gfa_m2 === subtotal &&
      areas.observed_total_gfa_m2 == null) {
    areas.assumed_total_gfa_m2 = subtotal;
  }
  plan.areas = areas;

  if (base.basis !== draft.basis) {
    plan.construction_basis = draft.basis || null;
  }
  if (plan.construction_basis !== 'explicit') {
    plan.construction_basis_area_m2 = null;
  }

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

  let prices = request.scenario.price_rows as Price[] | null;
  let priceImpactChanged = false;
  const resolvedEmptyProductsMode: ProductsMode =
    draft.products.length > 0
      ? 'list'
      : draft.productsMode === 'empty' || draft.generalSale.trim() === '0'
        ? 'empty'
        : 'null';

  if (productChanged || (draft.products.length === 0 && base.productsMode !== resolvedEmptyProductsMode)) {
    if (draft.products.length === 0) {
      if (resolvedEmptyProductsMode === 'empty') {
        plan.products = [];
        prices = [];
      } else {
        plan.products = null;
        prices = null;
      }
      priceImpactChanged = true;
    } else {
      const ids = new Set<string>();
      const rowMatched = draft.products.map(row => {
        const id = row.id.trim();
        if (!id || ids.has(id)) throw Error('빈 이름이나 중복 주택형을 수정하세요.');
        ids.add(id);
        const lookupId = row.sourceTypeId || id;
        const old = previous.find(item => item.type_id === lookupId) ?? previous.find(item => item.type_id === id);
        const initial =
          base.products.find(item => (row.sourceTypeId ? item.sourceTypeId === row.sourceTypeId : item.id === id)) ??
          base.products.find(item => item.id === id);
        return { row, id, old, initial };
      });

      plan.products = rowMatched.map(({ row, id, old, initial }) => {
        const exactUnchanged =
          initial &&
          initial.id.trim() === id &&
          productFields.every(key => initial[key] === row[key]);
        if (exactUnchanged && old) return old;

        const areaChanged = !initial || productFields.slice(1).some(key => initial[key] !== row[key]);
        const unitsChanged = !initial || initial.units !== row.units;
        if (!areaChanged && !unitsChanged && old) {
          // Display-name-only modification: preserve permit_type_id and all observed/derived areas.
          return { ...old, type_id: id };
        }
        const nextUnits =
          !unitsChanged && old && row.units === '' && old.units === null ? null : count(row.units);
        return {
          ...old,
          type_id: id,
          permit_type_id: old?.permit_type_id ?? id,
          allocation: 'general_sale',
          units: nextUnits,
          ...(areaChanged
            ? {
                private_m2: value(row.private_m2),
                common_m2: value(row.common_m2),
                other_common_m2: value(row.other_common_m2),
                supply_m2: null,
                contract_m2: null,
                derive_areas: true,
              }
            : {}),
        };
      });

      const occupiedPriceIds = new Set((prices ?? []).map(price => price.row_id));
      prices = rowMatched.flatMap(({ row, id, old, initial }, index) => {
        const previousTypeId = old ? String(old.type_id) : id;
        const matching = (prices ?? []).filter(price => price.type_id === previousTypeId);
        const areaChanged = !initial || productFields.slice(1).some(key => initial[key] !== row[key]);
        const unitsChanged = !initial || initial.units !== row.units;
        if (areaChanged || unitsChanged) priceImpactChanged = true;

        const nextUnits =
          !unitsChanged && old && row.units === '' && old.units === null ? null : count(row.units);
        if (nextUnits === 0 || nextUnits === null) return [];

        if (old && !areaChanged && !unitsChanged && matching.length > 0) {
          return matching.map(price => ({ ...price, type_id: id }));
        }
        if (old && matching.length > 1) {
          return matching.map(price => ({
            ...price,
            type_id: id,
            units: unitsChanged ? null : price.units,
            price_krw: areaChanged ? null : price.price_krw,
          }));
        }
        if (old && matching.length === 1) {
          return [{
            row_id: matching[0].row_id,
            type_id: id,
            units: nextUnits,
            price_krw: areaChanged ? null : matching[0].price_krw,
            floor: matching[0].floor,
          }];
        }
        const rowId = newPriceRowId(index, occupiedPriceIds);
        occupiedPriceIds.add(rowId);
        return [{ row_id: rowId, type_id: id, units: nextUnits, price_krw: null, floor: '미지정' }];
      });
      if (rowMatched.length !== previous.length) {
        priceImpactChanged = true;
      }
    }
  }

  const unitsOf = (rows: ProductDraft[]) =>
    JSON.stringify(rows.map(row => [row.sourceTypeId || row.id.trim(), row.units]).sort());
  const quantityChanged =
    unitsOf(base.products) !== unitsOf(draft.products) ||
    (draft.products.length === 0 && base.productsMode !== resolvedEmptyProductsMode);
  const householdQuantityChanged =
    quantityChanged ||
    base.generalSale !== draft.generalSale ||
    base.member !== draft.member ||
    base.rental !== draft.rental;

  if (householdQuantityChanged) {
    const products = plan.products as Product[] | null;
    const prevGeneralSale = (request.plan.allocations as Product | null)?.general_sale ?? null;
    const sale =
      products && products.length > 0
        ? products.every(row => typeof row.units === 'number')
          ? products.reduce((sum, row) => sum + Number(row.units), 0)
          : quantityChanged
            ? null
            : prevGeneralSale
        : resolvedEmptyProductsMode === 'empty'
          ? 0
          : draft.generalSale !== base.generalSale
            ? draft.generalSale === ''
              ? null
              : count(draft.generalSale)
            : prevGeneralSale;
    const member = draft.member === '' ? null : count(draft.member);
    const rental = draft.rental === '' ? null : count(draft.rental);
    plan.allocations = { general_sale: sale, member_including_reserved: member, rental };
    if (typeof sale === 'number' && member !== null && rental !== null) {
      plan.total_units = sale + member + rental;
      if (!Number.isSafeInteger(plan.total_units)) {
        throw Error('총 세대수가 지원 범위를 초과했습니다.');
      }
    } else {
      // Retain only an independent plan total while allocation is incomplete.
      if (!preserveTotal) plan.total_units = null;
      const known = [sale, member, rental].reduce<number>((sum, v) => sum + (typeof v === 'number' ? v : 0), 0);
      if (typeof plan.total_units === 'number' && known > plan.total_units) {
        throw Error('입력한 세대수 합계가 기존 전체 세대수를 초과합니다.');
      }
    }
    if (base.member !== draft.member) {
      plan.evidence_ids = (plan.evidence_ids as string[]).filter(id =>
        !id.startsWith('regional-existing-households:') && !id.startsWith('regional-planned-member:'));
    }
    if (base.rental !== draft.rental) {
      plan.evidence_ids = (plan.evidence_ids as string[]).filter(id => !id.startsWith('regional-planned-rental:'));
    }
  }

  let budget = request.budget;
  if (changed(request.scenario.price_rows, prices) && priceImpactChanged) {
    const evidence = budget.base_evidence as Record<string, Product>;
    budget = {
      ...budget,
      base_evidence: {
        ...evidence,
        general_sale: {
          ...evidence.general_sale,
          status: 'assumed',
          note: '수정안의 주택형별 세대수와 분양 단가를 적용했습니다.',
        },
      },
    };
  }
  return { ...request, plan, budget, scenario: { ...request.scenario, price_rows: prices } };
}
