import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { LatestRequest } from '../src/api';
import type { Session, ReviewRequest } from '../src/contracts';
import { editorSource, retainEditorSessions, releaseCleanEditorSessions, applyStageChanges, pendingForStage, type EditorDirty, type EditorSessions } from '../src/features/finance/stage-inputs';
import {
  SpatialAnalysisPanel,
  useSpatialSummary,
  type ParcelAreaReference,
  type SpatialSummary,
} from '../src/features/spatial-studio/SpatialAnalysisPanel';
import {
  developmentDraft,
  developmentRequest,
  farSubtotalAssumption,
  withFarSubtotalAssumption,
} from '../src/features/spatial-studio/development-draft';
import { resolveFieldProvenance } from '../src/features/spatial-studio/plan-provenance';

type Load = (url: string, context: unknown, next: (url: string, context: unknown) => unknown) => unknown;
const cssLoader = `export function load(url, context, next) {
  if (url.endsWith('.css')) return { format: 'module', source: '', shortCircuit: true };
  return next(url, context);
}`;
if (typeof (nodeModule as unknown as { registerHooks?: unknown }).registerHooks === 'function') {
  (nodeModule as unknown as { registerHooks(hooks: { load: Load }): void }).registerHooks({
    load: (url, context, next) =>
      url.endsWith('.css') ? { format: 'module', source: '', shortCircuit: true } : next(url, context),
  });
} else if (typeof nodeModule.register === 'function') {
  nodeModule.register('data:text/javascript,' + encodeURIComponent(cssLoader));
}
if (!('self' in globalThis)) Object.assign(globalThis, { self: globalThis });

const { SpatialStudio } = await import('../src/features/spatial-studio/SpatialStudio');

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

test('server-generated housing mix displays as expected without a pending edit', async () => {
  const session = makeSession();
  const { plan, scenario } = session.view.request;
  plan.evidence_ids = ['housing-mix|expected|ax_expected_report_v1||standard_housing_mix_59_84|2026-12-01'];
  plan.total_units = 1564;
  plan.allocations = { general_sale: 300, member_including_reserved: null, rental: null };
  plan.products = [
    { type_id: '59', units: 180, private_m2: '59', supply_m2: '82' },
    { type_id: '84', units: 120, private_m2: '84', supply_m2: '110' },
  ];
  scenario.price_rows = [
    { row_id: 'studio-0', type_id: '59', floor: '미지정', units: 180, price_krw: 837800000 },
    { row_id: 'studio-1', type_id: '84', floor: '미지정', units: 120, price_krw: 1108800000 },
  ];
  let dirty: boolean | undefined;
  let renderer!: ReactTestRenderer;
  await act(async () => {
    renderer = create(<SpatialStudio session={session} baseline={null} locked={false} applying={false}
      financeDraftDirty={false} onDirtyChange={value => { dirty = value; }}
      onApplyRequest={async () => { assert.fail('expected initialization does not apply a draft'); }}
      onUndo={() => {}} onNavigateFinance={() => {}} />);
  });
  assert.ok(renderer.root.findAllByType('h2').some(h => h.children.join('') === '주택형·세대 구성 (예상)'));
  assert.equal(dirty, false);
  await act(async () => { renderer.unmount(); });
});

function makeSummary(area: number, edition = 'seoul-2026-12', region = '11'): SpatialSummary {
  return {
    parcel_sources: [{ edition, region, reference_date: '2026-12-01' }],
    building_sources: [],
    missing_building_regions: [],
    parcel_count: 1,
    parcel_area_m2: area,
    missing_pnus: [],
    duplicate_geometry_pnus: [],
    building_state: 'partial',
    mapped_building_count: 3,
    geometry_footprint_m2: 420,
    building_use_distribution: [{ category: 'multifamily', count: 3 }],
  };
}

function makeSession(overrides?: {
  siteArea?: string | null;
  totalGfa?: string | null;
  officialSiteArea?: boolean;
  regional?: boolean;
}): Session {
  const siteArea = overrides?.siteArea ?? null;
  const totalGfa = overrides?.totalGfa ?? null;
  const officialSiteArea = overrides?.officialSiteArea ?? false;
  return {
    session_id: 'sess-regression-1',
    event_version: 1,
    view: {
      contract_version: 'x1-1',
      revision: 1,
      request_sequence: 1,
      mode: 'recorded',
      source_state: 'ready',
      snapshot_id: 'snap-1',
      freshness: { retrieval: 'current', reference: 'unverified' },
      mapping: {
        site_id: 'site-1',
        site_version: 'v1',
        snapshot_id: 'snap-1',
        plan_site_id: 'site-1',
        basis: 'catalog',
      },
      request: {
        contract_version: 'dev1-1',
        model_version: 'dev1-model-1',
        plan: {
          site_id: 'site-1',
          plan_id: 'plan-1',
          version: 1,
          source_version: 'catalog-only',
          evidence_status: officialSiteArea ? 'observed' : 'assumed',
          evidence_ids: officialSiteArea ? ['doc-site-v1'] : [],
          area_unit: 'm2',
          area_partition: 'unknown',
          construction_basis: 'total_gfa_m2',
          construction_basis_area_m2: null,
          total_units: null,
          allocations: { general_sale: null, member_including_reserved: null, rental: null },
          products: null,
          areas: {
            legal_site_area_m2: siteArea,
            building_footprint_m2: null,
            assumed_bcr_percent: null,
            assumed_far_percent: null,
            assumed_far_gfa_m2: null,
            observed_far_gfa_m2: null,
            other_residential_far_m2: null,
            commercial_far_m2: null,
            above_grade_excluded_m2: null,
            below_grade_gfa_m2: null,
            observed_total_gfa_m2: totalGfa,
            assumed_total_gfa_m2: null,
          },
        },
        scenario: {
          site_id: 'site-1',
          plan_id: 'plan-1',
          plan_version: 1,
          scenario_id: 'scen-1',
          version: 1,
          price_rows: null,
          construction_rate_krw_m2: null,
          periods: [],
        },
        budget: {
          base_evidence: {
            general_sale: { status: 'unknown', source_ref: 'catalog-only', note: '' },
            construction: { status: 'unknown', source_ref: 'catalog-only', note: '' },
          },
        },
        finance: {},
      },
      source: {
        mode: 'recorded',
        state: 'ready',
        source_version: 'v1',
        snapshot_id: 'snap-1',
        usage_rights: 'open',
        freshness: { retrieval: 'current', reference_date: '2026-12-01', stale: false },
        records: [],
        project_review: {
          catalog_id: 'cat-1',
          key: 'project-1',
          status: 'catalog_only',
          spatial: officialSiteArea
            ? [
                {
                  field: 'site_area_m2',
                  label: '대지면적',
                  value: String(siteArea),
                  unit: 'm2',
                  status: 'observed',
                  version: 'doc-site-v1',
                  applied: true,
                },
              ]
            : [],
          finance: [],
          observations: [],
          ...(overrides?.regional
            ? {
                regional_evidence: {
                  catalog_id: 'cat-1',
                  source: { source_url: 'https://example.test/regional' },
                  address: { location: { location: { pnu: '1111010100100010000' } } },
                  assumptions: {},
                },
              }
            : {}),
        },
      },
      result: null,
      quantity_result: null,
      calculation_state: 'stale',
      calculation_status: 'not_calculated',
      can_undo: false,
      screening_input: null,
      screening_mapping: null,
      rule_id: null,
    },
  } as unknown as Session;
}

