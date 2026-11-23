import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(process.env.ATLAS_PLAYWRIGHT).href);
const bridge=spawn('python',['-u','-m','tests.atlas_parcel_fixture','stdio','18767'],{stdio:['pipe','pipe','inherit']});
const lines=createInterface({input:bridge.stdout})[Symbol.asyncIterator](); let queue=Promise.resolve();
function exchange(path) { const p=queue.then(async()=>{bridge.stdin.write(JSON.stringify(path)+'\n'); return JSON.parse((await lines.next()).value)}); queue=p.then(()=>{},()=>{});return p; }
const requests=[]; const browser=await chromium.launch({executablePath:process.env.ATLAS_CHROMIUM,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader','--disable-gpu-sandbox']});
try {
 const page=await browser.newPage({viewport:{width:1440,height:1200}});
 await page.route('http://127.0.0.1:18767/**',async route=>{const u=new URL(route.request().url()), reply=await exchange(u.pathname+u.search), body=Buffer.from(reply.body,'base64');
   if(u.pathname==='/api/atlas/redevelopment-boundaries') { const data=JSON.parse(body); requests.push({bbox:u.searchParams.get('bbox'),state:data.state,count:data.features.length,unlinked:data.features.every(f=>f.properties.linked_site_id===null)}); }
   return route.fulfill({status:reply.status,headers:reply.headers,body}); });
 await page.goto('http://127.0.0.1:18767/#/atlas'); const entry=page.getByRole('button',{name:'후보를 새로 찾기'}); if(await entry.isVisible())await entry.click();
 const map=page.getByRole('region',{name:'Atlas 지적 필지 지도'}); await map.getByText(/정비구역 참고 경계 · 참고 자료/).waitFor();
 const canvas=map.locator('canvas.maplibregl-canvas'); const rect=await canvas.boundingBox();
 const before=requests.length; await page.mouse.move(rect.x+rect.width/2,rect.y+rect.height/2); await page.mouse.down(); await page.mouse.move(rect.x+rect.width/2+160,rect.y+rect.height/2,{steps:8}); await page.mouse.up();
 for(let i=0;i<50 && requests.length<=before;i++) await page.waitForTimeout(100);
 assert.ok(requests.length>before); assert.notEqual(requests.at(-1).bbox,requests[0].bbox); assert.ok(requests.every(x=>x.unlinked && ['ok','partial'].includes(x.state)));
 await page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용').click(); const panel=page.locator('details').filter({has:page.getByText('전국 정비사업 카탈로그 검색 · 읽기 전용')}).first();
 const n=requests.length; await page.getByLabel('시도',{exact:true}).fill('경기도'); await panel.getByRole('button',{name:'전국 검색'}).click(); await panel.getByText(/총 241건/).waitFor(); await panel.locator('ul button').first().click(); await panel.getByText(/지도 참고 경계 연결 미확인/).waitFor();
 await panel.getByRole('button',{name:'다음'}).click(); await panel.getByText('2 페이지').waitFor(); assert.equal(requests.length,n);
 console.log(JSON.stringify({live_viewports:requests,pan_updates:true,filter_pagination_independent:true,unlinked_details:true}));
} finally { await browser.close(); bridge.kill(); }
