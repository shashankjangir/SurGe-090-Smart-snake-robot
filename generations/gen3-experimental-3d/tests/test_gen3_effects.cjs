const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const web = path.join(__dirname, '../backend/web_dashboard');
const read = name => fs.readFileSync(path.join(web, name), 'utf8');

function element() {
  return {
    attributes: {}, plays: [], children: [], style: {}, isConnected: true, classes: new Set(),
    classList: {toggle(name, on) { this.owner.classes[on ? 'add' : 'delete'](name); }},
    setAttribute(name, value) { this.attributes[name] = value; this.plays.push([name, value]); },
    removeAttribute(name) { delete this.attributes[name]; },
    append(child) { this.children.push(child); child.parent = this; },
    remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); },
    get firstElementChild() { return this.children[0]; },
    querySelector() { return this.text ||= {}; },
    closest() { return this; }
  };
}
function effects({reduced = false, setTimeout: timer = () => 0} = {}) {
  const parts = {};
  const part = name => {
    if (!parts[name]) { parts[name] = element(); parts[name].classList.owner = parts[name]; }
    return parts[name];
  };
  const window = {settled: 0, SurgeSimulation: {settleCamera() { window.settled++; }}};
  const document = {body: part('body'), createElement: () => element(), getElementById: part, querySelector: part};
  vm.runInNewContext(read('static/pages/gen3-effects.js'), {
    window, document, WeakMap, Promise, matchMedia: () => ({matches: reduced}),
    getComputedStyle: () => ({height: '80px'}), setTimeout: timer, clearTimeout() {}
  });
  return {fx: window.SurgeGen3Effects, part, window};
}
const idle = {busy: false, simulation_state: 'disconnected'};
const wrapper = '.sim-3d-canvas-wrapper';

test('status effects play once per change, never on the first or a repeated sample', () => {
  const {fx, part, window} = effects();
  fx.observe({busy: true, simulation_state: 'connected'});
  assert.equal(part('.status-primary').plays.length, 0);
  assert.equal(part(wrapper).children.length, 0, 'a page refresh while connected stays quiet');
  fx.observe(null);
  fx.observe(idle);
  for (let i = 0; i < 20; i++) fx.observe(idle);
  assert.equal(part('.status-primary').plays.length, 0, 'recovering a lost connection is not a run change');
  for (let i = 0; i < 20; i++) fx.observe({busy: false, simulation_state: 'connected'});
  assert.equal(part(wrapper).children.length, 1);
  assert.equal(window.settled, 1);
  fx.observe({busy: true, simulation_state: 'running'});
  fx.observe({busy: false, simulation_state: 'connected'});
  assert.equal(part('.status-primary').plays.length, 2, 'run start and run end');
  assert.equal(part(wrapper).children.length, 1, 'a finished run is not a new connection');
});

test('the feedback table is marked stale only while the connection is lost', () => {
  const {fx, part} = effects();
  fx.observe(idle);
  fx.observe(null);
  assert(part('telemetry-body').classes.has('is-stale'));
  fx.observe(idle);
  assert(!part('telemetry-body').classes.has('is-stale'));
});

test('reduced motion skips the simulator overlay, camera move and collapse', async () => {
  const {fx, part, window} = effects({reduced: true});
  fx.observe(idle);
  fx.observe({busy: false, simulation_state: 'connected'});
  assert.equal(part(wrapper).children.length, 0);
  assert.equal(window.settled, 0);
  await fx.collapse({isConnected: true, animate() { assert.fail('must not animate'); }});
});

test('collapse resolves even when the browser never finishes the animation', async () => {
  const {fx} = effects({setTimeout});
  let animated = false;
  await fx.collapse({isConnected: true, style: {}, animate() { animated = true; return {finished: new Promise(() => {})}; }});
  assert(animated);
});

test('at most two toasts show, and record names are written as text', () => {
  const {fx, part} = effects();
  for (const name of ['one', 'two', '<img onerror=x>']) fx.toast(name);
  const shown = part('body').children[0].children;
  assert.deepEqual(shown.map(toast => toast.text.textContent), ['two', '<img onerror=x>']);
  assert(shown.every(toast => !toast.innerHTML.includes('onerror')));
});