test('C1: useSpatialSummary retrieves spatial summary without opening modal, deduplicates, rejects stale responses, and clears on project switch', async () => {
  const oldFetch = globalThis.fetch;
  const calls: string[] = [];
  const resolvers: Array<(res: Response) => void> = [];
  globalThis.fetch = (async (_input, init) => {
    const body = JSON.parse(String(init?.body ?? '{}')) as { pnus?: string[] };
    calls.push((body.pnus ?? []).join(','));
    return await new Promise<Response>(resolve => {
      resolvers.push(resolve);
    });
  }) as typeof fetch;

  let latest: ReturnType<typeof useSpatialSummary> | undefined;
  function Harness({ selection, enabled, modalOpen }: { selection: string; enabled: boolean; modalOpen: boolean }) {
    const hook = useSpatialSummary(selection, enabled);
    latest = hook;
    return modalOpen ? (
      <SpatialAnalysisPanel
        selection={selection}
        state={hook}
      />
    ) : null;
  }

  let renderer!: ReactTestRenderer;
  const selA = '1111010100100010000,1111010100100020000';
  const selB = '1111010100100030000';
  try {
    // 1. Navigating to Spatial (enabled=true) with modal closed fetches once automatically.
    await act(async () => {
      renderer = create(<Harness selection={selA} enabled={true} modalOpen={false} />);
    });
    assert.deepEqual(calls, [selA]);

    // 2. Switching to selB BEFORE selA resolves: delayed selA response must NOT overwrite selB.
    await act(async () => {
      renderer.update(<Harness selection={selB} enabled={true} modalOpen={false} />);
    });
    assert.deepEqual(calls, [selA, selB]);

    // Resolve selB first, then resolve stale selA later.
    await act(async () => {
      resolvers[1](new Response(JSON.stringify(makeSummary(4500))));
      await Promise.resolve();
    });
    assert.equal(latest?.area?.area, 4500);
    assert.deepEqual(latest?.area?.evidenceIds, ['parcel-area|seoul-2026-12|1111010100100030000']);

    await act(async () => {
      resolvers[0](new Response(JSON.stringify(makeSummary(1200))));
      await Promise.resolve();
    });
    // Still selB's 4500, not overwritten by stale selA!
    assert.equal(latest?.area?.area, 4500);

    // 3. Opening and closing modal + unrelated rerenders + enabled toggle do NOT trigger duplicate fetches or clear evidence.
    await act(async () => {
      renderer.update(<Harness selection={selB} enabled={true} modalOpen={true} />);
    });
    assert.match(JSON.stringify(renderer.toJSON()), /4,500/);
    assert.equal(calls.length, 2);

    await act(async () => {
      renderer.update(<Harness selection={selB} enabled={true} modalOpen={false} />);
    });
    assert.equal(latest?.area?.area, 4500);
    assert.equal(calls.length, 2);

    await act(async () => {
      renderer.update(<Harness selection={selB} enabled={false} modalOpen={false} />);
      renderer.update(<Harness selection={selB} enabled={true} modalOpen={false} />);
    });
    assert.equal(latest?.area?.area, 4500);
    assert.equal(calls.length, 2);

    // 4. Clearing selection (project switch) clears spatial summary and area.
    await act(async () => {
      renderer.update(<Harness selection="" enabled={true} modalOpen={false} />);
    });
    assert.equal(latest?.summary, null);
    assert.equal(latest?.area, undefined);

    await act(async () => {
      renderer.unmount();
    });
  } finally {
    globalThis.fetch = oldFetch;
  }
});

test('C1: unavailable spatial-summary endpoint degrades gracefully without throwing or blocking', async () => {
  const oldFetch = globalThis.fetch;
  globalThis.fetch = (async () => new Response('error', { status: 503 })) as typeof fetch;

  let latest: ReturnType<typeof useSpatialSummary> | undefined;
  function Harness({ selection }: { selection: string }) {
    latest = useSpatialSummary(selection, true);
    return null;
  }

  let renderer!: ReactTestRenderer;
  try {
    await act(async () => {
      renderer = create(<Harness selection="1111010100100010000" />);
      await Promise.resolve();
    });
    assert.equal(latest?.status, 'error');
    assert.equal(latest?.area, undefined);
    assert.equal(latest?.summary, null);
    await act(async () => {
      renderer.unmount();
    });
  } finally {
    globalThis.fetch = oldFetch;
  }
});

test('F1: manual refresh preserves existing valid summary on failure and modal closure during retrieval does not interrupt or leave loading stuck', async () => {
  const oldFetch = globalThis.fetch;
  const resolvers: Array<{ resolve: (res: Response) => void; reject: (err: unknown) => void; signal?: AbortSignal }> = [];
  globalThis.fetch = ((_input, init) =>
    new Promise<Response>((resolve, reject) => {
      resolvers.push({ resolve, reject, signal: init?.signal ?? undefined });
    })) as typeof fetch;

  let latest: ReturnType<typeof useSpatialSummary> | undefined;
  function Harness({ selection, modalOpen }: { selection: string; modalOpen: boolean }) {
    const hook = useSpatialSummary(selection, true);
    latest = hook;
    return modalOpen ? <SpatialAnalysisPanel selection={selection} state={hook} /> : null;
  }

  let renderer!: ReactTestRenderer;
  const selA = '1111010100100010000';
  const selB = '1111010100100020000';
  try {
    // 1. Initial automatic retrieval succeeds.
    await act(async () => {
      renderer = create(<Harness selection={selA} modalOpen={true} />);
    });
    assert.equal(resolvers.length, 1);
    await act(async () => {
      resolvers[0].resolve(new Response(JSON.stringify(makeSummary(2400))));
      await Promise.resolve();
    });
    assert.equal(latest?.status, 'ready');
    assert.equal(latest?.area?.area, 2400);

    // 2. Manual refresh from panel fails (503): valid summary & area are preserved, and status settles to 'error' (never stuck in 'loading').
    const refreshBtn = renderer.root.findByType('button');
    await act(async () => {
      void refreshBtn.props.onClick();
    });
    assert.equal(resolvers.length, 2);
    assert.equal(latest?.status, 'loading');
    assert.equal(latest?.area?.area, 2400);

    await act(async () => {
      resolvers[1].resolve(new Response('unavailable', { status: 503 }));
      await Promise.resolve();
    });
    assert.equal(latest?.status, 'error');
    assert.equal(latest?.area?.area, 2400);
    assert.equal(latest?.summary?.parcel_area_m2, 2400);

    // 3. Trigger manual refresh, then IMMEDIATELY close modal while request is in flight:
    // closing modal must NOT abort or invalidate; response still updates shared state to 'ready'.
    await act(async () => {
      void renderer.root.findByType('button').props.onClick();
    });
    assert.equal(resolvers.length, 3);
    assert.equal(latest?.status, 'loading');

    await act(async () => {
      renderer.update(<Harness selection={selA} modalOpen={false} />);
    });
    assert.equal(resolvers[2].signal?.aborted, false);

    await act(async () => {
      resolvers[2].resolve(new Response(JSON.stringify(makeSummary(2600))));
      await Promise.resolve();
    });
    assert.equal(latest?.status, 'ready');
    assert.equal(latest?.area?.area, 2600);

    // 4. Changing selection immediately invalidates previous evidence and aborts any superseded request.
    await act(async () => {
      renderer.update(<Harness selection={selB} modalOpen={false} />);
    });
    assert.equal(latest?.summary, null);
    assert.equal(latest?.area, undefined);
    assert.equal(resolvers.length, 4);

    await act(async () => {
      renderer.unmount();
    });
  } finally {
    globalThis.fetch = oldFetch;
  }
});

test('F2: LatestRequest invalidation during project transition discards delayed search responses', async () => {
  const req = new LatestRequest();
  let resolveSearch!: (val: string) => void;
  let published: string | undefined;
  let aborted = false;

  const pending = req.run<string>(
    signal =>
      new Promise<string>(resolve => {
        signal.addEventListener('abort', () => {
          aborted = true;
        });
        resolveSearch = resolve;
      }),
    outcome => {
      if ('value' in outcome) published = outcome.value;
    },
  );

  // Project transition invalidates pending search before delayed response arrives.
  req.invalidate();
  assert.equal(aborted, true);

  resolveSearch('1111010100100010000');
  await pending;
  assert.equal(published, undefined);
});

