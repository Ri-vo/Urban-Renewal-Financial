import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { createApiClient, LatestRequest } from '../src/api';
import { boundIdList, catalogSiteLinks, MAX_CATALOG_ID_LIST, projectIndex, resolveCatalogLocation } from '../src/features/site-selection/NationwideCatalog';
import { atlasProjectsSchema, catalogSchema, type AtlasProjects } from '../src/features/site-selection/catalog-contract';
const data = JSON.parse(execFileSync('python', ['-c', "import json; from services.review_ui.atlas_catalog import search; print(json.dumps(search('page_size=3'), ensure_ascii=True))"], { cwd: '..', encoding: 'utf8' }));
test('actual catalog response validates and rejects fabricated geometry', async () => {
  const parsed = catalogSchema.parse(data);
  assert.equal(parsed.total, 1566); assert.equal(parsed.records[0].geometry, null);
  const client = createApiClient({ fetch: async () => new Response(JSON.stringify(data)) });
  assert.equal((await client.catalog({ q: '서울' })).records[0].catalog_id, parsed.records[0].catalog_id);
  const invalid = structuredClone(data); invalid.records[0].pnu = 'fake';
  const bad = createApiClient({ fetch: async () => new Response(JSON.stringify(invalid)) });
  await assert.rejects(bad.catalog({}), { kind: 'invalid_response' });
});
test('catalog rejects duplicate IDs and IDs bound to a different snapshot', () => {
  const duplicate = structuredClone(data);
  duplicate.records.push(duplicate.records[0]);
  assert.equal(catalogSchema.safeParse(duplicate).success, false);

  const mismatch = structuredClone(data);
  mismatch.records[0].source_snapshot.sha256 = 'a'.repeat(64);
  assert.equal(catalogSchema.safeParse(mismatch).success, false);
});
test('catalog accepts a reordered edition with a different record count', () => {
  const other = structuredClone(data);
  const sha = 'b'.repeat(64);
  other.total_snapshot_records = other.total = 3;
  other.source.sha256 = sha;
  other.records.reverse().forEach((row: typeof data.records[number], index: number) => {
    row.source_row = index + 2;
    row.catalog_id = 'molit:15160169:' + sha + ':' + row.source_row;
    row.source_snapshot.sha256 = sha;
  });
  assert.equal(catalogSchema.parse(other).total_snapshot_records, 3);
});
test('only the latest catalog search publishes', async () => {
  const request = new LatestRequest(); const published: string[] = [];
  let resolveFirst!: (value: string) => void;
  const first = request.run(() => new Promise<string>(resolve => { resolveFirst = resolve; }), outcome => { if ('value' in outcome) published.push(outcome.value); });
  await request.run(async () => 'new', outcome => { if ('value' in outcome) published.push(outcome.value); });
  resolveFirst('old'); await first; assert.deepEqual(published, ['new']);
});

test('discovery joins registered records only to unique mappings in the same catalog edition', () => {
  const [first, second, third] = catalogSchema.parse(data).records;
  const catalog_edition = 'molit:15160169:' + first.source_snapshot.sha256;
  const location = { kind: 'reference', basis: 'recorded_parcel', pnu: '1153010600102310000',
    parcel_edition: 'parcel-edition', source_edition: 'source-edition', source_url: null,
    source_record: 'record', reference_date: null, address: null } as const;
  const projects: AtlasProjects['projects'] = [
    { record: first, location, position: [126.87, 37.51], site_id: 'shared' },
    { record: second, location, position: [126.88, 37.52], site_id: 'shared' },
    { record: { ...third, verification: 'unverified' }, location, position: [126.89, 37.53], site_id: 'exact' },
  ];
  const reply: AtlasProjects = { state: 'partial', catalog_edition, projects, boundaries: [] };
  const indexed = projectIndex(reply, catalog_edition);
  assert.equal(indexed.projects.size, 3);
  assert.equal(indexed.registered.has('shared'), false);
  assert.equal(indexed.registered.get('exact')?.record.catalog_id, third.catalog_id);
  assert.equal(projectIndex(reply, 'different-edition').registered.size, 0);
  assert.equal(projectIndex({ ...reply, catalog_edition: undefined }).registered.size, 0);
  assert.equal(projectIndex({ ...reply, projects: [projects[2], { ...projects[2], record: { ...third, verification: 'ambiguous' } }] }).registered.size, 0);
});

