"""Built D4 React design preview; synthetic fixtures, no NVDA/real-data claim."""
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'tmp/d4-tsx'
URL='http://127.0.0.1:8778/atlas-screening.html'

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    report={'status':'error','nvda':'not_run','fixture':'synthetic-d4-tsx-1','checks':[],'axe':[]}
    server=subprocess.Popen(['python','-m','http.server','8778','--bind','127.0.0.1','--directory',str(ROOT/'frontend/dist')],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                with urlopen(URL,timeout=1):break
            except OSError:time.sleep(.1)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('D4_CHROMIUM_EXECUTABLE') or None)
            try:
                baseline=os.environ.get('D4_BEFORE_DIST')
                if baseline:
                    before_server=subprocess.Popen(['python','-m','http.server','8779','--bind','127.0.0.1','--directory',str(ROOT/baseline)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                    try:
                        for _ in range(100):
                            try:
                                with urlopen('http://127.0.0.1:8779/d4.html',timeout=1):break
                            except OSError:time.sleep(.1)
                        before=browser.new_page(viewport={'width':1440,'height':1000},reduced_motion='reduce')
                        before.goto('http://127.0.0.1:8779/d4.html?layout=a',wait_until='networkidle')
                        before.get_by_role('button',name='신길 B 검토 후보',exact=False).click()
                        before.screenshot(path=str(OUT/'v13-before-1440-atlas.png'),full_page=True)
                        before.get_by_role('button',name='법적 미판정·추가 확인 보기 →',exact=True).click()
                        before.screenshot(path=str(OUT/'v13-before-1440-screening.png'),full_page=True)
                        before.close()
                        report['visual_baseline']={'source_head':'06b551bcb35f8d363e80aed8e91d6b4edbbf2508','version':'v1.3','layout':'a','width':1440,'fixture':'MOCK-002'}
                    finally:before_server.terminate();before_server.wait(timeout=10)
                for layout in ['a','b']:
                    for width in [390,768,1440]:
                        page=browser.new_page(viewport={'width':width,'height':1000},reduced_motion='reduce')
                        errors=[]
                        page.on('pageerror',lambda error:errors.append(str(error)))
                        def capture(name):
                            page.screenshot(path=str(OUT/f'{layout}-{width}-{name}.png'),full_page=True)
                            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),f'page overflow: {name}'
                        def select(name='신길 B 검토 후보'):
                            page.get_by_role('button',name=name,exact=False).press('Enter')
                            expect(page.get_by_role('heading',name=name,exact=True)).to_be_focused()
                        def audit(name):
                            page.add_script_tag(path=str(ROOT/'frontend/node_modules/axe-core/axe.min.js'))
                            result=page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,help:v.help,nodes:v.nodes.map(n=>({target:n.target,failureSummary:n.failureSummary,any:n.any.map(c=>({id:c.id,message:c.message,data:c.data}))}))}))}}""")
                            report['axe'].append({'layout':layout,'width':width,'screen':name,**result})
                            if result['incomplete']:print('AXE_REVIEW',json.dumps({'layout':layout,'width':width,'screen':name,'incomplete':result['incomplete']},ensure_ascii=False),flush=True)
                            assert not result['violations'],result
                            if name=='dialog':
                                # Independently inspect all actual dialog paragraph text, including axe's
                                # top-layer overlap/unknown-background review nodes. No rule is disabled.
                                review=page.evaluate("""() => {
                                  const dialog=document.querySelector('dialog');
                                  const bg=getComputedStyle(dialog);
                                  const rgb=value=>value.match(/[0-9.]+/g).slice(0,3).map(Number);
                                  const luminance=value=>rgb(value).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((s,x,i)=>s+x*[.2126,.7152,.0722][i],0);
                                  return [...dialog.querySelectorAll('p')].map(el=>{
                                    el.scrollIntoView({block:'center'});
                                    const style=getComputedStyle(el),range=document.createRange();
                                    range.selectNodeContents(el);
                                    const samples=[...range.getClientRects()].filter(r=>r.width&&r.height).map(r=>{
                                      const x=(r.left+r.right)/2,y=(r.top+r.bottom)/2,top=document.elementFromPoint(x,y);
                                      return {visible:y>=0&&y<innerHeight&&x>=0&&x<innerWidth&&!!top&&(top===el||el.contains(top))};
                                    });
                                    const a=luminance(style.color),b=luminance(bg.backgroundColor);
                                    return {text:el.textContent,foreground:style.color,background:bg.backgroundColor,
                                      foregroundOpacity:style.opacity,dialogOpacity:bg.opacity,backgroundImage:bg.backgroundImage,
                                      ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05),samples};
                                  });
                                }""")
                                for item in review:
                                    assert item['foregroundOpacity']=='1' and item['dialogOpacity']=='1'
                                    assert item['backgroundImage']=='none' and item['background']=='rgb(21, 25, 34)'
                                    assert item['ratio']>=4.5 and item['samples'] and all(x['visible'] for x in item['samples']),item
                                report.setdefault('dialog_contrast_review',[]).append({'layout':layout,'width':width,'paragraphs':review})
                        page.goto(URL+'?layout='+layout,wait_until='networkidle')
                        capture('atlas-list');audit('atlas-list')
                        # Approved D13 consumer contract: inspect actual computed paint, not source literals.
                        tokens=page.locator('.d4').evaluate("""el=>{const s=getComputedStyle(el);return {canvas:s.backgroundColor,ink:s.color,font:s.fontFamily}}""")
                        assert tokens['canvas']=='rgb(11, 13, 17)' and tokens['ink']=='rgb(244, 245, 247)',tokens
                        assert 'Pretendard' in tokens['font'],tokens
                        primary=page.locator('.filter .primary').evaluate("""el=>{const s=getComputedStyle(el);return {bg:s.backgroundColor,fg:s.color,border:s.borderColor}}""")
                        assert primary['bg']=='rgb(244, 245, 247)' and primary['fg']=='rgb(11, 13, 17)',primary
                        report.setdefault('d13_tokens',[]).append({'layout':layout,'width':width,**tokens,'primary':primary})
                        assert page.locator('.d4 .d13-badge').count()>0, 'D13 common StatusBadge must render'
                        select();capture('atlas-detail')
                        expect(page.get_by_role('region',name='현재 판단과 미확인 사항')).to_contain_text('추진단계 미확인')
                        details=page.locator('.detail-panel .evidence-disclosure')
                        expect(details).not_to_have_attribute('open','')
                        details.locator('summary').click()
                        expect(details).to_have_attribute('open','')
                        expect(details).to_contain_text('문서 기준일')
                        details.locator('summary').click()
                        expect(details).not_to_have_attribute('open','')
                        expect(page.locator('.detail-panel')).not_to_contain_text('MOCK-')
                        expect(page.locator('.detail-panel .key-status')).to_have_text('추진단계 미확인')
                        opener=page.get_by_role('button',name='근거 확인',exact=True)
                        opener.press('Enter');expect(page.get_by_role('dialog')).to_be_visible()
                        expect(page.get_by_role('dialog')).not_to_contain_text('MOCK-')
                        expect(page.get_by_role('dialog')).not_to_contain_text('공식 ID')
                        capture('dialog');audit('dialog')
                        for key in ['Tab','Shift+Tab']*3:
                            page.keyboard.press(key)
                            assert page.evaluate('document.querySelector("dialog").contains(document.activeElement)')
                        page.evaluate("() => document.querySelector('dialog').addEventListener('close', () => document.body.dataset.d4DialogClosed='yes', {once:true})")
                        page.keyboard.press('Escape');expect(page.get_by_role('dialog')).to_be_hidden();page.wait_for_function("document.body.dataset.d4DialogClosed === 'yes'");expect(opener).to_be_focused()
                        page.get_by_role('button',name='법적 미판정·추가 확인 보기 →',exact=True).press('Enter')
                        expect(page.get_by_role('heading',name='확인된 자료와 남은 검토')).to_be_focused()
                        capture('screening');audit('screening')
                        page.locator('.next-actions .primary').hover()
                        audit('primary-hover')
                        expect(page.locator('.legal')).to_contain_text('법적 적용 미판정')
                        expect(page.locator('.legal .d13-badge--warning')).to_contain_text('전문가 검토 필요')
                        expect(page.locator('.next-actions button').first).to_have_text('확인할 근거·판본 보기 →')
                        expect(page.locator('.next-actions button').nth(1)).to_have_text('독립 가정 분석 안내')
                        if layout=='a' and width==390:
                            table=page.get_by_role('region',name='자료 확인표, 좁은 화면에서 가로 스크롤')
                            table.focus();page.keyboard.press('ArrowRight');page.wait_for_timeout(250)
                            assert table.evaluate('(e)=>e.scrollLeft>0')
                        # Reasons are on demand in A and B; all seven remain independently readable.
                        disclosure=page.locator('.axis-reason' if layout=='a' else '.axis')
                        expect(disclosure).to_have_count(7)
                        for item in disclosure.all():
                            expect(item).not_to_have_attribute('open','')
                            item.locator('summary').press('Enter')
                            expect(item).to_have_attribute('open','')
                            expect(item.locator('p')).to_be_visible()
                            expect(page.locator('.legal')).to_be_visible()
                            item.locator('summary').press('Enter')
                        disclosure.nth(1).locator('summary').press('Enter')
                        capture('axis-detail');audit('axis-detail')
                        disclosure.nth(1).locator('summary').press('Enter')
                        text=page.locator('#content').inner_text()
                        for internal in ['MOCK-', 'needs_expert', 'Rule OFF', 'Claim', 'Fixture', 'null']:
                            assert internal not in text,(internal,text)
                        expect(page.locator('.legal')).to_be_visible()
                        expect(page.locator('.observation-disclosure')).not_to_have_attribute('open','')
                        page.locator('.observation-disclosure summary').press('Enter')
                        expect(page.locator('#content').get_by_test_id('area')).to_be_visible()
                        # Diagnostics are still available outside the product flow, opt-in only.
                        page.locator('.lab>summary').click()
                        expect(page.locator('.lab')).to_contain_text('MOCK-002')
                        expect(page.locator('.lab')).to_contain_text('Rule OFF / needs_expert')
                        page.locator('.lab>summary').click()
                        def change_state(value):
                            page.locator('.lab>summary').click()
                            page.get_by_label('상태',exact=True).select_option(value)
                            page.locator('.lab>summary').click()
                        report.setdefault('progressive_disclosure',[]).append({'layout':layout,'width':width,'axes':7,'all_reasons_keyboard_readable':True,'warning_outside_disclosures':True,'product_internal_labels_absent':True})
                        for value in ['rights','recorded','stale','unsupported','missing']:
                            change_state(value)
                            expect(page.get_by_role('status')).to_contain_text({'rights':'좌표','recorded':'수집','stale':'구버전','unsupported':'미산정','missing':'미산정'}[value])
                            expect(page.locator('.legal')).to_contain_text('자동 법적 판정은 꺼져 있습니다')
                            if value=='stale':expect(page.locator('#content').get_by_test_id('area')).to_have_text('이전 값 숨김')
                            capture(value)
                        for value in ['loading','empty','error','outside']:
                            change_state(value)
                            expect(page.get_by_role('heading',name='이번 조회의 사전 검토 대상 없음')).to_be_visible()
                            expect(page.locator('#content').get_by_test_id('area')).to_have_count(0)
                            expect(page.locator('.screen-grid')).to_have_count(0)
                            capture(value)
                        change_state('normal')
                        page.get_by_role('button',name='← 탐색으로 복귀',exact=True).press('Enter')
                        for name,expected in [('유효 0 상태 표본','0 ㎡'),('성수 C 검토 후보','미확인 — 0 아님')]:
                            select(name)
                            page.locator('.detail-panel .evidence-disclosure summary').click()
                            expect(page.locator('#content').get_by_test_id('area')).to_have_text(expected)
                            capture('zero' if expected=='0 ㎡' else 'unknown')
                            if layout=='b' or width==390:page.get_by_role('button',name='← 후보 목록으로',exact=True).press('Enter')
                        search=page.get_by_label('후보명 · 지역 검색')
                        search.fill('없는 후보');search.press('Enter')
                        expect(page.get_by_role('heading',name='검색 조건에 맞는 후보가 없습니다')).to_be_visible()
                        expect(page.locator('#content').get_by_test_id('area')).to_have_count(0)
                        page.get_by_role('button',name='검색 조건 해제',exact=True).press('Enter')
                        select()
                        page.get_by_role('button',name='법적 미판정·추가 확인 보기 →',exact=True).press('Enter')
                        page.get_by_role('button',name='독립 가정 분석 안내',exact=True).press('Enter')
                        expect(page.get_by_role('dialog')).to_contain_text('계산·세션 생성을 수행하지 않습니다')
                        page.evaluate("() => {delete document.body.dataset.d4FinanceClosed; document.querySelector('dialog').addEventListener('close', () => document.body.dataset.d4FinanceClosed='yes', {once:true});}")
                        page.keyboard.press('Escape')
                        expect(page.get_by_role('dialog')).to_be_hidden()
                        page.wait_for_function("document.body.dataset.d4FinanceClosed === 'yes'")
                        expect(page.get_by_role('button',name='독립 가정 분석 안내',exact=True)).to_be_focused()
                        page.get_by_role('button',name='← 탐색으로 복귀',exact=True).press('Enter')
                        expect(page.get_by_role('heading',name='신길 B 검토 후보',exact=True)).to_be_visible()
                        page.get_by_role('button',name='시각 연구·구조 비교',exact=True).click()
                        capture('research')
                        assert not errors,errors
                        report['checks'].append({'layout':layout,'width':width,'status':'passed'})
                        page.close()
                # Exercise the actual sequential keyboard order, without locator.focus/press/click.
                for layout in ['a','b']:
                    for width,forced in [(320,'none'),(640,'none'),(1440,'none'),(390,'active')]:
                        page=browser.new_page(viewport={'width':width,'height':1000},forced_colors=forced)
                        page.goto(URL+'?layout='+layout,wait_until='networkidle')
                        trace=[]
                        def tab_to(target):
                            for _ in range(45):
                                if target.evaluate('(el)=>el===document.activeElement'):return
                                page.keyboard.press('Tab')
                                trace.append(page.evaluate('document.activeElement.tagName+":"+(document.activeElement.getAttribute("aria-label")||document.activeElement.textContent||"").trim().slice(0,90)'))
                            raise AssertionError('Keyboard target unreachable: '+str(trace))
                        skip=page.get_by_role('link',name='본문으로 이동',exact=True)
                        tab_to(skip);page.keyboard.press('Enter');expect(page.locator('#content')).to_be_focused()
                        search=page.get_by_label('후보명 · 지역 검색')
                        tab_to(search);page.keyboard.type('신길');page.keyboard.press('Enter')
                        selected=page.get_by_role('button',name='신길 B 검토 후보',exact=False)
                        tab_to(selected);page.keyboard.press('Enter')
                        expect(page.get_by_role('heading',name='신길 B 검토 후보',exact=True)).to_be_focused()
                        evidence=page.get_by_role('button',name='근거 확인',exact=True)
                        tab_to(evidence);page.keyboard.press('Enter')
                        expect(page.get_by_role('dialog')).to_be_visible()
                        for key in ['Tab','Shift+Tab']*3:
                            page.keyboard.press(key)
                            assert page.evaluate('document.querySelector("dialog").contains(document.activeElement)')
                        page.evaluate("() => document.querySelector('dialog').addEventListener('close', () => document.body.dataset.d4DialogClosed='yes', {once:true})")
                        page.keyboard.press('Escape');expect(page.get_by_role('dialog')).to_be_hidden();page.wait_for_function("document.body.dataset.d4DialogClosed === 'yes'");expect(evidence).to_be_focused()
                        tab_to(page.get_by_role('button',name='법적 미판정·추가 확인 보기 →',exact=True));page.keyboard.press('Enter')
                        expect(page.get_by_role('heading',name='확인된 자료와 남은 검토')).to_be_focused()
                        expect(page.locator('.legal')).to_contain_text('법정 대지·유효 조례·인가/변경판본')
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
                        page.screenshot(path=str(OUT/f'keyboard-{layout}-{width}-{forced}-screening.png'),full_page=True)
                        tab_to(page.get_by_role('button',name='← 탐색으로 복귀',exact=True));page.keyboard.press('Enter')
                        expect(search).to_have_value('신길')
                        expect(page.get_by_role('heading',name='신길 B 검토 후보',exact=True)).to_be_visible()
                        if layout=='b' or width<=600:
                            tab_to(page.get_by_role('button',name='← 후보 목록으로',exact=True));page.keyboard.press('Enter')
                            expect(selected).to_be_focused()
                        expect(selected).to_have_attribute('aria-pressed','true')
                        expect(page.get_by_role('button',name='상도 A 검토 후보',exact=False)).to_have_count(0)
                        report.setdefault('keyboard_reflow',[]).append({'layout':layout,'width':width,'forced_colors':forced,'status':'passed','tab_trace':trace,'reflow_equivalent_only':width in [320,640]})
                        page.close()
                report['status']='passed'
            finally:browser.close()
    except Exception as error:
        report['error']=repr(error)
        raise
    finally:
        server.terminate();server.wait(timeout=10)
        (OUT/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
if __name__=='__main__':main()

