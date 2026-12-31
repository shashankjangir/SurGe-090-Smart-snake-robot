'use strict';

// Watch a learned-policy run in 3D. Changing mode only changes a setting the trainer reads; the run continues.
(() => {
  const $ = id => document.getElementById(id);
  if (!$('training-view')) return;
  const HELP = {
    live: 'Watch one robot make its real training attempts, fail and start again. All robots slow down to the speed you choose.',
    fast: 'Every robot trains at full speed in the background, without a picture.',
    preview: 'Training stays near full speed while a separate robot shows the newest learned behaviour in real time.',
  };
  const SPEEDS = [1, 2, 4, 0], POLL_MS = 250, DELAY_S = .45;
  const camera = {yaw: -.7, pitch: .75, distance: 2.7};
  let view = {mode: 'fast', speed: 1, robot: 0, place: null, difficulty: .3};
  let active = false, stage = null, loading = false, failed = false, live = null, frames = [], attempts = new Map();
  let playhead = 0, playedAt = 0, shownAttempt = null, timer = null, animation = 0, saving = 0;

  const visible = () => !document.hidden && $('panel-ml-training').classList.contains('active');
  const watching = () => active && view.mode !== 'fast' && visible();
  const say = text => { if ($('training-message').textContent !== text) $('training-message').textContent = text; };
  const place = attempt => `${attempt.label}, ${Math.round(attempt.difficulty * 100)}% difficulty`;
  const outcome = result => result.reached ? `Reached the goal in ${result.seconds.toFixed(1)} s`
    : result.broken ? 'Failed: the simulation became unstable' : `Failed: out of time, ${result.distance.toFixed(2)} m from the goal`;

  // --- 3D stage ---------------------------------------------------------------
  async function load() {
    if (stage || loading || failed) return;
    loading = true;
    try {
      const T = window.THREE, response = await fetch('/static/models/gen3-cad.json');
      if (!T || !response.ok) throw new Error('unavailable');
      const model = await response.json();
      const renderer = new T.WebGLRenderer({canvas: $('training-canvas'), antialias: true});
      renderer.outputEncoding = T.sRGBEncoding;
      const robot = window.SurgeRobotModel.build(T, model, renderer);
      renderer.shadowMap.enabled = true;
      renderer.setClearColor(0x0f172a);
      const scene = new T.Scene(), grid = new T.GridHelper(10, 20, 0x50647e, 0x334155);
      grid.rotation.x = Math.PI / 2;
      const floor = new T.Mesh(new T.PlaneGeometry(10, 10), new T.MeshStandardMaterial({color: 0x1e293b, roughness: .95}));
      floor.position.z = -.002; floor.receiveShadow = true;
      const key = new T.DirectionalLight(0xfff5e8, 1.1);
      key.position.set(2, -3, 5); key.castShadow = true; key.shadow.mapSize.set(2048, 2048);
      Object.assign(key.shadow.camera, {left: -2.5, right: 2.5, top: 2.5, bottom: -2.5}); key.shadow.bias = -.0005;
      scene.add(floor, grid, new T.HemisphereLight(0xffffff, 0x475569, .8), key, ...robot.bodies);
      stage = {T, renderer, scene, bodies: robot.bodies, view: new T.PerspectiveCamera(42, 16 / 9, .05, 60),
        a: new T.Quaternion(), b: new T.Quaternion(), obstacles: null, center: [0, 0]};
    } catch (_) {
      failed = true;
    } finally {
      loading = false;
    }
  }

  async function showScene(attempt) {
    let built = null;
    let goal = [0, 0];
    try {
      const {scene} = await Gen3Physics.trainingScene(attempt);
      goal = scene.goal;
      built = window.SurgeObstacles.build(stage.T, scene);
    } catch (error) { say(error.message); }
    if (!built) return;
    // A newer attempt may have started while this place was loading.
    if (shownAttempt !== attempt.id) { built.dispose(); return; }
    if (stage.obstacles) { stage.scene.remove(stage.obstacles.group); stage.obstacles.dispose(); }
    stage.obstacles = built;
    // Halfway to the goal keeps both the start and the ring in the picture.
    stage.center = goal.map(value => value / 2);
    stage.scene.add(built.group);
  }

  function draw(now) {
    animation = 0;
    if (!watching() || !stage || !frames.length) return;
    const last = frames[frames.length - 1];
    playhead += Math.min(.1, (now - playedAt) / 1000);
    playedAt = now;
    // Stay just behind the newest frame: enough to smooth polling, never seconds late.
    if (playhead > last.t) playhead = last.t;
    if (playhead < last.t - 1.4) playhead = last.t - DELAY_S;
    while (frames.length > 2 && frames[1].t <= playhead) frames.shift();
    const from = frames[0], next = frames[1], gap = next ? Math.min(.15, next.t - from.t) : 0;
    const blend = next && next.attempt === from.attempt && gap ? Math.max(0, Math.min(1, (playhead - next.t + gap) / gap)) : 0;
    stage.bodies.forEach((body, i) => {
      const a = from.poses[i], b = blend ? next.poses[i] : a;
      body.position.set(...[0, 1, 2].map(axis => a[axis] + (b[axis] - a[axis]) * blend));
      body.quaternion.copy(stage.a.fromArray(a, 3).normalize()).slerp(stage.b.fromArray(b, 3).normalize(), blend);
    });
    const attempt = attempts.get(from.attempt);
    if (attempt && shownAttempt !== attempt.id) { shownAttempt = attempt.id; void showScene(attempt); }
    if (attempt) readout(attempt, from);
    render();
    animation = requestAnimationFrame(draw);
  }

  function render() {
    if (!stage) return;
    const {renderer, scene, view: eye} = stage, width = $('training-stage').clientWidth, height = $('training-stage').clientHeight;
    if (!width) return;
    if (stage.width !== width || stage.height !== height) {
      Object.assign(stage, {width, height});
      renderer.setPixelRatio(Math.min(2, devicePixelRatio)); renderer.setSize(width, height, false);
      eye.aspect = width / height; eye.updateProjectionMatrix();
    }
    const flat = camera.distance * Math.cos(camera.pitch), [x, y] = stage.center;
    eye.position.set(x + flat * Math.sin(camera.yaw), y - flat * Math.cos(camera.yaw), camera.distance * Math.sin(camera.pitch));
    eye.up.set(0, 0, 1); eye.lookAt(x, y, .02);
    renderer.render(scene, eye);
  }

  function readout(attempt, frame) {
    const layout = view.mode === 'preview' && view.place ? 'layout you chose' : attempt.seed ? 'random layout' : 'practice layout';
    const text = `${place(attempt)}, ${layout}\n${view.mode === 'live' ? `Robot ${attempt.robot + 1}` : `Network after ${live.steps.toLocaleString()} steps`}, ` +
      `${frame.clock.toFixed(1)} of 30 s, ${frame.distance.toFixed(2)} m to the goal\nGait: ${frame.gait.replaceAll('_', ' ')}, ${frame.floor} floor version`;
    if ($('training-readout').textContent !== text) $('training-readout').textContent = text;
    // Keep the last result on screen for the first seconds of the next attempt.
    const before = attempts.get(attempt.id - 1), recent = before?.result && before.robot === attempt.robot && frame.clock < 3;
    $('training-outcome').hidden = !recent;
    if (recent) {
      $('training-outcome').textContent = outcome(before.result);
      $('training-outcome').classList.toggle('reached', before.result.reached);
    }
  }

  // --- data ---------------------------------------------------------------------
  function reset() {
    frames = []; attempts = new Map(); live = null; shownAttempt = null;
    $('training-readout').textContent = ''; $('training-outcome').hidden = true;
    $('training-attempts').replaceChildren();
  }

  function receive(data) {
    if (!saving) { view = data.view; controls(); }
    live = data.live;
    // Right after a switch the file can still hold the previous mode.
    if (!live || live.mode !== view.mode) { say(active ? 'Waiting for the first picture' : ''); return; }
    // Numbers restart with every run.
    if (live.attempts.length && live.attempts[live.attempts.length - 1].id < Math.max(0, ...attempts.keys())) {
      const fresh = live; reset(); live = fresh;
    }
    attempts = new Map(live.attempts.map(attempt => [attempt.id, attempt]));
    const seen = frames.length ? frames[frames.length - 1].t : 0;
    frames.push(...live.frames.filter(frame => frame.t > seen));
    if (frames.length && !playhead) playhead = frames[frames.length - 1].t - DELAY_S;
    $('training-attempts').replaceChildren(...live.attempts.filter(attempt => attempt.result).map(attempt => {
      const item = document.createElement('li');
      item.className = attempt.result.reached ? 'reached' : 'failed';
      item.textContent = `${attempt.label}: ${outcome(attempt.result)}`;
      return item;
    }));
    robots(live.robots);
    say(live.problem || (failed ? 'The 3D view is unavailable in this browser. Attempts are listed above.'
      : live.phase === 'learning' && view.mode === 'live' ? 'Learning from the attempts just made' : ''));
    if (!animation && stage) { playedAt = performance.now(); animation = requestAnimationFrame(draw); }
  }

  async function poll() {
    clearTimeout(timer);
    if (watching()) {
      void load();
      try { receive(await Gen3Physics.trainingView(frames.length ? frames[frames.length - 1].t : 0)); } catch (error) { say(error.message); }
    }
    clearTimeout(timer);
    timer = setTimeout(poll, watching() ? POLL_MS : 1000);
  }

  // --- controls -------------------------------------------------------------------
  function robots(count) {
    const select = $('training-robot');
    if (select.options.length === count) return;
    select.replaceChildren(...Array.from({length: count}, (_, i) => new Option(`${i + 1} of ${count}`, i)));
    select.value = view.robot % count;
  }

  function controls() {
    for (const button of document.querySelectorAll('[data-training-mode]')) {
      button.setAttribute('aria-pressed', String(button.dataset.trainingMode === view.mode));
    }
    for (const form of document.querySelectorAll('[data-training-for]')) form.hidden = form.dataset.trainingFor !== view.mode;
    $('training-mode-help').textContent = HELP[view.mode];
    $('training-stage').hidden = view.mode === 'fast' || !active;
    $('training-attempts').hidden = $('training-stage').hidden;
    if ($('training-stage').hidden) say(active || view.mode === 'fast' ? '' : 'Start training to see the robot here.');
    if (!saving) {
      $('training-speed').value = SPEEDS.indexOf(view.speed);
      $('training-difficulty').value = Math.round(view.difficulty * 100);
      $('training-place').value = view.place || '';
      if ($('training-robot').options.length) $('training-robot').value = view.robot % $('training-robot').options.length;
    }
    $('training-speed-value').textContent = view.speed ? `${view.speed}x` : 'As fast as possible';
    $('training-difficulty').disabled = !view.place;
    $('training-difficulty-value').textContent = `${Math.round(view.difficulty * 100)}%`;
  }

  async function change(settings) {
    if (settings.mode && settings.mode !== view.mode) { reset(); playhead = 0; }
    view = {...view, ...settings};
    saving++;
    controls();
    try { view = (await Gen3Physics.setTrainingView(settings)).view; } catch (error) { say(error.message); } finally { saving--; }
    controls();
    void poll();
  }

  for (const button of document.querySelectorAll('[data-training-mode]')) {
    button.addEventListener('click', () => void change({mode: button.dataset.trainingMode}));
  }
  $('training-speed').addEventListener('input', event => void change({speed: SPEEDS[event.target.value]}));
  $('training-robot').addEventListener('change', event => void change({robot: Number(event.target.value)}));
  $('training-place').addEventListener('change', event => void change({place: event.target.value || null}));
  $('training-difficulty').addEventListener('input', event => { $('training-difficulty-value').textContent = `${event.target.value}%`; });
  $('training-difficulty').addEventListener('change', event => void change({difficulty: Number(event.target.value) / 100}));

  const canvas = $('training-canvas');
  function turn(yaw, pitch, zoom = 1) {
    camera.yaw += yaw;
    camera.pitch = Math.max(.08, Math.min(1.5, camera.pitch + pitch));
    camera.distance = Math.max(.8, Math.min(8, camera.distance * zoom));
    render();
  }
  canvas.addEventListener('pointerdown', event => canvas.setPointerCapture(event.pointerId));
  canvas.addEventListener('pointermove', event => {
    if (canvas.hasPointerCapture(event.pointerId)) turn(-event.movementX * .008, event.movementY * .008);
  });
  // The wheel zooms only after a click on the picture, so the page still scrolls past it.
  canvas.addEventListener('wheel', event => {
    if (document.activeElement !== canvas) return;
    event.preventDefault();
    turn(0, 0, event.deltaY > 0 ? 1.08 : .92);
  }, {passive: false});
  canvas.addEventListener('keydown', event => {
    const move = {ArrowLeft: [-.08, 0], ArrowRight: [.08, 0], ArrowUp: [0, .06], ArrowDown: [0, -.06], '+': [0, 0, .9], '=': [0, 0, .9], '-': [0, 0, 1.1]}[event.key];
    if (move) { event.preventDefault(); turn(...move); }
  });

  window.SurgeTrainingView = {setActive(value) {
    if (active === value) return;
    active = value;
    reset(); playhead = 0; controls(); void poll();
  }};

  Gen3Physics.environments().then(({environments}) => {
    $('training-place').append(...environments.map(item => new Option(item.label, item.name)));
    return Gen3Physics.trainingView(0);
  }).then(data => { view = data.view; controls(); }).catch(error => say(error.message));
  controls();
  void poll();
})();