test('C2: SpatialStudio auto-populates empty site area from selectedParcelArea in default FAR mode, preserves parcel provenance, and never overwrites verified or user values', async () => {
  const oldFetch = globalThis.fetch;
  // Stub ProjectSpatialFacts fetch so no real network call is made.
  globalThis.fetch = (async () => new Response(JSON.stringify({}), { status: 404 })) as typeof fetch;

  const parcelRef: ParcelAreaReference = {
    area: 3250.5,
    evidenceIds: ['parcel-area|seoul-2026-12|1111010100100010000'],
  };

  try {
    // Case A: Empty site area in default FAR mode -> auto-populated from selectedParcelArea, and FAR apply succeeds.
    const emptySession = makeSession({ siteArea: null, totalGfa: null, regional: true });
    let dirty = false;
    let appliedRequest: Session['view']['request'] | undefined;
    let renderer!: ReactTestRenderer;
    await act(async () => {
      renderer = create(
        <SpatialStudio
          session={emptySession}
          baseline={null}
          locked={false}
          applying={false}
          financeDraftDirty={false}
          selectedParcelArea={parcelRef}
          onDirtyChange={value => { dirty = value; }}
          onApplyRequest={async req => {
            appliedRequest = req;
          }}
          onUndo={() => {}}
          onNavigateFinance={() => {}}
        />,
      );
    });

    const siteInput = renderer.root.findAllByType('input')[0];
    assert.equal(siteInput.props.value, '3250.5');
    const html = JSON.stringify(renderer.toJSON());
    assert.match(html, /선택 필지 합계 면적/);
    assert.equal(dirty, false);
    await act(async () => { siteInput.props.onChange({ target: { value: '3000' } }); });
    assert.equal(dirty, true);
    await act(async () => { siteInput.props.onChange({ target: { value: '3250.5' } }); });
    assert.equal(dirty, false);
    assert.match(html, /사업지 공식 경계와 별도/);

    // Enter FAR 250% and apply
    const farInput = renderer.root.findAllByType('input').find(node => node.props.placeholder === '예: 250');
    assert.ok(farInput);
    await act(async () => {
      farInput.props.onChange({ target: { value: '250' } });
    });

    const buttonText = (node: { children: Array<unknown> }): string =>
      node.children.map(child => (typeof child === 'string' ? child : child && typeof child === 'object' && 'children' in child ? buttonText(child as { children: Array<unknown> }) : '')).join('');

    const applyButton = renderer.root
      .findAllByType('button')
      .find(btn => buttonText(btn).includes('수정안 적용'));
    assert.ok(applyButton);
    assert.equal(applyButton.props.disabled, false);

    await act(async () => {
      await applyButton.props.onClick();
    });

    assert.ok(appliedRequest);
    const appliedAreas = appliedRequest!.plan.areas as Record<string, unknown>;
    assert.equal(appliedAreas.legal_site_area_m2, '3250.5');
    assert.equal(appliedAreas.assumed_far_percent, '250');
    assert.equal(appliedAreas.assumed_total_gfa_m2, '8126.25');
    assert.deepEqual(appliedRequest!.plan.evidence_ids, ['parcel-area|seoul-2026-12|1111010100100010000']);

    // Provenance distinguishes selected parcel area from official site area.
    const prov = resolveFieldProvenance(appliedRequest!, emptySession.view.source.project_review);
    assert.equal(prov.siteArea.kind, 'assumed');
    assert.equal(prov.siteArea.label, '선택 필지 합계 가정');

    await act(async () => {
      renderer.unmount();
    });

    // Case B: Verified official site area is NOT overwritten automatically, but explicit replacement button is available.
    const verifiedSession = makeSession({ siteArea: '9800', totalGfa: null, officialSiteArea: true });
    await act(async () => {
      renderer = create(
        <SpatialStudio
          session={verifiedSession}
          baseline={null}
          locked={false}
          applying={false}
          financeDraftDirty={false}
          selectedParcelArea={parcelRef}
          onDirtyChange={() => {}}
          onApplyRequest={async () => {}}
          onUndo={() => {}}
          onNavigateFinance={() => {}}
        />,
      );
    });
    const verifiedInput = renderer.root.findAllByType('input')[0];
    assert.equal(verifiedInput.props.value, '9800');
    const verifiedProv = resolveFieldProvenance(verifiedSession.view.request, verifiedSession.view.source.project_review);
    assert.equal(verifiedProv.siteArea.kind, 'official');
    assert.equal(verifiedProv.siteArea.label, '인가 문서 기록');

    // Explicit click replaces with selected parcel area.
    const replaceBtn = renderer.root
      .findAllByType('button')
      .find(btn => buttonText(btn).includes('선택 필지 합계'));
    assert.ok(replaceBtn);
    await act(async () => {
      replaceBtn.props.onClick();
    });
    assert.equal(renderer.root.findAllByType('input')[0].props.value, '3250.5');

    await act(async () => {
      renderer.unmount();
    });

    // Case C: FAR subtotal calculation works with parcel-area reference intact.
    const base = developmentDraft(emptySession.view.request);
    const draft = structuredClone(base);
    draft.gfaMode = 'far';
    draft.farMode = 'ratio';
    draft.far = '200';
    draft.area.legal_site_area_m2 = '1500';
    draft.references.parcel = ['parcel-area|seoul-2026-12|1111010100100010000'];
    assert.equal(farSubtotalAssumption(draft), '3000');
    const req = developmentRequest(emptySession.view.request, base, withFarSubtotalAssumption(base, draft));
    assert.equal((req.plan.areas as Record<string, unknown>).assumed_total_gfa_m2, '3000');
    assert.equal((req.plan.evidence_ids as string[]).includes('parcel-area|seoul-2026-12|1111010100100010000'), true);
  } finally {
    globalThis.fetch = oldFetch;
  }
});


test('#485: 후행 draft 중 물량 입력·사업수지 이동 시 draft 보존 및 요청 중 잠금', async () => {
  const session = makeSession({ siteArea: '1000', totalGfa: '3000' });
  let renderer!: ReactTestRenderer;
  let calls = 0;
  let dirty = false;
  let navigations = 0;
  const props = { session, baseline: null, locked: false, applying: false,
    financeDraftDirty: true, onDirtyChange: (value: boolean) => { dirty = value; },
    onApplyRequest: async () => { calls++; }, onUndo: () => {}, onNavigateFinance: () => { navigations++; } };
  await act(async () => { renderer = create(<SpatialStudio {...props} />); });
  const siteInput = renderer.root.findAllByType('input').find(i => i.props.value === '1000')!;
  assert.equal(siteInput.props.disabled, false);
  await act(async () => { siteInput.props.onChange({ target: { value: '1200' } }); });
  assert.equal(dirty, true);
  const apply = renderer.root.findAllByType('button').find(b => b.children.includes('수정안 적용'))!;
  assert.equal(apply.props.disabled, false);
  await act(async () => { await apply.props.onClick(); });
  assert.equal(calls, 1);
  const finance = renderer.root.findAllByType('button').find(b => b.children.includes('사업수지 검토 →'))!;
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, 'window');
  Object.defineProperty(globalThis, 'window', { configurable: true, value: { confirm: () => true } });
  try {
    await act(async () => { finance.props.onClick(); });
  } finally {
    if (previousWindow) Object.defineProperty(globalThis, 'window', previousWindow);
    else Reflect.deleteProperty(globalThis, 'window');
  }
  assert.equal(navigations, 1);
  assert.equal(dirty, true);
  assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '1200'));
  assert.equal(calls, 1);
  await act(async () => { renderer.update(<SpatialStudio {...props} locked applying />); });
  const busyApply = renderer.root.findAllByType('button').find(b => b.props['aria-busy'])!;
  assert.equal(busyApply.props.disabled, true);
  await act(async () => { busyApply.props.onClick(); });
  assert.equal(calls, 1);
  assert.equal(renderer.root.findAllByType('input').find(i => i.props.value === '1200')!.props.disabled, true);
  await act(async () => { renderer.update(<SpatialStudio {...props} />); });
  assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '1200'));
  await act(async () => { renderer.unmount(); });
});

