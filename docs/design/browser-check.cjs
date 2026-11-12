const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { pathToFileURL } = require('node:url');
const root = path.resolve(process.env.DESIGN_ROOT || 'docs/design');
const out = path.resolve('design-browser-results');
fs.mkdirSync(out, { recursive: true });
const results = [];
async function check(name, fn) {
  try { await fn(); results.push({ name, pass: true }); }
  catch(e) { results.push({ name, pass: false, error: e.message }); }
}
(async () => {
  const browser = await chromium.launch({ headless: true });
  for (const task of ['D4','D6','D7','D8']) for (const variant of ['a','b']) {
    const page = await browser.newPage();
    const errors=[]; page.on('pageerror',e=>errors.push(e.message));
    const filename=task==='D4'?'prototype-v0.5.html':variant+'.html';
    await page.goto(pathToFileURL(path.join(root,task,filename)).href);
    if(task==='D4') await page.locator('#design').selectOption(variant);
    for(const width of [1440,768,390]) {
      await page.setViewportSize({width,height:1000});
      await check(`${task}/${variant}/${width}: no document overflow`,async()=>{
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
      });
      await page.screenshot({path:path.join(out,`${task}-${variant}-${width}.png`),fullPage:true});
    }
    await page.setViewportSize({width:1440,height:1000});
    if(task==='D7') await check(`D7/${variant}: registration, resume, return, archive recovery`,async()=>{
      await page.locator('#new-name').fill('새 검토 <문자>');
      await page.getByRole('button',{name:'로컬 제안 등록',exact:true}).click();
      const record=page.locator('[data-id="CASE-004"]');
      const resume=record.getByRole('button',{name:'검토 재개',exact:true});
      await resume.click(); assert.equal(await page.locator('#resume-title').textContent(),'새 검토 <문자>');
      await page.getByRole('button',{name:'← 제안 목록으로',exact:true}).click();
      assert.equal(await resume.evaluate(e=>e===document.activeElement),true);
      await record.getByRole('button',{name:'보관',exact:true}).click();
      assert.equal(await record.isVisible(),false);
      await page.locator('#archive-toggle').click();
      await record.getByRole('button',{name:'보관 해제',exact:true}).click();
      await page.locator('#archive-toggle').click();
      assert.equal(await record.isVisible(),true);
      await page.locator('#save-fail').check();
      await page.locator('#new-name').fill('실패 시 유지');
      await page.getByRole('button',{name:'로컬 제안 등록',exact:true}).click();
      assert.equal(await page.locator('#new-name').inputValue(),'실패 시 유지');
      assert.equal(await page.locator('[data-id="CASE-005"]').count(),0);
    });
    if(task==='D6') await check(`D6/${variant}: state boundary and keyboard dialog`,async()=>{
      for(const state of ['404','denied','conflict','stale','zero']) {
        await page.locator('#condition').selectOption(state);
        assert.ok((await page.locator('#state-reason').textContent()).length>10);
      }
      assert.match(await page.locator('#doc-value').textContent(),/^0%/);
      await page.locator('details').filter({has:page.locator('button[onclick="openOriginal()"]')}).locator('summary').click();
      const opener=page.locator('button[onclick="openOriginal()"]');
      await opener.focus(); await page.keyboard.press('Enter');
      assert.equal(await page.locator('#original').isVisible(),true);
      await page.keyboard.press('Escape');
      assert.equal(await opener.evaluate(e=>e===document.activeElement),true);
      await page.locator('#condition').selectOption('stale');
      assert.match(await page.locator('#doc-value').textContent(),/숨김/);
    });
    if(task==='D8') await check(`D8/${variant}: zero, blocked cell, modal and stale return`,async()=>{
      await page.locator('#case').selectOption('zero');
      assert.equal(await page.locator('#a-value').textContent(),'0 ㎡');
      await page.locator('#case').selectOption('rights');
      assert.equal(await page.locator('#c-value').textContent(),'비교 불가');
      const opener=page.getByRole('button',{name:'미비교 사유',exact:true});
      await opener.focus(); await page.keyboard.press('Enter');
      assert.equal(await page.locator('#cell').isVisible(),true);
      await page.keyboard.press('Escape');
      assert.equal(await opener.evaluate(e=>e===document.activeElement),true);
      await page.getByRole('button',{name:'A 상세 열기 →',exact:true}).click();
      await page.getByRole('button',{name:'상세에서 입력 변경한 상태 시연',exact:true}).click();
      await page.getByRole('button',{name:'← 비교표로 복귀',exact:true}).click();
      assert.equal(await page.locator('#a-value').textContent(),'이전 수치 숨김');
    });
    if(task==='D4') await check(`D4/${variant}: source error, empty, explicit zero and keyboard evidence`,async()=>{
      for(const state of ['error','empty','loading']) {
        await page.locator('#state').selectOption(state);
        assert.equal(await page.locator('.candidate').count(),0);
        assert.match(await page.locator('.inspector').textContent(),/이전 선택 상세·수치는 숨겼습니다/);
      }
      await page.locator('#state').selectOption('normal');
      await page.locator('.candidate').filter({hasText:'유효 0 상태 표본'}).click();
      assert.match(await page.locator('.inspector').textContent(),/0 ㎡/);
      const opener=page.getByRole('button',{name:'근거 확인',exact:true});
      await opener.focus(); await page.keyboard.press('Enter');
      assert.equal(await page.locator('#evidence').isVisible(),true);
      await page.keyboard.press('Escape');
      assert.equal(await opener.evaluate(e=>e===document.activeElement),true);
    });
    await check(`${task}/${variant}: no uncaught JavaScript errors`,async()=>assert.deepEqual(errors,[]));
    await page.close();
  }
  await browser.close();
  fs.writeFileSync(path.join(out,'results.json'),JSON.stringify({boundary:'Chromium synthetic design prototypes; not human observation, React adoption, live API, or screen-reader acceptance',results},null,2));
  console.log(JSON.stringify(results,null,2));
  if(results.some(x=>!x.pass))process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
