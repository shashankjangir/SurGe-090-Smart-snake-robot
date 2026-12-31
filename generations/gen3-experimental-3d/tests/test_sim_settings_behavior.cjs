const {readAsset} = require('./asset-source.cjs');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const gen3 = readAsset(process.env.SURGE_GEN3_SOURCE || 'generations/gen3-experimental-3d/backend/web_dashboard/static/pages/gen3-sim.js', 'utf8');
function element(value = '') { return {value, checked:false, style:{display:'none'}, events:{}, addEventListener(type,fn){this.events[type]=fn;}}; }
(async () => {
  const slider = element('5'), val = element(), apply = element(), reset = element(), pill = element();
  const items = {'sim-param-yaw-amp':slider,'val-sim-yaw-amp':val,'btn-sim-apply-physics':apply,'btn-sim-reset-physics':reset,'sim-physics-applied-pill':pill};
  let prompts = 0;
  const c = { $:id=>items[id] || null, window:{confirmParameterChanges:async()=>{prompts++;return true;}},
    activeParams:{yaw:5}, DEFAULT_PARAMS:{yaw:5}, simulationSettingsDirty:false, clearTimeout(){},setTimeout(){} };
  vm.createContext(c);
  vm.runInContext(gen3.slice(gen3.indexOf('  function initSliders()'),gen3.indexOf('  // 3. Preset Selector')) + '\ninitSliders();',c);
  slider.value = '12'; slider.events.input();
  assert.equal(c.activeParams.yaw,5,'slider must not change effective settings before confirmation');
  // Simulation settings apply directly: no confirmation pop-up (hardware keeps its confirmation).
  await apply.events.click();
  assert.equal(prompts,0,'simulation settings must not open a confirmation');
  assert.equal(c.activeParams.yaw,12); assert.equal(c.simulationSettingsDirty,false);
  console.log('Simulation settings: draft, failed request and direct-apply states passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