test('#485: 공통 shell은 dirty를 입력 잠금 대신 적용·계산 조건으로 전달한다', async () => {
  const { readFileSync } = await import('node:fs');
  const source = readFileSync(new URL('../src/main.tsx', import.meta.url), 'utf8');
  for (const name of ['SpatialStudio', 'ConstructionPricing', 'HousingPrices', 'FinanceScheduleEditor']) {
    const tags = source.split('<' + name).slice(1);
    assert.ok(tags.length, name);
    for (const tag of tags) {
      const inputLock = tag.match(/(?:locked|disabled|busy)=\{([^}]+)\}/);
      assert.equal(inputLock?.[1], 'busy || needsRefresh', name);
    }
  }
  assert.ok(source.includes('financeDraftDirty={!!draft?.dirty || housingPricesDirty || financeCostDirty || scheduleDirty || pricingDirty}'));
  assert.ok(source.includes('liveSession={session}'));
  assert.ok(source.includes('applyStageChanges(editor, source, request, session)'));
  assert.doesNotMatch(source, /applyBlocked=\{(?:developmentDirty|housingPricesDirty)/);
  assert.ok(source.includes('retainEditorSessions(draftSources, previous, reply, editorDirty, appliedEditor)'));
  for (const editor of ['development', 'pricing', 'housing', 'financeCost', 'schedule']) {
    assert.ok(source.includes(`editorKey('${editor}')`));
    assert.ok(source.includes(`sourceFor('${editor}')`));
    assert.ok(source.includes(`applyEditorRequest('${editor}', request`));
  }
});

test('#485: 사업수지·자금수지의 자동 기준과 미완성 수정안을 판본 변경에도 보존한다', async () => {
  const { ConstructionPricing } = await import('../src/features/finance/ConstructionPricing');
  const { HousingPrices } = await import('../src/features/finance/HousingPrices');
  const { FinanceScheduleEditor } = await import('../src/features/finance/FinanceScheduleEditor');
  const { readFileSync } = await import('node:fs');
  const request = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  const session = makeSession();
  session.view.request = request;
  const original = JSON.stringify(request);
  let calls = 0;
  const write = () => { calls++; };
  const scheduleDirty: boolean[] = [];
  const editors = [
    <ConstructionPricing request={request} disabled={false} onEdit={write}
      inline={{ formId: 'test', baseline: null, blocked: false, onDraftChange: () => {}, onCalculate: write }} />,
    <HousingPrices request={request} locked={false} onDirty={() => {}} onApply={async () => write()} />,
    ...(['profit', 'cashflow'] as const).map(view => <FinanceScheduleEditor session={session} view={view} busy={false} onDirtyChange={dirty => scheduleDirty.push(dirty)} onEdit={write} />),
  ];
  for (const [index, rawEditor] of editors.entries()) {
    const editorId = (['pricing', 'housing', 'financeCost', 'schedule'] as const)[index];
    const draftText = editorId === 'housing' ? '-' : '123';
    const editor = React.cloneElement(rawEditor, { key: session.session_id + ':' + session.event_version });
    let renderer!: ReactTestRenderer;
    await act(async () => { renderer = create(editor); });
    if (editorId === 'financeCost' || editorId === 'schedule') assert.equal(scheduleDirty.at(-1), false);
    assert.ok(renderer.root.findAllByType('fieldset').length > 0);
    for (const fieldset of renderer.root.findAllByType('fieldset')) assert.equal(fieldset.props.disabled, false);
    if (editor.props.view === 'profit') {
      await act(async () => { renderer.root.findAllByType('select')[0].props.onChange({ target: { value: 'total' } }); });
    }
    if (editorId === 'housing') await act(async () => { renderer.root.findAllByType('button').find(b => b.children.includes('가격 수정'))!.props.onClick(); });
    const input = renderer.root.findAllByType('input').find(i => (!i.props.type || i.props.type === 'text') && i.props.onChange)!;
    assert.ok(input);
    await act(async () => {
      if (input.props.onInput) input.props.onInput({ currentTarget: {
        value: draftText, selectionStart: draftText.length, setSelectionRange() {}, setCustomValidity() {},
      } });
      else input.props.onChange({ target: { value: draftText } });
    });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === draftText));
    assert.equal(calls, 0);
    await act(async () => { renderer.update(React.cloneElement(editor, { busy: true, disabled: true, locked: true } as any)); });
    await act(async () => { renderer.update(editor); });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === draftText));
    const updated = structuredClone(session); updated.event_version++;
    (updated.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2 = '12000';
    const retained = retainEditorSessions({}, session, updated, allDirty, 'development');
    const source = editorSource(updated, retained, editorId);
    await act(async () => { renderer.update(React.cloneElement(editor, {
      key: source.session_id + ':' + source.event_version, request: source.view.request, session: source,
    } as any)); });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === draftText));

    await act(async () => { renderer.unmount(); });
  }
  assert.equal(JSON.stringify(request), original);
});


const allDirty: EditorDirty = { development: true, pricing: true, housing: true, financeCost: true, schedule: true };

