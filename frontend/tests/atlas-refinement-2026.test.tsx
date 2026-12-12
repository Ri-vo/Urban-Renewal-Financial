import { CatalogCandidateDetails } from '../src/features/site-selection/CatalogCandidateDetails';
import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { createApiClient } from '../src/api';
import { normalizeStageGroup, STAGE_GROUPS, stageGroupLabel } from '../src/features/site-selection/stage-normalization';
import { classifyAtlasSearchQuery } from '../src/features/site-selection/parcel-data';
import {
  catalogFacts,
  inViewportBounds,
  matchesDiscoveryFilter,
  NationwideCatalog,
  type DiscoveryFilter,
} from '../src/features/site-selection/NationwideCatalog';
import { layerEligible, useAtlasLayers } from '../src/features/site-selection/atlas-layers';
import { GeographicMarket } from '../src/features/market/GeographicMarket';
import type { AtlasProjects, CatalogRecord } from '../src/features/site-selection/catalog-contract';
import type { AtlasViewport } from '../src/features/site-selection/AtlasMapCanvas';

const SHA = '0fa3fbd498fbb45502e0d47190a6b9800ca56055639b0c76e10ca9f224815eb6';

function makeRecord(row = 2, rawOverrides: Record<string, string> = {}): CatalogRecord {
  return {
    catalog_id: `molit:15160169:${SHA}:${row}`,
    source_snapshot: {
      source_id: 'molit:15160169',
      file: 'raw/molit.csv',
      url: null,
      sha256: SHA,
      encoding: 'utf-8',
      reference_date: '2026-01-01',
      retrieved_at: null,
    },
    source_row: row,
    pnu: null,
    geometry: null,
    coordinates: null,
    mode: 'catalog_only',
    verification: 'unverified',
    review_basis: null,
    review_evidence: null,
    households: 320,
    legal_site_area: null,
    investment_availability: null,
    financial_feasibility: null,
    legal_verdict: 'needs_expert',
    raw_fields: {
      구역명칭: '고척 제4구역',
      시도: '서울특별시',
      시군구: '구로구',
      사업유형: '재개발',
      '현 사업추진단계': '05 사업시행',
      대표지번: '고척동 100',
      ...rawOverrides,
    },
  };
}

test('A04/C6 stage normalization uses lifecycle phase labels and keeps legal milestones distinct', () => {
  assert.ok(STAGE_GROUPS.length >= 6);
  assert.equal(stageGroupLabel('association'), '조합설립 단계');
  assert.equal(stageGroupLabel('project_approval'), '사업시행 단계');
  assert.equal(normalizeStageGroup('01 예정구역'), 'before_designation');
  assert.equal(normalizeStageGroup('02 정비구역'), 'zone_designated');
  assert.equal(normalizeStageGroup('조합설립인가'), 'association');
  assert.equal(normalizeStageGroup('05 사업시행'), 'project_approval');
  assert.equal(normalizeStageGroup('관리처분계획인가'), 'management_disposal');
  assert.equal(normalizeStageGroup('07 착공'), 'under_construction');
  assert.equal(normalizeStageGroup('준공인가'), 'completed');
  assert.equal(normalizeStageGroup('신탁방식 사업시행자 지정'), 'trustee_or_public');
  assert.equal(normalizeStageGroup('기타'), 'other');
});

test('C3 discovery filter matches combined region, project_type, and exact city/province', () => {
  const gangseo = catalogFacts(makeRecord(2, { 시도: '서울특별시', 시군구: '강서구', 구역명칭: '가양 재건축', 사업유형: '재건축' }));
  assert.equal(matchesDiscoveryFilter(gangseo, { q: '서울특별시 강서구' }), true);
  assert.equal(matchesDiscoveryFilter(gangseo, { q: '재건축' }), true);
  assert.equal(matchesDiscoveryFilter(gangseo, { province: '서울특별시', city: '강서구' }), true);
  assert.equal(matchesDiscoveryFilter(gangseo, { city: '서구' }), false);
});

