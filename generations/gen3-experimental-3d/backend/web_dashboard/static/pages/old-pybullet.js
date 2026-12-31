'use strict';

// The old PyBullet simulation on the Old Training Methods page. It has its own settings, view and server state,
// and shares nothing with the Simulation or Hardware pages except the drawing of the robot.
(() => {
  const $ = id => document.getElementById(id);
  const panel = $('panel-old-training'), form = $('old-pybullet-form'), holder = $('old-pybullet-view');
  if (!panel || !form || !holder) return;
  const T = window.THREE;
  let view = null, loading = false, poses = null, running = false, timer = 0;
  const orbit = {yaw: -.9, pitch: .5, distance: 2.4};

  const visible = () => panel.classList.contains('active') && !document.hidden;
  const say = text => { if ($('old-pybullet-status').textContent !== text) $('old-pybullet-status').textContent = text; };

  function draw() {
    if (!view || !visible()) return;
    const {renderer, scene, camera, bodies, neutral, floor} = view;
    const width = holder.clientWidth, height = holder.clientHeight;
    if (!width || !height) return;
    if (view.width !== width || view.height !== height) {
      view.width = width; view.height = height;
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
      renderer.setSize(width, height, false);
      camera.aspect = width / height; camera.updateProjectionMatrix();
    }
    const middle = new T.Vector3();
    bodies.forEach((body, i) => {
      body.position.fromArray(poses ? poses[i].position : neutral[i]);
      body.quaternion.fromArray(poses ? poses[i].quaternion : [0, 0, 0, 1]);
      middle.addScaledVector(body.position, 1 / bodies.length);
    });
    floor.position.set(Math.round(middle.x * 2) / 2, Math.round(middle.y * 2) / 2, 0);
    const flat = Math.cos(orbit.pitch) * orbit.distance;
    camera.position.set(middle.x + Math.sin(orbit.yaw) * flat, middle.y - Math.cos(orbit.yaw) * flat, Math.sin(orbit.pitch) * orbit.distance);
    camera.lookAt(middle.x, middle.y, 0);
    renderer.render(scene, camera);
  }

  async function load() {
    if (view || loading) return;
    loading = true;
    try {
      const response = await fetch('/static/models/gen3-cad.json');
      if (!response.ok) throw new Error('Robot model unavailable');
      const model = await response.json();
      const renderer = new T.WebGLRenderer({antialias: true});
      renderer.outputEncoding = T.sRGBEncoding;
      renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
      const scene = new T.Scene();
      scene.background = new T.Color('#e3edf6');
      scene.add(new T.HemisphereLight(0xffffff, 0x8a97a6, .9));
      const sun = new T.DirectionalLight(0xffffff, .7);
      sun.position.set(2, -3, 5); scene.add(sun);
      const floor = new T.GridHelper(20, 40, 0x7d8ea1, 0xb9c6d3);
      floor.rotation.x = Math.PI / 2; scene.add(floor);
      const metal = window.SurgeSnakeMetal.create(T, renderer);
      const shapes = model.shapes.map(shape => {
        const geometry = new T.BufferGeometry();
        geometry.setAttribute('position', new T.Float32BufferAttribute(shape.vertices, 3));
        geometry.setIndex(shape.faces); geometry.computeVertexNormals();
        return geometry;
      });
      const bodies = model.bodies.map(() => { const body = new T.Group(); scene.add(body); return body; });
      for (const part of model.meshes) {
        const mesh = new T.Mesh(shapes[part.shape], metal.materialFor(part.name));
        if (part.matrix) mesh.applyMatrix4(new T.Matrix4().set(...part.matrix, 0, 0, 0, 1));
        bodies[part.body].add(mesh);
      }
      const neutral = model.bodies.map(body => body.origin.map((v, axis) => v + body.center[axis] + (axis === 2 ? .06 : 0)));
      const camera = new T.PerspectiveCamera(40, 1, .05, 100);
      camera.up.set(0, 0, 1);
      holder.replaceChildren(renderer.domElement);
      view = {renderer, scene, camera, bodies, neutral, floor};
      draw();
    } catch (_) {
      holder.textContent = '3D view unavailable. The distance below still updates.';
    } finally {
      loading = false;
    }
  }

  function render(state) {
    running = state.running;
    if (state.poses) poses = state.poses;
    $('old-pybullet-start').disabled = running || !state.available;
    $('old-pybullet-stop').disabled = !running;
    $('old-pybullet-distance').textContent = `${state.distance_cm.toFixed(1)} cm`;
    $('old-pybullet-time').textContent = `${state.elapsed.toFixed(1)} s`;
    say(!state.available ? 'PyBullet is not installed on this computer.'
      : state.error || (running ? 'Running' : state.elapsed ? 'Finished' : 'Ready'));
    draw();
  }

  async function poll() {
    clearTimeout(timer);
    if (!visible()) return;
    try { render(await OldPybulletApi.status()); }
    catch (_) { running = false; say('The dashboard is not answering.'); }
    clearTimeout(timer);
    if (visible()) timer = setTimeout(poll, running ? 80 : 2000);
  }

  function wake() {
    if (!visible()) return;
    void load(); void poll(); draw();
  }

  form.addEventListener('input', event => {
    const output = event.target.closest('label')?.querySelector('output');
    if (output) output.textContent = event.target.value;
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const settings = Object.fromEntries([...new FormData(form)].map(([key, value]) => [key, Number(value)]));
    try { await OldPybulletApi.start(settings); await poll(); }
    catch (error) { say(error.message); }
  });
  $('old-pybullet-stop').addEventListener('click', async () => {
    try { await OldPybulletApi.stop(); await poll(); }
    catch (error) { say(error.message); }
  });

  let drag = null;
  holder.addEventListener('pointerdown', event => { drag = [event.clientX, event.clientY]; holder.setPointerCapture(event.pointerId); });
  holder.addEventListener('pointermove', event => {
    if (!drag) return;
    orbit.yaw -= (event.clientX - drag[0]) * .008;
    orbit.pitch = Math.min(1.5, Math.max(.05, orbit.pitch + (event.clientY - drag[1]) * .008));
    drag = [event.clientX, event.clientY];
    draw();
  });
  for (const end of ['pointerup', 'pointercancel']) holder.addEventListener(end, () => { drag = null; });
  $('old-pybullet-zoom').addEventListener('input', event => { orbit.distance = Number(event.target.value); draw(); });

  new MutationObserver(wake).observe(panel, {attributes: true, attributeFilter: ['class']});
  document.addEventListener('visibilitychange', wake);
  window.addEventListener('resize', draw);
  wake();
})();
