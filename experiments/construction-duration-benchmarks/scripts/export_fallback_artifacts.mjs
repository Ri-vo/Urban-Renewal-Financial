import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');

const benchmarks = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'duration_benchmarks.json'), 'utf8'));
const checks = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'classification_justification_checks.json'), 'utf8'));

const m = benchmarks.modern_2015_2026;
const toMap = arr => Object.fromEntries(arr.map(x => [x.bucket, x]));

const fallbackTable = {
  schema_version: 'urf-construction-duration-benchmark-v1',
  cohort: 'seoul_completed_apartments_2015_2026',
  cohort_n: m.overall_all_30plus.n,
  methodology: 'descriptive_statistics_only_no_ml_no_regression',
  evidence_status_for_finance: 'assumed',
  selection_gates: {
    min_cell_sample_size: 25,
    min_meaningful_median_delta_months: 3.0,
  },
  rule_0_highrise_override: {
    condition: 'max_above_ground_floors >= 36 AND (households >= 100 OR gross_floor_area_m2 >= 15000)',
    stats: toMap(m.by_above_ground_floors)['36F+'],
  },
  rule_1_scale_x_underground: {
    condition: 'households >= 30 AND max_underground_floors IS NOT NULL',
    cells: toMap(m.by_scale_x_underground),
    recent_2020_2026_sensitivity: toMap(checks.scale_x_under_2020_2026_sensitivity),
  },
  rule_2_gfa_x_underground: {
    condition: 'gross_floor_area_m2 > 0 AND max_underground_floors IS NOT NULL',
    cells: toMap(m.by_gfa_x_underground),
  },
  rule_3a_households_only: {
    condition: 'households >= 30',
    cells: {
      '30-99': toMap(m.by_households)['30-99'],
      '100-299': toMap(m.by_households)['100-299'],
      '300-499': toMap(m.by_households)['300-499'],
      '500-999': toMap(m.by_households)['500-999'],
      '1000+': (() => {
        const s = m.by_scale_x_underground.filter(x => x.bucket.startsWith('mega_1000_plus'));
        // Compute exact 1000+ from normalized dataset via by_scale_x_source_tier? Better: load directly from normalized projects
        return null;
      })(),
    },
  },
  rule_3b_gfa_only: {
    condition: 'gross_floor_area_m2 > 0',
    cells: toMap(m.by_gfa),
  },
  rule_4_above_ground_only: {
    condition: 'max_above_ground_floors >= 5',
    cells: toMap(m.by_above_ground_floors),
  },
  rule_5_coarse_redevelopment_prior: {
    condition: 'no_physical_specs_available (redevelopment/reconstruction complex >=300 units prior)',
    stats: m.overall_300plus,
  },
};

// Fill exact 1000+ 1D stats directly from normalized dataset
const { projects } = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'seoul_completed_apartments_normalized.json'), 'utf8'));
const mega = projects.filter(p => p.use_approval_year >= 2015 && p.households >= 1000).map(p => p.duration_months).sort((a, b) => a - b);
const q = (arr, p) => {
  const idx = (arr.length - 1) * p;
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  return lo === hi ? Number(arr[lo].toFixed(2)) : Number((arr[lo] + (arr[hi] - arr[lo]) * (idx - lo)).toFixed(2));
};
const p25 = q(mega, 0.25), p75 = q(mega, 0.75);
fallbackTable.rule_3a_households_only.cells['1000+'] = {
  bucket: '1000+',
  n: mega.length,
  min: Number(mega[0].toFixed(2)),
  p10: q(mega, 0.10),
  p25,
  median: q(mega, 0.50),
  p75,
  p90: q(mega, 0.90),
  max: Number(mega[mega.length - 1].toFixed(2)),
  iqr: Number((p75 - p25).toFixed(2)),
};

fs.writeFileSync(path.join(DATA_DIR, 'fallback_lookup_table.json'), JSON.stringify(fallbackTable, null, 2), 'utf8');

// Export flat CSV of all benchmark tables for spreadsheet / R3 inspection
const rows = [['table', 'cohort', 'bucket', 'n', 'min', 'p10', 'p25', 'median', 'p75', 'p90', 'max', 'iqr']];
const pushRows = (table, cohort, list) => {
  for (const r of list) {
    rows.push([table, cohort, r.bucket, r.n, r.min ?? '', r.p10 ?? '', r.p25 ?? '', r.median ?? '', r.p75 ?? '', r.p90 ?? '', r.max ?? '', r.iqr ?? '']);
  }
};
pushRows('era', '1960_2026_all', benchmarks.all_years_by_era);
pushRows('era_ge100', '1960_2026_ge100', benchmarks.all_years_ge100_by_era);
pushRows('scale_x_underground', '2015_2026', m.by_scale_x_underground);
pushRows('scale_x_underground', '2020_2026_sensitivity', checks.scale_x_under_2020_2026_sensitivity);
pushRows('gfa_x_underground', '2015_2026', m.by_gfa_x_underground);
pushRows('households_1d', '2015_2026', m.by_households);
pushRows('gfa_1d', '2015_2026', m.by_gfa);
pushRows('above_ground_1d', '2015_2026', m.by_above_ground_floors);
pushRows('underground_1d', '2015_2026', m.by_underground_floors);
pushRows('regional_redevelopment_scale', '2015_2026_gg_dg_gw', benchmarks.regional_redevelopment_cross_validation.recent_2015_plus_by_scale);
pushRows('regional_redevelopment_type', '2015_2026_gg_dg_gw', benchmarks.regional_redevelopment_cross_validation.recent_2015_plus_by_type);

fs.writeFileSync(path.join(DATA_DIR, 'benchmark_tables.csv'), '\uFEFF' + rows.map(r => r.join(',')).join('\n') + '\n', 'utf8');
console.log('Exported fallback_lookup_table.json and benchmark_tables.csv (' + (rows.length - 1) + ' rows)');
