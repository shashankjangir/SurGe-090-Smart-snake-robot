/* SURGE phone controller.
 * Sends a standard-gamepad snapshot (4 axes, 17 buttons) to the laptop every 50 ms.
 * The laptop dashboard treats it as a gamepad, so LB + A start, hold-to-run, the 0.5 s
 * input expiry and the hardware confirmation all stay on the laptop side.
 * HOLD pad = LB (dead-man) and its slide = RT (throttle); letting go stops. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const LB = 4, RT = 7, MIN_PRESS_MS = 250;  // the laptop samples every 100 ms; short taps must still be seen
  const axes = [0, 0, 0, 0];
  const held = new Array(17).fill(false);
  const pressedUntil = new Array(17).fill(0);
  const client = crypto.getRandomValues(new Uint32Array(2)).join('-');
  let key = new URLSearchParams(location.search).get('key') || '';
  let throttle = 0, sequence = 0, inFlight = false;
  let stopRequestedAt = 0, stopFailed = false, lastStatus = '';
  const resetPointers = [];

  try {
    if (key) BrowserPreferences.savePhoneKey(key);
    else key = BrowserPreferences.readPhoneKey();
  } catch (_) { /* Storage may be blocked; the link key still works for this visit. */ }

  const timeout = ms => (AbortSignal.timeout ? AbortSignal.timeout(ms) : undefined);
  const capture = (el, id) => { try { el.setPointerCapture(id); } catch (_) { /* Pointer already gone. */ } };
  const buzz = () => { try { navigator.vibrate?.(12); } catch (_) { /* No haptics. */ } };

  function buttons() {
    const now = performance.now();
    return held.map((down, i) => {
      if (i === RT) return held[LB] ? Math.round(throttle * 1000) / 1000 : 0;
      return down || now < pressedUntil[i] ? 1 : 0;
    });
  }

  function payload() {
    return JSON.stringify({key, client, sequence: ++sequence,
      axes: axes.map(v => Math.round(v * 1000) / 1000), buttons: buttons()});
  }

  const LINK_TEXT = {
    connecting: 'Connecting…',
    linked: 'Laptop linked',
    waiting: 'Open the dashboard on the laptop',
    offline: 'No connection to laptop',
    key: 'Pairing key needed',
  };
  function setLink(state, message) {
    const chip = $('link');
    const label = message || LINK_TEXT[state];
    if (chip.dataset.state === state && chip.textContent === label) return;
    chip.dataset.state = state;
    chip.textContent = label;
    $('key-form').hidden = state !== 'key';
  }

  async function send() {
    if (!key) { setLink('key'); return; }
    if (inFlight) return;
    inFlight = true;
    try {
      const response = await fetch('/api/phone/input', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: payload(), cache: 'no-store', signal: timeout(400)});
      const data = await response.json().catch(() => ({}));
      if (response.status === 403) setLink('key');
      else if (!response.ok) setLink('error', data.error || 'Input rejected');
      else setLink(data.laptop_listening ? 'linked' : 'waiting');
    } catch (_) {
      setLink('offline');
    } finally {
      inFlight = false;
    }
  }

  function stopNow() {
    const request = stopRequestedAt = performance.now();
    stopFailed = false;
    showRunState('Stop requested', 'Waiting for dashboard confirmation.', false);
    // Stop is sent directly even when the laptop is not consuming phone input.
    fetch('/api/gen3/stop', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}',
      keepalive: true, signal: timeout(1500)})
      .then(response => { if (!response.ok) throw Error('Stop request failed'); })
      .catch(() => {
        if (stopRequestedAt !== request) return;
        stopFailed = true;
        showRunState('Stop unconfirmed', 'Check the laptop dashboard. Use the physical stop if needed.', false);
      });
  }

  function releaseAll() {
    resetPointers.forEach(reset => reset());
    held.fill(false);
    pressedUntil.fill(0);
    axes.fill(0);
    throttle = 0;
    document.querySelectorAll('.is-pressed, .is-active, .is-held').forEach(el => el.classList.remove('is-pressed', 'is-active', 'is-held'));
    document.querySelectorAll('.knob').forEach(knob => { knob.style.transform = ''; });
    renderHold();
    if (key) navigator.sendBeacon?.('/api/phone/input', new Blob([payload()], {type: 'application/json'}));
  }

  // Keyboard and assistive clicks have no pointer click count.
  $('stop').addEventListener('click', event => {
    if (event.detail === 0) stopNow();
  });

  // Buttons
  document.querySelectorAll('[data-button]').forEach(el => {
    const index = Number(el.dataset.button);
    const pointers = new Set();
    resetPointers.push(() => pointers.clear());
    if (el.id !== 'stop') el.addEventListener('click', event => {
      if (event.detail !== 0) return;
      pressedUntil[index] = performance.now() + MIN_PRESS_MS;
      void send();
    });
    el.addEventListener('pointerdown', event => {
      event.preventDefault();
      capture(el, event.pointerId);
      pointers.add(event.pointerId);
      held[index] = true;
      pressedUntil[index] = performance.now() + MIN_PRESS_MS;
      el.classList.add('is-pressed');
      buzz();
      if (el.id === 'stop') stopNow();
      void send();
    });
    const up = event => {
      pointers.delete(event.pointerId);
      if (pointers.size) return;
      held[index] = false;
      el.classList.remove('is-pressed');
    };
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) el.addEventListener(type, up);
  });

  // Sticks: left = axes 0/1 (steer), right = axes 2/3 (head inspection)
  function bindStick(el, ix, iy) {
    const knob = el.querySelector('.knob');
    let id = null, cx = 0, cy = 0, radius = 1;
    const keys = new Set();
    resetPointers.push(() => { id = null; keys.clear(); });
    function update(dx, dy) {
      const length = Math.max(1, Math.hypot(dx, dy));
      axes[ix] = dx / length;
      axes[iy] = dy / length;
      knob.style.transform = `translate(${axes[ix] * radius}px, ${axes[iy] * radius}px)`;
    }
    function useKeys(event) {
      if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key) || id !== null) return;
      event.preventDefault();
      if (event.type === 'keydown') keys.add(event.key);
      else keys.delete(event.key);
      radius = Math.max(1, (el.clientWidth - knob.offsetWidth) / 2);
      update(Number(keys.has('ArrowRight')) - Number(keys.has('ArrowLeft')),
        Number(keys.has('ArrowDown')) - Number(keys.has('ArrowUp')));
      el.classList.toggle('is-active', keys.size > 0);
      void send();
    }
    el.addEventListener('keydown', useKeys);
    el.addEventListener('keyup', useKeys);
    function centreKeys() {
      if (!keys.size) return;
      keys.clear();
      update(0, 0);
      el.classList.remove('is-active');
    }
    el.addEventListener('blur', () => {
      if (!keys.size) return;
      centreKeys();
      void send();
    });
    function move(event) {
      if (event.pointerId !== id) return;
      update((event.clientX - cx) / radius, (event.clientY - cy) / radius);
    }
    el.addEventListener('pointerdown', event => {
      if (id !== null) return;
      event.preventDefault();
      keys.clear();
      id = event.pointerId;
      capture(el, id);
      const box = el.getBoundingClientRect();
      cx = box.left + box.width / 2; cy = box.top + box.height / 2;
      radius = Math.max(1, (box.width - knob.offsetWidth) / 2);
      el.classList.add('is-active');
      move(event);
    });
    el.addEventListener('pointermove', move);
    const end = event => {
      if (event.pointerId !== id) return;
      id = null;
      axes[ix] = axes[iy] = 0;
      knob.style.transform = '';
      el.classList.remove('is-active');
      void send();
    };
    for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) el.addEventListener(type, end);
    return {useKeys, centreKeys};
  }
  const steering = bindStick($('steer'), 0, 1);
  bindStick($('head'), 2, 3);

  // HOLD pad: touching holds LB; sliding up from the first touch raises RT.
  const hold = $('hold');
  let holdId = null, startY = 0, keyboardHold = false;
  resetPointers.push(() => { holdId = null; keyboardHold = false; });
  function renderHold() {
    const percent = Math.round((held[LB] ? throttle : 0) * 100);
    $('hold-fill').style.height = `${percent}%`;
    $('hold-value').textContent = held[LB] ? `Speed ${percent}%` : 'to run';
    hold.setAttribute('aria-pressed', String(held[LB]));
    hold.classList.toggle('is-held', held[LB]);
  }
  hold.addEventListener('pointerdown', event => {
    if (holdId !== null || keyboardHold) return;
    event.preventDefault();
    holdId = event.pointerId;
    capture(hold, holdId);
    startY = event.clientY;
    held[LB] = true;
    throttle = 0;
    buzz();
    renderHold();
    void send();
  });
  hold.addEventListener('pointermove', event => {
    if (event.pointerId !== holdId) return;
    throttle = Math.max(0, Math.min(1, (startY - event.clientY) / (hold.clientHeight * .8)));
    renderHold();
  });
  const releaseHold = event => {
    if (event.pointerId !== holdId) return;
    holdId = null;
    releaseHoldInput();
  };
  function releaseHoldInput() {
    if (keyboardHold) steering.centreKeys();
    keyboardHold = false;
    held[LB] = false;
    throttle = 0;
    renderHold();
    void send();
  }
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) hold.addEventListener(type, releaseHold);
  hold.addEventListener('keydown', event => {
    if (event.key === ' ' && holdId === null) {
      event.preventDefault();
      if (event.repeat) return;
      keyboardHold = held[LB] = true;
    } else if (keyboardHold && event.key.toLowerCase() === 'a' && !event.repeat) {
      pressedUntil[0] = performance.now() + MIN_PRESS_MS;
    } else if (keyboardHold && (['ArrowLeft', 'ArrowRight'].includes(event.key) ||
        (event.shiftKey && ['ArrowUp', 'ArrowDown'].includes(event.key)))) {
      steering.useKeys(event);
      return;
    } else if (keyboardHold && ['ArrowUp', 'ArrowDown'].includes(event.key)) {
      event.preventDefault();
      throttle = Math.max(0, Math.min(1, throttle + (event.key === 'ArrowUp' ? .1 : -.1)));
    } else return;
    renderHold();
    void send();
  });
  window.addEventListener('keyup', event => {
    if (!keyboardHold) return;
    if (event.key === ' ') releaseHoldInput();
    else steering.useKeys(event);
  });
  hold.addEventListener('blur', () => { if (keyboardHold) releaseHoldInput(); });
  window.addEventListener('blur', releaseAll);

  document.addEventListener('contextmenu', event => event.preventDefault());
  document.addEventListener('visibilitychange', () => { if (document.hidden) releaseAll(); });
  window.addEventListener('pagehide', releaseAll);

  $('key-form').addEventListener('submit', event => {
    event.preventDefault();
    key = $('key-input').value.trim();
    try { BrowserPreferences.savePhoneKey(key); } catch (_) { /* Not remembered. */ }
    history.replaceState(null, '', `?key=${encodeURIComponent(key)}`);
    setLink('connecting');
  });

  const fullscreen = $('fullscreen');
  const fullscreenMessage = $('fullscreen-message');
  document.addEventListener('fullscreenchange', () => {
    fullscreen.setAttribute('aria-label', document.fullscreenElement ? 'Exit full screen' : 'Full screen');
  });
  fullscreen.addEventListener('click', async () => {
    fullscreenMessage.textContent = '';
    try {
      if (document.fullscreenElement) { await document.exitFullscreen(); return; }
      await document.documentElement.requestFullscreen();
    } catch (_) {
      fullscreenMessage.textContent = 'Full screen is unavailable in this browser.';
      return;
    }
    if (screen.orientation?.lock) {
      try { await screen.orientation.lock('landscape'); return; }
      catch (_) { /* The device may still rotate manually. */ }
    }
    fullscreenMessage.textContent = 'Rotate your phone for landscape controls.';
  });

  function showRunState(label, detail, busy) {
    const heading = $('run-state');
    if (heading.textContent !== label) heading.textContent = label;
    heading.dataset.busy = String(busy);
    $('run-detail').textContent = detail;
  }

  async function status() {
    const startedAt = performance.now();
    try {
      const response = await fetch('/api/gen3/status', {cache: 'no-store', signal: timeout(1500)});
      if (!response.ok) throw Error('Status request failed');
      const state = await response.json();
      if (typeof state.busy !== 'boolean' || typeof state.status !== 'string') throw Error('Invalid status');
      if (stopRequestedAt > startedAt) return;
      const failed = /failed|unconfirmed|error|fault/i.test(state.status);
      const stopped = !state.busy && /^(Stopped|Completed|Idle|Disconnected|Ready)\b/i.test(state.status);
      const stopping = /^Stop requested/i.test(state.status);
      const mode = {hardware: 'Robot running', simulation: 'Simulation running', preview: 'Dry run'}[state.execution] || 'Running';
      const label = failed ? (stopRequestedAt ? 'Stop unconfirmed' : 'Robot status unknown') : stopping ? 'Stop requested' : state.busy ? mode
        : /^Stopped\b/i.test(state.status) ? 'Stopped' : stopped ? 'Idle' : 'Robot status unknown';
      lastStatus = failed || label === 'Robot status unknown' ? lastStatus : `${label} at ${new Date().toLocaleTimeString()}`;
      if (stopRequestedAt && (failed || stopped)) {
        stopRequestedAt = 0;
        stopFailed = false;
      } else if (stopRequestedAt) {
        const unconfirmed = stopFailed || performance.now() - stopRequestedAt > 3000;
        showRunState(unconfirmed ? 'Stop unconfirmed' : 'Stop requested',
          unconfirmed ? 'Check the laptop dashboard. Use the physical stop if needed.' : 'Waiting for dashboard confirmation.', false);
        return;
      }
      const c = state.controller;
      const detail = label === mode && c
        ? `Shape ${c.preset + 1} · yaw ${Math.round(c.yaw_gain * 100)}% · pitch ${Math.round(c.pitch_gain * 100)}% · rate ${Number(c.rate).toFixed(2)}${c.reversed ? ' · reversed' : ''}`
        : state.status;
      showRunState(label, detail, label === mode);
    } catch (_) {
      if (stopRequestedAt > startedAt) return;
      showRunState(stopRequestedAt ? 'Stop unconfirmed' : 'Robot status unknown',
        lastStatus ? `Last known: ${lastStatus}. Dashboard status unavailable.` : 'Dashboard status unavailable.', false);
    } finally {
      setTimeout(status, 500);
    }
  }

  renderHold();
  setInterval(send, 50);
  void send();
  void status();
})();
