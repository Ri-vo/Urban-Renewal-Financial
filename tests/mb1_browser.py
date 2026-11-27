"""Capture explicit registration and verify its stored decision in Chrome."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from .mf1_browser import BASE, ORIGIN, proposal, server


def main():
    output = Path('tmp/mb1-browser')
    output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright, server(True):
        browser = playwright.chromium.launch(channel='chrome', timeout=15000)
        with browser.new_context(viewport={'width': 1440, 'height': 1100}) as context:
            page = context.new_page()
            page.set_default_timeout(15000)
            submit = proposal(page, 'MB1 통합 검증')
            assert page.evaluate('window.innerWidth') == 1440
            assert page.request.get(ORIGIN + BASE).json() == []
            page.screenshot(path=output / 'registration-form.png', full_page=True)
            with page.expect_response(lambda reply: reply.url.endswith(BASE) and reply.request.method == 'POST') as pending:
                submit.click()
            registration = pending.value
            assert registration.status == 201, registration.text()
            project = registration.json()
            reference = project['registration']['decision_reference']
            reply = page.request.get(f"{ORIGIN}{BASE}/{project['id']}/registration-decision")
            assert reply.status == 200, reply.text()
            stored = reply.json()
            assert stored['status'] == 'captured'
            for field in ('decision', 'note', 'event_version', 'input_hash'):
                assert stored['snapshot'][field] == reference[field]
            assert stored['snapshot']['baseline_version'] == 1
            link = page.locator(f"a[href='#/manage/{project['id']}']").first
            expect(link).to_be_visible()
            page.screenshot(path=output / 'registration-confirmed.png', full_page=True)
            link.click()
            expect(page.get_by_role('tab', name='위험·조치', exact=False)).to_be_visible()
            page.screenshot(path=output / 'management-reentry.png', full_page=True)
            print('MB1 Chrome 1440 CSS px: registration, captured decision API and management reentry passed')
        browser.close()


if __name__ == '__main__':
    main()