test('A01 unified search classifies PNU, address, project/region without relaxing validation', () => {
  assert.equal(classifyAtlasSearchQuery('   '), 'empty');
  assert.equal(classifyAtlasSearchQuery('1153010600102310000'), 'pnu');
  assert.equal(classifyAtlasSearchQuery('11530-10600-10231-0000'), 'project_or_region');
  assert.equal(classifyAtlasSearchQuery('서울특별시 구로구 경인로 123'), 'address');
  assert.equal(classifyAtlasSearchQuery('고척동 100-5'), 'address');
  assert.equal(classifyAtlasSearchQuery('고척 4구역'), 'project_or_region');
  assert.equal(classifyAtlasSearchQuery('서울특별시 구로구'), 'project_or_region');
});

test('A02/A05/A06/A07 discovery filter synchronizes stageGroups, viewport, and removes normal status clutter', async () => {
  const recA = makeRecord(2);
  const recB = makeRecord(3, { 구역명칭: '잠실 제5단지', 시군구: '송파구', '현 사업추진단계': '07 착공' });
  const filter: DiscoveryFilter = { stageGroups: ['project_approval'], viewportOnly: true, location: 'located' };
  const viewport: AtlasViewport = { bounds: [126.80, 37.45, 126.90, 37.55], zoom: 15 };

  assert.equal(inViewportBounds([126.86, 37.50], viewport), true);
  assert.equal(inViewportBounds([127.10, 37.50], viewport), false);
  assert.equal(matchesDiscoveryFilter(catalogFacts(recA), filter), true);
  assert.equal(matchesDiscoveryFilter(catalogFacts(recB), filter), false);

  const catalogReply = {
    contract_version: 'atlas-r6-catalog-v1',
    mode: 'catalog_only',
    state: 'ready',
    source: recA.source_snapshot,
    total_snapshot_records: 2,
    total: 2,
    page: 1,
    page_size: 20,
    limitations: [],
    filter_options: {
      provinces: ['서울특별시'],
      cities: [
        { province: '서울특별시', name: '구로구' },
        { province: '서울특별시', name: '송파구' },
      ],
      types: ['재개발'],
      stages: ['05 사업시행', '07 착공'],
      stage_groups: [
        { id: 'project_approval', label: '사업시행인가' },
        { id: 'under_construction', label: '착공·시공 중' },
      ],
    },
    records: [recA, recB],
  };
  const projectsReply: AtlasProjects = {
    state: 'ok',
    catalog_edition: `molit:15160169:${SHA}`,
    projects: [{
      record: recA,
      position: [126.86, 37.50],
      site_id: null,
      location: {
        kind: 'reference',
        basis: 'recorded_parcel',
        pnu: '1153010600102310000',
        parcel_edition: 'parcel-v1',
        source_edition: 'src-v1',
        source_url: null,
        source_record: 'row-2',
        reference_date: null,
        address: null,
      },
    }],
    boundaries: [],
  };

  const oldWindow = globalThis.window;
  const oldDocument = globalThis.document;
  Object.assign(globalThis, {
    window: globalThis,
    document: { addEventListener: () => {}, removeEventListener: () => {}, querySelector: () => null },
    IS_REACT_ACT_ENVIRONMENT: true,
  });
  const api = createApiClient({ fetch: async () => new Response(JSON.stringify(catalogReply)) });
  let renderer!: ReactTestRenderer;
  try {
    await act(async () => {
      renderer = create(
        <NationwideCatalog
          api={api}
          active
          projects={projectsReply}
          projectFailed={false}
          registered={[]}
          bindings={{}}
          selected={recA.catalog_id}
          mapViewport={viewport}
          filter={{}}
          onFilterChange={() => {}}
          onSelect={() => {}}
          onCatalogEdition={() => {}}
        />,
      );
      await new Promise(resolve => setTimeout(resolve, 20));
    });
    const text = JSON.stringify(renderer.toJSON());
    assert.equal(text.includes('지도 위치 있음'), false);
    assert.equal(text.includes('카탈로그 기록으로 검토 가능'), false);
    assert.equal(text.includes('검토 자료 연결'), false);
    assert.equal(text.includes('고척 제4구역'), true);
    assert.equal(text.includes('잠실 제5단지'), true);
    assert.equal(text.includes('위치 정보 미제공'), true);
    await act(async () => {
      renderer.update(
        <NationwideCatalog
          api={api}
          active
          projectFailed
          registered={[]}
          bindings={{}}
          selected={recA.catalog_id}
          mapViewport={viewport}
          filter={{}}
          onFilterChange={() => {}}
          onSelect={() => {}}
          onCatalogEdition={() => {}}
        />,
      );
    });
    const failedText = JSON.stringify(renderer.toJSON());
    assert.equal(failedText.includes('지도 위치 미확인'), true);
    assert.equal(failedText.includes('위치 정보 미제공'), false);
    await act(async () => { renderer.unmount(); });
  } finally {
    Object.assign(globalThis, { window: oldWindow, document: oldDocument, IS_REACT_ACT_ENVIRONMENT: false });
  }
});

