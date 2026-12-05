import fs from 'node:fs';
import path from 'node:path';

const DEFAULT_TABLE_PATH = path.resolve(import.meta.dirname, '..', 'data', 'fallback_lookup_table.json');

export function loadFallbackTable(tablePath = DEFAULT_TABLE_PATH) {
  return JSON.parse(fs.readFileSync(tablePath, 'utf8'));
}

/**
 * Deterministic, descriptive-statistics-only construction duration assumption lookup.
 * Research-only artifact for subsequent R3 validation; NOT integrated into production Finance.
 */
export function resolveConstructionDurationAssumption(input = {}, table = loadFallbackTable()) {
  const households = Number.isFinite(input.households) && input.households > 0 ? input.households : null;
  const gfa = Number.isFinite(input.gross_floor_area_m2) && input.gross_floor_area_m2 > 0 ? input.gross_floor_area_m2 : null;
  const above = Number.isFinite(input.max_above_ground_floors) && input.max_above_ground_floors > 0 ? input.max_above_ground_floors : null;
  const under = Number.isFinite(input.max_underground_floors) && input.max_underground_floors >= 0 ? input.max_underground_floors : null;

  const pack = (ruleId, cellKey, stats, specificity, note) => ({
    rule_id: ruleId,
    cell_key: cellKey,
    specificity,
    evidence_status: 'assumed',
    duration_semantics: 'observed_physical_construction_period_start_to_use_approval',
    cohort: table.cohort,
    sample_n: stats.n,
    base_months_p50: stats.median,
    base_months_rounded: Math.round(stats.median),
    p25_months: stats.p25,
    p75_months: stats.p75,
    p90_months: stats.p90,
    note,
  });

  // Rule 0: High-rise override (36F+ with apartment project scale)
  if (above !== null && above >= 36 && ((households !== null && households >= 100) || (gfa !== null && gfa >= 15000))) {
    return pack('rule_0_highrise_override', '36F+', table.rule_0_highrise_override.stats, 'high',
      'High-rise >=36F override justified by n=35 and +7.5m median shift over 26-35F.');
  }

  const underTier = under !== null ? (under >= 3 ? 'B3+' : 'B0-B2') : null;

  // Rule 1: Households x Underground Depth
  if (households !== null && households >= 30 && underTier !== null) {
    const scaleKey = households < 100 ? 'small_30_99'
      : households < 300 ? 'mid_small_100_299'
      : households < 1000 ? 'mid_large_300_999'
      : 'mega_1000_plus';
    const cellKey = `${scaleKey} | ${underTier}`;
    return pack('rule_1_scale_x_underground', cellKey, table.rule_1_scale_x_underground.cells[cellKey], 'high',
      'Primary lookup: household scale x underground depth (all cells n>=27, underground delta +4.5m to +11.5m).');
  }

  // Rule 2: GFA x Underground Depth
  if (gfa !== null && underTier !== null) {
    const gfaKey = gfa < 15000 ? '<15k_m2'
      : gfa < 50000 ? '15k-50k_m2'
      : gfa < 150000 ? '50k-150k_m2'
      : '150k+_m2';
    const cellKey = `${gfaKey} | ${underTier}`;
    return pack('rule_2_gfa_x_underground', cellKey, table.rule_2_gfa_x_underground.cells[cellKey], 'high',
      'Secondary lookup: GFA x underground depth (all cells n>=25).');
  }

  // Rule 3a: Households only
  if (households !== null && households >= 30) {
    const hKey = households < 100 ? '30-99'
      : households < 300 ? '100-299'
      : households < 500 ? '300-499'
      : households < 1000 ? '500-999'
      : '1000+';
    return pack('rule_3a_households_only', hKey, table.rule_3a_households_only.cells[hKey], 'medium',
      'Fallback without underground floor count; underground depth B3+ typically adds +4.5m to +6.8m.');
  }

  // Rule 3b: GFA only
  if (gfa !== null) {
    const gKey = gfa < 15000 ? '<15k_m2'
      : gfa < 50000 ? '15k-50k_m2'
      : gfa < 100000 ? '50k-100k_m2'
      : gfa < 200000 ? '100k-200k_m2'
      : '200k+_m2';
    return pack('rule_3b_gfa_only', gKey, table.rule_3b_gfa_only.cells[gKey], 'medium',
      'Fallback using GFA only without underground floor count.');
  }

  // Rule 4: Above-ground floor count only
  if (above !== null && above >= 5) {
    const aKey = above <= 15 ? '5-15F' : above <= 25 ? '16-25F' : above <= 35 ? '26-35F' : '36F+';
    return pack('rule_4_above_ground_only', aKey, table.rule_4_above_ground_only.cells[aKey], 'low_medium',
      'Fallback using above-ground floor count only.');
  }

  // Rule 5: Coarse redevelopment/reconstruction prior
  return pack('rule_5_coarse_redevelopment_prior', 'seoul_2015_2026_ge300', table.rule_5_coarse_redevelopment_prior.stats, 'low',
    'Coarse fallback for redevelopment/reconstruction projects when no physical specs are available; do not treat as site-specific.');
}
