'use strict';

// Start Gait Form with confirmation on custom factors
const gaitForm = $('gait-form');
if (gaitForm) {
  gaitForm.onsubmit = e => {
  e.preventDefault();
  action(async () => {
    const execution = hardwareExecution();
    const draft = getDraftSettings();
    const changes = [];
    if (draft.speed !== 100) {
      changes.push({
        key: 'speed',
        label: PARAMETER_METADATA.speed.label,
        unit: PARAMETER_METADATA.speed.unit,
        oldVal: 100,
        newVal: draft.speed,
        warning: PARAMETER_METADATA.speed.warning
      });
    }
    if (draft.yaw !== 5) {
      changes.push({
        key: 'yaw',
        label: PARAMETER_METADATA.yaw.label,
        unit: PARAMETER_METADATA.yaw.unit,
        oldVal: 5,
        newVal: draft.yaw,
        warning: PARAMETER_METADATA.yaw.warning
      });
    }
    if (draft.pitch !== 5) {
      changes.push({
        key: 'pitch',
        label: PARAMETER_METADATA.pitch.label,
        unit: PARAMETER_METADATA.pitch.unit,
        oldVal: 5,
        newVal: draft.pitch,
        warning: PARAMETER_METADATA.pitch.warning
      });
    }

    const joints = readJointOverrides();
    const customJoints = Object.keys(joints);
    if (customJoints.length) {
      changes.push({
        key: 'joints',
        label: 'Per-joint gait settings',
        unit: '',
        oldVal: 'shared',
        newVal: `custom on ${customJoints.join(', ')}`,
        warning: 'Disabled joints hold at zero; gain, phase shift and bias change only the listed joints.'
      });
    }

    if (changes.length > 0) {
      const confirmed = await confirmParameterChanges(changes, 'Confirm Motion Trial Parameters');
      if (!confirmed) return;
    }

        await api('start', {
      request_id: gen3RequestId(),
      mode: 'gait',
      execution,
      port: $('port').value,
      ...draft,
      ...(draftMotionPreset ? {motion_preset: draftMotionPreset} : {}),
      ...(customJoints.length ? {joints} : {}),
    });
  });
  };
}

function motionDockStartButton() {
  const state = window.latestGen3State;
  if (!statusOnline || !state || state.busy || state.firmware?.is_busy || pendingAction ||
      parameterConfirmationPending || window.SurgeMLTraining?.isRunning()) return null;
  const simulation = $('tab-simulation').getAttribute('aria-selected') === 'true';
  const hardware = $('tab-operate').getAttribute('aria-selected') === 'true';
  const start = simulation ? $('btn-gen3-sim-start') : hardware ? $('btn-start') : null;
  return start && !start.disabled ? start : null;
}

function renderMotionDock() {
  const dock = $('floating-stop-btn');
  const start = motionDockStartButton();
  const label = start?.id === 'btn-gen3-sim-start' ? 'Start simulation'
    : start ? 'Start trial' : 'STOP / torque off';
  dock.classList.toggle('motion-dock-start', Boolean(start));
  if ($('floating-motion-label').textContent !== label) $('floating-motion-label').textContent = label;
  dock.title = start ? start.textContent : 'Emergency STOP / Torque Off';
}

async function stopGen3Motion() {
  try {
    await api('stop', {});
    await poll(true);
  } catch (err) {
    $('floating-stop-state').textContent = 'Stop unconfirmed';
    showError(err);
  }
}

$('floating-stop-btn').onclick = () => {
  const start = motionDockStartButton();
  if ($('floating-stop-btn').classList.contains('motion-dock-start') && start) start.click();
  else void stopGen3Motion();
};

let simulationPausePending = false;
document.addEventListener('keydown', async event => {
  if (event.key !== ' ' || event.defaultPrevented || event.isComposing ||
      event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const target = event.target;
  if (target.closest(
    'input, textarea, select, [contenteditable], [role="textbox"], [role="slider"], dialog[open]'
  )) return;
  const state = window.latestGen3State;
  if (!statusOnline || !state) return;
  if (state.busy && state.execution !== 'simulation') return;
  if (!state.busy && ($('tab-simulation').getAttribute('aria-selected') !== 'true' || document.fullscreenElement)) return;
  event.preventDefault();
  if (event.repeat || simulationPausePending) return;
  if (!state.busy) {
    const start = $('btn-gen3-sim-start');
    if (!start.disabled) start.click();
    return;
  }
  if (!['motion', 'settle'].includes(state.stage) || state.controller || state.status.startsWith('Stop requested')) return;
  simulationPausePending = true;
  try {
    await api('simulation/pause', {run_id: state.run_id, paused: !state.simulation_paused});
    await poll(true);
  } catch (error) {
    showError(error);
  } finally {
    simulationPausePending = false;
  }
});
