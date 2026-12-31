'use strict';

let draftPitchRatio = 1;
let draftMotionPreset = null;

function calculateSpeedDemand() {
  const yawDeg = number('yaw');
  const pitchDeg = number('pitch');
  const biasDeg = number('bias');
  const freq = Math.abs(number('frequency'));
  const ramp = Math.max(0.5, number('ramp'));
  const yawRad = (yawDeg * Math.PI) / 180;
  const pitchRad = (pitchDeg * Math.PI) / 180;
  const biasRad = (biasDeg * Math.PI) / 180;
  const pitchRatio = appliedSettings?.pitch_freq_ratio ?? draftPitchRatio;
  const rampTerm = Math.PI / (2 * ramp);
  if (draftMotionPreset) {
    const pairRate = freq * ((currentConfig?.joints?.length || 12) / 2);
    return COUNTS_PER_RADIAN * (Math.PI / 2) * Math.max(
      yawRad * (2 * pairRate + 1 / ramp), pitchRad * (3 * pairRate + 1 / ramp)
    );
  }
  const yawDemand = 2 * Math.PI * freq * yawRad + rampTerm * (yawRad + Math.abs(biasRad));
  const pitchDemand = 2 * Math.PI * freq * pitchRatio * pitchRad + rampTerm * pitchRad;
  return COUNTS_PER_RADIAN * Math.max(yawDemand, pitchDemand);
}

function hardwareSpeedCeiling() {
  return hardwareExecution() === 'hardware' ? currentConfig?.speed ?? 3000 : 3000;
}

function updateSpeedDemand() {
  const demand = calculateSpeedDemand();
  const ceiling = hardwareSpeedCeiling();
  $('speed').max = ceiling;
  const speedLimit = Math.min(number('speed'), ceiling);
  const degPerSec = (speedLimit * 360) / 4096;
  $('speed-deg-equiv').textContent = `~${degPerSec.toFixed(1)} °/s`;
  const ratioReadout = $('hardware-pitch-ratio');
  if (ratioReadout) {
    const liveRatio = appliedSettings?.pitch_freq_ratio;
    const label = `Pitch frequency ratio: ${draftPitchRatio}×` + (liveRatio != null && liveRatio !== draftPitchRatio ? ` · active: ${liveRatio}×` : '');
    if (ratioReadout.textContent !== label) ratioReadout.textContent = label;
  }

  const el = $('demand-readout');
  const exceeds = demand > speedLimit;
  if ($('demand-value') && typeof updateRollingNumber === 'function') {
    updateRollingNumber($('demand-value'), demand, { precision: 1 });
  }
  const badge = $('demand-limit-badge');
  if (badge) {
    badge.className = `badge ${exceeds ? 'badge-danger' : 'badge-success'}`;
    badge.textContent = 'EXCEEDS LIMIT';
    badge.hidden = !exceeds;
  }
  const fixBtn = $('btn-apply-demand-limit');
  if (fixBtn) {
    fixBtn.hidden = !exceeds;
    const needed = Math.ceil(demand);
    fixBtn.textContent = needed <= ceiling
      ? `Set speed ${needed} & proceed`
      : `Set max speed ${ceiling}`;
  }
  if (el) {
    el.innerHTML = exceeds
      ? '<span class="text-danger">Exceeds run speed limit. Lower amplitude or raise speed.</span>'
      : '<span class="text-success">Within hardware speed envelope</span>';
  }

  checkDraftDifferences();
}

['yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'speed', 'ramp'].forEach(id => {
  $(id).addEventListener('input', updateSpeedDemand);
});
['yaw', 'pitch', 'bias', 'frequency', 'lag', 'offset', 'speed', 'direction'].forEach(id => {
  $(id).addEventListener('change', event => {
    const state = window.latestGen3State;
    if (state?.execution !== 'hardware' && state?.execution !== 'preview') return;
    if (!event.target.checkValidity()) return;
    const draft = getDraftSettings();
    queueLiveGait(state, Object.fromEntries(LIVE_GAIT_FIELDS.map(key => [key, draft[key]])));
  });
});
$('direction').addEventListener('change', updateSpeedDemand);
$('hardware-dry-run')?.addEventListener('change', updateSpeedDemand);

