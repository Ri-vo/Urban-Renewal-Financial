import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import test from 'node:test';
import { createApiClient, LatestRequest } from '../src/api';
import { projectIndex } from '../src/features/site-selection/NationwideCatalog';
import { catalogSchema, type AtlasProjects } from '../src/features/site-selection/catalog-contract';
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
