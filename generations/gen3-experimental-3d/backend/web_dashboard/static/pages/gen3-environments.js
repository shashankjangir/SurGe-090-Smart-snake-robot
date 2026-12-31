'use strict';

// Environment card in the Simulation workspace: environment and brain.
(() => {
  const $ = id => document.getElementById(id);
  if (!$('sim-environment-card')) return;
  let shown = null, policies = [], state = null, applying = false;

  const say = text => { $('sim-environment-status').textContent = text; };
  const connected = () => ['connected', 'running'].includes(state?.simulation_state);

  function selection() {
    // Empty until the list loads; leaving it out lets the server use its default place.
    return {environment: $('sim-environment').value || undefined,
      difficulty: Number($('sim-difficulty').value) / 100, seed: Math.max(0, Math.trunc(Number($('sim-seed').value) || 0))};
  }

  function render() {
    const busy = Boolean(state?.busy);
    for (const id of ['sim-environment', 'sim-difficulty', 'sim-seed', 'btn-sim-new-layout']) $(id).disabled = busy || applying;
    $('sim-policy').disabled = busy || !policies.some(policy => policy.usable);
    $('sim-difficulty-value').textContent = `${$('sim-difficulty').value}%`;
  }

  function describe(scene) {
    if (!scene) return 'Connect the simulation to load a place.';
    const slope = scene.slope_deg ? ` Slope ${scene.slope_deg.toFixed(0)}°, drawn level.` : '';
    return `${scene.label}, floor friction ${scene.friction.toFixed(2)}.${slope} The yellow ring is the goal.`;
  }

  async function showScene() {
    const {scene} = await Gen3Physics.scene();
    window.SurgeSimulation?.setScene(scene);
    say(describe(scene));
  }

  async function apply() {
    render();
    if (!connected() || state.busy) return;
    applying = true; render();
    try {
      const {scene} = await Gen3Physics.setEnvironment(selection());
      window.SurgeSimulation?.setScene(scene);
      say(describe(scene));
    } catch (error) {
      say(error.message);
    } finally {
      applying = false; render();
    }
  }

  function observe(status) {
    state = status;
    const gait = status?.busy && status.brain?.gait;
    $('sim-gait-playing').hidden = !gait;
    if (gait) $('sim-gait-playing').textContent = `Gait now: ${gait.replaceAll('_', ' ')}, ${status.brain.floor} floor version`;
    if (status && connected()) {
      const scene = status.simulation_scene;
      const key = scene ? `${scene.name}/${scene.difficulty}/${scene.seed}` : 'none';
      if (key !== shown && !applying) {
        shown = key;
        showScene().catch(error => { shown = null; say(error.message); });
      }
    } else if (shown) {
      shown = null;
      window.SurgeSimulation?.setScene(null);
    }
    render();
  }

  function setPolicies(list) {
    policies = list;
    const select = $('sim-policy'), current = select.value;
    select.replaceChildren(new Option('None (use the gait settings)', ''),
      ...list.map(policy => {
        const score = policy.benchmark ? `, reaches ${Math.round(policy.benchmark.success * 100)}%` : '';
        const option = new Option(policy.usable ? `${policy.name}${score}` : `${policy.name} (other body or old method)`, policy.name);
        option.disabled = !policy.usable;
        return option;
      }));
    if ([...select.options].some(option => option.value === current && !option.disabled)) select.value = current;
    render();
  }

  async function open(environment, difficulty, seed) {
    $('sim-environment').value = environment;
    $('sim-difficulty').value = Math.round(difficulty * 100);
    $('sim-seed').value = seed;
    $('tab-simulation').click();
    if (connected()) await apply();
    else { render(); say('Select Connect simulation to open this case.'); }
  }

  window.SurgeEnvironments = {selection, observe, setPolicies, open,
    policy: () => (!$('sim-policy').disabled && $('sim-policy').value) || null,
    choosePolicy(name) { $('sim-policy').value = name; render(); }};

  $('sim-environment').addEventListener('change', apply);
  $('sim-seed').addEventListener('change', apply);
  $('sim-difficulty').addEventListener('input', render);
  $('sim-difficulty').addEventListener('change', apply);
  $('btn-sim-new-layout').addEventListener('click', () => {
    $('sim-seed').value = Math.floor(Math.random() * 100000);
    void apply();
  });

  Gen3Physics.environments().then(info => {
    const groups = new Map();
    for (const item of info.environments) {
      if (!groups.has(item.group)) {
        const group = document.createElement('optgroup');
        group.label = item.group;
        groups.set(item.group, group);
      }
      groups.get(item.group).append(new Option(item.label, item.name));
    }
    $('sim-environment').replaceChildren(...groups.values());
    if (info.estimates.length) $('sim-estimates').textContent = `${info.estimates.length} robot values are still estimates. See robot_params.json.`;
    render();
  }).catch(error => say(error.message));
})();
