import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');

const dataset = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'seoul_completed_apartments_normalized.json'), 'utf8'));
const redevel = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'redevelopment_schedules_existing.json'), 'utf8'));
const contractual = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'contractual_durations_opendart.json'), 'utf8'));

const projects = dataset.projects;

function quantile(sorted, p) {
  if (!sorted.length) return null;
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  if (lo === hi) return Number(sorted[lo].toFixed(2));
  return Number((sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo)).toFixed(2));
}

function stats(rows) {
  const vals = rows.map(r => r.duration_months).filter(x => Number.isFinite(x)).sort((a, b) => a - b);
  if (!vals.length) return { n: 0 };
  const p25 = quantile(vals, 0.25);
  const p75 = quantile(vals, 0.75);
  return {
    n: vals.length,
    min: Number(vals[0].toFixed(2)),
    p10: quantile(vals, 0.10),
    p25,
    median: quantile(vals, 0.50),
    p75,
    p90: quantile(vals, 0.90),
    max: Number(vals[vals.length - 1].toFixed(2)),
    iqr: Number((p75 - p25).toFixed(2)),
  };
}

function groupBy(rows, fn, order = null) {
  const map = new Map();
  for (const r of rows) {
    const k = fn(r);
    if (!map.has(k)) map.set(k, []);
    map.get(k).push(r);
  }
  const keys = order ? order.filter(k => map.has(k)) : [...map.keys()].sort();
  return keys.map(k => ({ bucket: k, ...stats(map.get(k)) }));
}

const eraBucket = p => {
  if (p.use_approval_year < 2005) return 'pre_2005';
  if (p.use_approval_year <= 2014) return '2005_2014';
  if (p.use_approval_year <= 2019) return '2015_2019';
  return '2020_2026';
};

const unitBucket = p => {
  const u = p.households;
  if (u < 100) return '30-99';
  if (u < 300) return '100-299';
  if (u < 500) return '300-499';
  if (u < 1000) return '500-999';
  if (u < 2000) return '1000-1999';
  return '2000+';
};

const gfaBucket = p => {
  const g = p.gross_floor_area_m2;
  if (g < 15000) return '<15k_m2';
  if (g < 50000) return '15k-50k_m2';
  if (g < 100000) return '50k-100k_m2';
  if (g < 200000) return '100k-200k_m2';
  return '200k+_m2';
};

const aboveBucket = p => {
  const f = p.max_above_ground_floors;
  if (f <= 15) return '5-15F';
  if (f <= 25) return '16-25F';
  if (f <= 35) return '26-35F';
  return '36F+';
};

const underBucket = p => {
  const u = p.max_underground_floors;
  if (u <= 1) return 'B0-B1';
  if (u === 2) return 'B2';
  if (u === 3) return 'B3';
  return 'B4+';
};

const UNIT_ORDER = ['30-99', '100-299', '300-499', '500-999', '1000-1999', '2000+'];
const GFA_ORDER = ['<15k_m2', '15k-50k_m2', '50k-100k_m2', '100k-200k_m2', '200k+_m2'];
const ABOVE_ORDER = ['5-15F', '16-25F', '26-35F', '36F+'];
const UNDER_ORDER = ['B0-B1', 'B2', 'B3', 'B4+'];
const ERA_ORDER = ['pre_2005', '2005_2014', '2015_2019', '2020_2026'];

// 1. Era comparison across ALL 4,255 projects and across >=100-unit projects
const modern2015 = projects.filter(p => p.use_approval_year >= 2015);
const modern2015Ge100 = modern2015.filter(p => p.households >= 100);
const modern2015Ge300 = modern2015.filter(p => p.households >= 300);

// 2. Check year-by-year trend (2010-2024) for >=100 units
const yearlyGe100 = groupBy(
  projects.filter(p => p.use_approval_year >= 2010 && p.households >= 100),
  p => String(p.use_approval_year)
);

// 3. Check 2D cross-tabs on modern 2015-2024 cohort:
// (a) Households tier x Underground depth (B0-B2 vs B3+)
const scaleTier3 = p => {
  if (p.households < 100) return 'small_30_99';
  if (p.households < 300) return 'mid_small_100_299';
  if (p.households < 1000) return 'mid_large_300_999';
  return 'mega_1000_plus';
};
const SCALE3_ORDER = ['small_30_99', 'mid_small_100_299', 'mid_large_300_999', 'mega_1000_plus'];

const under2 = p => (p.max_underground_floors >= 3 ? 'B3+' : 'B0-B2');
const above2 = p => (p.max_above_ground_floors >= 26 ? '26F+' : '5-25F');

const crossScaleUnder2015 = groupBy(
  modern2015,
  p => `${scaleTier3(p)} | ${under2(p)}`,
  SCALE3_ORDER.flatMap(s => ['B0-B2', 'B3+'].map(u => `${s} | ${u}`))
);

const crossScaleAbove2015 = groupBy(
  modern2015,
  p => `${scaleTier3(p)} | ${above2(p)}`,
  SCALE3_ORDER.flatMap(s => ['5-25F', '26F+'].map(a => `${s} | ${a}`))
);

