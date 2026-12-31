"""Explicit isolated Chrome controller check. Run with the Playwright Python env."""
import asyncio
import importlib.util
import json
import logging
import math
from pathlib import Path
import sys
import tempfile
import threading
import time

from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[3]
GEN = ROOT / 'generations/gen3-experimental-3d'
sys.path.insert(0, str(GEN / 'backend'))
OUT = ROOT / 'docs/gen3/workspace-separation'


async def verify(base, gen3):
    from playwright.async_api import async_playwright
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True, args=['--enable-unsafe-swiftshader'])
        context = await browser.new_context(viewport={'width': 1440, 'height': 1000})
        await context.add_init_script("""
          window.offlinePad = {id: 'Offline Xbox', index: 0, connected: true, mapping: 'standard', axes: [0,0,0,0],
            buttons: Array.from({length: 17}, () => ({pressed: false, value: 0}))};
          navigator.getGamepads = () => [window.offlinePad];
        """)
        page = await context.new_page()
        errors, inputs = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda req: inputs.append(dict(url=req.url, body=req.post_data_json))
                if req.method == 'POST' and req.url.endswith(('/controller', '/start', '/stop')) else None)
        for route in ('/', '/?hardware-dry-run'):
            is_simulation = route == '/'
            controller = 'simulation-controller' if is_simulation else 'hardware-controller'
            await page.goto(base + route)
            await page.bring_to_front()
            await page.wait_for_function('window.latestGen3State')  # Clicks before the scripts run are lost.
            if is_simulation:
                await page.locator('#btn-gen3-sim-connect').click()
                await page.wait_for_function("!document.querySelector('#btn-gen3-sim-start').disabled")
                await page.locator('#sim-route-line').click()
                await page.locator('#simulation-controller [data-gamepad=assist]').select_option('route')
            else:
                await page.locator('#tab-operate').click()
                await page.locator('#hardware-dry-run').check()
                await page.locator('#hardware-gamepad > summary').click()
            await page.wait_for_function(f"!document.querySelector('#{controller} [data-gamepad=enable]').disabled")
            await page.locator(f'#{controller} [data-gamepad=enable]').click()
            await page.wait_for_timeout(150)
            await page.evaluate("offlinePad.buttons[0].pressed = true; offlinePad.buttons[4].pressed = true")
            await page.wait_for_timeout(1500)
            try:
                await page.wait_for_function(f"document.querySelector('#{controller} [data-gamepad=status]').textContent.includes('Hold to run')")
            except Exception:
                print(route, await page.locator(f'#{controller} [data-gamepad=status]').text_content(), gen3.state['status'], errors, flush=True)
                raise
            await page.evaluate("offlinePad.buttons[0].pressed = false; offlinePad.buttons[7].pressed = true; offlinePad.buttons[7].value = 1; offlinePad.axes[0] = .5")
            await page.wait_for_function(f"document.querySelector('#{controller} [data-gamepad=preset]').textContent.includes('rate')")
            if is_simulation:
                await page.wait_for_function("document.querySelector('#hud-sim-state').textContent !== 'No active simulation'")
                assert gen3.state['execution'] == 'simulation' and gen3.state['simulation_links']
                before = json.dumps(gen3.state['simulation_links'])
                await page.wait_for_timeout(400)
                assert json.dumps(gen3.state['simulation_links']) != before, 'PyBullet links must move'
            for width in (1280, 390, 320):
                await page.set_viewport_size({'width': width, 'height': 1000})
                await page.evaluate('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                if not await page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'):
                    await page.screenshot(path=str(OUT / 'overflow-debug.png'), full_page=True)
                    print(await page.evaluate("[...document.querySelectorAll('body *')].filter(el => el.getBoundingClientRect().right > innerWidth + 1).map(el => ({tag:el.tagName,id:el.id,cls:String(el.className),right:el.getBoundingClientRect().right})).slice(0,20)"))
                assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), (route, width, 'overflow')
                await page.screenshot(path=str(OUT / f'{controller}-{width}.png'), full_page=True)
            # Release is a real browser event stream; the server must stop the owned job.
            async with page.expect_response(lambda r: r.url.endswith('/api/gen3/stop')) as stopping:
                await page.evaluate("offlinePad.buttons[4].pressed = false")
            assert (await stopping.value).status == 200
            # The run stops, but the controller stays enabled until Disable Controller is pressed.
            enable = page.locator(f'#{controller} [data-gamepad=enable]')
            assert await enable.get_attribute('aria-pressed') == 'true'
            await enable.click()
            assert await enable.get_attribute('aria-pressed') == 'false'
            await asyncio.to_thread(gen3.thread.join, 2)
            assert not gen3.state['busy']
            if not is_simulation: assert gen3.state['telemetry'] == {}
            await page.locator(f'#{controller}').screenshot(path=str(OUT / 'gen3-controller.png'))
            if is_simulation:
                await page.locator('#btn-gen3-sim-connect').click()
                await page.wait_for_function("document.querySelector('#sim-connection-status').textContent.includes('disconnected')")
            await page.evaluate('offlinePad.buttons.forEach(b => {b.pressed = false; b.value = 0})')
            if not is_simulation:
                sim_yaw = await page.locator('#sim-param-yaw-amp').input_value()
                await page.locator('#yaw').fill('9')
                assert await page.locator('#sim-param-yaw-amp').input_value() == sim_yaw
                speed = await page.locator('#speed').input_value()
                await page.locator('#copy-from-simulation').click()
                assert float(await page.locator('#yaw').input_value()) == float(sim_yaw)
                assert await page.locator('#speed').input_value() == speed
                await page.locator('#yaw').fill('9')
                await page.locator('#tab-runs').click()
                await page.locator('#presets-list input[type=radio]').first.check()
                await page.locator('#load-preset-simulation').click()
                assert await page.locator('#tab-simulation').get_attribute('aria-selected') == 'true'
                assert await page.locator('#yaw').input_value() == '9'
                await page.locator('#tab-runs').click()
                await page.locator('#runs-workspace-filter').select_option('simulation')
                await page.wait_for_function("[...document.querySelectorAll('#runs-table-body tr')].length > 0 && [...document.querySelectorAll('#runs-table-body tr')].every(row=>row.children[3].textContent==='Simulation')")
                await page.locator('#tab-operate').click()
                await page.locator('#tab-runs').click()
                assert await page.locator('#runs-workspace-filter').input_value() == 'simulation'
                await page.locator('#tab-operate').click()
                await page.locator('#hardware-dry-run').uncheck()
                await page.locator('#port').select_option('')
                await page.evaluate("document.querySelector('#gait-form').requestSubmit()")
                await page.locator('#factor-confirm-proceed').click()
                await page.wait_for_function("document.querySelector('#error').textContent.includes('transmitter port')")
                assert not gen3.state['busy']

        duplicates = await page.evaluate("[...document.querySelectorAll('[id]')].filter((el,i,all)=>all.findIndex(other=>other.id===el.id)!==i).map(el=>el.id)")
        assert not [item for item in duplicates if item != 'distorted-glass-filter'], duplicates
        assert not errors, errors
        assert any('/api/gen3/controller' in r['url'] for r in inputs)
        assert all(r['body'].get('execution') in ('preview', 'simulation') for r in inputs if r['url'].endswith('/api/gen3/start'))
        (OUT / 'browser-results.json').write_text(json.dumps(dict(page_errors=errors, motion_requests=inputs, widths=[1280, 390, 320]), indent=2))
        await browser.close()


def main():
    spec = importlib.util.spec_from_file_location('controller_browser_web', GEN / 'backend/web_dashboard/web_app.py')
    web = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(web)
    app = web.create_app()
    gen3 = app.config['GEN3']
    gen3.hardware_factory = lambda **kw: (_ for _ in ()).throw(AssertionError('Physical transport prohibited'))
    with tempfile.TemporaryDirectory() as temp:
        gen3.map_path = Path(temp) / 'joint_map.json'
        gen3.map_path.write_text(json.dumps(dict(json.loads((GEN / 'joint_map.json').read_text()), calibrated=True)))
        logging.getLogger('werkzeug').setLevel(logging.ERROR)
        server = make_server('127.0.0.1', 0, app, threaded=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            asyncio.run(verify(f'http://127.0.0.1:{server.server_port}', gen3))
            print('Gen 3 dashboard: streamed input, release Stop, no page errors or overflow at 1280/390/320 px. No hardware used.')
        finally:
            gen3.close()
            server.shutdown()


if __name__ == '__main__': main()
