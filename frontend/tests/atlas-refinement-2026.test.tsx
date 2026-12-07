import assert from 'node:assert/strict';
import test from 'node:test';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { act, create, type ReactTestRenderer } from 'react-test-renderer';
import { createApiClient } from '../src/api';
import { normalizeStageGroup, STAGE_GROUPS } from '../src/features/site-selection/stage-normalization';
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

test('A04 stage normalization distinguishes construction milestones and nonstandard implementers', () => {
  assert.ok(STAGE_GROUPS.length >= 6);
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
  const filter: DiscoveryFilter = { stageGroups: ['project_approval'], viewportOnly: true, locatedOnly: true };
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
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
  const api = createApiClient({ fetch: async () => new Response(JSON.stringify(catalogReply)) });
  let renderer!: ReactTestRenderer;
  try {
    await act(async () => {
      renderer = create(
        <NationwideCatalog
          api={api}
          active
          full={false}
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
    await act(async () => { renderer.unmount(); });
  } finally {
    Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false });
  }
});

test('A08/A09/A11/A15 layer bar has no duplicate primary controls and legend starts collapsed', async () => {
  assert.equal(layerEligible('buildings', 16), true);
  assert.equal(layerEligible('buildings', 15.9), false);
  const oldWindow = globalThis.window;
  Object.assign(globalThis, { window: globalThis, IS_REACT_ACT_ENVIRONMENT: true });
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
    Object.assign(globalThis, { window: oldWindow, IS_REACT_ACT_ENVIRONMENT: false });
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
