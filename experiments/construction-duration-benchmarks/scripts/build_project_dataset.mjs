import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const BULK_DIR = path.join(ROOT, 'local-data', 'building-register-bulk');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');
const MANIFEST_PATH = path.join(DATA_DIR, 'source_manifest.json');
fs.mkdirSync(DATA_DIR, { recursive: true });

const RECAP_PATH = path.join(BULK_DIR, 'seoul_OA-22423_recap_title.csv');
const TITLE_PATH = path.join(BULK_DIR, 'seoul_OA-22424_title.csv');

function parseCsvLine(line) {
  const out = [];
  let cur = '';
  let inQ = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (inQ) {
      if (ch === '"') {
        if (line[i + 1] === '"') { cur += '"'; i++; }
        else inQ = false;
      } else cur += ch;
    } else {
      if (ch === '"') inQ = true;
      else if (ch === ',') { out.push(cur); cur = ''; }
      else cur += ch;
    }
  }
  out.push(cur);
  return out;
}

function parseIsoDate(raw) {
  if (!raw) return null;
  const s = String(raw).trim();
  if (!s || s === '0' || s === '00000000') return null;
  let y, m, d;
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    [y, m, d] = s.split('-').map(Number);
  } else if (/^\d{8}$/.test(s)) {
    y = Number(s.slice(0, 4));
    m = Number(s.slice(4, 6));
    d = Number(s.slice(6, 8));
  } else {
    return null;
  }
  if (y < 1960 || y > 2026 || m < 1 || m > 12 || d < 1 || d > 31) return null;
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) return null;
  return `${String(y).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function daysBetween(d1, d2) {
  if (!d1 || !d2) return null;
  return Math.round((Date.parse(d2 + 'T00:00:00Z') - Date.parse(d1 + 'T00:00:00Z')) / 86400000);
}

function num(v) {
  if (v === undefined || v === null) return null;
  const s = String(v).replace(/,/g, '').trim();
  if (!s) return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

function intOrNull(v) {
  const n = num(v);
  return n === null ? null : Math.round(n);
}

function makeSiteKey(sigungu, bjdong, platGb, bun, ji) {
  const b = String(bun || '').trim().padStart(4, '0');
  const j = String(ji || '').trim().padStart(4, '0');
  return `${String(sigungu || '').trim()}|${String(bjdong || '').trim()}|${String(platGb || '').trim()}|${b}|${j}`;
}

function isApartmentUse(mainUse, etcUse) {
  const m = String(mainUse || '').trim();
  const e = String(etcUse || '').trim();
  if (m !== '공동주택') return false;
  if (/기숙사/.test(e) && !/아파트/.test(e)) return false;
  if (/(다세대|연립|원룸형|도시형생활주택\(단지형다세대\)|도시형생활주택\(단지형연립\))/.test(e) && !/아파트/.test(e)) return false;
  return true;
}

async function streamEucKrCsv(filePath, onRow) {
  const decoder = new TextDecoder('euc-kr');
  const stream = fs.createReadStream(filePath, { highWaterMark: 1024 * 1024 });
  let leftover = '';
  let header = null;
  let idx = null;
  let lineNo = 0;

  for await (const chunk of stream) {
    const text = leftover + decoder.decode(chunk, { stream: true });
    const lines = text.split(/\r?\n/);
    leftover = lines.pop() ?? '';
    for (const line of lines) {
      if (!line) continue;
      lineNo++;
      const cols = parseCsvLine(line);
      if (!header) {
        header = cols;
        idx = Object.fromEntries(header.map((c, i) => [c, i]));
      } else {
        onRow(cols, idx, lineNo);
      }
    }
  }
  const tail = leftover + decoder.decode();
  if (tail.trim()) {
    lineNo++;
    const cols = parseCsvLine(tail);
    if (header) onRow(cols, idx, lineNo);
  }
  return lineNo - 1;
}

async function main() {
  const manifest = fs.existsSync(MANIFEST_PATH) ? JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf8')) : { sources: [] };
  const recapMeta = manifest.sources.find(s => s.source_id === 'seoul:OA-22423') || {};
  const titleMeta = manifest.sources.find(s => s.source_id === 'seoul:OA-22424') || {};

  // Step 1: Read OA-22423 Recap Title (총괄표제부)
  console.log('Reading OA-22423 recap title...');
  const recapBySite = new Map();
  let recapTotalRows = 0;
  let recapAptRawRows = 0;
  await streamEucKrCsv(RECAP_PATH, (r, idx, lineNo) => {
    recapTotalRows++;
    const mainUse = r[idx['주용도코드명']] || '';
    const etcUse = r[idx['기타용도내용']] || '';
    if (!isApartmentUse(mainUse, etcUse)) return;
    recapAptRawRows++;

    const siteKey = makeSiteKey(
      r[idx['시군구코드명']], r[idx['법정동코드명']], r[idx['대지구분코드명']],
      r[idx['주지번']], r[idx['부지번']]
    );
    const rec = {
      source_row: lineNo,
      recap_pk: (r[idx['건축물대장일련번호']] || '').trim(),
      site_key: siteKey,
      address: (r[idx['대지위치']] || '').trim(),
      district: (r[idx['시군구코드명']] || '').replace(/^서울특별시\s*/, '').trim(),
      bjdong: (r[idx['법정동코드명']] || '').trim(),
      main_use: mainUse.trim(),
      etc_use: etcUse.trim(),
      site_area_m2: num(r[idx['대지면적']]),
      building_area_m2: num(r[idx['건축면적']]),
      gross_floor_area_m2: num(r[idx['연면적']]),
      far_gfa_m2: num(r[idx['용적률산정연면적']]),
      far_pct: num(r[idx['용적률']]),
      households: intOrNull(r[idx['세대수']]),
      main_building_count: intOrNull(r[idx['주건축물수']]),
      attached_building_count: intOrNull(r[idx['부속건축물수']]),
      permit_date: parseIsoDate(r[idx['허가일자']]),
      start_date: parseIsoDate(r[idx['착공일자']]),
      use_approval_date: parseIsoDate(r[idx['사용승인일자']]),
    };
    if (!recapBySite.has(siteKey)) recapBySite.set(siteKey, []);
    recapBySite.get(siteKey).push(rec);
  });
  console.log(`OA-22423: total=${recapTotalRows}, apt_raw=${recapAptRawRows}, unique_sites=${recapBySite.size}`);

  // Step 2: Stream OA-22424 Title (표제부) -> aggregate building stats per site_key
  // For sites in recapBySite: collect ALL buildings (main + attached/podium/parking) to get exact max underground floors and max above-ground residential floors!
  // For sites NOT in recapBySite: collect apartment buildings (공동주택 & isApartmentUse) so single-building/non-recap apartment projects are also captured!
  console.log('Streaming OA-22424 title (276 MB)...');
  const titleBuildingsBySite = new Map();
  let titleTotalRows = 0;
  let titleMatchedRecapRows = 0;
  let titleStandaloneAptRows = 0;
  let dataCollectedSample = null;

  await streamEucKrCsv(TITLE_PATH, (r, idx, lineNo) => {
    titleTotalRows++;
    if (!dataCollectedSample && r[idx['데이터수집일']]) dataCollectedSample = r[idx['데이터수집일']].trim();

    const siteKey = makeSiteKey(
      r[idx['시군구코드명']], r[idx['법정동코드명']], r[idx['대지구분코드명']],
      r[idx['주지번']], r[idx['부지번']]
    );
    const inRecap = recapBySite.has(siteKey);
    const mainUse = (r[idx['주용도코드명']] || '').trim();
    const etcUse = (r[idx['기타용도내용']] || '').trim();
    const aptUse = isApartmentUse(mainUse, etcUse);

    if (!inRecap && !aptUse) return;
    if (inRecap) titleMatchedRecapRows++;
    else titleStandaloneAptRows++;

    const bldg = {
      source_row: lineNo,
      title_pk: (r[idx['건축물대장일련번호']] || '').trim(),
      address: (r[idx['대지위치']] || '').trim(),
      district: (r[idx['시군구코드명']] || '').replace(/^서울특별시\s*/, '').trim(),
      bjdong: (r[idx['법정동코드명']] || '').trim(),
      dong_name: (r[idx['동명']] || '').trim(),
      main_attached: (r[idx['주부속구분코드명']] || '').trim(),
      main_use: mainUse,
      etc_use: etcUse,
      is_apt_use: aptUse,
      site_area_m2: num(r[idx['대지면적']]),
      gross_floor_area_m2: num(r[idx['연면적']]),
      households: intOrNull(r[idx['세대수']]),
      above_ground_floors: intOrNull(r[idx['지상층수']]),
      underground_floors: intOrNull(r[idx['지하층수']]),
      height_m: num(r[idx['높이']]),
      permit_date: parseIsoDate(r[idx['허가일자']]),
      start_date: parseIsoDate(r[idx['착공일자']]),
      use_approval_date: parseIsoDate(r[idx['사용승인일자']]),
    };

    if (!titleBuildingsBySite.has(siteKey)) titleBuildingsBySite.set(siteKey, []);
    titleBuildingsBySite.get(siteKey).push(bldg);
  });
  console.log(`OA-22424: total=${titleTotalRows}, matched_recap_rows=${titleMatchedRecapRows}, standalone_apt_rows=${titleStandaloneAptRows}, unique_sites=${titleBuildingsBySite.size}`);

  // Step 3: Normalize & deduplicate into project-level candidates
  const candidates = [];
  const exclusions = {};
  const exclude = (reason, item) => {
    exclusions[reason] = (exclusions[reason] || 0) + 1;
  };

  let multiRecapSameSiteMerged = 0;
  let multiRecapDistinctPhases = 0;

  // 3A. Recap-anchored complexes
  for (const [siteKey, recaps] of recapBySite.entries()) {
    // Deduplicate multiple recap rows on same site_key if their use_approval_date is identical or within 180 days
    const sortedRecaps = [...recaps].sort((a, b) => (b.households || 0) - (a.households || 0));
    const clusters = [];
    for (const rc of sortedRecaps) {
      const existing = clusters.find(c => {
        if (!c.use_approval_date || !rc.use_approval_date) return true;
        return Math.abs(daysBetween(c.use_approval_date, rc.use_approval_date)) <= 180;
      });
      if (existing) {
        multiRecapSameSiteMerged++;
        // Keep the richer record (more households / valid dates)
        if ((!existing.start_date && rc.start_date) || ((rc.households || 0) > (existing.households || 0))) {
          Object.assign(existing, rc);
        }
      } else {
        if (clusters.length > 0) multiRecapDistinctPhases++;
        clusters.push({ ...rc });
      }
    }

    const siteTitles = titleBuildingsBySite.get(siteKey) || [];

    for (let ci = 0; ci < clusters.length; ci++) {
      const rc = clusters[ci];
      // Match title rows belonging to this development phase (within ±365 days of recap use_approval_date if available, else all on site)
      const matchedTitles = siteTitles.filter(t => {
        if (!rc.use_approval_date || !t.use_approval_date) return true;
        return Math.abs(daysBetween(rc.use_approval_date, t.use_approval_date)) <= 365;
      });
      const titlesToUse = matchedTitles.length ? matchedTitles : siteTitles;
      const aptTitles = titlesToUse.filter(t => t.is_apt_use && (t.above_ground_floors || 0) >= 1);

      const maxAbove = aptTitles.length
        ? Math.max(...aptTitles.map(t => t.above_ground_floors || 0))
        : (titlesToUse.length ? Math.max(...titlesToUse.map(t => t.above_ground_floors || 0)) : null);
      const undergroundVals = titlesToUse.map(t => t.underground_floors).filter(v => v !== null && v >= 0);
      const maxUnder = undergroundVals.length ? Math.max(...undergroundVals) : null;

      // Date resolution: prefer recap_title; if recap lacks start_date, check if title rows have consistent start_date
      let startDate = rc.start_date;
      let useAprDate = rc.use_approval_date;
      let dateSource = 'recap_title';
      if (!startDate && aptTitles.length) {
        const starts = aptTitles.map(t => t.start_date).filter(Boolean).sort();
        if (starts.length) {
          startDate = starts[0];
          dateSource = 'title_start_fallback';
        }
      }
      if (!useAprDate && aptTitles.length) {
        const ends = aptTitles.map(t => t.use_approval_date).filter(Boolean).sort();
        if (ends.length) {
          useAprDate = ends[ends.length - 1];
          dateSource = 'title_dates_fallback';
        }
      }

      // Households & GFA: prefer recap_title; fallback to sum of title rows if missing
      const titleUnitsSum = aptTitles.reduce((s, t) => s + (t.households || 0), 0);
      const titleGfaSum = titlesToUse.reduce((s, t) => s + (t.gross_floor_area_m2 || 0), 0);
      const households = (rc.households && rc.households > 0) ? rc.households : (titleUnitsSum > 0 ? titleUnitsSum : null);
      const gfa = (rc.gross_floor_area_m2 && rc.gross_floor_area_m2 > 0) ? rc.gross_floor_area_m2 : (titleGfaSum > 0 ? Number(titleGfaSum.toFixed(2)) : null);

      candidates.push({
        project_id: `seoul:recap:${rc.recap_pk}`,
        source_tier: 'seoul_recap_plus_title',
        date_source: dateSource,
        province: '서울특별시',
        district: rc.district,
        bjdong: rc.bjdong,
        address: rc.address,
        site_key: siteKey,
        recap_pk: rc.recap_pk,
        title_rows_merged: titlesToUse.length,
        apt_building_count: aptTitles.length || rc.main_building_count || null,
        etc_use: rc.etc_use,
        site_area_m2: rc.site_area_m2,
        gross_floor_area_m2: gfa,
        households,
        max_above_ground_floors: maxAbove,
        max_underground_floors: maxUnder,
        permit_date: rc.permit_date,
        construction_start_date: startDate,
        use_approval_date: useAprDate,
        provenance: {
          recap_source_id: 'seoul:OA-22423',
          recap_sha256: recapMeta.sha256 || null,
          recap_row: rc.source_row,
          title_source_id: 'seoul:OA-22424',
          title_sha256: titleMeta.sha256 || null,
          title_rows_count: titlesToUse.length,
        },
      });
    }
  }

  // 3B. Standalone / non-recap apartment developments from OA-22424
  for (const [siteKey, titles] of titleBuildingsBySite.entries()) {
    if (recapBySite.has(siteKey)) continue;
    // Cluster buildings on same site_key by use_approval_date within 180 days
    const sorted = [...titles].sort((a, b) => (a.use_approval_date || '').localeCompare(b.use_approval_date || ''));
    const clusters = [];
    for (const t of sorted) {
      const cl = clusters.find(c => {
        if (!c.ref_end || !t.use_approval_date) return true;
        return Math.abs(daysBetween(c.ref_end, t.use_approval_date)) <= 180;
      });
      if (cl) cl.rows.push(t);
      else clusters.push({ ref_end: t.use_approval_date, rows: [t] });
    }

    for (let ci = 0; ci < clusters.length; ci++) {
      const rows = clusters[ci].rows;
      const starts = rows.map(r => r.start_date).filter(Boolean).sort();
      const ends = rows.map(r => r.use_approval_date).filter(Boolean).sort();
      const permits = rows.map(r => r.permit_date).filter(Boolean).sort();
      const units = rows.reduce((s, r) => s + (r.households || 0), 0);
      const gfa = Number(rows.reduce((s, r) => s + (r.gross_floor_area_m2 || 0), 0).toFixed(2));
      const aboveVals = rows.map(r => r.above_ground_floors).filter(v => v !== null && v >= 0);
      const underVals = rows.map(r => r.underground_floors).filter(v => v !== null && v >= 0);
      const rep = rows[0];

      candidates.push({
        project_id: `seoul:title:${rep.title_pk}${clusters.length > 1 ? ':p' + (ci + 1) : ''}`,
        source_tier: 'seoul_title_aggregated',
        date_source: 'title_only',
        province: '서울특별시',
        district: rep.district,
        bjdong: rep.bjdong,
        address: rep.address,
        site_key: siteKey,
        recap_pk: null,
        title_rows_merged: rows.length,
        apt_building_count: rows.length,
        etc_use: rep.etc_use,
        site_area_m2: rep.site_area_m2,
        gross_floor_area_m2: gfa > 0 ? gfa : null,
        households: units > 0 ? units : null,
        max_above_ground_floors: aboveVals.length ? Math.max(...aboveVals) : null,
        max_underground_floors: underVals.length ? Math.max(...underVals) : null,
        permit_date: permits[0] || null,
        construction_start_date: starts[0] || null,
        use_approval_date: ends[ends.length - 1] || null,
        provenance: {
          recap_source_id: null,
          recap_sha256: null,
          recap_row: null,
          title_source_id: 'seoul:OA-22424',
          title_sha256: titleMeta.sha256 || null,
          title_rows_count: rows.length,
        },
      });
    }
  }

  // Step 4: Apply strict validity & apartment-project filters with exclusive exclusion audit
  const validProjects = [];
  for (const p of candidates) {
    if (!p.households || p.households < 30) {
      exclude('below_30_households_or_missing', p);
      continue;
    }
    if (!p.max_above_ground_floors || p.max_above_ground_floors < 5) {
      exclude('below_5_above_ground_floors_or_missing', p);
      continue;
    }
    if (!p.gross_floor_area_m2 || p.gross_floor_area_m2 <= 0) {
      exclude('missing_or_nonpositive_gfa', p);
      continue;
    }
    if (!p.construction_start_date || !p.use_approval_date) {
      exclude('missing_start_or_use_approval_date', p);
      continue;
    }
    const days = daysBetween(p.construction_start_date, p.use_approval_date);
    if (days === null || days <= 0) {
      exclude('non_positive_duration', p);
      continue;
    }
    const months = Number((days / 30.4375).toFixed(2));
    if (months < 6) {
      exclude('implausibly_short_under_6_months', p);
      continue;
    }
    if (months > 120) {
      exclude('implausibly_long_over_120_months', p);
      continue;
    }
    if (p.max_underground_floors === null || p.max_underground_floors < 0 || p.max_underground_floors > 12) {
      exclude('missing_or_invalid_underground_floors', p);
      continue;
    }
    // Sanity check: GFA per household should be reasonable for apartments (20 m2 to 600 m2)
    const gfaPerUnit = p.gross_floor_area_m2 / p.households;
    if (gfaPerUnit < 20 || gfaPerUnit > 600) {
      exclude('implausible_gfa_per_household_ratio', p);
      continue;
    }

    const useYear = Number(p.use_approval_date.slice(0, 4));
    validProjects.push({
      ...p,
      duration_days: days,
      duration_months: months,
      use_approval_year: useYear,
      gfa_per_household_m2: Number(gfaPerUnit.toFixed(1)),
      permit_to_start_months: p.permit_date ? Number((daysBetween(p.permit_date, p.construction_start_date) / 30.4375).toFixed(2)) : null,
    });
  }

  validProjects.sort((a, b) => a.project_id.localeCompare(b.project_id));

  const summary = {
    built_at_utc: new Date().toISOString(),
    data_collected_sample_timestamp: dataCollectedSample,
    raw_counts: {
      oa_22423_total_rows: recapTotalRows,
      oa_22423_apartment_candidate_rows: recapAptRawRows,
      oa_22424_total_rows: titleTotalRows,
      oa_22424_matched_recap_rows: titleMatchedRecapRows,
      oa_22424_standalone_apartment_rows: titleStandaloneAptRows,
    },
    deduplication: {
      multi_recap_same_site_merged: multiRecapSameSiteMerged,
      multi_recap_distinct_phases_preserved: multiRecapDistinctPhases,
      total_project_candidates_before_filters: candidates.length,
    },
    exclusions,
    valid_projects_total: validProjects.length,
    valid_by_source_tier: {
      seoul_recap_plus_title: validProjects.filter(p => p.source_tier === 'seoul_recap_plus_title').length,
      seoul_title_aggregated: validProjects.filter(p => p.source_tier === 'seoul_title_aggregated').length,
    },
    valid_by_completion_era: {
      pre_2005: validProjects.filter(p => p.use_approval_year < 2005).length,
      '2005_2014': validProjects.filter(p => p.use_approval_year >= 2005 && p.use_approval_year <= 2014).length,
      '2015_2019': validProjects.filter(p => p.use_approval_year >= 2015 && p.use_approval_year <= 2019).length,
      '2020_plus': validProjects.filter(p => p.use_approval_year >= 2020).length,
    },
  };

  // Write JSON and CSV deliverables
  const outJsonPath = path.join(DATA_DIR, 'seoul_completed_apartments_normalized.json');
  fs.writeFileSync(outJsonPath, JSON.stringify({ summary, projects: validProjects }, null, 2), 'utf8');

  const csvHeader = [
    'project_id', 'source_tier', 'date_source', 'province', 'district', 'bjdong', 'address',
    'site_key', 'recap_pk', 'title_rows_merged', 'apt_building_count',
    'gross_floor_area_m2', 'households', 'gfa_per_household_m2',
    'max_above_ground_floors', 'max_underground_floors',
    'permit_date', 'construction_start_date', 'use_approval_date', 'use_approval_year',
    'duration_days', 'duration_months', 'recap_source_id', 'title_source_id'
  ];
  const csvEsc = v => {
    if (v === null || v === undefined) return '';
    const s = String(v);
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csvLines = [csvHeader.join(',')];
  for (const p of validProjects) {
    csvLines.push([
      p.project_id, p.source_tier, p.date_source, p.province, p.district, p.bjdong, p.address,
      p.site_key, p.recap_pk, p.title_rows_merged, p.apt_building_count,
      p.gross_floor_area_m2, p.households, p.gfa_per_household_m2,
      p.max_above_ground_floors, p.max_underground_floors,
      p.permit_date, p.construction_start_date, p.use_approval_date, p.use_approval_year,
      p.duration_days, p.duration_months, p.provenance.recap_source_id, p.provenance.title_source_id
    ].map(csvEsc).join(','));
  }
  const outCsvPath = path.join(DATA_DIR, 'seoul_completed_apartments_normalized.csv');
  fs.writeFileSync(outCsvPath, '\uFEFF' + csvLines.join('\n') + '\n', 'utf8');

  console.log('SUMMARY:', JSON.stringify(summary, null, 2));
}

main().catch(err => {
  console.error('BUILD_ERROR:', err);
  process.exit(1);
});
