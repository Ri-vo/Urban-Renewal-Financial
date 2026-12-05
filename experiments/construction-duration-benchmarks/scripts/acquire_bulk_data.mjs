import crypto from 'node:crypto';
import fs from 'node:fs';
import https from 'node:https';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..', '..', '..');
const OUT_DIR = path.join(ROOT, 'local-data', 'building-register-bulk');
const MANIFEST_PATH = path.join(ROOT, 'experiments', 'construction-duration-benchmarks', 'data', 'source_manifest.json');
fs.mkdirSync(OUT_DIR, { recursive: true });
fs.mkdirSync(path.dirname(MANIFEST_PATH), { recursive: true });

function downloadStream(url, destPath, { method = 'GET', body = null, headers = {}, timeoutMs = 180000 } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const req = https.request(u, {
      method,
      headers: { 'User-Agent': 'URF-research/1.0', ...headers },
      timeout: timeoutMs,
    }, res => {
      if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
        res.resume();
        const nextUrl = new URL(res.headers.location, url).toString();
        return resolve(downloadStream(nextUrl, destPath, { method: 'GET', headers: { 'User-Agent': 'URF-research/1.0' }, timeoutMs }));
      }
      const hash = crypto.createHash('sha256');
      const ws = fs.createWriteStream(destPath);
      let bytes = 0;
      res.on('data', chunk => {
        bytes += chunk.length;
        hash.update(chunk);
        ws.write(chunk);
      });
      res.on('end', () => {
        ws.end(() => {
          resolve({
            url,
            method,
            status: res.statusCode,
            bytes,
            sha256: hash.digest('hex'),
            content_type: res.headers['content-type'] || null,
            content_disposition: res.headers['content-disposition'] || null,
            retrieved_at_utc: new Date().toISOString(),
            local_path: path.relative(ROOT, destPath).replace(/\\/g, '/'),
          });
        });
      });
      res.on('error', err => {
        ws.destroy();
        reject(err);
      });
    });
    req.on('error', reject);
    req.on('timeout', () => req.destroy(new Error(`timeout after ${timeoutMs}ms`)));
    if (body) req.write(body);
    req.end();
  });
}

function fetchText(url, { method = 'GET', body = null, headers = {} } = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const req = https.request(u, {
      method,
      headers: { 'User-Agent': 'URF-research/1.0', ...headers },
      timeout: 30000,
    }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString('utf8') }));
    });
    req.on('error', reject);
    req.on('timeout', () => req.destroy(new Error('timeout')));
    if (body) req.write(body);
    req.end();
  });
}

async function downloadSeoulSheet(infId, filename) {
  const dest = path.join(OUT_DIR, filename);
  const url = 'https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do';
  const formBody = `srvType=S&infId=${infId}&serviceKind=1&pageNo=1&ssUserId=SAMPLE_VIEW&strWhere=&strOrderby=`;
  console.log(`Downloading Seoul ${infId} -> ${filename} ...`);
  const meta = await downloadStream(url, dest, {
    method: 'POST',
    body: formBody,
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
      'Referer': `https://data.seoul.go.kr/dataList/${infId}/S/1/datasetView.do`,
    },
    timeoutMs: 600000,
  });
  console.log(`  done: status=${meta.status} bytes=${meta.bytes} sha256=${meta.sha256.slice(0, 12)}...`);
  return {
    source_id: `seoul:${infId}`,
    portal_url: `https://data.seoul.go.kr/dataList/${infId}/S/1/datasetView.do`,
    form_params: { infId, srvType: 'S', serviceKind: '1' },
    ...meta,
  };
}

async function downloadDataGoKr(pid, filename) {
  const pageUrl = `https://www.data.go.kr/data/${pid}/fileData.do`;
  console.log(`Resolving data.go.kr ${pid} -> ${filename} ...`);
  const page = await fetchText(pageUrl);
  const m = page.body.match(/fn_fileDataDown\('([^']+)',\s*'([^']+)',\s*'([^']*)',\s*'([^']+)'/);
  if (!m) throw new Error(`fn_fileDataDown not found for ${pid}`);
  const [, pk, detail, attach, num] = m;
  const resolveBody = new URLSearchParams({
    publicDataPk: pk,
    publicDataDetailPk: detail,
    atchFileId: attach,
    fileDetailSn: num,
    publicDataTyCode: 'PR0051',
  }).toString();
  const resJson = await fetchText('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do', {
    method: 'POST',
    body: resolveBody,
    headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'Referer': pageUrl },
  });
  const j = JSON.parse(resJson.body);
  if (!j.status) throw new Error(`selectFileDataDownload failed for ${pid}: ${resJson.body}`);
  const dlUrl = `https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=${encodeURIComponent(j.atchFileId)}&fileDetailSn=${encodeURIComponent(j.fileDetailSn)}`;
  const dest = path.join(OUT_DIR, filename);
  const meta = await downloadStream(dlUrl, dest, { headers: { Referer: pageUrl }, timeoutMs: 120000 });
  console.log(`  done: status=${meta.status} bytes=${meta.bytes} sha256=${meta.sha256.slice(0, 12)}...`);
  return {
    source_id: `data.go.kr:${pid}`,
    portal_url: pageUrl,
    public_data_detail_pk: detail,
    atch_file_id: j.atchFileId,
    file_detail_sn: j.fileDetailSn,
    ...meta,
  };
}

async function main() {
  const args = new Set(process.argv.slice(2));
  const manifest = fs.existsSync(MANIFEST_PATH)
    ? JSON.parse(fs.readFileSync(MANIFEST_PATH, 'utf8'))
    : { generated_at_utc: null, sources: [] };
  const upsert = entry => {
    manifest.sources = manifest.sources.filter(s => s.source_id !== entry.source_id);
    manifest.sources.push(entry);
  };

  if (args.size === 0 || args.has('seoul-recap')) {
    upsert(await downloadSeoulSheet('OA-22423', 'seoul_OA-22423_recap_title.csv'));
  }
  if (args.size === 0 || args.has('gg-gwangju')) {
    upsert(await downloadDataGoKr('15123010', 'gg_gwangju_15123010_recap_title.csv'));
    upsert(await downloadDataGoKr('15122760', 'gg_gwangju_15122760_title.csv'));
  }
  if (args.has('seoul-title')) {
    upsert(await downloadSeoulSheet('OA-22424', 'seoul_OA-22424_title.csv'));
  }

  manifest.generated_at_utc = new Date().toISOString();
  fs.writeFileSync(MANIFEST_PATH, JSON.stringify(manifest, null, 2), 'utf8');
  console.log('Saved manifest:', MANIFEST_PATH);
}

main().catch(err => {
  console.error('ACQUIRE_ERROR:', err);
  process.exit(1);
});