// Also check GFA x Underground depth (B0-B2 vs B3+) on modern 2015-2024 cohort
const gfaTier3 = p => {
  if (p.gross_floor_area_m2 < 15000) return '<15k_m2';
  if (p.gross_floor_area_m2 < 50000) return '15k-50k_m2';
  if (p.gross_floor_area_m2 < 150000) return '50k-150k_m2';
  return '150k+_m2';
};
const GFA3_ORDER = ['<15k_m2', '15k-50k_m2', '50k-150k_m2', '150k+_m2'];
const crossGfaUnder2015 = groupBy(
  modern2015,
  p => `${gfaTier3(p)} | ${under2(p)}`,
  GFA3_ORDER.flatMap(g => ['B0-B2', 'B3+'].map(u => `${g} | ${u}`))
);

// 4. Compare source_tier (recap multi-building vs title single-building) controlling for scale
const bySourceTier2015 = groupBy(modern2015, p => `${scaleTier3(p)} | ${p.source_tier}`);

// 5. Cross-check regional redevelopment/reconstruction catalog (Gyeonggi+Daegu+Gangwon) by household scale & project type
const redevelValid = redevel.records.filter(r => r.construction_months !== null && r.construction_months >= 6 && r.construction_months <= 120);
const redevelRecent2015 = redevelValid.filter(r => r.completion_date >= '2015-01-01');
const redevelByScale = groupBy(
  redevelRecent2015.filter(r => r.planned_households && r.planned_households >= 30),
  r => {
    const u = r.planned_households;
    if (u < 300) return '30-299';
    if (u < 1000) return '300-999';
    return '1000+';
  },
  ['30-299', '300-999', '1000+']
);
const redevelByTypeRecent = groupBy(
  redevelRecent2015,
  r => (/재개발/.test(r.project_type) ? 'redevelopment' : (/재건축/.test(r.project_type) ? 'reconstruction' : 'other')),
  ['redevelopment', 'reconstruction', 'other']
);
// Also check median household size of redevelopment vs reconstruction in recent Gyeonggi/Daegu/Gangwon!
const redevelTypeUnits = {};
for (const t of ['redevelopment', 'reconstruction']) {
  const arr = redevelRecent2015
    .filter(r => (t === 'redevelopment' ? /재개발/.test(r.project_type) : /재건축/.test(r.project_type)) && r.planned_households > 0)
    .map(r => r.planned_households)
    .sort((a, b) => a - b);
  redevelTypeUnits[t] = { n_with_units: arr.length, median_units: quantile(arr, 0.50), p75_units: quantile(arr, 0.75) };
}

const output = {
  generated_at_utc: new Date().toISOString(),
  all_years_overall: stats(projects),
  all_years_by_era: groupBy(projects, eraBucket, ERA_ORDER),
  all_years_ge100_by_era: groupBy(projects.filter(p => p.households >= 100), eraBucket, ERA_ORDER),
  yearly_2010_2026_ge100: yearlyGe100,
  modern_2015_2026: {
    overall_all_30plus: stats(modern2015),
    overall_100plus: stats(modern2015Ge100),
    overall_300plus: stats(modern2015Ge300),
    by_households: groupBy(modern2015, unitBucket, UNIT_ORDER),
    by_gfa: groupBy(modern2015, gfaBucket, GFA_ORDER),
    by_above_ground_floors: groupBy(modern2015, aboveBucket, ABOVE_ORDER),
    by_underground_floors: groupBy(modern2015, underBucket, UNDER_ORDER),
    by_scale_x_underground: crossScaleUnder2015,
    by_scale_x_above_ground: crossScaleAbove2015,
    by_gfa_x_underground: crossGfaUnder2015,
    by_scale_x_source_tier: bySourceTier2015,
  },
  all_years_by_households: groupBy(projects, unitBucket, UNIT_ORDER),
  all_years_by_gfa: groupBy(projects, gfaBucket, GFA_ORDER),
  all_years_by_underground: groupBy(projects, underBucket, UNDER_ORDER),
  all_years_by_above_ground: groupBy(projects, aboveBucket, ABOVE_ORDER),
  regional_redevelopment_cross_validation: {
    recent_2015_plus_overall: stats(redevelRecent2015.map(r => ({ duration_months: r.construction_months }))),
    recent_2015_plus_by_scale: redevelByScale.map(x => x),
    recent_2015_plus_by_type: redevelByTypeRecent,
    recent_2015_plus_type_household_scale: redevelTypeUnits,
  },
  contractual_opendart_comparators: contractual,
};

// Fix redevelByScale & redevelByTypeRecent stats (map construction_months -> duration_months)
output.regional_redevelopment_cross_validation.recent_2015_plus_by_scale = groupBy(
  redevelRecent2015.filter(r => r.planned_households && r.planned_households >= 30).map(r => ({ ...r, duration_months: r.construction_months })),
  r => (r.planned_households < 300 ? '30-299' : (r.planned_households < 1000 ? '300-999' : '1000+')),
  ['30-299', '300-999', '1000+']
);
output.regional_redevelopment_cross_validation.recent_2015_plus_by_type = groupBy(
  redevelRecent2015.map(r => ({ ...r, duration_months: r.construction_months })),
  r => (/재개발/.test(r.project_type) ? 'redevelopment' : (/재건축/.test(r.project_type) ? 'reconstruction' : 'other')),
  ['redevelopment', 'reconstruction', 'other']
);

fs.writeFileSync(path.join(DATA_DIR, 'duration_benchmarks.json'), JSON.stringify(output, null, 2), 'utf8');
console.log(JSON.stringify(output, null, 2));
