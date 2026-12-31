'use strict';

window.SurgeGamepad.mount($('hardware-controller'), {
  accepts: state => state.execution !== 'simulation',
  visible: () => $('tab-operate').getAttribute('aria-selected') === 'true',
  start: async (controller, freshInput) => {
    if (!statusOnline || pendingAction) throw Error('Connection required');
    if (draftMotionPreset) throw Error('Use Start for the trained snake caterpillar gait.');
    if (Object.keys(readJointOverrides()).length) throw Error('Reset per-joint overrides before controller mode');
    const execution = hardwareExecution();
    const draft = getDraftSettings();
    if (execution === 'hardware' && !(await confirmParameterChanges([{
      key: 'controller', label: 'Hold-to-run controller', oldVal: 'Stopped', newVal: controller.inspection ? 'Head inspection' : 'Live gait', unit: '',
      warning: `Hold LB throughout motion. Speed limit ${draft.speed} counts/s. Runs until release, B, or Stop. Verify clearance and all twelve servo replies.`
    }], 'Confirm Controller Motion'))) throw Error('Start cancelled');
    const input = freshInput();
    return api('start', {request_id: gen3RequestId(), mode: 'gait', execution,
      port: $('port').value, ...draft, controller, input});
  }
});

window.SurgeGamepad.mount($('simulation-controller'), {
  accepts: state => state.execution === 'simulation',
  visible: () => $('tab-simulation').getAttribute('aria-selected') === 'true',
  start: async (controller, freshInput) => {
    const {simulation_path, ...payload} = window.SurgeSimulation.startPayload();
    if (payload.motion_preset) throw Error('Use Start simulation for the trained snake caterpillar gait.');
    if (controller.assist === 'route' && !controller.path) controller.path = simulation_path;
    const steering = window.SurgeSimulation.steering();
    if (steering) controller.steering = steering;
    // Hold-to-run already bounds a controller run; run until release, B, or Stop.
    return api('start', {...payload, controller, input: freshInput()});
  }
});
