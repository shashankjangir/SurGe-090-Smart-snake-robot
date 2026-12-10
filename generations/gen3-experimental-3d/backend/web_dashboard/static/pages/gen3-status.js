'use strict';

// The Gen 3 status response feeds both workspaces.

function formatRunTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '--:--';
  const whole = Math.floor(seconds);
  return `${String(Math.floor(whole / 60)).padStart(2, '0')}:${String(whole % 60).padStart(2, '0')}`;
}

// ST3215: 4096 counts per revolution.
function countsToDegrees(counts) {
  return (counts * 360 / 4096).toFixed(1);
}

function trackingErrorHtml(err, limit) {
  const text = `${err} <small>(${countsToDegrees(err)}°)</small>`;
  if (typeof limit !== 'number') return text;
  if (err > limit) return `<span class="text-danger font-bold">${text}</span>`;
  if (err >= 0.5 * limit) return `<span class="text-warn">${text}</span>`;
  return text;
}

function errorSparkline(history, limit) {
  if (!Array.isArray(history) || history.length < 2) return '—';
  const w = 80, h = 20;
  const top = Math.max(typeof limit === 'number' ? limit : 0, ...history, 1);
  const y = v => (h - 1 - (v / top) * (h - 2)).toFixed(1);
  const points = history.map((v, i) => `${(i * (w / (history.length - 1))).toFixed(1)},${y(v)}`).join(' ');
  const limitLine = typeof limit === 'number' ? `<line class="spark-limit" x1="0" x2="${w}" y1="${y(limit)}" y2="${y(limit)}"/>` : '';
  return `<svg class="error-spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Last ${history.length} tracking errors, latest ${history[history.length - 1]} counts">${limitLine}<polyline points="${points}"/></svg>`;
}

function setStatusText(id, text) {
  const element = $(id);
  if (element.textContent !== text) element.textContent = text;
}

// Announce meaningful transitions once (screen reader support).
const announced = new Set();
function announceOnce(key, text) {
  if (announced.has(key)) return;
  let live = $('sr-live');
  if (!live) {
    live = document.createElement('div');
    live.id = 'sr-live';
    live.setAttribute('aria-live', 'polite');
    live.setAttribute('aria-atomic', 'true');
    live.style.cssText = 'position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0;';
    document.body.appendChild(live);
  }
  live.textContent = text;
  announced.add(key);
  setTimeout(() => { if (live.textContent === text) live.textContent = ''; }, 3000);
}

