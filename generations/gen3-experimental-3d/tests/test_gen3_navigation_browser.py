"""Explicit offline UI check. Mocked motion; no controller worker or serial access."""
import asyncio
import copy
import importlib.util
import json
import logging
from pathlib import Path
import threading

from flask import abort, request
try:
    from playwright.async_api import async_playwright
except ImportError:
    async_playwright = None
from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / '.scratch/gen3-simulation-proposal'
MODEL = json.loads((ROOT / 'generations/gen3-experimental-3d/backend/web_dashboard/static/models/gen3-cad.json').read_text())


async def verify(base, initial):
    state = copy.deepcopy(initial)
    state.update(simulation_state='connected', busy=False)
    writes, errors = [], []
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel='chrome', headless=True, args=['--enable-unsafe-swiftshader'])
        page = await browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.on('pageerror', lambda error: errors.append(str(error)))

        async def status(route):
            await route.fulfill(json=state)


        async def start(route):
            payload = route.request.post_data_json
            writes.append(payload)
            positions = [[.2 + b['origin'][0] + b['center'][0] - MODEL['bodies'][0]['center'][0],
                          .05 + b['center'][1], .04 + b['center'][2]] for b in MODEL['bodies']]
            state.update(execution='simulation', busy=True, status='Running', run_id='browser-sim',
                         stage='motion', simulation_paused=False,
                         active_settings={'yaw': payload['yaw'], 'pitch': payload['pitch']}, settings_revision=1,
                         simulation_head=dict(position=[.2, .05, .04], quaternion=[0, 0, 0, 1], yaw=0),
                         simulation_links=positions,
                         simulation_poses=[dict(position=position, quaternion=[0, 0, 0, 1]) for position in positions],
                         simulation_route=dict(target_path=payload['simulation_path'], actual_path=[[-.05, 0, .04], [.2, .05, .04]],
                                               state='tracking', progress=.2, error_m=.05, target=[.35, 0], rejected_samples=0))
            await route.fulfill(status=202, json={'success': True})

        async def stop(route):
            state['busy'] = False
            state['simulation_paused'] = False
            state['status'] = 'Stopped'
            state['simulation_route']['state'] = 'stopped'
            await route.fulfill(json={'success': True})

        async def pause(route):
            assert route.request.post_data_json['run_id'] == state['run_id']
            paused = route.request.post_data_json['paused']
            state.update(simulation_paused=paused, status='Paused' if paused else 'Running')
            await route.fulfill(json={'success': True})

        await page.route('**/api/gen3/status', status)
        await page.route('**/api/gen3/start', start)
        await page.route('**/api/gen3/stop', stop)
        await page.route('**/api/gen3/simulation/pause', pause)
        await page.route('**/api/gen3/apply', lambda route: route.fulfill(
            json={'status': 'accepted', 'revision': 2, 'transition_duration': 1.5}))
        await page.route('**/api/gen3/simulation/settings', lambda route: route.fulfill(status=202, json={'success': True}))
        await page.goto(base + '/gen3')
        await page.locator('#gen3SimCanvas').scroll_into_view_if_needed()
        await page.wait_for_function("document.querySelector('#sim-model-status').textContent.includes('13 connectors')")
        assert await page.locator('.sim-cad-layer').count() == 1
        assert 'ID 12: Waveshare bus servo driver + ESP32' in await page.locator('#sim-model-status').text_content()
        canvas = page.locator('#gen3SimCanvas')
        for _ in range(4):
            await canvas.press('+')
        await page.wait_for_timeout(300)
        preview = ROOT / '.scratch/gen3-assembly-simulation/neutral-preview.png'
        preview.parent.mkdir(parents=True, exist_ok=True)
        await page.locator('#sim-canvas-hub').screenshot(path=str(preview))
        await canvas.press('Home')
        await page.locator('#sim-route-line').click()
        assert len((await page.locator('#sim-route-points').input_value()).splitlines()) == 41
        await page.locator('#sim-camera-mode').select_option('follow')
        dock = page.locator('#floating-stop-btn')
        await page.wait_for_function("document.querySelector('#floating-motion-label').textContent === 'Start simulation'")
        assert await dock.evaluate("el => getComputedStyle(el).backgroundColor") == 'rgb(21, 128, 61)'
        route_points = page.locator('#sim-route-points')
        await route_points.evaluate("el => { if (el.closest('details')) el.closest('details').open = true; }")
        await route_points.focus()
        assert await route_points.evaluate('el => document.activeElement === el')
        await page.keyboard.press('Space')
        assert not writes
        await page.locator('#sim-route-line').click()
        await canvas.press('Space')
        await page.wait_for_function("document.querySelector('#sim-route-status').textContent.includes('20%')")
        assert await dock.evaluate("el => !el.classList.contains('motion-dock-start')")
        assert await page.locator('#floating-motion-label').text_content() == 'STOP / torque off'
        await canvas.press('Space')
        await page.wait_for_function("document.querySelector('#hud-sim-state').textContent === 'Paused'")
        assert state['busy']
        await canvas.press('Space')
        await page.wait_for_function("document.querySelector('#hud-sim-state').textContent === 'Running'")
        assert len(writes) == 1
        assert writes[0]['execution'] == 'simulation'
        assert writes[0]['speed'] == 3000
        assert writes[0]['autonomous_brain'] is True
        assert writes[0]['duration'] == 120
        assert len(writes[0]['simulation_path']) == 41
        assert await page.locator('#sim-route-clear').is_disabled()
        async with page.expect_request(lambda req: req.url.endswith('/api/gen3/apply')) as gait:
            await page.locator('#sim-param-yaw-amp').evaluate(
                "el => { el.value = '25'; el.dispatchEvent(new Event('change', {bubbles:true})); }")
        assert (await gait.value).post_data_json['settings']['yaw'] == 25
        async with page.expect_request(lambda req: req.url.endswith('/api/gen3/simulation/settings')) as physics:
            await page.locator('#sim-param-slope').evaluate(
                "el => { el.value = '4'; el.dispatchEvent(new Event('change', {bubbles:true})); }")
        assert (await physics.value).post_data_json == {'run_id': 'browser-sim', 'settings': {'slope_deg': 4}}
        assert await page.locator('#tab-progress').count() == 0
        assert await page.locator('#panel-ml-training #ml-btn-train-hardware').count() == 1
        await page.locator('#sim-fullscreen').click()
        await page.wait_for_function('!!document.fullscreenElement')
        assert await page.locator('#sim-fullscreen-stop').is_visible()
        await page.locator('#sim-fullscreen-stop').click()
        await page.wait_for_function("document.querySelector('#sim-route-status').textContent.includes('stopped')")
        await page.locator('#sim-fullscreen').click()
        await page.wait_for_function('!document.fullscreenElement')
        await page.wait_for_function("document.querySelector('#floating-motion-label').textContent === 'Start simulation'")
        await page.locator('#tab-operate').click()
        assert await page.locator('#floating-motion-label').text_content() == 'Start trial'
        await page.locator('#tab-simulation').click()
        await page.evaluate('document.activeElement.blur()')
        await page.keyboard.down('Space')
        await page.wait_for_function("document.querySelector('#floating-motion-label').textContent === 'STOP / torque off'")
        await page.keyboard.down('Space')
        await page.keyboard.up('Space')
        assert state['busy']
        await page.locator('#tab-operate').click()
        async with page.expect_request(lambda req: req.url.endswith('/api/gen3/stop')):
            await dock.click()
        assert len(writes) == 2
        await page.locator('#tab-simulation').click()
        await page.locator('#sim-camera-mode').select_option('overview')
        await page.locator('#sim-canvas-hub').screenshot(path=str(OUT / 'navigation-desktop.png'))
        for width in [1280, 1024, 768, 390, 320]:
            await page.set_viewport_size({'width': width, 'height': 1000})
            assert await page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert await page.locator('#sim-route-status').is_visible()
        await page.locator('#sim-canvas-hub').screenshot(path=str(OUT / 'navigation-mobile.png'))
        await page.locator('#sim-route-draw').click()
        canvas = page.locator('#gen3SimCanvas')
        await canvas.click(position={'x': 90, 'y': 150})
        await canvas.click(position={'x': 150, 'y': 200})
        assert len((await page.locator('#sim-route-points').input_value()).splitlines()) >= 2
        await page.locator('#sim-route-draw').click()
        await page.locator('#sim-route-clear').click()
        assert await page.locator('#sim-route-points').input_value() == ''
        await page.evaluate("""() => {
            const canvas = document.querySelector('.sim-cad-layer');
            const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
            gl.getExtension('WEBGL_lose_context').loseContext();
        }""")
        await page.wait_for_function("document.querySelector('#sim-model-status').textContent.includes('context lost')")
        assert await page.locator('.sim-cad-layer').count() == 0
        assert not errors, errors
        print('CAD, route submission, progress/trail, fullscreen Stop, drawing, 320–1440px and context-loss fallback passed. Mocked UI motion; no hardware.')
        await browser.close()


def main():
    spec = importlib.util.spec_from_file_location('navigation_app', ROOT / 'generations/gen3-experimental-3d/backend/web_dashboard/web_app.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = module.create_app()

    @app.before_request
    def read_only():
        if request.method != 'GET':
            abort(403)

    logging.getLogger('werkzeug').setLevel(logging.ERROR)
    OUT.mkdir(parents=True, exist_ok=True)
    server = make_server('127.0.0.1', 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        asyncio.run(verify(f'http://127.0.0.1:{server.server_port}', app.config['GEN3'].snapshot()))
    finally:
        server.shutdown()


if __name__ == '__main__':
    main()
