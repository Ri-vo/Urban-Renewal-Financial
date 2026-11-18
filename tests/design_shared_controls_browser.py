"""D6/7/8 D13 control consumption on built synthetic previews; no participant/SR claim."""
import json
import os
import subprocess
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'tmp/design-shared-controls'

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report = {'checks': [], 'axe': [], 'screen_reader': 'NOT RUN',
              'native_browser_zoom': 'NOT RUN', 'fixture': 'synthetic preview'}
    server = subprocess.Popen(['python', '-m', 'http.server', '8782', '--bind',
                              '127.0.0.1', '--directory', str(ROOT / 'frontend/dist')],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                urlopen('http://127.0.0.1:8782/evidence-reader.html', timeout=1).close()
                break
            except OSError:
                time.sleep(.1)
        with sync_playwright() as p:
            options = {'executable_path': os.environ['D4_CHROMIUM_EXECUTABLE']} if os.environ.get('D4_CHROMIUM_EXECUTABLE') else {}
            browser = p.chromium.launch(**options)
            for task in ['d6', 'd7', 'd8']:
                for layout in ['a', 'b']:
                    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.goto(f"http://127.0.0.1:8782/{ {'d6':'evidence-reader','d7':'workspace-pipeline','d8':'site-comparison'}[task] }.html?layout={layout}")
                    page.locator('.lab>summary').click()
                    select = page.get_by_label('전체 화면 구조', exact=True)
                    select.focus()
                    expect(select).to_be_focused()
                    if not os.environ.get('D678_CAPTURE_BASELINE'):
                        assert select.evaluate("e=>getComputedStyle(e).outlineStyle") == 'solid'
                    if task == 'd7':
                        page.get_by_role('button', name='기존 제안 검토', exact=True).press('Enter')
                        page.get_by_role('button', name='중앙역 제안 · 제안 2', exact=False).press('Enter')
                    if task in ['d6', 'd7']:
                        memo = page.get_by_label('검토 메모', exact=True)
                        memo.fill('독립 메모 · 입력과 복귀 유지')
                        memo.press('Tab')
                        expect(memo).to_have_value('독립 메모 · 입력과 복귀 유지')
                        if not os.environ.get('D678_CAPTURE_BASELINE'):
                            assert memo.evaluate('e=>getComputedStyle(e).fontFamily') == select.evaluate('e=>getComputedStyle(e).fontFamily')
                    else:
                        checkbox = page.get_by_label('인천권 후보', exact=True)
                        checkbox.focus()
                        checkbox.press('Space')
                        expect(checkbox).not_to_be_checked()
                        checkbox.press('Space')
                        expect(checkbox).to_be_checked()
                        if not os.environ.get('D678_CAPTURE_BASELINE'):
                            assert checkbox.evaluate('e=>getComputedStyle(e).appearance') == 'none'
                            assert checkbox.evaluate("e=>getComputedStyle(e, '::after').content") == '"✓"'
                        opener = page.get_by_role('button', name='인천권 후보 면적 근거 확인', exact=True)
                        opener.press('Enter')
                        expect(page.get_by_role('dialog')).not_to_contain_text('20,000')
                        page.keyboard.press('Escape')
                        expect(opener).to_be_focused()
                    label = 'before' if os.environ.get('D678_CAPTURE_BASELINE') else 'after'
                    page.screenshot(path=str(OUT / f'{task}-{layout}-{label}.png'), full_page=True)
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
                    if not os.environ.get('D678_CAPTURE_BASELINE'):
                        page.add_script_tag(path=str(ROOT / 'frontend/node_modules/axe-core/axe.min.js'))
                        result = page.evaluate("""async()=>{const r=await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return {violations:r.violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)})),incomplete:r.incomplete.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))}}""")
                        report['axe'].append({'task': task, 'layout': layout, **result})
                        assert not result['violations'], result
                        for item in result['incomplete']:
                            if item['id'] != 'color-contrast':
                                continue
                            for target in item['targets']:
                                colors = page.locator(target[0]).first.evaluate("""e=>{const s=getComputedStyle(e);const lum=c=>c.match(/[0-9.]+/g).slice(0,3).map(Number).map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4).reduce((a,x,i)=>a+x*[.2126,.7152,.0722][i],0);const a=lum(s.color),b=lum(s.backgroundColor);return {foreground:s.color,background:s.backgroundColor,opacity:s.opacity,ratio:(Math.max(a,b)+.05)/(Math.min(a,b)+.05)}}""")
                                assert colors['opacity'] == '1' and colors['ratio'] >= 4.5, colors
                                report.setdefault('computed_contrast', []).append({'task': task, 'layout': layout, 'target': target, **colors})
                        if task == 'd8' and layout == 'b':
                            expect(page.get_by_role('group', name='집중할 확인 항목', exact=True)).to_be_visible()
                        page.emulate_media(forced_colors='active')
                        if task == 'd8':
                            checkbox.focus()
                            assert checkbox.evaluate('e=>getComputedStyle(e).appearance') == 'auto'
                            checkbox.press('Space')
                            expect(checkbox).not_to_be_checked()
                            checkbox.press('Space')
                            expect(checkbox).to_be_checked()
                        page.emulate_media(forced_colors='none')
                        # CSS zoom exercises desktop reflow; does not claim Windows Ctrl+plus validation.
                        for zoom in [2, 4]:
                            page.evaluate('(z)=>document.documentElement.style.zoom=String(z)', zoom)
                            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (task, layout, zoom)
                            if task == 'd8':
                                checkbox.focus()
                                expect(checkbox).to_be_focused()
                                assert checkbox.bounding_box()['width'] >= 18
                            else:
                                memo.focus()
                                expect(memo).to_be_focused()
                                expect(memo).to_have_value('독립 메모 · 입력과 복귀 유지')
                        page.evaluate("document.documentElement.style.zoom='1'")
                    assert not errors, errors
                    report['checks'].append({'task': task, 'layout': layout, 'status': 'PASS'})
                    page.close()
            browser.close()
        report['status'] = 'PASS'
    finally:
        server.terminate()
        server.wait(timeout=10)
        (OUT / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False))

if __name__ == '__main__':
    main()