$('btn-apply-demand-limit')?.addEventListener('click', () => {
  const demand = calculateSpeedDemand();
  const ceiling = hardwareSpeedCeiling();
  const needed = Math.min(ceiling, Math.max(1, Math.ceil(demand)));
  $('speed').value = String(needed);
  updateSpeedDemand();
  if (demand > ceiling) {
    showError(new Error(`Demand ${demand.toFixed(1)} counts/s exceeds the ${ceiling} counts/s limit. Lower amplitude or frequency, or increase ramp.`));
  } else {
    showError(null);
    const applyBtn = $('btn-apply');
    if (applyBtn && !applyBtn.disabled) applyBtn.click();
  }
});

// Gait mode selector buttons
$('btn-mode-yaw').onclick = () => {
  $('pitch').value = 0;
  $('btn-mode-yaw').classList.add('active');
  $('btn-mode-pitch').classList.remove('active');
  $('btn-mode-combined').classList.remove('active');
  if (modeTogglesAnimated) modeTogglesAnimated.sync();
  updateSpeedDemand();
};
$('btn-mode-pitch').onclick = () => {
  $('yaw').value = 0;
  $('bias').value = 0;
  $('btn-mode-pitch').classList.add('active');
  $('btn-mode-yaw').classList.remove('active');
  $('btn-mode-combined').classList.remove('active');
  if (modeTogglesAnimated) modeTogglesAnimated.sync();
  updateSpeedDemand();
};
$('btn-mode-combined').onclick = () => {
  if (number('yaw') === 0) $('yaw').value = 5;
  if (number('pitch') === 0) $('pitch').value = 5;
  $('btn-mode-combined').classList.add('active');
  $('btn-mode-yaw').classList.remove('active');
  $('btn-mode-pitch').classList.remove('active');
  if (modeTogglesAnimated) modeTogglesAnimated.sync();
  updateSpeedDemand();
};

function getDraftSettings() {
  const dir = Number($('direction').value);
  return {
    yaw: number('yaw'),
    pitch: number('pitch'),
    bias: number('bias'),
    frequency: number('frequency') * dir,
    pitch_freq_ratio: draftPitchRatio,
    lag: number('lag'),
    offset: number('offset'),
    speed: number('speed'),
    ramp: number('ramp')
  };
}

const LIVE_GAIT_FIELDS = ['yaw', 'pitch', 'bias', 'frequency', 'pitch_freq_ratio', 'lag', 'offset', 'speed'];

function requestGaitTransition(state, settings) {
  if (!state?.busy || !state.run_id || !state.active_settings) throw Error('No active gait to update.');
  return api('apply', {
    settings,
    expected_revision: state.settings_revision,
    run_id: state.run_id,
    request_id: gen3RequestId()
  });
}

let queuedGait;
let sendingGait = false;
let liveRevision = 0;
let revisionRun;

function clearLiveGait() {
  queuedGait = null;
}

function queueLiveGait(state, settings) {
  if (!state?.busy || !state.active_settings || state.active_settings.motion_preset || !statusOnline) return;
  queuedGait = { run: state.run_id, settings };
  void flushLiveGait(state);
}

async function flushLiveGait(state) {
  if (queuedGait && (!state.busy || state.run_id !== queuedGait.run)) queuedGait = null;
  if (!queuedGait || sendingGait || state.transition_state === 'transitioning' ||
      (state.run_id === revisionRun && state.settings_revision < liveRevision)) return;
  const { settings } = queuedGait;
  queuedGait = null;
  sendingGait = true;
  try {
    const result = await requestGaitTransition(state, settings);
    revisionRun = state.run_id;
    liveRevision = result.revision;
  } catch (error) {
    showError(error);
  } finally {
    sendingGait = false;
  }
}

function checkDraftDifferences() {
  if (!appliedSettings || !currentRunId || appliedSettings.motion_preset) {
    $('btn-apply').disabled = true;
    $('btn-apply').textContent = 'Apply Live Tuning (0 changes)';
    return;
  }
  const draft = getDraftSettings();
  let diffCount = 0;
  LIVE_GAIT_FIELDS.forEach(k => {
    let appVal = appliedSettings[k];
    if (Math.abs(Number(draft[k]) - Number(appVal)) > 0.001) {
      diffCount++;
    }
  });

  const btn = $('btn-apply');
  if (btn) {
    btn.disabled = !statusOnline || diffCount === 0 || pendingAction;
    btn.textContent = `Apply Live Tuning (${diffCount} changes)`;
  }
}


