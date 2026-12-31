"""Hardware tab: three cards, one preset picker, Joints views, folds and search. Run directly; commands are refused."""
from pathlib import Path
import sys
import threading

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))


def check(base):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel='chrome', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 900})
        errors, starts = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))

        def refuse(route):
            if route.request.method == 'GET':
                return route.continue_()
            if route.request.url.endswith('/api/gen3/start'):
                starts.append(route.request.post_data_json)
            return route.fulfill(status=403, json={'error': 'Refused by the test'})
        page.route('**/api/**', refuse)
        # Connect still sends a valid request when pressed before the list of places has loaded.
        page.route('**/api/gen3/environments', lambda route: route.abort())
        page.goto(base + '/gen3')
        page.wait_for_function('window.latestGen3State')
        with page.expect_request('**/simulation/connect') as connect:
            page.locator('#btn-gen3-sim-connect').click()
        assert connect.value.post_data_json.get('environment') != '', connect.value.post_data
        page.unroute('**/api/gen3/environments')
        page.goto(base + '/gen3')
        page.wait_for_function("document.querySelectorAll('#hardware-preset optgroup').length === 2")
        page.locator('#tab-operate').click()
        expect(page.locator('#panel-operate > .card')).to_have_count(3)

        # One picker loads either list and keeps showing the choice.
        saved = page.locator('#hardware-preset optgroup').nth(0).locator('option').first.get_attribute('value')
        spatial = page.evaluate("[...document.querySelectorAll('#operate-spatial-preset option')].find(o => /sidewind/i.test(o.text)).value")
        for value in (saved, f'operate-spatial-preset|{spatial}'):
            page.locator('#yaw').fill('1.5')
            page.locator('#hardware-preset').select_option(value)
            assert page.locator('#yaw').input_value() != '1.5', value
            assert page.locator('#hardware-preset').input_value() == value
        page.locator('#hardware-preset-search').fill('zzzz')
        expect(page.locator('#hardware-preset option')).to_have_text(['No matching presets'])
        page.locator('#hardware-preset-search').fill('')

        # Each view shows only its own controls; custom joint settings stay visible on the button.
        expect(page.locator('#telemetry-body')).to_be_visible()
        page.locator('#joint-views [data-show=gait]').click()
        expect(page.locator('#telemetry-body')).to_be_hidden()
        expect(page.locator('.pose-slider').first).to_be_hidden()
        page.locator('.ov-gain').first.fill('0.5')
        expect(page.locator('#joint-view-gait')).to_have_text('Gait adjustments (1)')
        page.locator('#btn-overrides-reset').click()
        expect(page.locator('#joint-view-gait')).to_have_text('Gait adjustments')
        page.locator('#joint-views [data-show=pose]').click()
        expect(page.locator('.pose-slider').first).to_be_visible()
        expect(page.locator('.ov-gain').first).to_be_hidden()
        page.locator('#joint-views [data-show=feedback]').click()

        # Search opens a hidden view and a folded section.
        for query, card, target in (('Capture hand-positioned', 'Joints', '#btn-pose-capture'), ('Phase Lag', 'Run a Gait', '#lag')):
            page.locator('#console-search-input').fill(query)
            page.locator('#console-search-list button', has_text=query).filter(has_text=card).first.click()
            expect(page.locator(target)).to_be_visible()

        # An invalid value inside a closed fold is revealed instead of blocking Start silently.
        page.evaluate("document.querySelector('#lag').closest('details').open = false")
        page.evaluate("document.querySelector('#lag').value = 999")
        page.locator('#floating-stop-btn').click()
        expect(page.locator('#lag')).to_be_visible()
        assert not starts
        page.locator('#lag').fill('90')
        page.locator('#floating-stop-btn').click()
        page.locator('#factor-confirm-proceed').click()
        expect(page.locator('#error')).to_contain_text('Refused by the test')
        assert [s['execution'] for s in starts] == ['preview'], starts

        for width in (1440, 1280, 390):
            page.set_viewport_size({'width': width, 'height': 900})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        assert not errors, errors
        browser.close()
    print('Browser: Hardware layout passed; no command reached the server')


def main():
    from werkzeug.serving import make_server
    from web_dashboard.web_app import create_app
    app = create_app()
    server = make_server('127.0.0.1', 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        check(f'http://127.0.0.1:{server.server_port}')
    finally:
        server.shutdown()
        app.config['GEN3'].close()


if __name__ == '__main__':
    main()