test('selecting a tab animates once in the right direction', () => {
  const source = read('static/pages/gen3.js');
  const calls = [];
  const tabs = [0, 1, 2].map(i => ({
    attributes: {'aria-selected': String(i === 0), 'aria-controls': 'panel-' + i},
    getAttribute(name) { return this.attributes[name]; },
    setAttribute(name, value) { this.attributes[name] = value; }
  }));
  const context = {consoleTabs: tabs, $: id => id, tabNavAnimated: null,
    window: {SurgeGen3Effects: {tabChanged: (panel, direction) => calls.push([panel, direction])}}};
  vm.runInNewContext(source.slice(source.indexOf('function selectTab('), source.indexOf('consoleTabs.forEach((btn')), context);
  for (const index of [0, 2, 2, 1]) context.selectTab(index, false);
  assert.deepEqual(calls, [['panel-2', 'next'], ['panel-1', 'previous']]);
});

test('a refused delete leaves the preset in place without a confirmation', async () => {
  const source = read('static/pages/gen3-gait-presets.js');
  const start = source.indexOf('() => action(async () => {\n      await Gen3Records.deleteGaitPreset');
  const handler = source.slice(start, source.indexOf('});', start) + 2);
  assert(start > 0);
  for (const refused of [true, false]) {
    const calls = [];
    const context = {p: {name: 'wave'}, card: {}, action: run => run(), loadPresets: async () => calls.push('reload'),
      Gen3Records: {deleteGaitPreset: async () => { if (refused) throw new Error('refused'); }},
      window: {SurgeGen3Effects: {toast: () => calls.push('toast'), collapse: async () => calls.push('collapse')}}};
    await vm.runInNewContext(handler, context)().catch(() => {});
    assert.deepEqual(calls, refused ? [] : ['toast', 'collapse', 'reload']);
  }
});

test('Gen 3 effects cannot block STOP or reach the other pages', () => {
  const pages = fs.readdirSync(path.join(web, 'static/pages')).filter(name => name.startsWith('gen3'));
  for (const name of pages) {
    assert(!/\.startViewTransition\s*\(/.test(read('static/pages/' + name)),
      `${name}: a full-page view transition makes the STOP dock unclickable; animate the panel with CSS instead`);
  }
  const css = read('static/gen3.css');
  const block = css.slice(css.indexOf('Gen 3 effects'), css.indexOf('End of Gen 3 effects'));
  assert(block.length > 1000);
  assert(!/floating-(stop|action|motion)|dock-/.test(block), 'effects must not style the STOP dock');
  assert(!/scale\(/.test(block), 'scaled panels break the measured list heights');
  for (const page of ['phone']) {
    assert(!/gen3-effects\.js|href="[^"]*gen3\.css/.test(read(`templates/pages/${page}.html`)), page);
  }
  assert(read('templates/pages/gen3.html').includes('pages/gen3-effects.js'));
});

test('the camera settles once and any camera change ends it', () => {
  const source = read('static/pages/gen3-sim.js');
  const slice = (from, to) => source.slice(source.indexOf(from), source.indexOf(to));
  const camera = {settleFrom: 1000, distance: 1.6, yaw: 0, pitch: 0};
  let queued = 0;
  const context = vm.createContext({camera, cameraMode: 'free', $: () => null, lastFrameTime: 0, simCanvasOnScreen: true,
    needsRender: false, telemetryEls: [], draw3DScene() {}, requestAnimationFrame() { return ++queued; }});
  vm.runInContext(slice('  function endCameraSettle()', '  // 3D Math & Projection') + slice('  function renderLoop(', '  // Draw Scene on Canvas'), context);
  context.renderLoop(1000);
  assert.equal(camera.settle, 1.065);
  assert.equal(queued, 1);
  context.renderLoop(1700);
  context.renderLoop(1716);
  assert.equal(camera.settle, 1);
  assert.equal(queued, 2, 'the loop stops once settled');
  camera.settleFrom = 2000;
  context.renderLoop(2100);
  context.updateCameraHUD();
  assert.deepEqual([camera.settle, camera.settleFrom, camera.distance], [1, 0, 1.6]);
});
