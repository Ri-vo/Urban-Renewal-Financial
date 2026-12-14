import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { LatestRequest } from '../src/api';
import type { Session } from '../src/contracts';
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

function makeSummary(area: number, edition = 'seoul-2026-12', region = '11'): SpatialSummary {
  return {
    parcel_sources: [{ edition, region, reference_date: '2026-12-01' }],
    building_sources: [],
    missing_building_regions: [],
    parcel_count: 2,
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
    const emptySession = makeSession({ siteArea: null, totalGfa: null });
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
          onDirtyChange={() => {}}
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
    assert.match(html, /선택 필지 합계 면적을 초기 가정으로 사용합니다/);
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
  assert.equal(apply.props.disabled, true);
  await act(async () => { await apply.props.onClick(); });
  assert.equal(calls, 0);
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
  assert.equal(calls, 0);
  await act(async () => { renderer.update(<SpatialStudio {...props} locked applying />); });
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
});

test('#485: 사업수지·자금수지 입력과 적용 조건을 분리한다', async () => {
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
  const editors = [
    <ConstructionPricing request={request} disabled={false} applyBlocked onEdit={write}
      inline={{ formId: 'test', baseline: null, blocked: false, onDraftChange: () => {}, onCalculate: write }} />,
    <HousingPrices request={request} locked={false} applyBlocked onDirty={() => {}} onApply={async () => write()} />,
    ...(['profit', 'cashflow'] as const).map(view => <FinanceScheduleEditor session={session} view={view} busy={false} applyBlocked onEdit={write} />),
  ];
  for (const editor of editors) {
    let renderer!: ReactTestRenderer;
    await act(async () => { renderer = create(editor); });
    assert.ok(renderer.root.findAllByType('fieldset').length > 0);
    for (const fieldset of renderer.root.findAllByType('fieldset')) assert.equal(fieldset.props.disabled, false);
    if (editor.props.view === 'profit') {
      await act(async () => { renderer.root.findAllByType('select')[0].props.onChange({ target: { value: 'total' } }); });
    }
    const input = renderer.root.findAllByType('input').find(i => (!i.props.type || i.props.type === 'text') && i.props.onChange)!;
    assert.ok(input);
    await act(async () => {
      if (input.props.onInput) input.props.onInput({ currentTarget: {
        value: '123', selectionStart: 3, setSelectionRange() {}, setCustomValidity() {},
      } });
      else input.props.onChange({ target: { value: '123' } });
    });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '123'));
    await act(async () => { await renderer.root.findByType('form').props.onSubmit({ preventDefault() {} }); });
    assert.equal(calls, 0);
    await act(async () => { renderer.update(React.cloneElement(editor, { busy: true, disabled: true, locked: true } as any)); });
    await act(async () => { renderer.update(editor); });
    assert.ok(renderer.root.findAllByType('input').some(i => i.props.value === '123'));

    await act(async () => { renderer.unmount(); });
  }
  assert.equal(JSON.stringify(request), original);
});
