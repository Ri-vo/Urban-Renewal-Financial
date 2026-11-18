import json
from pathlib import Path
import sys
import os
from http.server import ThreadingHTTPServer
from threading import Thread
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.review_ui.server import Handler
server=ThreadingHTTPServer(('127.0.0.1',8767),Handler)
Thread(target=server.serve_forever,daemon=True).start()
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

OUT=ROOT/'tmp/d4-product-ux'
OUT.mkdir(parents=True,exist_ok=True)
EXE=os.environ.get('D4_CHROMIUM_EXECUTABLE')
AXE=str(ROOT/'frontend/node_modules/axe-core/axe.min.js')
report={'browser_executable':EXE or 'Playwright default','fixture':'offline mock, real Review/X1 API','viewport':1440,'checks':[],'axe':[],'errors':[]}
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=EXE)
 page=b.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
 page.set_default_timeout(10000)
 page.on('pageerror',lambda e:report['errors'].append(str(e)))
 def check(label):report['checks'].append(label);print('PASS',label,flush=True)
 def audit(label):
  page.evaluate(Path(AXE).read_text())
  r=page.evaluate("async()=>{let r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>({target:n.target,summary:n.failureSummary}))})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))}}")
  report['axe'].append({'screen':label,**r});print('AXE',label,len(r['violations']),flush=True)
 def capture(label):page.screenshot(path=str(OUT/(label+'.png')),full_page=True)
 try:
  page.goto('http://127.0.0.1:8767/')
  page.get_by_role('button',name='후보를 새로 찾기',exact=True).click()
  page.get_by_label('원천 조회 모드').select_option('mock')
  page.get_by_role('button',name='자료 조회 / 다시 조회',exact=True).press('Enter')
  confirm=page.get_by_role('checkbox',name='이 자료는 사업지와 근거 확인에 사용하며, 수지 검토의 면적·세대수·가격 등은 별도 가정임을 확인합니다.')
  connect=page.get_by_role('button',name='이 사업지로 계획·수지 검토 시작',exact=True)
  expect(confirm).to_be_visible();expect(connect).to_be_disabled()
  confirm.focus();confirm.press('Space');expect(confirm).to_be_checked();expect(connect).to_be_enabled()
  confirm.press('Space');expect(connect).to_be_disabled();confirm.press('Space')
  check('A5-7 checkbox Space and connection disabled/enabled')
  audit('atlas-inspector');capture('after-atlas-1440')
  for i in range(2):
   connect.press('Enter')
   expect(page.get_by_role('heading',name='Plan·Finance 연결 완료 · 선택 사업지 · Screening · 금융 입력은 미검증 가정 · 법적 적용 미판정',exact=True)).to_be_focused()
  check('A8 repeated connection focuses named result heading')
  axes=page.locator('.d4-judgment').first
  expect(axes.locator('.claim-overview > div')).to_have_count(7)
  for summary in axes.locator('.claim-overview dd > details > summary').all():
   summary.press('Enter');expect(summary.locator('..')).to_have_attribute('open','');summary.press('Enter')
  expect(axes.locator('details[open]')).to_have_count(0)
  expect(axes.locator('.claim-warning')).to_be_visible()
  check('A10-11 seven axes toggle and all closed retain legal warning')
  axes.scroll_into_view_if_needed();audit('screening');capture('after-screening-1440')
  note=page.get_by_role('textbox',name='검토 메모',exact=True)
  note.fill('세 진입점 왕복 후 유지할 메모')
  before_storage=page.evaluate('JSON.stringify(sessionStorage)')
  for entry in ('Inspector','Screening','Brief'):
   opener=page.get_by_role('button',name=('검토 근거 보기' if entry == 'Screening' else entry+' 근거·판본 열람'),exact=True)
   opener.press('Enter');expect(page.get_by_role('dialog')).to_be_visible()
   for key in ('Tab','Shift+Tab')*3:
    page.keyboard.press(key);assert page.get_by_role('dialog').evaluate('(el)=>el.contains(document.activeElement)')
   audit('evidence-'+entry);page.keyboard.press('Escape');expect(opener).to_be_focused()
   expect(note).to_have_value('세 진입점 왕복 후 유지할 메모')
   assert page.evaluate('JSON.stringify(sessionStorage)')==before_storage
  check('A12 all three Reader entry contexts preserve note/storage and Escape restores opener')
  page.get_by_role('button',name='명시적 가정 연결 · 재계산',exact=True).press('Enter')
  expect(page.get_by_role('table',name='대안 월별 수지 (원)',exact=True)).to_be_visible()
  page.get_by_role('button',name='현재 대안으로 A/B 비교',exact=True).press('Enter')
  expect(page.get_by_role('table',name='A/B 비교 (원)',exact=True)).to_be_visible();audit('calculated-comparison');capture('after-comparison-1440')
  check('B14-17 actual calculation and comparison tables')
  price=page.get_by_label('일반분양 단가 (원/세대)',exact=True);value=price.input_value();price.fill(str(int(value)+1))
  page.get_by_role('button',name='조건 적용 · 이전 결과 숨기기',exact=True).press('Enter')
  expect(page.get_by_role('table',name='대안 월별 수지 (원)',exact=True)).to_have_count(0)
  expect(page.get_by_role('table',name='A/B 비교 (원)',exact=True)).to_have_count(0)
  page.get_by_role('button',name='입력 Undo',exact=True).press('Enter');expect(price).to_have_value(value)
  check('B15-16 edit invalidates results and comparison; Undo restores input only')
  # Forward/reverse full-document tab traversal: collect landmarks and verify cycling.
  page.evaluate('document.activeElement.blur()');page.keyboard.press('Control+Home')
  names=[]
  for _ in range(100):
   page.keyboard.press('Tab');names.append(page.evaluate("document.activeElement.tagName+':'+(document.activeElement.getAttribute('name')||document.activeElement.textContent||'').trim().slice(0,60)"))
  assert any('자료 조회' in n for n in names) and any('입력 Undo' in n for n in names)
  for _ in range(100):page.keyboard.press('Shift+Tab')
  check('A4 forward/reverse keyboard traversal reaches source and input controls')
  report['tab_order']=names
  assert not report['errors'], report['errors']
  assert all(not item['violations'] for item in report['axe']),report['axe']
  report['status']='pass'
 finally:
  page.screenshot(path=str(OUT/'last-state.png'),full_page=True)
  (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
  b.close()