function render(state) {
  window.latestGen3State = state;
  renderBusMetrics(state.diagnostic, state);
  if (!statusOnline) showError(null);
  statusOnline = true;
  if (typeof flushLiveGait === 'function') void flushLiveGait(state);
  void refreshHardwareMetrics(state);
  window.SurgeGamepad?.observe(state);
  $('btn-save-preset').disabled = pendingAction;
  setStatusText('status', state.status);
  setStatusText('hardware-workspace-status', state.busy && state.execution === 'simulation'
    ? 'Simulation run active; hardware start disabled. Stop the current job first.'
    : `${$('port').value || 'No port selected'} · connected · ${state.busy ? 'busy' : 'stopped'}`);
  $('stage').textContent = state.stage ? `[${state.stage}]` : '';
  if ($('conn-status')) $('conn-status').textContent = state.status;
  if ($('status-dot')) $('status-dot').className = 'dot' + (state.status === 'running' || state.busy ? ' active' : '');
  const elapsedFormatted = formatRunTime(state.elapsed_seconds ?? 0);
  if (typeof updateRollingNumber === 'function' && $('run-elapsed')) {
    updateRollingNumber($('run-elapsed'), elapsedFormatted);
  } else {
    $('run-elapsed').textContent = elapsedFormatted;
  }
  const durationFormatted = formatRunTime(state.motion_duration);
  if (typeof updateRollingNumber === 'function' && $('run-duration')) {
    updateRollingNumber($('run-duration'), durationFormatted);
  } else {
    $('run-duration').textContent = durationFormatted;
  }
  $('run-timer-state').textContent = state.simulation_paused ? 'Paused'
    : state.busy ? (state.stage === 'align' ? 'Aligning' : 'Active') : state.run_id ? 'Ended' : 'Idle';
  const gaitRunning = Boolean(state.busy && state.active_settings);
  for (const id of ['btn-start']) {
    $(id).textContent = gaitRunning ? (state.status === 'Starting' ? 'Starting…' : 'Running') : id === 'btn-start' ? 'Start Finite Motion Trial' : 'Start motion';
    $(id).classList.toggle('motion-active', gaitRunning);
  }
  document.querySelector('.run-timers').classList.toggle('is-running', Boolean(state.busy));
  if (typeof MotionState !== 'undefined') {
    setStatusText('floating-stop-state', MotionState.label(MotionState.classify(state.status, Boolean(state.busy))));
    MotionState.render(['btn-start'], MotionState.classify(state.status, Boolean(state.busy)));
  }

  currentRunId = state.run_id;
  appliedSettings = state.busy && state.execution !== 'simulation' ? state.active_settings : null;

  if (appliedSettings) {
    $('applied-readout').innerHTML = `Applied: <strong>Yaw ${appliedSettings.yaw ?? 0}° | Pitch ${appliedSettings.pitch ?? 0}° | Freq ${appliedSettings.frequency ?? 0}Hz | Speed ${appliedSettings.speed ?? 100}</strong> (Rev ${state.settings_revision})`;
  } else {
    $('applied-readout').textContent = 'Applied: No active motion';
  }

  if (state.pending_settings) {
    $('pending-readout').innerHTML = `Pending (${state.transition_state}): <strong>Yaw ${state.pending_settings.yaw ?? 0}° | Freq ${state.pending_settings.frequency ?? 0}Hz</strong>`;
    $('pending-readout').hidden = false;
  } else {
    $('pending-readout').hidden = true;
  }

  $('exec-badge').textContent = state.execution ? state.execution.toUpperCase() : 'PREVIEW';
  const dot = $('conn-dot');
  dot.className = state.busy ? 'status-indicator-dot running' : 'status-indicator-dot idle';

  if (state.log && !state.busy) {
    $('log').hidden = false;
    $('log').href = `/api/gen3/log/${encodeURIComponent(state.log)}`;
  } else {
    $('log').hidden = true;
  }

  document.querySelectorAll('.job').forEach(btn => {
    btn.disabled = state.busy || pendingAction;
  });

  $('btn-start').disabled = state.busy || pendingAction;
  $('btn-pose-save').disabled = state.busy || pendingAction || !capturedPose;
  $('btn-pose-recalibrate').disabled = $('btn-pose-capture').disabled || !$('pose-preset').value.startsWith('saved:');
  checkDraftDifferences();

  // Render Telemetry Table with in-place row reuse.
  const tbody = $('telemetry-body');
  const operateActive = document.getElementById('panel-operate')?.classList?.contains?.('active');
  const hasFeedback = Object.values(state.telemetry || {}).some(row => row?.valid);
  const existingRows = tbody.children;

  const limit = state.tracking?.error ?? currentConfig?.tracking_error ?? null;
  const timeout = state.tracking?.timeout ?? currentConfig?.tracking_timeout ?? null;
  let worst = null;

  if (operateActive || existingRows.length === 0) {
    for (let id = 1; id <= JOINT_COUNT; id++) {
      const data = state.telemetry?.[id];
      const axis = (currentConfig && currentConfig.joints && currentConfig.joints[id - 1]) ? currentConfig.joints[id - 1].axis : (id % 2 === 1 ? 'pitch' : 'yaw');
      const target = data?.target ?? '—';
      const pos = data?.position ?? '—';
      let errStr = '—';
      if (typeof target === 'number' && typeof pos === 'number') {
        errStr = trackingErrorHtml(Math.abs(pos - target), limit);
      }
      const peak = data?.peak_error;
      const peakStr = typeof peak === 'number' ? trackingErrorHtml(peak, limit) : '—';
      if (typeof peak === 'number' && (!worst || peak > worst.peak)) worst = { id, peak };

      let tr = existingRows[id - 1];
      if (!tr) {
        tr = document.createElement('tr');
        for (let c = 0; c < 10; c++) tr.appendChild(document.createElement('td'));
        tr.cells[0].innerHTML = `<strong>${id}</strong>`;
        tbody.append(tr);
      }
      const cells = tr.cells;
      const setCellText = (cell, val) => { const s = String(val); if (cell.textContent !== s) cell.textContent = s; };
      const setCellHtml = (cell, html) => {
        if (cell.textContent === 'Stale' || cell._lastHtml !== html) {
          cell._lastHtml = html;
          cell.innerHTML = html;
        }
      };
      setCellText(cells[1], axis);
      const statusCell = cells[2];
      if (!data) setCellHtml(statusCell, '<span class="text-muted">Not sampled</span>');
      else if (data.valid) setCellHtml(statusCell, '<span class="text-success">Valid</span>');
      else setCellHtml(statusCell, '<span class="text-danger font-bold" aria-label="Missing or invalid feedback">Missing/Invalid</span>');
      setCellText(cells[3], target);
      setCellText(cells[4], pos);
      setCellHtml(cells[5], errStr);
      setCellHtml(cells[6], peakStr);
      setCellHtml(cells[7], errorSparkline(data?.error_history, limit));
      setCellText(cells[8], data?.velocity ?? '—');
      setCellText(cells[9], data?.load ?? '—');
    }
  }

  $('telemetry-limit').textContent = typeof limit === 'number'
    ? `Tracking limit: ${limit} counts (${countsToDegrees(limit)}°) sustained ${timeout ?? '—'} s stops the run` +
      (worst ? ` · worst peak: ID ${worst.id} at ${worst.peak} counts (${Math.round(100 * worst.peak / limit)}% of limit)` : '')
    : 'Tracking limit: not loaded';

  // Single freshness signal based on producer data. Mark stale readings with text as well as color.
  const feedbackAt = state.feedback_at || 0;
  const ageSec = hasFeedback ? Math.max(0, Date.now() / 1000 - feedbackAt) : null;
  const stale = hasFeedback && ageSec > 5;
  if (hasFeedback) {
    if (stale) {
      $('feedback-age').textContent = `Feedback: stale · ${ageSec.toFixed(1)} s old`;
      announceOnce('feedback-stale', 'Feedback is stale. Check robot connection.');
    } else {
      $('feedback-age').textContent = `Feedback: ${state.busy ? 'running' : 'snapshot'} · ${ageSec.toFixed(1)} s old`;
      announceOnce('feedback-fresh', 'Feedback is fresh.');
    }
  } else {
    $('feedback-age').textContent = 'Feedback: not sampled';
  }

  // Feed unified Gen 3 status to the simulation observer.
  window.SurgeSimulation?.observeStatus?.(state);
  if (typeof renderMotionDock === 'function') renderMotionDock();
}