test('unified multi-edition catalog validates records from both editions and rejects mismatches', () => {
  const parsed = catalogSchema.parse(data);
  const natSource = parsed.source;
  const regSha = 'c'.repeat(64);
  const regEdition = 'urf:regional-catalog:' + regSha;
  const regSource = {
    ...natSource, file: 'regional.jsonl', url: null, sha256: regSha,
    reference_date: null, retrieved_at: null, edition_id: regEdition, source_id: 'urf:regional-catalog',
  };
  const natEdition = 'molit:15160169:' + natSource.sha256;
  const regRecord = {
    ...structuredClone(parsed.records[0]),
    source_row: 2,
    catalog_id: regEdition + ':2',
    source_snapshot: regSource,
  };
  const unified = {
    ...structuredClone(parsed),
    sources: [natSource, regSource],
    editions: [natEdition, regEdition],
    total_snapshot_records: parsed.total_snapshot_records + 1,
    total: 2,
    records: [parsed.records[0], regRecord],
  };
  assert.equal(catalogSchema.parse(unified).records.length, 2);

  // Rejects record whose source edition is not in the unified response's allowed edition set
  const rogue = structuredClone(unified);
  rogue.records[1].source_snapshot.sha256 = 'd'.repeat(64);
  rogue.records[1].source_snapshot.edition_id = 'urf:regional-catalog:' + 'd'.repeat(64);
  rogue.records[1].catalog_id = rogue.records[1].source_snapshot.edition_id + ':2';
  assert.equal(catalogSchema.safeParse(rogue).success, false);

  // Rejects duplicate canonical IDs across unified records
  const dup = structuredClone(unified);
  dup.records[1].catalog_id = dup.records[0].catalog_id;
  assert.equal(catalogSchema.safeParse(dup).success, false);

  // Rejects duplicate sources, missing primary source, and duplicate editions
  const dupSources = structuredClone(unified);
  dupSources.sources.push(structuredClone(regSource));
  assert.equal(catalogSchema.safeParse(dupSources).success, false);

  const missingPrimary = structuredClone(unified);
  missingPrimary.sources = [regSource];
  missingPrimary.editions = [regEdition];
  missingPrimary.records = [regRecord];
  missingPrimary.total = 1;
  assert.equal(catalogSchema.safeParse(missingPrimary).success, false);

  const dupEditions = structuredClone(unified);
  dupEditions.editions = [natEdition, natEdition];
  assert.equal(catalogSchema.safeParse(dupEditions).success, false);
});

test('atlasProjectsSchema enforces catalog_edition and catalog_editions consistency', () => {
  const [first] = catalogSchema.parse(data).records;
  const natEdition = 'molit:15160169:' + first.source_snapshot.sha256;
  const regSha = 'f'.repeat(64);
  const regEdition = 'urf:regional-catalog:' + regSha;
  const location = {
    kind: 'representative', basis: 'regional_representative_parcel', pnu: '1153010600102310000',
    parcel_edition: null, source_edition: 'ed', source_url: null, source_record: '2', reference_date: null, address: null,
  } as const;
  const valid: AtlasProjects = {
    state: 'ok',
    catalog_edition: `${natEdition},${regEdition}`,
    catalog_editions: [natEdition, regEdition],
    projects: [{ record: first, location, position: [126.87, 37.51], site_id: null }],
    boundaries: [],
  };
  assert.equal(atlasProjectsSchema.safeParse(valid).success, true);

  const mismatch = structuredClone(valid);
  mismatch.catalog_edition = natEdition;
  assert.equal(atlasProjectsSchema.safeParse(mismatch).success, false);

  const dupProj = structuredClone(valid);
  dupProj.projects.push(structuredClone(valid.projects[0]));
  assert.equal(atlasProjectsSchema.safeParse(dupProj).success, false);
});

