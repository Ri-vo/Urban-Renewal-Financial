import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { resolveConstructionDurationAssumption, loadFallbackTable } from './lookup_duration_assumption.mjs';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');

function quantile(sorted, p) {
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  return lo === hi ? Number(sorted[lo].toFixed(2)) : Number((sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo)).toFixed(2));
}

function sha256File(p) {
  const hash = crypto.createHash('sha256');
  const fd = fs.openSync(p, 'r');
  const buf = Buffer.alloc(1024 * 1024);
  let bytesRead = 0;
  while ((bytesRead = fs.readSync(fd, buf, 0, buf.length, null)) > 0) {
    hash.update(buf.subarray(0, bytesRead));
  }
  fs.closeSync(fd);
  return hash.digest('hex');
}

let passed = 0;
const check = (name, fn) => {
  fn();
  passed++;
  console.log(`PASS: ${name}`);
};

// 1. Source manifest & optional local raw file SHA-256 verification
const manifest = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'source_manifest.json'), 'utf8'));
check('source_manifest_contains_seoul_bulk_sources', () => {
  const ids = new Set(manifest.sources.map(s => s.source_id));
  assert.ok(ids.has('seoul:OA-22423'));
  assert.ok(ids.has('seoul:OA-22424'));
  for (const s of manifest.sources) {
    assert.match(s.sha256, /^[0-9a-f]{64}$/);
    const fullPath = path.join(ROOT, s.local_path);
    if (fs.existsSync(fullPath)) {
      assert.equal(sha256File(fullPath), s.sha256, `SHA-256 mismatch for ${s.local_path}`);
    }
  }
});

// 2. Normalized project-level dataset invariants
const dataset = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'seoul_completed_apartments_normalized.json'), 'utf8'));
const projects = dataset.projects;
check('normalized_dataset_invariants_and_deduplication', () => {
  assert.equal(projects.length, dataset.summary.valid_projects_total);
  assert.ok(projects.length >= 4000, 'Expected >=4000 normalized Seoul apartment projects');
  const ids = new Set();
  for (const p of projects) {
    assert.ok(!ids.has(p.project_id), `Duplicate project_id: ${p.project_id}`);
    ids.add(p.project_id);
    assert.ok(p.households >= 30);
    assert.ok(p.max_above_ground_floors >= 5);
    assert.ok(p.max_underground_floors >= 0 && p.max_underground_floors <= 12);
    assert.ok(p.gross_floor_area_m2 > 0);
    assert.ok(p.duration_months >= 6 && p.duration_months <= 120);
    // Independent date arithmetic recomputation
    const days = Math.round((Date.parse(p.use_approval_date + 'T00:00:00Z') - Date.parse(p.construction_start_date + 'T00:00:00Z')) / 86400000);
    assert.equal(p.duration_days, days);
    assert.equal(p.duration_months, Number((days / 30.4375).toFixed(2)));
  }
});

// 3. Independent descriptive statistics recomputation against fallback_lookup_table.json
const table = loadFallbackTable();
check('independent_benchmark_recomputation_and_sample_gates', () => {
  const modern = projects.filter(p => p.use_approval_year >= 2015);
  assert.equal(modern.length, table.cohort_n);
  // Verify Rule 1 cells independently
  for (const [cellKey, expected] of Object.entries(table.rule_1_scale_x_underground.cells)) {
    assert.ok(expected.n >= 25, `Cell ${cellKey} below n=25 gate: ${expected.n}`);
    const [scaleKey, underKey] = cellKey.split(' | ');
    const matched = modern.filter(p => {
      const sk = p.households < 100 ? 'small_30_99' : p.households < 300 ? 'mid_small_100_299' : p.households < 1000 ? 'mid_large_300_999' : 'mega_1000_plus';
      const uk = p.max_underground_floors >= 3 ? 'B3+' : 'B0-B2';
      return sk === scaleKey && uk === underKey;
    }).map(p => p.duration_months).sort((a, b) => a - b);
    assert.equal(matched.length, expected.n);
    assert.equal(quantile(matched, 0.25), expected.p25);
    assert.equal(quantile(matched, 0.50), expected.median);
    assert.equal(quantile(matched, 0.75), expected.p75);
    assert.equal(quantile(matched, 0.90), expected.p90);
  }
  // Verify Rule 0 high-rise override independently
  const hr = modern.filter(p => p.max_above_ground_floors >= 36).map(p => p.duration_months).sort((a, b) => a - b);
  assert.equal(hr.length, table.rule_0_highrise_override.stats.n);
  assert.equal(quantile(hr, 0.50), table.rule_0_highrise_override.stats.median);
});

// 4. Fallback rule resolution & real URF anchor checks (Gocheok4 & Sindang10)
check('fallback_rule_hierarchy_and_anchor_alignment', () => {
  const r0 = resolveConstructionDurationAssumption({ households: 800, max_above_ground_floors: 42, max_underground_floors: 4 }, table);
  assert.equal(r0.rule_id, 'rule_0_highrise_override');
  assert.equal(r0.evidence_status, 'assumed');
  assert.equal(r0.base_months_p50, 43.99);

  // Gocheok4 anchor: 983 units, B3, ~25F (contractual 38-39m)
  const gocheok = resolveConstructionDurationAssumption({ households: 983, max_above_ground_floors: 25, max_underground_floors: 3 }, table);
  assert.equal(gocheok.rule_id, 'rule_1_scale_x_underground');
  assert.equal(gocheok.cell_key, 'mid_large_300_999 | B3+');
  assert.ok(gocheok.base_months_p50 <= 39 && gocheok.p75_months >= 38);

  // Sindang10 anchor: 1,423 units, B4, 35F (contractual 42m)
  const sindang = resolveConstructionDurationAssumption({ households: 1423, max_above_ground_floors: 35, max_underground_floors: 4 }, table);
  assert.equal(sindang.rule_id, 'rule_1_scale_x_underground');
  assert.equal(sindang.cell_key, 'mega_1000_plus | B3+');
  assert.ok(sindang.base_months_p50 <= 42 && sindang.p75_months >= 42);

  // Rule 2: GFA x Underground fallback
  const r2 = resolveConstructionDurationAssumption({ gross_floor_area_m2: 120000, max_underground_floors: 3 }, table);
  assert.equal(r2.rule_id, 'rule_2_gfa_x_underground');

  // Rule 3a: Households only
  const r3a = resolveConstructionDurationAssumption({ households: 650 }, table);
  assert.equal(r3a.rule_id, 'rule_3a_households_only');

  // Rule 3b: GFA only
  const r3b = resolveConstructionDurationAssumption({ gross_floor_area_m2: 80000 }, table);
  assert.equal(r3b.rule_id, 'rule_3b_gfa_only');

  // Rule 4: Above-ground floors only
  const r4 = resolveConstructionDurationAssumption({ max_above_ground_floors: 29 }, table);
  assert.equal(r4.rule_id, 'rule_4_above_ground_only');

  // Rule 5: No physical specs
  const r5 = resolveConstructionDurationAssumption({}, table);
  assert.equal(r5.rule_id, 'rule_5_coarse_redevelopment_prior');
  assert.equal(r5.specificity, 'low');
});

console.log(`ALL R3 VALIDATION CHECKS PASSED (${passed}/${passed}).`);
