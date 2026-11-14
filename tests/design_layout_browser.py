"""D4 product / D7 synthetic layout regression. No participant or Windows claims."""
import json, os, subprocess, sys, time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect
from tests.rt6_browser import review_server
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/visual-layout'
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 report={'viewport':[1440,1000],'product_fixture':'offline Mock via Review/X1','preview_fixture':'D7 existing synthetic proposals','windows':'NOT RUN','participants':0,'axe':[],'checks':[],'pageerrors':[]}
 server=subprocess.Popen([sys.executable,'-m','http.server','8780','--bind','127.0.0.1','--directory',str(ROOT/'frontend/dist')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:
  for _ in range(50):
   try:urlopen('http://127.0.0.1:8780/d7.html');break
   except OSError:time.sleep(.1)
  with review_server(),sync_playwright() as p:
   b=p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None)
   page=b.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
   page.on('pageerror',lambda e:report['pageerrors'].append(str(e)))
   def audit(name):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    page.evaluate((ROOT/'frontend/node_modules/axe-core/axe.min.js').read_text())
    r=page.evaluate("async()=>{let r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))}}")
    report['axe'].append({'screen':name,**r});assert not r['violations'],r
    for item in r['incomplete']:
     if item['id']!='color-contrast':continue
     for target in item['nodes']:
      value=page.locator(target[0]).first.evaluate("""el=>{let st=getComputedStyle(el),p=el,bg;do{bg=getComputedStyle(p).backgroundColor;p=p.parentElement}while((bg==='rgba(0, 0, 0, 0)'||bg==='transparent')&&p);let lum=s=>s.match(/[0-9.]+/g).slice(0,3).map(Number).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0);let a=lum(st.color),b=lum(bg);return {foreground:st.color,background:bg,opacity:st.opacity,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)}}""")
      report.setdefault('computed_contrast',[]).append({'screen':name,'target':target,**value});assert value['opacity']=='1' and value['ratio']>=4.5,value

   def capture(name):page.screenshot(path=str(OUT/f'{name}.png'),full_page=True)
   for layout in ['a','b']:
    page.goto('http://127.0.0.1:8780/d7.html?layout='+layout)
    summary=page.get_by_role('region',name='현재 제안 요약')
    assert summary.locator('strong').all_text_contents()==['3건','2건','1건','0건']
    assert page.get_by_role('region',name='세 가지 업무 진입').get_by_role('button').count()==3
    audit('d7-'+layout+'-home');capture('after-workspace-'+layout)
    page.get_by_role('button',name='기존 제안 검토',exact=True).click();expect(page.get_by_role('heading',name='사업과 제안을 구분해 검토하세요',exact=True)).to_be_focused()
    selected=page.get_by_role('button',name='중앙역 제안 · 제안 2',exact=False)
    selected.press('Enter');expect(page.get_by_role('heading',name='중앙역 제안',exact=True)).to_be_focused()
    audit('d7-'+layout+'-detail');capture('after-pipeline-'+layout)
    page.get_by_label('검토 메모',exact=True).fill('독립 제안 메모');page.get_by_role('button',name='메모 반영',exact=True).click()
    opener=page.get_by_role('button',name='근거 확인 안내',exact=True);opener.press('Enter')
    for key in ['Tab','Shift+Tab']*3:
     page.keyboard.press(key);assert page.get_by_role('dialog').evaluate('(el)=>el.contains(document.activeElement)')
    audit('d7-'+layout+'-dialog');page.keyboard.press('Escape');expect(opener).to_be_focused()
    page.get_by_role('button',name='← 제안 목록으로',exact=True).click();expect(selected).to_be_focused()
    page.get_by_role('button',name='중앙역 제안 · 제안 3',exact=False).click();expect(page.get_by_label('검토 메모',exact=True)).to_have_value('독립 대안 · 다른 메모')
    page.get_by_role('button',name='보관',exact=True).click()
    assert summary.locator('strong').all_text_contents()==['2건','1건','1건','1건']
    page.locator('.lab>summary').click();page.get_by_label('상태 표본',exact=True).select_option('save_error');page.locator('.lab>summary').click()
    page.get_by_label('제안 이름',exact=True).fill('실패 시 보존');page.get_by_role('button',name='화면에 제안 추가',exact=True).click()
    expect(page.get_by_role('status')).to_contain_text('저장 실패');expect(page.get_by_label('제안 이름',exact=True)).to_have_value('실패 시 보존')
    assert summary.locator('strong').all_text_contents()==['2건','1건','1건','1건']
    audit('d7-'+layout+'-save-error');capture('after-save-error-'+layout)
    report['checks'].append('D7 '+layout+': independent memo, summary counts, archive, failed-save preservation, dialog/return focus')
   page.goto('http://127.0.0.1:8767/')
   page.get_by_label('원천 조회 모드').select_option('mock');page.get_by_role('button',name='원천 조회 / 재조회',exact=True).click()
   choice=page.locator('.d4-candidate-list button').first;choice.press('Enter');expect(choice).to_have_attribute('aria-pressed','true')
   left=page.locator('.d4-candidate-list').bounding_box();right=page.locator('.d4-inspector').bounding_box();assert left['x']+left['width']<=right['x']
   audit('d4-atlas');page.locator('.d4-atlas-layout').screenshot(path=str(OUT/'after-atlas.png'))
   page.get_by_role('checkbox',name='원천은 사업지 식별·근거로 사용하며, 면적·세대수·가격·금융 입력은 미검증 가정임을 확인합니다.').press('Space')
   page.get_by_role('button',name='이 사업지로 Plan·Finance 연결',exact=True).press('Enter')
   screening=page.locator('.d4-screening-layout');expect(screening.locator('.claim-overview>div')).to_have_count(7)
   expect(screening.locator('.claim-warning')).to_contain_text('자동 법적 판정 꺼짐')
   audit('d4-screening');screening.screenshot(path=str(OUT/'after-screening.png'))
   for zoom in [2,4]:
    page.evaluate('(v)=>document.body.style.zoom=v',zoom);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
    expect(screening.locator('.claim-warning')).to_be_visible()
   page.evaluate('document.body.style.zoom=1');page.emulate_media(forced_colors='active');expect(screening.locator('.claim-warning')).to_be_visible();page.emulate_media(forced_colors='none')
   report['checks'].append('D4 list/Inspector parallel, seven axes/warning, CSS zoom 2/4 reflow and forced colors (not Windows actual zoom)')
   assert not report['pageerrors'];report['status']='pass';b.close()
 finally:
  server.terminate();server.wait();(OUT/'layout-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
 print(json.dumps({'status':report.get('status'),'scans':len(report['axe']),'checks':report['checks']},ensure_ascii=False))
if __name__=='__main__':main()
