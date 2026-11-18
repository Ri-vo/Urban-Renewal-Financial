"""D6/7/8 built React synthetic previews: actual browser evidence, not NVDA/participant results."""
import json,subprocess,time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/design-remaining'
URL='http://127.0.0.1:8780/'
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 report={'status':'error','fixture':'P27/P28/P29 synthetic','nvda':'NOT RUN','participants':0,'checks':[],'axe':[]}
 servers=[subprocess.Popen(['python','-m','http.server',str(port),'--bind','127.0.0.1','--directory',str(folder)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) for port,folder in [(8780,ROOT/'frontend/dist'),(8781,ROOT)]]
 try:
  for _ in range(100):
   try:
    with urlopen(URL+'evidence-reader.html',timeout=1):break
   except OSError:time.sleep(.1)
  with sync_playwright() as p:
   browser=p.chromium.launch()
   for task in ['d6','d7','d8']:
    for layout in ['a','b']:
     page=browser.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
     errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
     def capture(name):
      assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),name
      page.screenshot(path=str(OUT/f'{task}-{layout}-{name}.png'),full_page=True)
     def audit(name):
      page.add_script_tag(path=str(ROOT/'frontend/node_modules/axe-core/axe.min.js'))
      r=page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,nodes:v.nodes.map(n=>n.target)}))}}""")
      report['axe'].append({'task':task,'layout':layout,'screen':name,**r})
      assert not r['violations'],r
      # Preserve axe's incomplete records; independently inspect actual computed colors.
      for item in r['incomplete']:
       if item['id']!='color-contrast':continue
       for target in item['nodes']:
        review=page.locator(target[0]).first.evaluate("""el=>{
          const style=getComputedStyle(el);let parent=el,bg;
          do{bg=getComputedStyle(parent).backgroundColor;parent=parent.parentElement}while((bg==='rgba(0, 0, 0, 0)'||bg==='transparent')&&parent);
          const lum=s=>s.match(/[0-9.]+/g).slice(0,3).map(Number).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0);
          const a=lum(style.color),b=lum(bg);return {foreground:style.color,background:bg,opacity:style.opacity,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)};
        }""")
        assert review['opacity']=='1' and review['ratio']>=4.5,review
        report.setdefault('computed_contrast_review',[]).append({'task':task,'layout':layout,'screen':name,'target':target,**review})
     def setting(value):
      page.locator('.lab>summary').click();page.get_by_label('상태 표본',exact=True).select_option(value);page.locator('.lab>summary').click()
     def close_dialog(opener):
      dialog=page.get_by_role('dialog');expect(dialog).to_be_visible()
      for key in ['Tab','Shift+Tab']*3:
       page.keyboard.press(key);assert page.evaluate('document.querySelector("dialog").contains(document.activeElement)')
      page.keyboard.press('Escape');expect(dialog).to_have_count(0);expect(opener).to_be_focused()
     # Existing HTML is captured only as the design baseline, never as new TSX evidence.
     page.goto(f'http://127.0.0.1:8781/docs/design/{task.upper()}/{layout}.html',wait_until='networkidle')
     capture('before-html')
     page.goto(URL+{'d6':'evidence-reader','d7':'workspace-pipeline','d8':'site-comparison'}[task]+'.html?layout='+layout,wait_until='networkidle')
     capture('entry');audit('entry')
     if task=='d6':
      page.get_by_label('검토 메모',exact=True).fill('유지해야 할 메모')
      entry=page.get_by_role('button',name='적용 근거 확인',exact=True)
      entry.press('Enter');expect(page.get_by_role('heading',name='이 자료로 판단할 수 있는 범위')).to_be_focused()
      expect(page.get_by_test_id('observed')).to_have_text('50%')
      capture('reader');audit('reader')
      if layout=='a':page.get_by_text('출처·판본·적용 범위 확인',exact=True).press('Enter')
      expect(page.get_by_text('2026-09-30 · 합성 예시',exact=True)).to_be_visible()
      page.get_by_text('원문 위치·변경 계보 확인',exact=True).press('Enter')
      opener=page.get_by_role('button',name='원문 접근 상태 확인',exact=True);opener.press('Enter');capture('dialog');audit('dialog');close_dialog(opener)
      for state in ['404','denied','unknown','conflict','stale','retired','zero','legal_null','adjacent']:
       setting(state);expect(page.get_by_role('region',name='법적 판단 제한')).to_contain_text('자동 법적 판정은 꺼져 있습니다')
       if state in ['stale','retired']:expect(page.get_by_test_id('observed')).to_have_text('과거 수치 숨김')
       if state=='zero':expect(page.get_by_test_id('observed')).to_have_text('0%')
       if state=='conflict':expect(page.get_by_test_id('observed')).to_have_text('예시 v1: 50% / v2: 60%')
       capture(state)
      setting('normal');page.get_by_role('button',name='사전 검토로 돌아가기',exact=True).first.press('Enter');expect(entry).to_be_focused();expect(page.get_by_label('검토 메모',exact=True)).to_have_value('유지해야 할 메모')
      entry.press('Enter');page.go_back();expect(entry).to_be_focused()
      for context,cta,back in [('Inspector','이 근거 확인','사업지 검토로 돌아가기'),('Brief','당시 근거 보기','검토 기록으로 돌아가기')]:
       page.locator('.lab>summary').click();page.get_by_label('진입 맥락',exact=True).select_option(context);page.locator('.lab>summary').click()
       page.get_by_role('button',name=cta,exact=True).press('Enter');page.get_by_role('button',name=back,exact=True).first.press('Enter');expect(page.get_by_role('button',name=cta,exact=True)).to_be_focused()
     elif task=='d7':
      expect(page.get_by_role('region',name='세 가지 업무 진입').get_by_role('button')).to_have_count(3)
      opener=page.get_by_role('button',name='가정 분석 진입 안내',exact=True);opener.press('Enter');close_dialog(opener)
      page.get_by_role('button',name='기존 제안 검토',exact=True).press('Enter')
      capture('pipeline');audit('pipeline')
      a=page.get_by_role('button',name='중앙역 제안 · 제안 2',exact=False);a.press('Enter')
      expect(page.get_by_label('검토 메모',exact=True)).to_have_value('원가 범위 추가 확인')
      page.get_by_label('검토 메모',exact=True).fill('이 제안만의 메모')
      page.get_by_role('button',name='메모 반영',exact=True).press('Enter');capture('detail');audit('detail')
      page.get_by_role('button',name='← 제안 목록으로',exact=True).press('Enter');expect(a).to_be_focused()
      page.get_by_role('button',name='중앙역 제안 · 제안 3',exact=False).press('Enter');expect(page.get_by_label('검토 메모',exact=True)).to_have_value('독립 대안 · 다른 메모')
      page.get_by_role('button',name='← 제안 목록으로',exact=True).press('Enter')
      setting('save_error');page.get_by_label('제안 이름',exact=True).fill('중앙역 제안');page.get_by_role('button',name='화면에 제안 추가',exact=True).press('Enter');expect(page.get_by_role('status')).to_contain_text('저장 실패');expect(page.get_by_label('제안 이름',exact=True)).to_have_value('중앙역 제안');capture('save-error')
      setting('normal');page.get_by_role('button',name='화면에 제안 추가',exact=True).press('Enter');expect(page.get_by_role('button',name='중앙역 제안 · 제안 4',exact=False)).to_be_visible()
      a=page.get_by_role('button',name='중앙역 제안 · 제안 2',exact=False);a.press('Enter');expect(page.get_by_label('검토 메모',exact=True)).to_have_value('이 제안만의 메모');page.get_by_role('button',name='보관',exact=True).press('Enter');expect(a).to_have_count(0)
      page.get_by_role('button',name='보관함 보기',exact=True).press('Enter');page.get_by_role('button',name='중앙역 제안 · 제안 2',exact=False).press('Enter');page.get_by_role('button',name='보관 해제',exact=True).press('Enter');page.get_by_role('button',name='현재 목록 보기',exact=True).press('Enter');expect(page.get_by_role('button',name='중앙역 제안 · 제안 2',exact=False)).to_be_visible()
      for state in ['stale','restore','source_error','empty']:setting(state);capture(state)
     else:
      expect(page.get_by_test_id('area-a')).to_have_text('12,000 ㎡');expect(page.get_by_test_id('area-b')).to_have_text('비교불가');expect(page.get_by_test_id('area-c')).to_have_text('15,000 ㎡')
      capture('matrix');audit('matrix')
      opener=page.get_by_role('button',name='인천권 후보 면적 근거 확인',exact=True);opener.press('Enter');expect(page.get_by_role('dialog')).not_to_contain_text('20,000');expect(page.get_by_role('dialog')).not_to_contain_text('18%');capture('restricted-evidence');audit('restricted-evidence');close_dialog(opener)
      for state in ['definition','date','rights','coverage','zero','source_error','outside','all_blocked','map_error']:
       setting(state)
       if state in ['definition','date','rights','coverage']:
        expect(page.get_by_test_id('area-c')).to_have_text('비교불가');expect(page.get_by_test_id('area-a')).to_have_text('12,000 ㎡')
       if state=='zero':expect(page.get_by_test_id('area-a')).to_have_text('0 ㎡')
       capture(state)
      setting('normal');page.get_by_label('검토 조건 메모',exact=True).fill('자료 기준일 확인')
      a=page.get_by_role('button',name='부산권 후보 상세 열기',exact=True);a.press('Enter');expect(page.get_by_role('heading',name='부산권 후보 상세',exact=True)).to_be_focused();page.get_by_role('button',name='이 사업지의 자료 변경 시연',exact=True).press('Enter');page.get_by_role('button',name='← 비교로 돌아가기',exact=True).press('Enter');expect(a).to_be_focused();expect(page.get_by_label('검토 조건 메모',exact=True)).to_have_value('자료 기준일 확인');expect(page.get_by_test_id('area-c')).to_have_text('비교불가');expect(page.get_by_test_id('area-a')).to_have_text('12,000 ㎡');capture('detail-return-stale')
      page.get_by_label('인천권 후보',exact=True).uncheck();page.get_by_label('부산권 후보',exact=True).uncheck();expect(page.get_by_role('heading',name='서로 다른 후보 2개 이상을 선택하세요')).to_be_visible();page.get_by_label('인천권 후보',exact=True).check();expect(page.get_by_test_id('area-b')).to_have_text('비교불가')
      setting('empty');expect(page.get_by_role('heading',name='조건 일치 0건',exact=True)).to_be_visible();capture('empty')
     assert not errors,errors
     report['checks'].append({'task':task,'layout':layout,'status':'passed'})
     page.close()
   browser.close()
   report['status']='passed'
 except Exception as e:
  report['error']=repr(e);raise
 finally:
  for s in servers:s.terminate();s.wait(timeout=10)
  (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