let statusRequest = null;
let statusController = null;

async function poll(refresh = false) {
  if (refresh && statusRequest) await statusRequest;
  if (statusRequest) return statusRequest;
  if (document.hidden) return null;
  statusController = new AbortController();
  const signal = AbortSignal.any([statusController.signal, AbortSignal.timeout(1200)]);
  statusRequest = readStatus(signal, statusController.signal).finally(() => {
    statusRequest = null;
    statusController = null;
  });
  return statusRequest;
}

async function readStatus(signal, hiddenSignal) {
  try {
    const state = await api('status', undefined, 'GET', signal);
    if (signal.aborted && !hiddenSignal.aborted) throw new Error('Status request timed out');
    if (hiddenSignal.aborted || document.hidden) return null;
    if (typeof state?.status !== 'string') throw new Error('Invalid status response');
    render(state);
    return state;
  } catch (error) {
    if (hiddenSignal.aborted || document.hidden) return null;
    statusOnline = false;
    if (typeof clearLiveGait === 'function') clearLiveGait();
    setStatusText('status', 'Connection status unknown');
    setStatusText('hardware-workspace-status', 'Hardware status unknown');
    setStatusText('floating-stop-state', 'Status unknown');
    setStatusText('feedback-age', 'Feedback: stale');
    for (const row of $('telemetry-body').children) row.cells[2].textContent = 'Stale';
    for (const button of document.querySelectorAll('.job')) {
      if (button.id !== 'floating-stop-btn') button.disabled = true;
    }
    $('btn-start').disabled = true;
    $('btn-apply').disabled = true;
    showError(error);
    window.SurgeSimulation?.observeStatus?.(null);
    if (typeof renderMotionDock === 'function') renderMotionDock();
    return null;
  }
}

