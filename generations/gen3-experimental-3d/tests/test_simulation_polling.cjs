const {readAsset} = require('./asset-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const path = require('node:path');

const source = readAsset(path.join(__dirname, '../backend/web_dashboard/static/pages/gen3-sim.js'));
const elements = {};
const context = {
  $: id => elements[id] ||= {textContent: ''},
  visible: true,
  isSimulationVisible() { return context.visible; },
  updateSimulationControls() {},
  renderSimulationStatus() {},
  syncRouteStatus() {},
  updateTelemetryReadouts() {},
  requestRender() {},
  setText(element, value) { element.textContent = value; },
  JOINT_SPECS: [{id: 1, zero: 2048, sign: 1}, {id: 2, zero: 2048, sign: 1}],
  COUNTS_PER_DEGREE: 4096 / 360,
  currentAngles: [0, 0],
  measuredSamples: [null, null],
  snapshotAvailable: false,
  simulationState: 'unknown',
};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('  function observeStatus('), source.indexOf('  // Engine availability')), context);

const state = {
  execution: 'simulation',
  simulation_state: 'running',
  status: 'Running',
  busy: true,
  feedback_at: 12345,
  telemetry: {1: {position: 2050, valid: true}, 2: {position: 2051, valid: true}},
};
context.observeStatus(state);
assert.equal(elements['hud-sim-state'].textContent, 'Running');
assert.equal(context.measuredSamples[0].at, 12345);
context.observeStatus({...state, telemetry: {1: state.telemetry[1]}});
assert.equal(context.measuredSamples[0].at, 12345, 'Re-reading a snapshot does not refresh feedback age');
assert.equal(context.measuredSamples[1], null, 'A missing row clears the prior sample');

context.visible = false;
context.observeStatus(null);
assert.equal(elements['hud-sim-state'].textContent, 'Running');
context.visible = true;
context.observeStatus(null);
assert.equal(elements['hud-sim-state'].textContent, 'Simulation status unavailable');
assert.deepEqual(context.measuredSamples, [null, null]);
context.observeStatus({status: 'Idle', simulation_state: 'disconnected', busy: false});
assert.equal(elements['hud-sim-state'].textContent, 'No active simulation');
console.log('Simulation status display tracks visibility, feedback age, and recovery');
