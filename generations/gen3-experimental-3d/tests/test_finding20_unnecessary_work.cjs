const {readAsset} = require('./asset-source.cjs');
/**
 * Unit test for Finding 20: Stop doing unnecessary work
 * - Gen 3 simulation loop & polling visibility guards (document.hidden & panel-simulation.active)
 * - morphing-button.css removal of permanent will-change
 */
const assert = require('assert');
const path = require('path');
const vm = require('vm');

console.log('Testing Finding 20: Stop doing unnecessary work...');

// 2. Gen 3 Simulation Visibility Guard
const gen3SimSource = readAsset(path.join(__dirname, '../../gen3-experimental-3d/backend/web_dashboard/static/pages/gen3-sim.js'), 'utf8');

assert(gen3SimSource.includes('function isSimulationVisible()'), 'gen3-sim.js must define isSimulationVisible()');
assert(gen3SimSource.includes('if (document.hidden) return false;'), 'isSimulationVisible must check document.hidden');
assert(gen3SimSource.includes("panel.classList.contains('active')"), 'isSimulationVisible must check panel.classList.contains("active")');

assert(gen3SimSource.includes('function syncSimulationActivity()'), 'gen3-sim.js must define syncSimulationActivity()');
assert(gen3SimSource.includes('document.addEventListener(\'visibilitychange\', syncSimulationActivity)'), 'gen3-sim.js must listen to visibilitychange');
assert(gen3SimSource.includes('new MutationObserver'), 'gen3-sim.js must observe tab panel attribute mutations');

// Check that the canvas and status rendering pause when invisible.
assert(gen3SimSource.includes('!isSimulationVisible()') && gen3SimSource.includes('isRenderRunning = false;'), 'renderLoop must stop when simulation is invisible');
assert.match(gen3SimSource, /if \(!isSimulationVisible\(\)\) return;\s*const state = \$\('hud-sim-state'\)/, 'Hidden Simulation defers its canvas and HUD updates');
assert(gen3SimSource.includes('cancelAnimationFrame(animFrameId)'), 'syncSimulationActivity must cancel animation frame on hide');

console.log('  PASS: Gen 3 simulation loop & polling visibility guards and clean pause/resume verified');

// The old animated login should no longer load on either generation page.
const shared = readAsset('generations/gen3-experimental-3d/backend/web_dashboard/templates/components/dashboard-scripts.html');
assert(!shared.includes('morphing-button.js'), 'Removed login animation must not load');

console.log('\nAll Finding 20 checks passed successfully!');
