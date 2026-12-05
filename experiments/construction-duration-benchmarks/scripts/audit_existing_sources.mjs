import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const DATA_DIR = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data');
fs.mkdirSync(DATA_DIR, { recursive: true });

function sha256File(p) {
  return crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
}

function readXlsxAllSheets(relPath) {
  const fullPath = path.join(ROOT, relPath);
  const buf = fs.readFileSync(fullPath);
  let eocd = -1;
  for (let i = buf.length - 22; i >= Math.max(0, buf.length - 65557); i--) {
    if (buf.readUInt32LE(i) === 0x06054b50) { eocd = i; break; }
  }
  const entries = {};
  let p = buf.readUInt32LE(eocd + 16);
  const n = buf.readUInt16LE(eocd + 10);
  for (let i = 0; i < n; i++) {
    const m = buf.readUInt16LE(p + 10);
    const cs = buf.readUInt32LE(p + 20);
    const nl = buf.readUInt16LE(p + 28);
    const el = buf.readUInt16LE(p + 30);
    const cl = buf.readUInt16LE(p + 32);
    const off = buf.readUInt32LE(p + 42);
    const name = buf.slice(p + 46, p + 46 + nl).toString('utf8');
    p += 46 + nl + el + cl;
    const lnl = buf.readUInt16LE(off + 26);
    const lel = buf.readUInt16LE(off + 28);
    const ds = off + 30 + lnl + lel;
    const raw = buf.slice(ds, ds + cs);
    if (name === 'xl/sharedStrings.xml' || name.startsWith('xl/worksheets/sheet')) {
      entries[name] = (m === 0 ? raw : zlib.inflateRawSync(raw)).toString('utf8');
    }
  }
  const sst = (entries['xl/sharedStrings.xml'] || '').match(/<si>[\s\S]*?<\/si>/g) || [];
  const strings = sst.map(s => (s.match(/<t[^>]*>([\s\S]*?)<\/t>/g) || []).map(t => t.replace(/<[^>]+>/g, '')).join(''));
  const colIdx = ref => {
    const letters = (ref.match(/^[A-Z]+/) || ['A'])[0];
    let num = 0;
    for (const ch of letters) num = num * 26 + (ch.charCodeAt(0) - 64);
    return num - 1;
  };
  const out = {};
  for (const [k, sheetXml] of Object.entries(entries)) {
    if (!k.startsWith('xl/worksheets/sheet')) continue;
    const rowMatches = sheetXml.match(/<row[\s\S]*?<\/row>/g) || [];
    out[k] = rowMatches.map(rm => {
      const cells = [];
      const cms = rm.match(/<c [^>]*?(?:\/>|>[\s\S]*?<\/c>)/g) || [];
      for (const cm of cms) {
        const r = (cm.match(/r="([A-Z0-9]+)"/) || [])[1] || 'A1';
        const t = (cm.match(/t="([^"]+)"/) || [])[1] || '';
        const v = (cm.match(/<v>([\s\S]*?)<\/v>/) || [])[1] || '';
        const is = (cm.match(/<is>[\s\S]*?<t[^>]*>([\s\S]*?)<\/t>[\s\S]*?<\/is>/) || [])[1] || '';
        cells[colIdx(r)] = t === 's' ? (strings[Number(v)] || '') : (t === 'inlineStr' ? is : v);
      }
      return cells;
    });
  }
  return out;
}

function parseExcelDate(val) {
  if (val === undefined || val === null) return null;
  const s = String(val).trim();
  if (!s || s === '-' || s === '0') return null;
  if (/^\d{5}(\.\d+)?$/.test(s)) {
    const serial = Math.floor(Number(s));
    if (serial < 25000 || serial > 55000) return null;
    const ms = Date.UTC(1899, 11, 30) + serial * 86400000;
    const d = new Date(ms);
    return d.toISOString().slice(0, 10);
  }
  const m = s.match(/(\d{4})[.\-\/](\d{1,2})[.\-\/](\d{1,2})/);
  if (m) {
    const y = Number(m[1]), mo = Number(m[2]), da = Number(m[3]);
    if (y >= 1970 && y <= 2035 && mo >= 1 && mo <= 12 && da >= 1 && da <= 31) {
      return `${String(y).padStart(4, '0')}-${String(mo).padStart(2, '0')}-${String(da).padStart(2, '0')}`;
    }
  }
  if (/^\d{8}$/.test(s)) {
    const y = Number(s.slice(0, 4)), mo = Number(s.slice(4, 6)), da = Number(s.slice(6, 8));
    if (y >= 1970 && y <= 2035 && mo >= 1 && mo <= 12 && da >= 1 && da <= 31) {
      return `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}`;
    }
  }
  return null;
}

