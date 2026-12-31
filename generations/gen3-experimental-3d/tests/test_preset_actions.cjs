const {readAsset} = require('./asset-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const web = 'generations/gen3-experimental-3d/backend/web_dashboard/';

function page() {
  const elements = {}, calls = [];
  const $ = id => elements[id] ||= {value: '', textContent: '', hidden: false, on: {}, open: false, selectedOptions: [],
    classList: {toggle() {}}, focus() {}, dispatchEvent() {}, showModal() { this.open = true; }, close() { this.open = false; },
    addEventListener(name, fn) { this.on[name] = fn; }};
  const context = {$, setInterval: () => 1, clearInterval() {}, Event: class {}, statusOnline: true, draftMotionPreset: null, selectedPresetName: null, calls,
    presets: [{name: 'mine'}, {name: 'trained one', training_candidate: true}],
    getDraftSettings: () => ({yaw: 5, pitch: 5, frequency: .1, lag: 90, offset: 90, bias: 0, speed: 100, ramp: 2, duration: 10}),
    action: run => run(), renderPresets() {}, stopGen3Motion: async () => calls.push('stop'),
    loadPresets: async () => calls.push('reload'),
    Gen3Records: {saveGaitPreset: async (preset, expected) => calls.push(['save', preset, expected]), deleteGaitPreset: async name => calls.push(['delete', name])},
    window: {getSimulationSpeed: () => 3000, SurgeSimulation: {draft: () => ({yaw: 30, pitch: 10, frequency: .4, lag: 60, offset: 90, bias: 0, pitch_freq_ratio: 1})},
      SurgeSimulationPresets: {sidewinding: {name: 'Sidewinding'}, 'api:mine': {name: 'mine'}}}};
  vm.createContext(context);
  vm.runInContext(readAsset(web + 'static/components/preset-actions.js'), context);
  const settle = () => new Promise(resolve => setImmediate(resolve));
  return {$, calls, context, click: id => $(id).on.click(), submit: async () => { $('preset-dialog-form').on.submit({preventDefault() {}}); await settle(); }};
}

(async () => {
  let p = page();                                            // new preset from Simulation
  p.click('btn-sim-preset-new');
  assert(p.$('preset-dialog').open);
  await p.submit();
  assert.match(p.$('preset-dialog-status').textContent, /Enter a name/);
  p.$('preset-dialog-name').value = 'Sidewinding';
  await p.submit();
  assert.match(p.$('preset-dialog-status').textContent, /Choose another/);
  p.$('preset-dialog-name').value = ' crawl ';
  await p.submit();
  assert.equal(p.calls[0][1].name, 'crawl');
  assert.equal(p.calls[0][1].yaw, 30);
  assert.equal(p.calls[0][2], null);
  assert(!p.$('preset-dialog').open);

  p = page();                                                // replacing needs a second press
  p.click('btn-hardware-preset-new');
  p.$('preset-dialog-name').value = 'mine';
  await p.submit();
  assert.deepEqual(p.calls, []);
  await p.submit();
  assert.deepEqual(p.calls[0][2], {name: 'mine'});

  p = page();                                                // delete asks first; cancel keeps the preset
  p.$('sim-3d-preset').value = 'api:mine';
  p.click('btn-sim-preset-delete');
  p.click('preset-dialog-cancel');
  assert.deepEqual(p.calls, []);
  p.click('btn-sim-preset-delete');
  await p.submit();
  assert.deepEqual(p.calls, [['delete', 'mine'], 'reload']);

  for (const value of ['sidewinding', 'api:trained one']) {  // built-in and trained presets stay
    p = page();
    p.$('sim-3d-preset').value = value;
    p.click('btn-sim-preset-delete');
    assert(!p.$('preset-dialog').open);
    assert.match(p.$('sim-preset-manage-status').textContent, /cannot be deleted/);
  }

  p = page();                                                // Stop works while the pop-up covers the dock
  p.click('btn-hardware-preset-new');
  assert(p.$('preset-dialog-stop').hidden);
  p.context.window.latestGen3State = {busy: true};
  p.click('btn-hardware-preset-new');
  assert(!p.$('preset-dialog-stop').hidden);
  p.click('preset-dialog-stop');
  assert.deepEqual(p.calls, ['stop']);
  assert(!p.$('preset-dialog').open);
  console.log('Presets can be created and deleted from Simulation and Hardware');
})().catch(error => { console.error(error); process.exitCode = 1; });