test('catalogSchema accepts matched_check_ids for authoritative membership evaluation', () => {
  const withChecks = structuredClone(data);
  withChecks.matched_check_ids = [withChecks.records[0].catalog_id];
  withChecks.records[0].location_state = 'located';
  const parsed = catalogSchema.parse(withChecks);
  assert.deepEqual(parsed.matched_check_ids, [withChecks.records[0].catalog_id]);
  assert.equal(parsed.records[0].location_state, 'located');
});

test('resolveCatalogLocation preserves backend location_state when map is unavailable and keeps incomplete unfiltered unknown', () => {
  assert.equal(resolveCatalogLocation({ location_state: 'located' }, false, false), 'located');
  assert.equal(resolveCatalogLocation({ location_state: 'unlocated' }, false, false), 'unlocated');
  assert.equal(resolveCatalogLocation({ location_state: 'unknown' }, false, true), 'unknown');
  assert.equal(resolveCatalogLocation({}, false, false), 'unknown');
  assert.equal(resolveCatalogLocation({}, false, true), 'unlocated');
  assert.equal(resolveCatalogLocation({ location_state: 'unlocated' }, true, true), 'located');
});

test('boundIdList flags >100 IDs without silent truncation', () => {
  const within = Array.from({ length: MAX_CATALOG_ID_LIST }, (_, i) => `molit:15160169:${'a'.repeat(64)}:${i + 2}`);
  assert.equal(boundIdList(within).overflow, false);
  assert.equal(boundIdList(within).value.split(',').length, MAX_CATALOG_ID_LIST);

  const oversized = [...within, `molit:15160169:${'a'.repeat(64)}:999`];
  assert.deepEqual(boundIdList(oversized), { value: '', overflow: true });
});

test('projectIndex associates markers across unified multi-edition responses', () => {
  const [first] = catalogSchema.parse(data).records;
  const natEdition = 'molit:15160169:' + first.source_snapshot.sha256;
  const regSha = 'e'.repeat(64);
  const regEdition = 'urf:regional-catalog:' + regSha;
  const regRecord = {
    ...structuredClone(first),
    source_row: 2,
    catalog_id: regEdition + ':2',
    source_snapshot: { ...first.source_snapshot, sha256: regSha, edition_id: regEdition, source_id: 'urf:regional-catalog' },
  };
  const location = {
    kind: 'representative', basis: 'regional_representative_parcel', pnu: '1153010600102310000',
    parcel_edition: null, source_edition: 'ed', source_url: null, source_record: '2', reference_date: null, address: null,
  } as const;
  const reply: AtlasProjects = {
    state: 'ok',
    catalog_edition: `${natEdition},${regEdition}`,
    catalog_editions: [natEdition, regEdition],
    projects: [
      { record: first, location, position: [126.87, 37.51], site_id: 'site-nat' },
      { record: regRecord, location, position: [126.88, 37.52], site_id: null },
    ],
    boundaries: [],
  };
  const indexed = projectIndex(reply, `${natEdition},${regEdition}`);
  assert.equal(indexed.projects.size, 2);
  assert.equal(indexed.registered.get('site-nat')?.record.catalog_id, first.catalog_id);
});
test('#328 marker-verified site link fills a missing lookup without duplicating or overriding it', () => {
  const ed = 'molit:15160169:' + 'a'.repeat(64);
  const marker = (id: string) => ({ record: { catalog_id: `${ed}:${id}` } }) as never;
  const bySite = new Map([['site-1', marker('1')], ['site-2', marker('2')], ['site-3', marker('3')]]);
  const bindings = { 'site-2': `${ed}:2`, 'site-4': `${ed}:3` };
  const counts = new Map<string, number>();
  Object.values(bindings).forEach(id => counts.set(id, (counts.get(id) ?? 0) + 1));
  const links = catalogSiteLinks(bindings, counts, bySite, [ed]);
  assert.equal(links.get(`${ed}:1`), 'site-1');   // 조회가 비었어도 marker 관계로 한 행에 연결
  assert.equal(links.get(`${ed}:2`), 'site-2');   // 조회와 marker가 같으면 하나
  assert.equal(links.get(`${ed}:3`), 'site-4');   // 조회가 이미 다른 사업지에 연결했으면 marker로 덮지 않음
  assert.equal([...links.values()].includes('site-3'), false);
});