function diffMonths(d1, d2) {
  if (!d1 || !d2) return null;
  const t1 = Date.parse(d1 + 'T00:00:00Z');
  const t2 = Date.parse(d2 + 'T00:00:00Z');
  if (!Number.isFinite(t1) || !Number.isFinite(t2)) return null;
  const days = (t2 - t1) / 86400000;
  return Number((days / 30.4375).toFixed(2));
}

function parseIntOrNull(v) {
  if (v === undefined || v === null) return null;
  const s = String(v).replace(/,/g, '').trim();
  if (!s || s === '-') return null;
  const n = Number(s);
  return Number.isFinite(n) ? Math.round(n) : null;
}

function parseFloatOrNull(v) {
  if (v === undefined || v === null) return null;
  const s = String(v).replace(/,/g, '').trim();
  if (!s || s === '-') return null;
  const n = Number(s);
  return Number.isFinite(n) ? n : null;
}

function quantile(sorted, p) {
  if (!sorted.length) return null;
  const idx = (sorted.length - 1) * p;
  const lo = Math.floor(idx), hi = Math.ceil(idx);
  if (lo === hi) return sorted[lo];
  return Number((sorted[lo] + (sorted[hi] - sorted[lo]) * (idx - lo)).toFixed(2));
}

function summarize(arr) {
  const s = arr.filter(x => Number.isFinite(x)).sort((a, b) => a - b);
  if (!s.length) return { n: 0 };
  return {
    n: s.length,
    min: s[0],
    p10: quantile(s, 0.10),
    p25: quantile(s, 0.25),
    median: quantile(s, 0.50),
    p75: quantile(s, 0.75),
    p90: quantile(s, 0.90),
    max: s[s.length - 1],
  };
}

// 1. Extract Gyeonggi gg-main & gg-special redevelopment milestones
const redevelopmentRecords = [];

function processGyeonggi(relPath, isSpecial) {
  const fullPath = path.join(ROOT, relPath);
  const sha = sha256File(fullPath);
  const rows = readXlsxAllSheets(relPath)['xl/worksheets/sheet2.xml'] || [];
  let parsed = 0;
  for (let i = 5; i < rows.length; i++) {
    const r = rows[i];
    if (!r || !r[0] || !/^\d+$/.test(String(r[0]).trim())) continue;
    parsed++;
    const off = isSpecial ? 1 : 0;
    const city = (r[1 + off] || '').trim();
    const stage = (r[2 + off] || '').trim();
    const projectType = (r[3 + off] || '').trim();
    const projectName = (r[4 + off] || '').trim();
    const location = (r[5 + off] || '').trim();
    const areaM2 = parseFloatOrNull(r[6 + off]);
    const newUnits = parseIntOrNull(r[19 + off]) || parseIntOrNull(r[15 + off]);
    const designation = parseExcelDate(isSpecial ? r[40] : r[41]);
    const association = parseExcelDate(isSpecial ? r[43] : r[50]);
    const implApproval = parseExcelDate(isSpecial ? r[44] : r[51]);
    const disposalApproval = parseExcelDate(isSpecial ? r[45] : r[52]);
    const constructionStart = parseExcelDate(isSpecial ? r[46] : r[53]);
    const generalSale = parseExcelDate(isSpecial ? r[47] : r[54]);
    const completion = parseExcelDate(isSpecial ? r[48] : r[55]);
    const transferNotice = parseExcelDate(isSpecial ? r[49] : r[56]);

    redevelopmentRecords.push({
      source_file: relPath,
      source_sha256: sha,
      source_row: i + 1,
      province: '경기도',
      district: city,
      project_name: projectName,
      location,
      project_type: projectType,
      stage,
      site_area_m2: areaM2,
      planned_households: newUnits,
      designation_date: designation,
      association_date: association,
      implementation_date: implApproval,
      disposal_date: disposalApproval,
      construction_start_date: constructionStart,
      general_sale_date: generalSale,
      completion_date: completion,
      transfer_notice_date: transferNotice,
      construction_months: diffMonths(constructionStart, completion),
      disposal_to_start_months: diffMonths(disposalApproval, constructionStart),
      designation_to_completion_months: diffMonths(designation, completion),
      association_to_completion_months: diffMonths(association, completion),
    });
  }
  return parsed;
}

const ggMainCount = processGyeonggi('experiments/regional-catalog-trials/trial-3-5/raw/gg-main.xlsx', false);
const ggSpecialCount = processGyeonggi('experiments/regional-catalog-trials/trial-3-5/raw/gg-special.xlsx', true);