test('A08/A09/A11/A15 layer bar has no duplicate primary controls and legend starts collapsed', async () => {
  assert.equal(layerEligible('buildings', 15), true);
  assert.equal(layerEligible('buildings', 14.9), false);
  const oldWindow = globalThis.window;
  const oldDocument = globalThis.document;
  Object.assign(globalThis, {
    window: globalThis,
    document: { addEventListener: () => {}, removeEventListener: () => {}, querySelector: () => null },
    IS_REACT_ACT_ENVIRONMENT: true,
  });
  const view: AtlasViewport = { bounds: [126.8, 37.45, 126.85, 37.50], zoom: 16 };
  let latest!: ReturnType<typeof useAtlasLayers>;
  let renderer!: ReactTestRenderer;
  function Harness() {
    latest = useAtlasLayers(false, view, '', '', true, { hasProjects: true, hasSelected: true });
    return <>{latest.primaryControls}{latest.controls}{latest.legend}</>;
  }
  try {
    await act(async () => { renderer = create(<Harness />); });
    const primaryHtml = renderToStaticMarkup(<>{latest.primaryControls}</>);
    const secondaryHtml = renderToStaticMarkup(<>{latest.controls}</>);
    const legendHtml = renderToStaticMarkup(<>{latest.legend}</>);
    assert.equal(primaryHtml.includes('용도지역'), true);
    assert.equal(primaryHtml.includes('필지'), true);
    assert.equal(primaryHtml.includes('건물'), true);
    assert.equal(/<label[^>]*>.*?용도지역.*?<\/label>/.test(secondaryHtml), false);
    assert.equal(/<label[^>]*>.*?필지.*?<\/label>/.test(secondaryHtml), false);
    assert.equal(/<label[^>]*>.*?건물.*?<\/label>/.test(secondaryHtml), false);
    assert.equal(secondaryHtml.includes('행정경계'), true);
    assert.equal(legendHtml.includes('범례'), true);
    assert.equal(/<details\b[^>]*\bopen\b/.test(legendHtml), false);
    await act(async () => { renderer.unmount(); });
  } finally {
    Object.assign(globalThis, { window: oldWindow, document: oldDocument, IS_REACT_ACT_ENVIRONMENT: false });
  }
});

test('A17/A18/A19 GeographicMarket highlights target context and disables manual region input when coordinate-locked', () => {
  const api = createApiClient({ fetch: async () => new Response('{}') });
  const html = renderToStaticMarkup(
    <GeographicMarket
      api={api}
      session={null}
      location={{ label: '고척 제4구역 · 서울특별시 구로구', region: '서울특별시 구로구', point: [126.86, 37.50] }}
      adoptionBlocked={false}
      onBusy={() => {}}
      onAdopted={() => {}}
      onAdoptionError={() => {}}
    />,
  );
  assert.equal(html.includes('분석 대상'), true);
  assert.equal(html.includes('고척 제4구역'), true);
  assert.equal(html.includes('disabled=""'), true);
});

