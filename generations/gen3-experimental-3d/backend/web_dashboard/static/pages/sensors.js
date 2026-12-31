'use strict';

// Sensors page: direction and distances of the head, and its camera.
(() => {
  const $ = id => document.getElementById(id);
  const panel = $('panel-sensors');
  if (!panel) return;
  let state = {state: 'disconnected'}, timer = 0, note = '';
  const zones = [];

  const visible = () => panel.classList.contains('active') && !document.hidden;
  const put = (el, text) => { if (el.textContent !== text) el.textContent = text; };

  function statusText() {
    if (state.state === 'error') return `Sensors stopped: ${state.error}`;
    if (state.state === 'connecting') return state.port === 'wifi' ? 'Waiting for the head. Switch it on and check that it is on this Wi-Fi' : 'Waiting for sensor data';
    if (state.state !== 'connected') return 'Not connected';
    if (!state.head?.live) return state.port === 'simulation' ? 'Connect the simulation at the top of the page to see its sensors' : 'The head has gone quiet';
    const source = {demo: 'Demo data, not the robot', simulation: 'Simulated head, not the robot', wifi: `Head connected at ${state.address}`};
    return [source[state.port] || `Head connected on ${state.port}`, state.head.imu ? '' : 'the IMU is not answering',
      state.lost ? `${state.lost} readings lost` : '', state.recording ? 'recording' : ''].filter(Boolean).join(' · ');
  }

  function render() {
    const on = state.state === 'connected' || state.state === 'connecting';
    put($('sensor-connect'), on ? 'Disconnect sensors' : 'Connect sensors');
    $('sensor-port').disabled = on;
    $('sensor-straight').disabled = $('sensor-record').disabled = state.state !== 'connected';
    put($('sensor-record'), state.recording ? 'Stop recording' : 'Record');
    $('sensor-record').setAttribute('aria-pressed', String(Boolean(state.recording)));
    put($('sensor-status'), note ? `${statusText()} · ${note}` : statusText());
    $('sensor-status').classList.toggle('is-error', state.state === 'error');
    const head = state.head?.live && state.head.imu ? state.head : null;
    ['roll', 'pitch', 'yaw'].forEach((name, axis) => put($(`sensor-${name}`), head?.turn ? `${head.turn[axis].toFixed(0)}°` : '–'));
    put($('sensor-turning'), head ? `${Math.hypot(...head.gyro).toFixed(0)}°/s` : '–');
    const distance = state.distance?.live ? state.distance : null;
    put($('sensor-down'), distance && distance.down !== null ? `${distance.down} mm` : '–');
    for (let i = 0; i < 16; i++) {
      const zone = zones[i] ||= $('sensor-forward').appendChild(document.createElement('span'));
      const mm = distance?.forward[i] ?? null;
      put(zone, mm === null ? '–' : (mm / 10).toFixed(0));
      const near = mm === null ? 0 : Math.max(0, 1 - mm / 1500);
      zone.style.background = `rgba(77, 162, 255, ${(near * .85).toFixed(2)})`;
    }
  }

  async function poll() {
    clearTimeout(timer);
    if (!visible()) return;
    try { state = await SensorsApi.state(); }
    catch (_) { state = {state: 'error', error: 'the dashboard is not answering'}; }
    render();
    clearTimeout(timer);
    if (visible()) timer = setTimeout(poll, state.state === 'connected' || state.state === 'connecting' ? 120 : 2000);
  }

  async function loadPorts() {
    const select = $('sensor-port'), before = select.value;
    let ports = [];
    try { ({ports} = await SensorsApi.ports()); } catch (_) { /* the other sources stay available */ }
    select.replaceChildren(new Option('Head over Wi-Fi', 'wifi'), ...ports.map(port => new Option(`${port.device} · ${port.description}`, port.device)),
      new Option('Simulation', 'simulation'), new Option('Demo data (no hardware)', 'demo'));
    if ([...select.options].some(option => option.value === before)) select.value = before;
  }

  function act(run) {
    return async () => {
      note = '';
      try { note = await run() || ''; } catch (error) { note = error.message; }
      await poll();
    };
  }

  function showCamera(show) {
    const image = $('sensor-camera');
    $('sensor-camera-toggle').setAttribute('aria-pressed', String(show));
    put($('sensor-camera-toggle'), show ? 'Hide camera' : 'Show camera');
    put($('sensor-camera-status'), show ? 'Looking for the head camera' : '');
    image.hidden = true;
    if (show) image.src = `http://${state.address || 'surge-head.local'}/?${Date.now()}`;
    else image.removeAttribute('src'); // closes the stream, so the camera is free again
  }

  $('sensor-ports-refresh').addEventListener('click', loadPorts);
  $('sensor-connect').addEventListener('click', act(async () => {
    if (['connected', 'connecting'].includes(state.state)) await SensorsApi.disconnect();
    else await SensorsApi.connect($('sensor-port').value);
  }));
  $('sensor-straight').addEventListener('click', act(async () => { await SensorsApi.straight(); return 'straight pose set'; }));
  $('sensor-record').addEventListener('click', act(async () => {
    const {file} = await SensorsApi.record(!state.recording);
    return file ? `saving to runs/sensors/${file}` : 'recording saved';
  }));
  $('sensor-camera-toggle').addEventListener('click', () => showCamera($('sensor-camera-toggle').getAttribute('aria-pressed') !== 'true'));
  $('sensor-camera').addEventListener('load', () => { $('sensor-camera').hidden = false; put($('sensor-camera-status'), 'Live'); });
  $('sensor-camera').addEventListener('error', () => {
    if (!$('sensor-camera').getAttribute('src')) return;
    showCamera(false);
    put($('sensor-camera-status'), 'Camera not found. Check that the head and this computer are on the same Wi-Fi.');
  });

  function wake() {
    if (visible()) { void poll(); return; }
    clearTimeout(timer);
    if (!panel.classList.contains('active')) showCamera(false);
  }
  new MutationObserver(wake).observe(panel, {attributes: true, attributeFilter: ['class']});
  document.addEventListener('visibilitychange', wake);
  void loadPorts();
  wake();
})();