// 2. Extract Daegu redevelopment milestones
const daeguRel = 'experiments/regional-catalog-trials/raw/daegu.xlsx';
const daeguSha = sha256File(path.join(ROOT, daeguRel));
const daeguRows = readXlsxAllSheets(daeguRel)['xl/worksheets/sheet1.xml'] || [];
let daeguParsed = 0;
function ymd(r, idx) {
  const y = parseIntOrNull(r[idx]), m = parseIntOrNull(r[idx + 1]), d = parseIntOrNull(r[idx + 2]);
  if (!y || !m || !d || y < 1980 || y > 2035 || m < 1 || m > 12 || d < 1 || d > 31) return null;
  return `${String(y).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}
for (let i = 3; i < daeguRows.length; i++) {
  const r = daeguRows[i];
  if (!r || !(r[0] || '').includes('대구')) continue;
  daeguParsed++;
  const designation = ymd(r, 14);
  const association = ymd(r, 26);
  const implApproval = ymd(r, 29);
  const disposalApproval = ymd(r, 32);
  const constructionStart = ymd(r, 35);
  const generalSale = ymd(r, 38);
  const completion = ymd(r, 41);
  redevelopmentRecords.push({
    source_file: daeguRel,
    source_sha256: daeguSha,
    source_row: i + 1,
    province: '대구광역시',
    district: (r[1] || '').trim(),
    project_name: (r[3] || '').trim() || (r[2] || '').trim(),
    location: `${(r[4] || '').trim()} ${(r[5] || '').trim()}`.trim(),
    project_type: (r[7] || '').trim(),
    stage: (r[45] || '').trim(),
    site_area_m2: parseFloatOrNull(r[6]),
    planned_households: null,
    designation_date: designation,
    association_date: association,
    implementation_date: implApproval,
    disposal_date: disposalApproval,
    construction_start_date: constructionStart,
    general_sale_date: generalSale,
    completion_date: completion,
    transfer_notice_date: null,
    construction_months: diffMonths(constructionStart, completion),
    disposal_to_start_months: diffMonths(disposalApproval, constructionStart),
    designation_to_completion_months: diffMonths(designation, completion),
    association_to_completion_months: diffMonths(association, completion),
  });
}

// 3. Extract Gangwon redevelopment milestones
const gwRel = 'experiments/regional-catalog-trials/raw/gangwon.xlsx';
const gwSha = sha256File(path.join(ROOT, gwRel));
const gwRows = readXlsxAllSheets(gwRel)['xl/worksheets/sheet1.xml'] || [];
let gwParsed = 0;
for (let i = 4; i < gwRows.length; i++) {
  const r = gwRows[i];
  if (!r || !/^\d+$/.test(String(r[0] || '').trim())) continue;
  gwParsed++;
  const designation = parseExcelDate(r[6]);
  const association = parseExcelDate(r[7]);
  const implApproval = parseExcelDate(r[8]);
  const disposalApproval = parseExcelDate(r[9]);
  const constructionStart = parseExcelDate(r[10]);
  const completion = parseExcelDate(r[11]);
  const transferNotice = parseExcelDate(r[12]);
  redevelopmentRecords.push({
    source_file: gwRel,
    source_sha256: gwSha,
    source_row: i + 1,
    province: '강원특별자치도',
    district: (r[1] || '').trim(),
    project_name: (r[2] || '').trim(),
    location: (r[3] || '').trim(),
    project_type: (r[4] || '').trim(),
    stage: completion ? '준공' : (constructionStart ? '착공' : '추진중'),
    site_area_m2: null,
    planned_households: parseIntOrNull(r[13]),
    designation_date: designation,
    association_date: association,
    implementation_date: implApproval,
    disposal_date: disposalApproval,
    construction_start_date: constructionStart,
    general_sale_date: null,
    completion_date: completion,
    transfer_notice_date: transferNotice,
    construction_months: diffMonths(constructionStart, completion),
    disposal_to_start_months: diffMonths(disposalApproval, constructionStart),
    designation_to_completion_months: diffMonths(designation, completion),
    association_to_completion_months: diffMonths(association, completion),
  });
}

// Filter valid positive construction durations in regional redevelopment catalogs (12~96 months sanity check for summary, keep raw list too)
const validRedevelConst = redevelopmentRecords.filter(x => x.construction_months !== null && x.construction_months >= 6 && x.construction_months <= 120);
const validDisposalToStart = redevelopmentRecords.filter(x => x.disposal_to_start_months !== null && x.disposal_to_start_months >= 0 && x.disposal_to_start_months <= 180);
const validDesigToComp = redevelopmentRecords.filter(x => x.designation_to_completion_months !== null && x.designation_to_completion_months >= 24 && x.designation_to_completion_months <= 360);
const validAssocToComp = redevelopmentRecords.filter(x => x.association_to_completion_months !== null && x.association_to_completion_months >= 24 && x.association_to_completion_months <= 360);

const redevelSummary = {
  counts: {
    gg_main_rows: ggMainCount,
    gg_special_rows: ggSpecialCount,
    daegu_rows: daeguParsed,
    gangwon_rows: gwParsed,
    total_rows: redevelopmentRecords.length,
    with_both_start_and_completion_raw: redevelopmentRecords.filter(x => x.construction_months !== null).length,
    with_valid_construction_6_to_120m: validRedevelConst.length,
  },
  stage_durations_months: {
    construction_start_to_completion_all: summarize(validRedevelConst.map(x => x.construction_months)),
    construction_start_to_completion_redevelopment: summarize(validRedevelConst.filter(x => /재개발/.test(x.project_type)).map(x => x.construction_months)),
    construction_start_to_completion_reconstruction: summarize(validRedevelConst.filter(x => /재건축/.test(x.project_type)).map(x => x.construction_months)),
    construction_start_to_completion_recent_2018_plus: summarize(validRedevelConst.filter(x => x.completion_date >= '2018-01-01').map(x => x.construction_months)),
    disposal_approval_to_construction_start: summarize(validDisposalToStart.map(x => x.disposal_to_start_months)),
    designation_to_completion_overall: summarize(validDesigToComp.map(x => x.designation_to_completion_months)),
    association_to_completion_overall: summarize(validAssocToComp.map(x => x.association_to_completion_months)),
  },
  records: redevelopmentRecords,
};

fs.writeFileSync(path.join(DATA_DIR, 'redevelopment_schedules_existing.json'), JSON.stringify(redevelSummary, null, 2), 'utf8');

// 4. OpenDART contractual construction durations from existing URF artifacts
const contractualDurations = [
  {
    project_key: 'gocheok4',
    project_name: '고척푸르지오힐스테이트사업 (고척4구역 주택재개발)',
    project_type: '주택정비형재개발',
    contractor: '대우건설 (컨소시엄)',
    planned_households: 983,
    contract_or_start_month: '2025-05',
    expected_completion_month: '2028-07',
    contractual_duration_months: 38,
    contractual_duration_inclusive_months: 39,
    duration_semantics: 'contractor_order_book_expected_window',
    source_artifact: 'urban-renewal-data/data/contractor_disclosures.json',
    source_ids: ['S06 (20251114003889)', 'S07 (20260318006450)', 'S08 (20260515004630)'],
    notes: 'Order-book schedule (2025-05 to 2028-07) consistent across 3 consecutive quarterly/annual filings; OA-22856 confirms construction_start=2025-05-01. Does not yet have observed use approval date.',
  },
  {
    project_key: 'sindang10',
    project_name: '신당10구역 주택재개발정비사업',
    project_type: '주택정비형재개발',
    contractor: 'GS건설 (51% 지분) 컨소시엄',
    planned_households: 1423,
    contract_or_start_month: null,
    expected_completion_month: null,
    contractual_duration_months: 42,
    contractual_duration_inclusive_months: 42,
    duration_semantics: 'contractual_months_from_actual_commencement',
    source_artifact: 'experiments/p33-data-acquisition/site_crosswalk_p0.json',
    source_ids: ['GS건설 단일판매·공급계약 공시 20251223800423 (2025-12-23)'],
    notes: 'Explicitly states 42 months from actual commencement date (실착공일로부터 42개월); pre-commencement, no observed start or use approval date.',
  },
];
fs.writeFileSync(path.join(DATA_DIR, 'contractual_durations_opendart.json'), JSON.stringify(contractualDurations, null, 2), 'utf8');

// 5. Existing source availability audit matrix
const existingAudit = {
  audited_at_utc: new Date().toISOString(),
  sources: [
    {
      source_group: 'URF DB / Nationwide Catalog',
      artifact: 'experiments/r6-nationwide-catalog/raw/molit.csv (catalog.redevelopment_projects)',
      row_count: 1566,
      construction_start_date: 'unavailable (0)',
      use_approval_date: 'unavailable (0)',
      gross_floor_area: 'unavailable (0)',
      household_count: 'partial (1498 non-missing planned, 364 literal zero)',
      above_ground_floors: 'unavailable (0)',
      underground_floors: 'unavailable (0)',
      sufficient_for_duration_benchmarks: false,
    },
    {
      source_group: 'URF DB / Seoul Redevelopment Catalog',
      artifact: 'experiments/regional-catalog-trials/raw/seoul-20260630.xlsx (OA-22856)',
      row_count: 496,
      construction_start_date: 'partial (active 착공 projects only; 62 at 착공 stage)',
      use_approval_date: 'unavailable (0; completed projects drop out of active 추진현황)',
      gross_floor_area: 'unavailable (0)',
      household_count: 'available (496 planned, 81 literal zero)',
      above_ground_floors: 'unavailable (0)',
      underground_floors: 'unavailable (0)',
      sufficient_for_duration_benchmarks: false,
    },
    {
      source_group: 'URF Regional Catalogs (Gyeonggi, Daegu, Gangwon)',
      artifact: 'gg-main.xlsx, gg-special.xlsx, daegu.xlsx, gangwon.xlsx',
      row_count: redevelopmentRecords.length,
      construction_start_date: `partial (${redevelopmentRecords.filter(x => x.construction_start_date).length} rows)`,
      use_approval_date: `partial (${redevelopmentRecords.filter(x => x.completion_date).length} 준공일 rows; ${validRedevelConst.length} valid 착공~준공 pairs)`,
      gross_floor_area: 'unavailable (0)',
      household_count: `partial (${redevelopmentRecords.filter(x => x.planned_households > 0).length} rows; 0 in Daegu)`,
      above_ground_floors: 'unavailable (0)',
      underground_floors: 'unavailable (0)',
      sufficient_for_duration_benchmarks: false,
      reusable_role: 'Cross-validation of completed redevelopment/reconstruction projects & overall redevelopment schedule benchmark',
    },
    {
      source_group: 'URF Spatial DB (AL_D010 GIS Building Integrated)',
      artifact: 'geometric_diagram/AL_D010_*.zip (geo.buildings)',
      row_count: 'multi-million polygons across provinces',
      construction_start_date: 'unavailable (0; column absent from AL_D010 A0..A28 schema)',
      use_approval_date: 'available (A13)',
      gross_floor_area: 'available (A14)',
      household_count: 'unavailable (0; column absent from AL_D010 schema)',
      above_ground_floors: 'available (A26)',
      underground_floors: 'available (A27)',
      sufficient_for_duration_benchmarks: false,
    },
    {
      source_group: 'URF BuildingHUB API Captures',
      artifact: 'experiments/r8-legal-api/reports/buildinghub_evidence.json + tools/r3_validation/data/samples/quoted-building-gocheok-dong.txt',
      row_count: 81,
      construction_start_date: 'schema_supported (stcnsDay/realStcnsDay), only 6 small non-apartment/villa rows populated',
      use_approval_date: 'schema_supported (useAprDay)',
      gross_floor_area: 'schema_supported (totArea; max 2,144 m2 in existing captures)',
      household_count: 'schema_supported in raw XML (hhldCnt), omitted from R8 FIELDS whitelist',
      above_ground_floors: 'schema_supported (grndFlrCnt)',
      underground_floors: 'schema_supported (ugrndFlrCnt)',
      sufficient_for_duration_benchmarks: false,
      reusable_role: 'Validates exact BuildingHUB schema semantics (getBrRecapTitleInfo / getBrTitleInfo)',
    },
    {
      source_group: 'OpenDART Research Artifacts (P33, R10-A/B/C, R15, urban-renewal-data)',
      artifact: 'contractor_disclosures.json, p33/site_crosswalk_p0.json, r10-a/b/c, r15',
      row_count: '2 explicit contractual construction durations + 1,636 PF/guarantee observations',
      construction_start_date: 'contractual/planned only (2 projects: Gocheok4 2025-05, Sindang10 TBD)',
      use_approval_date: 'unavailable (0 observed; Gocheok4 expected 2028-07)',
      gross_floor_area: 'unavailable in standardized PF observations',
      household_count: 'partial (2 contractual sites + 49 HL D&I sales-rate rows)',
      above_ground_floors: 'unavailable',
      underground_floors: 'unavailable',
      sufficient_for_duration_benchmarks: false,
      reusable_role: 'Contractual construction duration comparator (38-42 months) vs observed physical construction period; PF loan tenors are distinct from construction duration',
    },
  ],
};
fs.writeFileSync(path.join(DATA_DIR, 'existing_source_audit.json'), JSON.stringify(existingAudit, null, 2), 'utf8');

console.log('Redevelopment schedule summary:', JSON.stringify(redevelSummary.counts));
console.log('Stage durations (months):', JSON.stringify(redevelSummary.stage_durations_months, null, 2));