test('C2/C4/C5 viewport pagination clamps on shrink, unified discovery retains scope and catalog filters, and filter apply drops PNU q', async () => {
  const records = Array.from({ length: 25 }, (_, i) =>
    makeRecord(i + 2, { 구역명칭: `구역-${i + 1}`, 시군구: i < 3 ? '구로구' : '송파구' }),
  );
  const catalogReply = {
    contract_version: 'atlas-r6-catalog-v1',
    mode: 'catalog_only',
    state: 'ready',
    source: records[0].source_snapshot,
    total_snapshot_records: 25,
    total: 25,
    page: 1,
    page_size: 20,
    limitations: [],
    filter_options: {
      provinces: ['서울특별시'],
      cities: [{ province: '서울특별시', name: '구로구' }, { province: '서울특별시', name: '송파구' }],
      types: ['재개발'],
      stages: ['05 사업시행'],
      stage_groups: [{ id: 'project_approval', label: '사업시행 단계' }],
    },
    records: records.slice(0, 20),
  };
  const projectsReply: AtlasProjects = {
    state: 'ok',
    catalog_edition: `molit:15160169:${SHA}`,
    projects: records.map((rec, i) => ({
      record: rec,
      position: (i < 3 ? [126.88 - i * 0.01, 37.50] : [127.10, 37.51]) as [number, number],
      site_id: null,
      location: {
        kind: 'reference' as const,
        basis: 'recorded_parcel' as const,
        pnu: '1153010600102310000',
        parcel_edition: 'parcel-v1',
        source_edition: 'src-v1',
        source_url: null,
        source_record: `row-${i + 2}`,
        reference_date: null,
        address: null,
      },
    })),
    boundaries: [],
  };

  const oldWindow = globalThis.window;
  const oldDocument = globalThis.document;
  Object.assign(globalThis, {
    window: globalThis,
    document: { addEventListener: () => {}, removeEventListener: () => {}, querySelector: () => null },
    IS_REACT_ACT_ENVIRONMENT: true,
  });
  const api = createApiClient({ fetch: async () => new Response(JSON.stringify(catalogReply)) });
  let renderer!: ReactTestRenderer;
  try {
    // C2: move from wide viewport (25 items, page 2) to narrow viewport (3 items) without leaving empty list
    let filterState: DiscoveryFilter = { viewportOnly: true };
    const wideView: AtlasViewport = { bounds: [126.8, 37.4, 127.2, 37.6], zoom: 12 };
    const narrowView: AtlasViewport = { bounds: [126.8, 37.45, 126.9, 37.55], zoom: 14 };
    await act(async () => {
      renderer = create(
        <NationwideCatalog
          api={api}
          active
          projects={projectsReply}
          projectFailed={false}
          registered={[]}
          bindings={{}}
          mapViewport={wideView}
          filter={filterState}
          onFilterChange={next => { filterState = next; }}
          onUnifiedSearch={() => {}}
          onSelect={() => {}}
          onCatalogEdition={() => {}}
        />,
      );
      await new Promise(resolve => setTimeout(resolve, 20));
    });
    const nextPageBtn = renderer.root.findAllByType('button').find(b => b.children.includes('다음'));
    assert.ok(nextPageBtn);
    await act(async () => { nextPageBtn!.props.onClick(); });
    await act(async () => {
      renderer.update(
        <NationwideCatalog
          api={api}
          active
          projects={projectsReply}
          projectFailed={false}
          registered={[]}
          bindings={{}}
          mapViewport={narrowView}
          filter={filterState}
          onFilterChange={next => { filterState = next; }}
          onUnifiedSearch={() => {}}
          onSelect={() => {}}
          onCatalogEdition={() => {}}
        />,
      );
      await new Promise(resolve => setTimeout(resolve, 20));
    });
    const results = renderer.root.findByProps({ 'aria-label': '사업지 검색 결과' });
    assert.deepEqual(results.findAllByType('strong').map(name => name.children.join('')),
      ['구역-3', '구역-2', '구역-1']);

    // C5: applying filter popover while PNU is typed does NOT copy PNU into DiscoveryFilter.q
    const searchInput = renderer.root.findAllByType('input').find(i => i.props.type === 'search')!;
    await act(async () => { searchInput.props.onChange({ target: { value: '1153010600102310000' } }); });
    const filterBtn = renderer.root.findAllByType('button').find(b => b.props['aria-controls'] === 'atlas-filter-popover')!;
    await act(async () => { filterBtn.props.onClick(); });
    const applyBtn = renderer.root.findAllByType('button').find(b => b.children.includes('조건 적용'))!;
    await act(async () => { applyBtn.props.onClick(); });
    assert.equal(filterState.q, undefined);
    assert.equal(renderer.root.findAllByType('input').find(i => i.props.type === 'search')!.props.value, '1153010600102310000');

    // C4: nationwide discovery uses the same list and filter popover.
    await act(async () => {
      renderer.update(
        <NationwideCatalog
          api={api}
          active
          projects={projectsReply}
          projectFailed={false}
          registered={[]}
          bindings={{}}
          onSelect={() => {}}
          onCatalogEdition={() => {}}
        />,
      );
      await new Promise(resolve => setTimeout(resolve, 20));
    });
    const nationwide = renderer.root.findAllByType('button').find(b => b.children.includes('전국'));
    assert.equal(nationwide?.props['aria-pressed'], true);
    assert.equal(renderer.root.findAllByType('table').length, 0);
    const filters = renderer.root.findAllByType('button').find(b => b.props['aria-controls'] === 'atlas-filter-popover');
    await act(async () => { filters!.props.onClick(); });
    const filterText = JSON.stringify(renderer.toJSON());
    assert.equal(filterText.includes('검토 연결'), true);
    assert.equal(filterText.includes('지도 위치 있음'), true);
    assert.equal(filterText.includes('카탈로그 기록으로 검토 가능'), true);
    await act(async () => { renderer.unmount(); });
  } finally {
    Object.assign(globalThis, { window: oldWindow, document: oldDocument, IS_REACT_ACT_ENVIRONMENT: false });
  }
});

