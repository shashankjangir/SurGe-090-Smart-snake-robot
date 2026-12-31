'use strict';

// Step 2, the brain, in the ML Training workspace: start, resume, stop, progress and results.
(() => {
  const $ = id => document.getElementById(id);
  if (!$('policy-card')) return;
  let data = null, timer = null;
  const percent = value => `${Math.round(value * 100)}%`;
  const say = text => { $('policy-status').textContent = text; };

  function cells(row, values) {
    for (const value of values) {
      const cell = document.createElement('td');
      if (value instanceof Node) cell.append(value); else cell.textContent = value;
      row.append(cell);
    }
    return row;
  }

  function button(label, action, disabled = false) {
    const element = document.createElement('button');
    element.type = 'button'; element.className = 'btn btn-secondary btn-sm'; element.textContent = label; element.disabled = disabled;
    element.addEventListener('click', () => { Promise.resolve(action()).catch(error => say(error.message)); });
    return element;
  }

  function drawProgress(run) {
    const svg = $('policy-chart'), points = run?.progress || [];
    svg.replaceChildren();
    $('policy-chart-empty').hidden = points.length > 1;
    if (points.length < 2) return;
    const make = (name, attributes, text) => {
      const node = document.createElementNS('http://www.w3.org/2000/svg', name);
      for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
      if (text) node.textContent = text;
      svg.append(node);
    };
    const width = 640, height = 170, left = 40, bottom = 24, last = points[points.length - 1];
    const x = step => left + (width - left - 10) * step / Math.max(1, last.steps);
    const y = value => 8 + (height - bottom - 8) * (1 - value);
    for (const value of [0, .5, 1]) {
      make('line', {x1: left, x2: width - 10, y1: y(value), y2: y(value), class: 'policy-grid'});
      make('text', {x: left - 6, y: y(value) + 4, 'text-anchor': 'end'}, percent(value));
    }
    // A new level starts a new line: its success rate is measured on harder scenes.
    let line = [], level = points[0].level;
    const finish = () => { if (line.length > 1) make('polyline', {points: line.join(' '), class: 'policy-line'}); line = []; };
    for (const point of points) {
      if (point.level !== level) {
        finish();
        level = point.level;
        make('line', {x1: x(point.steps), x2: x(point.steps), y1: 8, y2: height - bottom, class: 'policy-level'});
        make('text', {x: x(point.steps) + 4, y: height - bottom - 6}, `Level ${level + 1}`);
        continue;
      }
      line.push(`${x(point.steps).toFixed(1)},${y(point.success).toFixed(1)}`);
    }
    finish();
    make('text', {x: width - 10, y: height - 6, 'text-anchor': 'end'}, `${last.steps.toLocaleString()} steps`);
  }

  function render() {
    const run = data.runs[0], latest = run?.progress?.[run.progress.length - 1];
    const {missing, total} = data.calibration;
    $('policy-lock').hidden = !missing;
    $('policy-lock').textContent = missing ? `Locked: finish step 1 first. ${missing} of ${total} gaits are not calibrated for this body.` : '';
    $('policy-start').disabled = data.active || !data.trainer || missing > 0;
    $('policy-resume').disabled = data.active || !data.trainer || !run?.resumable;
    $('policy-stop').disabled = !data.active;
    if (!data.trainer) say('This Python has no training packages. Open the dashboard with Start Dashboard.cmd in the project folder.');
    else if (data.active) say(latest && latest.time > Date.now() / 1000 - 120
      ? `Training ${run.name}: level ${latest.level + 1} of ${latest.levels}, reaching ${percent(latest.success)} of goals, ${latest.steps_per_second.toLocaleString()} steps/s on ${run.device}.`
      : data.lines[data.lines.length - 1] || 'Starting');
    else if (data.lines.length && !/^(Saved policy|Benchmark|step )/.test(data.lines[data.lines.length - 1])) say(data.lines[data.lines.length - 1]);
    else say(run ? `Last run ${run.name}: ${run.steps.toLocaleString()} steps, level ${run.level + 1} of ${run.levels}.` : 'No training runs yet.');
    drawProgress(run);
    $('training-places').replaceChildren(...(latest?.places || []).map(place => {
      const item = document.createElement('li'), name = place.name.replaceAll('_', ' ');
      item.textContent = place.learned ? `${name}: learned, random layouts`
        : `${name}: ${percent(place.rate)} on its practice layout (${place.tries} of ${place.needed} tries)`;
      item.classList.toggle('learned', place.learned);
      return item;
    }));
    // A run started from PowerShell can be watched too.
    window.SurgeTrainingView?.setActive(data.active || Boolean(latest && !run.finished && latest.time > Date.now() / 1000 - 60));

    $('policy-rows').replaceChildren(...data.policies.map(policy => {
      const actions = document.createElement('div');
      actions.className = 'policy-actions';
      actions.append(
        button('Use in simulation', () => { window.SurgeEnvironments?.choosePolicy(policy.name); $('tab-simulation').click(); }, !policy.usable),
        button(policy.benchmark ? 'Show failures' : 'Benchmark', () => policy.benchmark ? showCases(policy.name)
          : Gen3Physics.train({evaluate: policy.name}).then(refresh), !policy.usable || (!policy.benchmark && data.active)));
      return cells(document.createElement('tr'), [policy.name, policy.steps.toLocaleString(), `${policy.level + 1} of ${policy.levels}`,
        policy.benchmark ? `${percent(policy.benchmark.success)}${policy.benchmark.goal_met ? ' (goal met)' : ''}` : 'Not scored', policy.baseline ? percent(policy.baseline.success) : 'Not scored', actions]);
    }));
    $('policy-empty').hidden = data.policies.length > 0;
    window.SurgeEnvironments?.setPolicies(data.policies);
  }

  async function showCases(name) {
    const {cases} = await Gen3Physics.cases(name);
    const failed = cases.filter(item => !item.reached);
    $('policy-cases').hidden = false;
    $('policy-cases-title').textContent = `${name}: ${failed.length} of ${cases.length} benchmark cases failed`;
    $('policy-case-list').replaceChildren(...failed.map(item => {
      const entry = document.createElement('li');
      entry.append(button(`${item.name.replaceAll('_', ' ')}, ${percent(item.difficulty)} difficulty, stopped ${item.distance.toFixed(2)} m away`, () => {
        window.SurgeEnvironments?.choosePolicy(name);
        return window.SurgeEnvironments?.open(item.name, item.difficulty, item.seed);
      }));
      return entry;
    }));
  }

  const visible = () => !document.hidden && $('panel-ml-training').classList.contains('active');
  async function refresh() {
    clearTimeout(timer);
    try { data = await Gen3Physics.policies(); render(); } catch (error) { say(error.message); }
    timer = setTimeout(tick, data?.active ? 3000 : 15000);
  }
  function tick() { if (visible()) void refresh(); else timer = setTimeout(tick, 3000); }

  function start(resume) {
    const steps = Math.round(Number($('policy-steps').value) * 1e6), name = $('policy-name').value.trim();
    // Resuming adds the chosen steps to the run instead of repeating its old target.
    const settings = resume ? {resume: true, name: data.runs[0].name, steps: data.runs[0].steps + steps} : {steps, ...(name ? {name} : {})};
    say('Starting');
    return Gen3Physics.train(settings).then(refresh);
  }
  $('policy-start').addEventListener('click', () => start(false).catch(error => say(error.message)));
  $('policy-resume').addEventListener('click', () => start(true).catch(error => say(error.message)));
  $('policy-stop').addEventListener('click', () => Gen3Physics.stopTraining()
    .then(({stopping}) => say(stopping ? 'Saving and stopping' : 'Nothing to stop yet. Try again in a moment.')).catch(error => say(error.message)));
  $('tab-ml-training').addEventListener('click', () => void refresh());
  void refresh();
})();