// Factor Metadata and Clear Safety Warnings
const PARAMETER_METADATA = {
  speed: {
    label: 'Run Speed of Counts',
    unit: 'counts/s',
    warning: 'Alters maximum joint servo angular velocity in encoder counts/sec. Increasing speed causes faster, more aggressive joint motion, higher kinetic inertia, higher instantaneous current draw from the power rail/LiPo battery, and increased mechanical stress on 3D-printed linkages. Decreasing speed slows motion and reduces peak demand.'
  },
  'cal-speed': {
    label: 'Default Map Speed of Counts',
    unit: 'counts/s',
    warning: 'Alters the baseline speed of counts used across all default motion runs, alignment cycles, and tests. Increasing this changes the nominal operating speed for all servos on this robot.'
  },
  yaw: {
    label: 'Yaw Amplitude',
    unit: '°',
    warning: 'Alters horizontal bending amplitude across odd/even joints. Larger angles produce tighter body curves and greater lateral ground shear, but increase mechanical stress, collision risk, and proximity to joint limits.'
  },
  pitch: {
    label: 'Pitch Amplitude',
    unit: '°',
    warning: 'Alters vertical undulation amplitude. Higher pitch lifts body segments higher, altering ground contact points, weight distribution, friction dynamics, and normal forces.'
  },
  bias: {
    label: 'Yaw Steering Bias',
    unit: '°',
    warning: 'Injects a constant angular offset into yaw joints, causing the snake robot to continuously turn or steer along a curved trajectory rather than traveling straight.'
  },
  frequency: {
    label: 'Wave Frequency',
    unit: 'Hz',
    warning: 'Alters wave cycles per second. Higher frequency drives faster undulations and drastically increases required joint velocity; verify that peak demand does not exceed the hardware speed envelope.'
  },
  lag: {
    label: 'Inter-segment Phase Lag',
    unit: '°',
    warning: 'Alters spatial wavelength spacing between consecutive joints along the body. Directly changes serpentine wave geometry, number of waves on the body, and propulsion efficiency.'
  },
  offset: {
    label: 'Pitch-to-Yaw Wave Offset',
    unit: '°',
    warning: 'Alters 3D phase relationship between pitch and yaw waves (90° produces helical sidewinding or rolling; 0° produces planar lateral undulation).'
  },
  direction: {
    label: 'Wave Direction',
    unit: '',
    warning: 'Reverses wave propagation direction, switching locomotion between forward (+1) and reverse (-1).'
  },
  ramp: {
    label: 'Envelope Ramp Duration',
    unit: 's',
    warning: 'Changes smooth cosine acceleration/deceleration time between straight neutral and full wave amplitude.'
  },
  duration: {
    label: 'Run Duration',
    unit: 's',
    warning: 'Sets total bounded runtime before automatic deceleration and torque release.'
  },
  'tracking-error': {
    label: 'Tracking Error Threshold',
    unit: 'counts',
    warning: 'Alters the encoder deviation threshold. If a motor lags its target by more than this count tolerance, an emergency tracking stop will trigger.'
  },
  'tracking-timeout': {
    label: 'Tracking Timeout',
    unit: 's',
    warning: 'Alters how long a joint position lag may persist before the safety watchdog cuts motor torque.'
  },
  calibrated: {
    label: 'Calibrated Flag',
    unit: '',
    warning: 'Marks the robot calibration state. Unchecking indicates unverified mechanical configuration; checking declares verified joint centering and limits.'
  }
};