// The project evidence request belongs to the selected detail, not the map.
test('spatial details load once on open and abort when the selected project changes', async () => {
  const originalFetch = globalThis.fetch;
  const calls: { url: string; signal?: AbortSignal | null }[] = [];
  globalThis.fetch = async (input, init) => {
    const url = String(input);
    if (url.includes('/api/atlas/project-spatial-evidence?')) {
      calls.push({ url, signal: init?.signal });
      const catalogId = new URL(url, 'http://localhost').searchParams.get('catalog_id')!;
      return new Response(JSON.stringify({
        catalog_id: catalogId,
        catalog_edition: catalogId.slice(0, catalogId.lastIndexOf(':')),
        state: 'ready',
        boundary_state: 'single',
        boundary: { area_m2: 1000 },
        parcels: { state: 'partial', observed_count: 2, intersection_area_sum_m2: 800 },
      }));
    }
    return new Response('{}', { status: 404 });
  };
  const api = createApiClient({ fetch: async () => new Response('{}', { status: 404 }) });
  const detail = (record: CatalogRecord) => <CatalogCandidateDetails key={record.catalog_id} record={record}
    api={api} busy={false} onBack={() => {}} onSource={() => {}} />;
  let renderer!: ReactTestRenderer;
  try {
    await act(async () => { renderer = create(detail(makeRecord())); });
    assert.equal(calls.length, 0);
    const toggle = (open: boolean) => renderer.root.findByProps({ className: 'atlas-detail-spatial' })
      .props.onToggle({ currentTarget: { open } });
    await act(async () => { toggle(true); });
    assert.equal(calls.length, 1);
    assert.match(JSON.stringify(renderer.toJSON()), /필지 교차 면적 합계/);
    await act(async () => { toggle(false); });
    await act(async () => { toggle(true); });
    assert.equal(calls.length, 1);
    await act(async () => { renderer.update(detail(makeRecord(3))); });
    assert.equal(calls[0].signal?.aborted, true);
    assert.equal(calls.length, 1);
    await act(async () => { toggle(true); });
    assert.equal(calls.length, 2);
    assert.match(calls[1].url, /%3A3$/);
  } finally {
    if (renderer) await act(async () => { renderer.unmount(); });
    globalThis.fetch = originalFetch;
  }
});
