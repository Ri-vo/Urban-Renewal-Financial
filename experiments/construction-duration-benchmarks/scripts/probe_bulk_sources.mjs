import https from 'node:https';

function fetchFull(url, method = 'GET', body = null, headers = {}) {
  return new Promise((resolve, reject) => {
    const u = new URL(url);
    const req = https.request(u, {
      method,
      headers: { 'User-Agent': 'URF-research/1.0', ...headers },
      timeout: 25000,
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

async function main() {
  for (const oa of ['OA-22423', 'OA-22424']) {
    const r = await fetchFull(
      `https://data.seoul.go.kr/dataList/sheetView.do?infId=${oa}&srvType=S`,
      'POST',
      `infId=${oa}&infSeq=1&srvType=S&serviceKind=1`,
      { 'Content-Type': 'application/x-www-form-urlencoded' }
    );
    console.log(`=== ${oa} doAction tail ===`);
    const actIdx = r.body.indexOf('function doAction');
    console.log(r.body.slice(actIdx + 1800, actIdx + 4800));
    const sel = r.body.match(/<select[^>]*id="selt_filterCol"[\s\S]*?<\/select>/i);
    console.log(`=== ${oa} filterCol options ===`);
    console.log(sel ? sel[0] : 'none');
  }
}

main().catch(e => { console.error(e); process.exit(1); });