test('#485: 적용한 편집기만 초기화하고 미적용 형제 draft의 원래 판본을 보존한다', () => {
  const original = makeSession({ siteArea: '1000', totalGfa: '3000' });
  const next = structuredClone(original); next.event_version++;
  (next.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1200';
  const held = retainEditorSessions({}, original, next, allDirty, 'development');
  assert.equal(editorSource(next, held, 'development'), next);
  for (const id of ['pricing', 'housing', 'financeCost', 'schedule'] as const) assert.equal(editorSource(next, held, id), original);
  const afterFinance = structuredClone(next); afterFinance.event_version++;
  const retained = retainEditorSessions(held, next, afterFinance, allDirty, 'financeCost');
  assert.equal(editorSource(afterFinance, retained, 'pricing'), original);
  assert.equal(editorSource(afterFinance, retained, 'financeCost'), afterFinance);
  assert.equal(editorSource(afterFinance, retained, 'development'), next);
  const released = releaseCleanEditorSessions(retained, { ...allDirty, pricing: false });
  assert.equal(editorSource(afterFinance, released, 'pricing'), afterFinance);
  assert.equal(editorSource(afterFinance, released, 'housing'), original);
  const replacement = { ...afterFinance, session_id: 'different-review' };
  assert.deepEqual(retainEditorSessions(retained, afterFinance, replacement, allDirty), {});
});

test('#485: 원래 draft의 변경분만 최신 판본에 결합하고 동일 필드 충돌·대상 교체는 거절한다', () => {
  const original = makeSession({ siteArea: '1000', totalGfa: '3000' });
  const draft = structuredClone(original.view.request);
  draft.scenario.construction_rate_krw_m2 = '123';
  const latest = structuredClone(original); latest.event_version++;
  (latest.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1200';
  latest.view.request.plan.version = 2;
  const saved = JSON.stringify([original, draft, latest]);
  const merged = applyStageChanges('pricing', original, draft, latest);
  assert.equal((merged.plan.areas as Record<string, unknown>).legal_site_area_m2, '1200');
  assert.equal(merged.plan.version, 2);
  assert.equal(merged.scenario.construction_rate_krw_m2, '123');
  assert.equal(JSON.stringify([original, draft, latest]), saved);
  latest.view.request.scenario.construction_rate_krw_m2 = '456';
  assert.throws(() => applyStageChanges('pricing', original, draft, latest), /같은 입력/);
  assert.equal(draft.scenario.construction_rate_krw_m2, '123');
  assert.equal(latest.view.request.scenario.construction_rate_krw_m2, '456');
  const arrayBase = structuredClone(original), arrayDraft = structuredClone(original.view.request), arrayLatest = structuredClone(latest);
  arrayBase.view.request.scenario.price_rows = [{ row_id: 'r1', units: 10, price_krw: 100 }];
  arrayDraft.scenario.price_rows = [{ row_id: 'r1', units: 10, price_krw: 123 }];
  arrayLatest.view.request.scenario.price_rows = [{ row_id: 'r1', units: 20, price_krw: 100 }];
  assert.throws(() => applyStageChanges('housing', arrayBase, arrayDraft, arrayLatest), /같은 입력/);
  assert.equal((arrayDraft.scenario.price_rows as Array<{ price_krw: number }>)[0].price_krw, 123);

  assert.throws(() => applyStageChanges('pricing', original, draft, { ...latest, session_id: 'different-review' }), /검토 대상/);
  const differentSource = structuredClone(latest); differentSource.view.snapshot_id = 'changed';
  assert.throws(() => applyStageChanges('pricing', original, draft, differentSource), /검토 대상/);
});

test('#485: 물량·사업수지 양방향 순차 적용 시 형제 draft 보존 및 최신 판본 결합', async () => {
  const { ConstructionPricing } = await import('../src/features/finance/ConstructionPricing');
  const { displayedReview } = await import('../src/state');
  for (const first of ['development', 'pricing'] as const) {
  let current = makeSession({ siteArea: '1000', totalGfa: '3000' });
  let held: EditorSessions = {};
  const dirty: EditorDirty = { development: false, pricing: false, housing: false, financeCost: false, schedule: false };
  let renderer!: ReactTestRenderer;
  const writes: Array<{ event: number; request: ReviewRequest }> = [];
  let rejectNext = false;
  function save(editor: 'development' | 'pricing', request: ReviewRequest) {
    const rebased = applyStageChanges(editor, editorSource(current, held, editor), request, current);
    if (rejectNext) { rejectNext = false; throw Error('합성 서버 검증 실패'); }
    writes.push({ event: current.event_version, request: rebased });
    const next = structuredClone(current); next.event_version++;
    next.view.request = rebased;
    next.view.calculation_state = 'stale'; next.view.calculation_status = 'recalculation_required'; next.view.result = null;
    held = retainEditorSessions(held, current, next, dirty, editor);
    current = next;
  }
  function editorTree() {
    const spatial = editorSource(current, held, 'development');
    const pricing = editorSource(current, held, 'pricing');
    return <>
      <SpatialStudio key={'spatial:' + spatial.event_version} session={spatial} baseline={null} locked={false} applying={false}
        financeDraftDirty={dirty.pricing} onDirtyChange={value => { dirty.development = value; }}
        onApplyRequest={async request => save('development', request)} onUndo={() => {}} onNavigateFinance={() => {}} />
      <ConstructionPricing key={'pricing:' + pricing.event_version} request={pricing.view.request} currentRequest={current.view.request} disabled={false}
        onEdit={request => save('pricing', request)} inline={{ formId: 'pricing', baseline: null, blocked: false,
          onDraftChange: value => { dirty.pricing = value.dirty; }, onCalculate: request => save('pricing', request) }} />
    </>;
  }
  await act(async () => { renderer = create(editorTree()); });
  const costInput = renderer.root.findAllByType('input').find(i => i.props['aria-label'] === '공사비 단가 (원/㎡)')!;
  await act(async () => { costInput.props.onInput({ currentTarget: { value: '123', selectionStart: 3, setSelectionRange() {}, setCustomValidity() {} } }); });
  const siteInput = renderer.root.findAllByType('input').find(i => i.props.value === '1000')!;
  await act(async () => { siteInput.props.onChange({ target: { value: '1200' } }); });
  assert.equal(dirty.development, true); assert.equal(dirty.pricing, true);
  async function applyEditor(editor: 'development' | 'pricing') {
    await act(async () => {
      if (editor === 'pricing') renderer.root.findByProps({ id: 'pricing' }).props.onSubmit({ preventDefault() {} });
      else {
        const apply = renderer.root.findAllByType('button').find(b => b.children.includes('수정안 적용'))!;
        assert.equal(apply.props.disabled, false);
        apply.props.onClick();
      }
    });
    await act(async () => { renderer.update(editorTree()); });
  }
  if (first === 'development') {
    rejectNext = true;
    await applyEditor(first);
    assert.equal(writes.length, 0);
    assert.equal(dirty.development, true); assert.equal(dirty.pricing, true);
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '1200'));
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '123'));
  }
  await applyEditor(first);
  assert.equal(writes.length, 1); assert.equal(writes[0].event, 1);
  const pending = first === 'development' ? 'pricing' : 'development';
  assert.equal(dirty[pending], true);
  assert.equal(current.view.request.scenario.construction_rate_krw_m2, first === 'development' ? null : '123');
  assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '1200'));
  assert.equal(renderer.root.findAllByType('input').find(i => i.props['aria-label'] === '공사비 단가 (원/㎡)')!.props.value, '123');
  assert.equal(displayedReview(current, { busy: false, needsRefresh: false, draftBlocked: true, redevelopment: false }).hidden, true);
  await applyEditor(pending);
  assert.equal(writes.length, 2); assert.equal(writes[1].event, 2);
  assert.equal((current.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2, '1200');
  assert.equal(String(current.view.request.scenario.construction_rate_krw_m2), '123');
  await act(async () => { renderer.update(editorTree()); });
  assert.equal(dirty.pricing, false); assert.equal(dirty.development, false);
  await act(async () => { renderer.unmount(); });
  }
});


test('#485 설계: 후행 draft와 무관하게 자동 면적을 채우고 기존 지상 제외·지하 면적을 지우지 않는다', async () => {
  const session = makeSession();
  const areas = session.view.request.plan.areas as Record<string, unknown>;
  areas.above_grade_excluded_m2 = '321'; areas.below_grade_gfa_m2 = '654';
  const original = JSON.stringify(session.view.request);
  const automatic: unknown[] = [];
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<SpatialStudio session={session} baseline={null} locked applying
    financeDraftDirty selectedParcelArea={{ area: 1400, evidenceIds: ['parcel-area|edition|1111010100100010000'] }}
    onAutomaticValue={value => automatic.push(value)} onDirtyChange={() => {}} onApplyRequest={async () => {}}
    onUndo={() => {}} onNavigateFinance={() => {}} />); });
  await act(async () => { renderer.update(<SpatialStudio session={session} baseline={null} locked applying
    financeDraftDirty selectedParcelArea={{ area: 1400, evidenceIds: ['parcel-area|edition|1111010100100010000'] }}
    onAutomaticValue={value => automatic.push(value)} onDirtyChange={() => {}} onApplyRequest={async () => {}}
    onUndo={() => {}} onNavigateFinance={() => {}} />); });
  await act(async () => { renderer.update(<SpatialStudio session={session} baseline={null} locked={false} applying={false}
    financeDraftDirty selectedParcelArea={{ area: 1400, evidenceIds: ['parcel-area|edition|1111010100100010000'] }}
    onAutomaticValue={value => automatic.push(value)} onDirtyChange={() => {}} onApplyRequest={async () => {}}
    onUndo={() => {}} onNavigateFinance={() => {}} />); });
  const values = () => renderer.root.findAllByType('input').map(i => i.props.value);
  assert.ok(values().includes('321')); assert.ok(values().includes('654')); assert.ok(values().includes('1,400') || values().includes('1400'));
  const site = renderer.root.findAllByType('input').find(i => i.props.value === '1400')!;
  await act(async () => { site.props.onChange({ target: { value: '1500' } }); });
  assert.ok(values().includes('1500'));
  assert.ok(automatic.some(value => (value as { value: string }).value === '1400'));
  assert.equal(JSON.stringify(session.view.request), original);
  await act(async () => { renderer.unmount(); });
});