async function pollSystemStats() {
  try {
    const res = await fetch('/api/system_stats', { signal: AbortSignal.timeout(3000) });
    if (res.ok) {
      const data = await res.json();
      const cpuEl = $('sys-cpu');
      const ramEl = $('sys-ram');
      const tempEl = $('sys-temp');
      const formatPercent = v => (v === null || v === undefined || v === 'N/A' || !Number.isFinite(Number(v))) ? 'N/A' : `${Number(v).toFixed(1)}%`;
      if (cpuEl) cpuEl.textContent = formatPercent(data.cpu);
      if (ramEl) ramEl.textContent = formatPercent(data.ram);
      if (tempEl) {
        tempEl.textContent = formatUnit(data.temp, '°C');
        tempEl.closest('.stat-pill').hidden = !Number.isFinite(Number(data.temp));
      }
      window.SurgeBattery?.render(data.battery);
    } else {
      window.SurgeBattery?.render(null);
    }
  } catch (_) { window.SurgeBattery?.render(null); }
}

// Phone pad polling: stop when no paired consumer is listening.
async function pollPhonePad() {
  try {
    const res = await fetch('/api/phone/pad', { signal: AbortSignal.timeout(1500) });
    if (res.ok) {
      const data = await res.json();
      if (!data || !data.pad) return;
    }
  } catch (_) { /* phone pad not available; ignore */ }
}

let phoneTimer = null;
let phonePolling = false;

function startPhonePolling() {
  if (phonePolling) return;
  phonePolling = true;
  async function loop() {
    if (!phonePolling || document.hidden) return;
    await pollPhonePad();
    phoneTimer = setTimeout(loop, 1000);
  }
  void loop();
}

function stopPhonePolling() {
  phonePolling = false;
  if (phoneTimer) clearTimeout(phoneTimer);
}

// Bootstrap
(async () => {
  try {
    tabNavAnimated = initAnimatedBackground(document.querySelector('.tab-nav'), { trackActive: true });
    modeTogglesAnimated = initAnimatedBackground(document.querySelector('.mode-toggles'), { trackActive: true });
    await loadMap();
    await loadPorts();
    await loadPresets().catch(error => { $('preset-save-status').textContent = error.message; });
    await loadRuns();
    await loadSavedPosePresets();
    syncHashTab();
    updateSpeedDemand();
    if (tabNavAnimated) tabNavAnimated.sync();
    if (modeTogglesAnimated) modeTogglesAnimated.sync();
    window.SurgeGenerationTransition?.ready();
  } catch (err) {
    showError(err);
    window.SurgeGenerationTransition?.fail();
  }
})();

let statusTimer;
let statsTimer;
let statusLoopRunning = false;
let statsLoopRunning = false;
async function statusLoop() {
  if (document.hidden || statusLoopRunning) return;
  statusLoopRunning = true;
  const state = await poll();
  statusLoopRunning = false;
  if (!document.hidden) {
    const simulationActive = $('panel-simulation').classList.contains('active');
    statusTimer = setTimeout(statusLoop, state?.busy || simulationActive && state?.simulation_state === 'connected' ? 100 : 600);
  }
}

async function statsLoop() {
  if (document.hidden || statsLoopRunning) return;
  statsLoopRunning = true;
  await pollSystemStats();
  statsLoopRunning = false;
  if (!document.hidden) statsTimer = setTimeout(statsLoop, 2000);
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) {
    clearTimeout(statusTimer);
    clearTimeout(statsTimer);
    statusController?.abort();
    stopPhonePolling();
  } else {
    void statusLoop();
    void statsLoop();
    // Resume phone polling only if a paired consumer is present.
    if (window.SurgeGamepad?.hasPairedConsumer?.()) startPhonePolling();
  }
});
document.addEventListener('DOMContentLoaded', statusLoop, { once: true });
document.addEventListener('DOMContentLoaded', statsLoop, { once: true });
document.addEventListener('DOMContentLoaded', () => {
  // Start phone polling if a paired consumer is listening.
  if (window.SurgeGamepad?.hasPairedConsumer?.()) startPhonePolling();
});

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initMarqueeToggle);
} else {
  initMarqueeToggle();
}
