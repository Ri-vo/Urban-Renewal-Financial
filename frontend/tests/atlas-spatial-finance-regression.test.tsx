import assert from 'node:assert/strict';
import test from 'node:test';
import * as nodeModule from 'node:module';
import React from 'react';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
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
        initialSummary={hook.summary}
        onSummary={hook.updateSummary}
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