let parameterConfirmationPending = false;
function confirmParameterChanges(changes, actionTitle = 'Confirm Factor Update') {
  return new Promise((resolve) => {
    if (!changes || changes.length === 0) {
      resolve(true);
      return;
    }

    const modal = $('factor-confirm-modal');
    const titleEl = $('factor-confirm-title');
    const listEl = $('factor-confirm-list');
    const btnProceed = $('factor-confirm-proceed');
    const btnCancel = $('factor-confirm-cancel');
    const btnClose = $('factor-confirm-close');

    if (!modal || !listEl) {
      const summary = changes.map(c => `${c.label || c.key}: ${c.oldVal} -> ${c.newVal}\nWARNING: ${c.warning || ''}`).join('\n\n');
      const ok = window.confirm(`${actionTitle}\n\n${summary}\n\nProceed with update?`);
      resolve(ok);
      return;
    }

    if (parameterConfirmationPending) { resolve(false); return; }
    titleEl.textContent = actionTitle;
    listEl.replaceChildren();

    // Compact review: one row per change (from → to) and a single combined warning line.
    const table = document.createElement('table');
    table.className = 'factor-confirm-table';
    table.innerHTML = '<thead><tr><th scope="col">Setting</th><th scope="col">From</th><th scope="col">To</th></tr></thead>';
    const body = document.createElement('tbody');
    changes.forEach(c => {
      const unit = c.unit ? ` ${c.unit}` : '';
      const row = document.createElement('tr');
      if (c.warning) row.title = c.warning;
      row.innerHTML = `<th scope="row">${escapeHTML(c.label || c.key)}</th><td>${escapeHTML(String(c.oldVal))}${unit}</td><td><strong>${escapeHTML(String(c.newVal))}${unit}</strong></td>`;
      body.appendChild(row);
    });
    table.appendChild(body);
    const warning = document.createElement('p');
    warning.className = 'factor-confirm-warning';
    warning.id = 'factor-confirm-warning';
    const motorDynamics = changes.some(c => c.key === 'speed' || c.key === 'cal-speed');
    warning.textContent = (motorDynamics ? 'Speed changes motor dynamics. ' : '') +
      'Check clearance, cable slack and a clear workspace before confirming.';
    listEl.append(table, warning);

    modal.showModal();
    parameterConfirmationPending = true;
    modal.returnValue = '';
    const btnStop = $('factor-confirm-stop');
    btnStop.onclick = () => {
      modal.close();
      void stopGen3Motion();
    };
    btnProceed.onclick = () => modal.close('confirm');
    btnCancel.onclick = btnClose.onclick = () => modal.close();
    modal.onkeydown = event => {
      if (event.key !== 'Tab') return;
      const edge = event.shiftKey ? btnClose : btnProceed;
      if (document.activeElement !== edge) return;
      event.preventDefault();
      (event.shiftKey ? btnProceed : btnClose).focus();
    };
    modal.addEventListener('close', () => {
      parameterConfirmationPending = false;
      modal.onkeydown = null;
      btnProceed.onclick = btnCancel.onclick = btnClose.onclick = btnStop.onclick = null;
      resolve(modal.returnValue === 'confirm');
    }, { once: true });
  });
}
window.confirmParameterChanges = confirmParameterChanges;
window.PARAMETER_METADATA = PARAMETER_METADATA;

// Live apply button click with confirmation & parameter warnings
const btnApply = $('btn-apply');
if (btnApply) {
  btnApply.onclick = () => {
  const draft = getDraftSettings();
  const changes = [];
  LIVE_GAIT_FIELDS.forEach(k => {
    let appVal = appliedSettings ? appliedSettings[k] : undefined;
    if (appVal !== undefined && Math.abs(Number(draft[k]) - Number(appVal)) > 0.001) {
      const meta = PARAMETER_METADATA[k] || { label: k, unit: '', warning: '' };
      changes.push({
        key: k,
        label: meta.label,
        unit: meta.unit,
        oldVal: appVal,
        newVal: draft[k],
        warning: meta.warning
      });
    }
  });

  if (changes.length === 0) return;

  action(async () => {
    const confirmed = await confirmParameterChanges(changes, 'Confirm Live Parameter Update');
    if (!confirmed) return;

    const state = await api('status', undefined, 'GET');
    if (state.execution === 'simulation') throw Error('Use the Simulation workspace for simulation settings.');
    if (state.run_id !== currentRunId) throw Error('The active run changed. Select the settings again.');
    const settings = Object.fromEntries(LIVE_GAIT_FIELDS.map(key => [key, draft[key]]));
    const res = await requestGaitTransition(state, settings);
    $('pending-readout').textContent = `Pending: Revision ${res.revision} transitioning (${res.transition_duration}s)…`;
    $('pending-readout').hidden = false;
  });
  };
}
