import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');
const { projects } = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'seoul_completed_apartments_normalized.json'), 'utf8'));

function quantile(sorted, p) {
  if (!sorted.length) return null;
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  return lo === hi ? Number(sorted[lo].toFixed(2)) : Number((sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo)).toFixed(2));
}
function stats(rows) {
  const vals = rows.map(r => r.duration_months).sort((a, b) => a - b);
  if (!vals.length) return { n: 0 };
  const p25 = quantile(vals, 0.25), p75 = quantile(vals, 0.75);
  return {
    n: vals.length,
    p10: quantile(vals, 0.10),
    p25,
    median: quantile(vals, 0.50),
    p75,
    p90: quantile(vals, 0.90),
    iqr: Number((p75 - p25).toFixed(2)),
  };
}
function groupBy(rows, fn, order = null) {
  const m = new Map();
  for (const r of rows) {
    const k = fn(r);
    if (!m.has(k)) m.set(k, []);
    m.get(k).push(r);
  }
  const keys = order ? order.filter(k => m.has(k)) : [...m.keys()].sort();
  return keys.map(k => ({ bucket: k, ...stats(m.get(k)) }));
}

const m2015 = projects.filter(p => p.use_approval_year >= 2015);
const m2020 = projects.filter(p => p.use_approval_year >= 2020);

const scale4 = p => p.households < 100 ? '30-99' : p.households < 300 ? '100-299' : p.households < 1000 ? '300-999' : '1000+';
const under2 = p => p.max_underground_floors >= 3 ? 'B3+' : 'B0-B2';
const height2 = p => p.max_above_ground_floors >= 26 ? '26F+' : '5-25F';
const highrise36 = p => p.max_above_ground_floors >= 36 ? '36F+' : (p.max_above_ground_floors >= 26 ? '26-35F' : '5-25F');

// 1. Test 3-way split (scale4 x under2 x height2) for sparsity
const threeWay = groupBy(m2015, p => `${scale4(p)} | ${under2(p)} | ${height2(p)}`);

// 2. Test whether 36F+ super-tall add-on is justified (n >= 25 & meaningful delta over 26-35F)
const byHeight2015 = groupBy(m2015.filter(p => p.households >= 100), highrise36, ['5-25F', '26-35F', '36F+']);

// 3. Test 2020-2026 sensitivity for proposed primary table (scale4 x under2)
const scaleUnder2020 = groupBy(
  m2020,
  p => `${scale4(p)} | ${under2(p)}`,
  ['30-99', '100-299', '300-999', '1000+'].flatMap(s => ['B0-B2', 'B3+'].map(u => `${s} | ${u}`))
);

// 4. Test whether B3 vs B4+ differs meaningfully within >=300 units
const b3vsb4 = groupBy(
  m2015.filter(p => p.households >= 300 && p.max_underground_floors >= 3),
  p => p.max_underground_floors >= 4 ? 'B4+' : 'B3',
  ['B3', 'B4+']
);

// 5. Test Gangnam/Core vs Outer Seoul (location check - should we add location? Let's test!)
const coreDistricts = new Set(['강남구', '서초구', '송파구', '용산구', '성동구', '마포구', '영등포구', '양천구']);
const byLocationGe300 = groupBy(
  m2015.filter(p => p.households >= 300),
  p => coreDistricts.has(p.district) ? 'seoul_core_8gu' : 'seoul_other_17gu',
  ['seoul_core_8gu', 'seoul_other_17gu']
);

// 6. Test 300-499 vs 500-999 within B0-B2 and B3+
const split300_500 = groupBy(
  m2015.filter(p => p.households >= 300 && p.households < 1000),
  p => `${p.households < 500 ? '300-499' : '500-999'} | ${under2(p)}`
);

const checks = {
  three_way_sparsity_check_2015_2026: threeWay,
  height_ge100_2015_2026: byHeight2015,
  scale_x_under_2020_2026_sensitivity: scaleUnder2020,
  b3_vs_b4_ge300_2015_2026: b3vsb4,
  seoul_core_vs_outer_ge300_2015_2026: byLocationGe300,
  split_300_499_vs_500_999_by_under: split300_500,
};

fs.writeFileSync(path.join(DATA_DIR, 'classification_justification_checks.json'), JSON.stringify(checks, null, 2), 'utf8');
console.log(JSON.stringify(checks, null, 2));