test('#485 설계: 단계 소유 필드만 적용하고 선행 값·자동 원본·월별 배분을 덮어쓰지 않는다', () => {
  const source = makeSession({ siteArea: '1000', totalGfa: '3000' });
  source.view.request.finance.cost_assumption = { mode: 'total', total: { value: 100, note: 'original', unit: 'KRW', status: 'assumed', as_of: '2026-12-14' } };
  const latest = structuredClone(source); latest.event_version++;
  (latest.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1200';
  latest.view.request.finance.cost_assumption = { mode: 'total', total: { value: 100, note: 'original', unit: 'KRW', status: 'assumed', as_of: '2026-12-14' }, allocation_method: 'uniform' };
  const edited = structuredClone(source.view.request);
  (edited.plan.areas as Record<string, unknown>).legal_site_area_m2 = '5';
  edited.scenario.construction_rate_krw_m2 = '123';
  edited.finance.cost_assumption = { mode: 'unknown' };
  const applied = applyStageChanges('pricing', source, edited, latest);
  assert.equal((applied.plan.areas as Record<string, unknown>).legal_site_area_m2, '1200');
  assert.equal(applied.scenario.construction_rate_krw_m2, '123');
  assert.deepEqual(applied.finance.cost_assumption, latest.view.request.finance.cost_assumption);
  const development = structuredClone(latest.view.request);
  development.plan.construction_basis = 'explicit';
  development.plan.construction_basis_area_m2 = '2468';
  const developmentApplied = applyStageChanges('development', latest, development, latest);
  assert.equal(developmentApplied.plan.construction_basis, 'explicit');
  assert.equal(developmentApplied.plan.construction_basis_area_m2, '2468');
  const cost = structuredClone(source.view.request);
  cost.finance.cost_assumption = { mode: 'total', total: { value: 200, note: 'edit', unit: 'KRW', status: 'assumed', as_of: '2026-12-14' } };
  const costApplied = applyStageChanges('financeCost', source, cost, latest);
  assert.equal((costApplied.finance.cost_assumption as { allocation_method: string }).allocation_method, 'uniform');
  const monthly = structuredClone(latest.view.request);
  monthly.finance.cost_assumption = { mode: 'monthly' };
  for (const editor of ['financeCost', 'schedule'] as const) {
    const switched = applyStageChanges(editor, latest, monthly, latest);
    assert.deepEqual(switched.finance.cost_assumption, { mode: 'monthly' });
    assert.throws(() => applyStageChanges(editor, source, monthly, latest), /금융비용 조건/);
  }
  assert.equal((source.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2, '1000');
});

test('#485 설계: 자동 원본·자동채움 보충값과 현재 적용값을 기존 탭 저장에서 구분해 보존한다', async () => {
  const { reviewState } = await import('../src/state');
  const original = makeSession({ siteArea: '1000', totalGfa: '3000' }).view.request;
  const applied = structuredClone(original);
  (applied.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1500';
  const before = JSON.stringify(original);
  const raw = reviewState.saveInputs({ case: 'synthetic', restoreA: null, restoreB: applied, decision: '', note: '',
    automaticInputs: original, automaticSnapshot: 'b'.repeat(64), sourceSnapshot: 'a'.repeat(64), automaticValues: [{ field: 'member', value: '0', kind: 'existing' }, { field: 'legal_site_area_m2', value: '1400', kind: 'reference' }] });
  const restored = reviewState.readInputs(raw);
  assert.equal(restored.state, 'ok');
  if (restored.state !== 'ok') return;
  assert.equal((restored.inputs.automaticInputs!.plan.areas as Record<string, unknown>).legal_site_area_m2, '1000');
  assert.equal((restored.inputs.restoreB.plan.areas as Record<string, unknown>).legal_site_area_m2, '1500');
  assert.equal(restored.inputs.automaticSnapshot, 'b'.repeat(64));
  assert.equal(restored.inputs.sourceSnapshot, 'a'.repeat(64));
  assert.equal(restored.inputs.automaticValues![0].value, '0');
  assert.equal(restored.inputs.automaticValues![1].value, '1400');
  assert.equal(JSON.stringify(original), before);
});


test('#485 설계: 후행 일정 draft는 물량·독립 총액 사업수지를 막지 않고 관련 월별 산정만 보류한다', () => {
  const request = makeSession().view.request;
  request.finance.cost_assumption = { mode: 'total', total: null };
  const dirty = { development: false, pricing: false, housing: false, financeCost: false, schedule: true };
  assert.equal(pendingForStage('development', dirty, request), false);
  assert.equal(pendingForStage('business', dirty, request), false);
  assert.equal(pendingForStage('cashflow', dirty, request), true);
  assert.equal(pendingForStage('scenario', dirty, request), true);
  request.finance.cost_assumption = { mode: 'monthly' };
  assert.equal(pendingForStage('business', dirty, request), true);
});


test('#485 설계: 공사비 draft는 유지하고 기준면적 미리보기만 최신 적용 물량을 사용한다', async () => {
  const { ConstructionPricing } = await import('../src/features/finance/ConstructionPricing');
  const original = makeSession({ siteArea: '1000', totalGfa: '3000' }).view.request;
  const latest = structuredClone(original);
  (latest.plan.areas as Record<string, unknown>).observed_total_gfa_m2 = '5000';
  let renderer!: ReactTestRenderer;
  const props = { request: original, disabled: false, onEdit: () => {},
    inline: { formId: 'preview', baseline: null, blocked: false, onDraftChange: () => {}, onCalculate: () => {} } };
  await act(async () => { renderer = create(<ConstructionPricing {...props} currentRequest={original} />); });
  const input = renderer.root.findAllByType('input').find(i => i.props['aria-label'] === '공사비 단가 (원/㎡)')!;
  await act(async () => { input.props.onInput({ currentTarget: { value: '123', selectionStart: 3, setSelectionRange() {}, setCustomValidity() {} } }); });
  await act(async () => { renderer.update(<ConstructionPricing {...props} currentRequest={latest} />); });
  assert.equal(renderer.root.findAllByType('input').find(i => i.props['aria-label'] === '공사비 단가 (원/㎡)')!.props.value, '123');
  assert.match(JSON.stringify(renderer.toJSON()), /5,000㎡/);
  assert.equal((original.plan.areas as Record<string, unknown>).observed_total_gfa_m2, '3000');
  await act(async () => { renderer.unmount(); });
});


test('#485 설계: 실제 backend edit 계약에서 양방향 적용·판본·자동 부분 면적이 유지된다', async () => {
  const { execFileSync } = await import('node:child_process');
  const { sessionSchema } = await import('../src/contracts');
  const { applyConstructionRateInput } = await import('../src/features/finance/construction-input');
  const program = `import json,sys
from services.x1_consumer.factory import build_pipeline
from services.x1_consumer.api import decimal_json
p=build_pipeline(calculate=False)
for request in json.loads(sys.stdin.buffer.read().decode('utf-8')):
    p.edit(p.view()['revision'],request)
print(json.dumps(dict(session_id='offline-stage-test',event_version=p.view()['revision'],view=p.view()),default=decimal_json))`;
  const backend = (requests: ReviewRequest[]) => sessionSchema.parse(JSON.parse(execFileSync('python', ['-B', '-c', program], {
    cwd: '..', input: JSON.stringify(requests), encoding: 'utf8',
  })));
  for (const first of ['development', 'pricing'] as const) {
    const original = backend([]);
    const base = developmentDraft(original.view.request);
    const quantity = structuredClone(base); quantity.area.legal_site_area_m2 = '11000';
    const quantityEdit = developmentRequest(original.view.request, base, quantity);
    const costEdit = applyConstructionRateInput(original.view.request, { rate: '123', includesFinance: false,
      sourceRef: 'user-input-construction', note: '합성 검증용 공사비 수정' });
    const edits = { development: quantityEdit, pricing: costEdit };
    const firstRequest = applyStageChanges(first, original, edits[first], original);
    const afterFirst = backend([firstRequest]);
    const second = first === 'development' ? 'pricing' : 'development';
    const secondRequest = applyStageChanges(second, original, edits[second], afterFirst);
    const complete = backend([firstRequest, secondRequest]);
    const area = complete.view.request.plan.areas as Record<string, unknown>;
    assert.equal(String(area.legal_site_area_m2), '11000');
    assert.equal(String(complete.view.request.scenario.construction_rate_krw_m2), '123');
    for (const key of ['above_grade_excluded_m2', 'below_grade_gfa_m2']) {
      assert.equal(String(area[key]), String((original.view.request.plan.areas as Record<string, unknown>)[key]));
    }
    assert.ok(complete.event_version > afterFirst.event_version);
    assert.equal(complete.view.request.scenario.plan_version, complete.view.request.plan.version);
    assert.equal(complete.view.result, null);
  }
});


test('#492: 다섯 편집기의 미완성 원문을 저장·새 세션 복원해도 원본과 적용값은 독립적이다', async () => {
  const { readFileSync } = await import('node:fs');
  const { reviewState } = await import('../src/state');
  const { captureEditorDraft, restoreEditorDrafts } = await import('../src/features/finance/editor-drafts');
  const { ConstructionPricing } = await import('../src/features/finance/ConstructionPricing');
  const { HousingPrices } = await import('../src/features/finance/HousingPrices');
  const { FinanceScheduleEditor } = await import('../src/features/finance/FinanceScheduleEditor');
  const source = makeSession({ regional: false });
  source.view.snapshot_id = 'a'.repeat(64);
  source.view.request = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  const original = structuredClone(source.view.request);
  (original.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1000';
  (source.view.request.plan.areas as Record<string, unknown>).legal_site_area_m2 = '1500';
  const appliedBefore = JSON.stringify(source.view.request);
  const originalBefore = JSON.stringify(original);
  let apiCalls = 0;
  const write = () => { apiCalls++; };
  for (const editor of ['development', 'pricing', 'housing', 'financeCost', 'schedule'] as const) {
    let journal: import('../src/features/finance/editor-drafts').EditorDrafts = {};
    let stored = '';
    const save = (data: any, dirty: boolean) => {
      if (dirty) (journal as any)[editor] = captureEditorDraft(editor, source, data, dirty);
      else delete journal[editor];
      stored = reviewState.saveInputs({ case: 'synthetic', restoreA: null, restoreB: source.view.request,
        automaticInputs: original, automaticSnapshot: source.view.snapshot_id,
        automaticValues: [{ field: 'member', value: '0', kind: 'existing' }],
        sourceSnapshot: source.view.snapshot_id, decision: '', note: '', editorDrafts: journal });
    };
    const element = (session: Session, raw?: any) => {
      const shared = { savedDraft: raw, onDraftState: save };
      if (editor === 'development') return <SpatialStudio {...shared} session={session} baseline={null}
        locked={false} applying={false} financeDraftDirty={false} onDirtyChange={() => {}}
        onApplyRequest={async () => write()} onUndo={write} onNavigateFinance={write} />;
      if (editor === 'pricing') return <ConstructionPricing {...shared} request={session.view.request} disabled={false}
        onEdit={write} inline={{ formId: 'refresh', baseline: null, blocked: false, onDraftChange() {}, onCalculate: write }} />;
      if (editor === 'housing') return <HousingPrices {...shared} request={session.view.request} locked={false} onDirty={() => {}} onApply={async () => write()} />;
      return <FinanceScheduleEditor {...shared} session={session} busy={false} view={editor === 'financeCost' ? 'profit' : 'cashflow'} onEdit={write} />;
    };
    let renderer!: ReactTestRenderer;
    await act(async () => { renderer = create(element(source)); });
    if (editor === 'financeCost') await act(async () => { renderer.root.findAllByType('select')[0].props.onChange({ target: { value: 'total' } }); });
    if (editor === 'housing') await act(async () => { renderer.root.findAllByType('button').find(b => b.children.includes('가격 수정'))!.props.onClick(); });
    const field = editor === 'development'
      ? renderer.root.findAllByType('input').find(i => i.props.value === '1500')!
      : renderer.root.findAllByType('input').find(i => (!i.props.type || i.props.type === 'text') && i.props.onChange)!;
    assert.ok(field, editor);
    await act(async () => {
      if (field.props.onInput) field.props.onInput({ currentTarget: { value: '-', selectionStart: 1, setSelectionRange() {}, setCustomValidity() {} } });
      else field.props.onChange({ target: { value: '-' } });
    });
    // No passive parent save/submit required: the raw input has already been captured.
    assert.ok(journal[editor], editor);
    const expected = structuredClone(journal[editor]!.data);
    const read = reviewState.readInputs(stored);
    assert.equal(read.state, 'ok'); if (read.state !== 'ok') return;
    assert.equal(JSON.stringify(read.inputs.automaticInputs), originalBefore);
    assert.equal(JSON.stringify(read.inputs.restoreB), appliedBefore);
    assert.equal(read.inputs.automaticValues![0].value, '0');
    await act(async () => { renderer.unmount(); });
    const fresh = structuredClone(source); fresh.session_id = 'new-authenticated-session'; fresh.event_version = 9;
    const restored = restoreEditorDrafts(read.inputs.editorDrafts, read.inputs.restoreB, fresh);
    assert.equal(restored.sessions[editor]!.session_id, fresh.session_id);
    assert.equal(restored.sessions[editor]!.event_version, 9);
    await act(async () => { renderer = create(element(restored.sessions[editor]!, restored.drafts[editor]!.data)); });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '-'), editor);
    assert.deepEqual(journal[editor]!.data, expected, editor);
    await act(async () => { renderer.unmount(); });
    assert.equal(JSON.stringify(source.view.request), appliedBefore);
    assert.equal(JSON.stringify(original), originalBefore);
  }
  assert.equal(apiCalls, 0, '새로고침은 draft를 적용하거나 계산하지 않는다');
});

test('#492: 새로고침 후 형제 적용·실패·충돌에서도 각 draft의 기준값을 유지한다', async () => {
  const { captureEditorDraft, restoreEditorDrafts, retainEditorDrafts } = await import('../src/features/finance/editor-drafts');
  const { reviewState } = await import('../src/state');
  const source = makeSession({ siteArea: '1000', totalGfa: '3000', regional: false });
  source.view.snapshot_id = 'a'.repeat(64);
  const base = developmentDraft(source.view.request);
  const raw = { ...base, area: { ...base.area, legal_site_area_m2: '1700', below_grade_gfa_m2: '' }, member: '0' };
  const pricing = { mode: 'rate', value: '-', note: '미완성', vatBasis: 'unknown', includesFinance: 'unknown', basisMode: 'explicit' as const, basisArea: '', price: '', footprint: '' };
  const drafts = { development: captureEditorDraft('development', source, { draft: raw, initialDraft: base, memberTouched: true, siteAreaTouched: true }, true),
    pricing: captureEditorDraft('pricing', source, pricing, true) };
  const applied = structuredClone(source); applied.event_version++;
  applied.view.request.scenario.construction_rate_krw_m2 = '800';
  const storage = reviewState.saveInputs({ case: 'synthetic', restoreA: null, restoreB: applied.view.request, decision: '', note: '', editorDrafts: drafts });
  const read = reviewState.readInputs(storage); assert.equal(read.state, 'ok'); if (read.state !== 'ok') return;
  const fresh = structuredClone(applied); fresh.session_id = 'fresh'; fresh.event_version = 7;
  const restored = restoreEditorDrafts(read.inputs.editorDrafts, applied.view.request, fresh);
  const held = restored.sessions.development!;
  const edit = developmentRequest(held.view.request, developmentDraft(held.view.request), restored.drafts.development!.data.draft);
  const combined = applyStageChanges('development', held, edit, fresh);
  assert.equal(combined.scenario.construction_rate_krw_m2, '800');
  assert.equal((combined.plan.areas as any).legal_site_area_m2, '1700');
  const beforeFailure = JSON.stringify(restored.drafts);
  const collision = structuredClone(fresh); (collision.view.request.plan.areas as any).legal_site_area_m2 = '1900';
  assert.throws(() => applyStageChanges('development', held, edit, collision));
  assert.equal(JSON.stringify(restored.drafts), beforeFailure);
  const next = structuredClone(fresh); next.event_version++;
  const retained = retainEditorSessions(restored.sessions, fresh, next,
    { development: true, pricing: true, housing: false, financeCost: false, schedule: false }, 'development');
  const remaining = retainEditorDrafts(restored.drafts, retained);
  assert.equal(remaining.development, undefined);
  assert.deepEqual(remaining.pricing, drafts.pricing);
  const wrong = structuredClone(fresh); wrong.view.snapshot_id = 'b'.repeat(64);
  assert.throws(() => restoreEditorDrafts(drafts, applied.view.request, wrong));
  wrong.view.snapshot_id = source.view.snapshot_id; wrong.view.mapping.site_version = 'v2';
  assert.throws(() => restoreEditorDrafts(drafts, applied.view.request, wrong));
  wrong.view.mapping.site_version = source.view.mapping.site_version; wrong.view.mapping.site_id = 'another-site';
  assert.throws(() => restoreEditorDrafts(drafts, applied.view.request, wrong));
  const otherReview = structuredClone(applied.view.request); otherReview.plan.plan_id = 'other-review';
  assert.throws(() => restoreEditorDrafts(drafts, otherReview, fresh));
  assert.deepEqual(restoreEditorDrafts(undefined, applied.view.request, fresh), { drafts: {}, sessions: {} });
});

test('#492: 손상·미지원 수정안 판본과 저장 용량 실패는 기존 저장본을 지우지 않는다', async () => {
  const { reviewState } = await import('../src/state');
  const { saveReview } = await import('../src/features/decision-brief/DecisionBrief');
  const original = makeSession().view.request;
  const inputs = { case: 'synthetic' as const, restoreA: null, restoreB: original, decision: '' as const, note: '' };
  const raw = reviewState.saveInputs(inputs);
  assert.equal(reviewState.readInputs(raw).state, 'ok', '기존 저장본 호환');
  const malformed = JSON.parse(raw); malformed.editorDrafts = { pricing: { version: 2 } };
  assert.equal(reviewState.readInputs(JSON.stringify(malformed)).state, 'corrupt');
  let stored = raw;
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage');
  Object.defineProperty(globalThis, 'sessionStorage', { configurable: true, value: {
    getItem: () => stored, setItem() { throw Error('quota'); }, removeItem() { stored = ''; },
  } });
  try { assert.throws(() => saveReview({ ...inputs, note: '용량 초과' }, undefined, 'review-a'), /quota/); assert.equal(stored, raw); }
  finally { if (previous) Object.defineProperty(globalThis, 'sessionStorage', previous); else Reflect.deleteProperty(globalThis, 'sessionStorage'); }
});


test('#492: 명시적으로 비운 자동채움·0·생성 설정은 계산 차단 여부와 별도로 복원한다', async () => {
  const { captureEditorDraft, restoreEditorDrafts } = await import('../src/features/finance/editor-drafts');
  const { reviewState } = await import('../src/state');
  const source = makeSession({ regional: false }); source.view.snapshot_id = 'a'.repeat(64);
  (source.view.request.plan.areas as Record<string, unknown>).below_grade_gfa_m2 = '0';
  const base = developmentDraft(source.view.request);
  const draft = { ...base, gfaMode: 'far' as const, farMode: 'ratio', far: '', member: '',
    area: { ...base.area, legal_site_area_m2: '', below_grade_gfa_m2: '0' } };
  const raw = { draft, initialDraft: draft, memberTouched: true, siteAreaTouched: true,
    automaticSiteArea: { value: '1400', source: 'parcel' as const }, referenceSiteArea: 1400 };
  const drafts = { development: captureEditorDraft('development', source, raw, false) };
  const stored = reviewState.saveInputs({ case: 'synthetic', restoreA: null, restoreB: source.view.request,
    automaticInputs: source.view.request, decision: '', note: '', editorDrafts: drafts });
  const read = reviewState.readInputs(stored); assert.equal(read.state, 'ok'); if (read.state !== 'ok') return;
  const restored = restoreEditorDrafts(read.inputs.editorDrafts, read.inputs.restoreB, source);
  assert.equal(restored.drafts.development!.dirty, false);
  let observed: any;
  let renderer!: ReactTestRenderer;
  await act(async () => { renderer = create(<SpatialStudio session={restored.sessions.development!} baseline={null}
    savedDraft={restored.drafts.development!.data} onDraftState={data => { observed = data; }}
    locked={false} applying={false} financeDraftDirty={false} selectedParcelArea={{ area: 2000, evidenceIds: ['new-parcel'] }}
    onDirtyChange={() => {}} onApplyRequest={async () => { throw Error('must not apply'); }} onUndo={() => {}} onNavigateFinance={() => {}} />); });
  assert.equal(observed.draft.area.legal_site_area_m2, '');
  assert.equal(observed.draft.area.below_grade_gfa_m2, '0');
  assert.equal(observed.draft.member, '');
  assert.equal(observed.siteAreaTouched, true);
  assert.equal(observed.memberTouched, true);
  await act(async () => { renderer.unmount(); });
});


test('#492: 일정 생성 보조 입력도 원문으로 새로고침 보존하며 자동 생성하지 않는다', async () => {
  const { readFileSync } = await import('node:fs');
  const { FinanceScheduleEditor } = await import('../src/features/finance/FinanceScheduleEditor');
  const { captureEditorDraft, restoreEditorDrafts } = await import('../src/features/finance/editor-drafts');
  const { reviewState } = await import('../src/state');
  const session = makeSession({ regional: false }); session.view.snapshot_id = 'a'.repeat(64);
  session.view.request = JSON.parse(readFileSync(new URL('../../urban-renewal-data/fixtures/dev1/synthetic_financed.json', import.meta.url), 'utf8'));
  let data: any; let dirty = false; let calls = 0; let renderer!: ReactTestRenderer;
  const element = (raw?: any) => <FinanceScheduleEditor session={session} view="cashflow" busy={false}
    savedDraft={raw} onDraftState={(raw, pending) => { data = raw; dirty = pending; }} onEdit={() => { calls++; }} />;
  await act(async () => { renderer = create(element()); });
  const method = renderer.root.findAllByType('select').find(select => select.findAllByType('option').some(option => option.props.value === 'installments'))!;
  await act(async () => { method.props.onChange({ target: { value: 'installments' } }); });
  const count = renderer.root.findAllByType('input').find(i => i.props.type === 'number' && i.props.min === '1' && i.props.step === '1')!;
  assert.ok(count);
  await act(async () => { count.props.onChange({ target: { value: '' } }); });
  assert.equal(data.installmentCount, '');
  const before = structuredClone(data);
  const stored = reviewState.saveInputs({ case: 'synthetic', restoreA: null, restoreB: session.view.request,
    decision: '', note: '', editorDrafts: { schedule: captureEditorDraft('schedule', session, data, dirty) } });
  await act(async () => { renderer.unmount(); });
  const read = reviewState.readInputs(stored); assert.equal(read.state, 'ok'); if (read.state !== 'ok') return;
  const restored = restoreEditorDrafts(read.inputs.editorDrafts, read.inputs.restoreB, session);
  await act(async () => { renderer = create(element(restored.drafts.schedule!.data)); });
  assert.deepEqual(data, before);
  assert.equal(calls, 0);
  await act(async () => { renderer.unmount(); });
});

test('Atlas evidence fills site area and member without creating a user draft', async () => {
  const session = makeSession();
  const project = session.view.source.project_review!;
  project.catalog_id = 'molit:fixture:1';
  session.view.snapshot_id = 'a'.repeat(64);
  session.view.source.records = [{
    site_id: 'site-1', version: 'v1', usage_rights: 'open', fields: {},
  }] as Session['view']['source']['records'];
  const axis = { state: 'limited' as const, reason: 'fixture', source: [], as_of: [],
    scope: 'recorded', next_action: 'inspect' };
  session.view.claim_boundary = {
    version: 'x1-claim-boundary-1', source_snapshot: session.view.snapshot_id,
    plan_version: 1, legal_rule_active: false, legal_threshold: null,
    source_state: 'ready', mode: 'recorded', usage_rights: 'open',
    axes: { catalog: axis, official_identity: axis, spatial: axis, administrative_edition: axis,
      legal_applicability: axis, finance_input: axis, scenario: axis },
  };
  const previous = globalThis.fetch;
  let renderer: ReactTestRenderer | undefined;
  try {
    for (const state of ['ok', 'partial']) {
      globalThis.fetch = (async url => new Response(JSON.stringify(String(url).includes('member-preview')
        ? { member: { value: 125, kind: 'planned' } }
        : {
          catalog_id: project.catalog_id, catalog_edition: 'molit:fixture', state: 'ready',
          boundary: { area_m2: 4500, boundary_id: 'b1', source_version: 'v1' },
          parcels: { state, coverage: state === 'ok' ? 'full' : 'partial',
            intersection_area_sum_m2: 3900, parcel_sources: [{ source_edition: 'p1' }] },
        }))) as typeof fetch;
      let dirty: boolean | undefined;
      const automatic = new Map<string, string>();
      await act(async () => {
        renderer = create(<SpatialStudio session={session} baseline={null} locked={false} applying={false}
          financeDraftDirty={false} selectedParcelArea={{ area: 4100, evidenceIds: ['parcel-area|p1|1111010100100010000'] }}
          onAutomaticValue={value => automatic.set(value.field, value.value)}
          onDirtyChange={value => { dirty = value; }} onApplyRequest={async () => {}}
          onUndo={() => {}} onNavigateFinance={() => {}} />);
      });
      await act(async () => {});
      assert.equal(renderer!.root.findAllByType('input')[0].props.value, state === 'ok' ? '3900' : '4100');
      assert.equal(automatic.get('member'), '125');
      assert.equal(dirty, false);
      await act(async () => { renderer!.unmount(); });
      renderer = undefined;
    }
  } finally {
    if (renderer) await act(async () => { renderer!.unmount(); });
    globalThis.fetch = previous;
  }
});
