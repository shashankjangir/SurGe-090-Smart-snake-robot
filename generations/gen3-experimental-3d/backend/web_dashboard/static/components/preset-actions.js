'use strict';

// Create and delete gait presets from the Simulation and Hardware tabs. Both tabs and Runs share one pop-up.
(() => {
  const dialog = $('preset-dialog');
  if (!dialog) return;
  let submit = null, watch = 0;

  const say = text => { $('preset-dialog-status').textContent = text; };
  const describe = p => `Yaw ${p.yaw}° · Pitch ${p.pitch}° · ${p.frequency} Hz · Lag ${p.lag}° · Offset ${p.offset}° · Bias ${p.bias}°`;

  // The pop-up covers the dock, so Stop appears here whenever something is running, even if it started elsewhere.
  function showStop() { $('preset-dialog-stop').hidden = !window.latestGen3State?.busy; }
  dialog.addEventListener('close', () => clearInterval(watch));

  function open({title, text, button, danger, fields}, onSubmit) {
    $('preset-dialog-title').textContent = title;
    $('preset-dialog-text').textContent = text;
    $('preset-dialog-fields').hidden = !fields;
    $('preset-dialog-name').value = ''; $('preset-dialog-desc').value = '';
    const ok = $('preset-dialog-ok');
    ok.textContent = button;
    ok.classList.toggle('btn-danger', danger); ok.classList.toggle('btn-primary', !danger);
    say(''); submit = onSubmit;
    showStop(); clearInterval(watch); watch = setInterval(showStop, 250);
    dialog.showModal();
    (fields ? $('preset-dialog-name') : $('preset-dialog-cancel')).focus();
  }

  function confirmDelete(name, remove) {
    open({title: 'Delete preset?', text: `“${name}” will be removed from Simulation, Hardware and Runs. This cannot be undone.`,
      button: 'Delete', danger: true, fields: false}, () => { dialog.close(); remove(); });
  }

  function create(settings, afterSave) {
    let replacing = null;
    open({title: 'New preset', text: describe(settings), button: 'Save', danger: false, fields: true}, async () => {
      if (!statusOnline) { say('Dashboard offline; reconnect before saving.'); return; }
      const name = $('preset-dialog-name').value.trim();
      if (!name) { say('Enter a name.'); return; }
      const previous = presets.find(p => p.name === name) || null;
      if (previous?.training_candidate || Object.entries(window.SurgeSimulationPresets || {}).some(([key, p]) => !key.startsWith('api:') && p.name === name)) {
        say('A built-in or trained preset has this name. Choose another.'); return;
      }
      if (previous && replacing !== name) {
        replacing = name; say('A preset with this name exists. Press Save again to replace it.'); return;
      }
      let saved = false;
      await action(async () => {
        try {
          await Gen3Records.saveGaitPreset({name, description: $('preset-dialog-desc').value.trim(), ...settings}, previous);
          saved = true;
        } catch (error) { say(error.message); return; }
        await loadPresets();
      });
      if (!saved) { if (!$('preset-dialog-status').textContent) say('Busy; try again.'); return; }
      dialog.close();
      window.SurgeGen3Effects?.toast(`Saved ${name}.`);
      afterSave(name);
    });
  }

  $('preset-dialog-form').addEventListener('submit', event => { event.preventDefault(); submit?.(); });
  $('preset-dialog-cancel').addEventListener('click', () => dialog.close());
  $('preset-dialog-stop').addEventListener('click', () => { dialog.close(); void stopGen3Motion(); });

  function removeChosen(name, status) {
    const preset = presets.find(p => p.name === name);
    if (!name) { status.textContent = 'Choose a preset first.'; return; }
    if (!preset || preset.training_candidate) { status.textContent = 'Built-in and trained presets cannot be deleted. You can delete presets you saved.'; return; }
    status.textContent = '';
    confirmDelete(name, () => action(async () => {
      await Gen3Records.deleteGaitPreset(name);
      await loadPresets();
      status.textContent = `Deleted ${name}.`;
      window.SurgeGen3Effects?.toast(`Deleted ${name}.`);
    }));
  }

  // Simulation
  const simPicker = $('sim-3d-preset'), simStatus = $('sim-preset-manage-status');
  $('btn-sim-preset-new').addEventListener('click', () => {
    const {motion_preset, ...settings} = window.SurgeSimulation.draft();
    if (motion_preset) { simStatus.textContent = 'This trained waveform has no wave settings to copy. Choose another gait first.'; return; }
    simStatus.textContent = '';
    create({...settings, speed: Math.min(3000, window.getSimulationSpeed()), ramp: 2, duration: 30}, name => {
      simPicker.value = `api:${name}`;
      simPicker.dispatchEvent(new Event('change', {bubbles: true}));
      simStatus.textContent = `Saved ${name}.`;
    });
  });
  $('btn-sim-preset-delete').addEventListener('click', () => {
    const value = simPicker.value;
    removeChosen(value.startsWith('api:') ? value.slice(4) : window.SurgeSimulationPresets?.[value]?.name || '', simStatus);
  });

  // Hardware: saving and deleting change the list only; nothing moves
  const hwPicker = $('hardware-preset'), hwStatus = $('hardware-preset-manage-status');
  $('btn-hardware-preset-new').addEventListener('click', () => {
    if (draftMotionPreset) { hwStatus.textContent = 'This trained waveform has no wave settings to copy. Choose another gait first.'; return; }
    hwStatus.textContent = '';
    create(getDraftSettings(), name => {
      selectedPresetName = name; renderPresets();
      $('operate-preset').value = name; hwPicker.value = `operate-preset|${name}`;
      hwStatus.textContent = `Saved ${name}.`;
    });
  });
  $('btn-hardware-preset-delete').addEventListener('click', () => {
    const [list, name] = hwPicker.value.split(/\|(.*)/s);
    removeChosen(list === 'operate-preset' ? name : hwPicker.selectedOptions[0]?.value ? hwPicker.selectedOptions[0].text : '', hwStatus);
  });

  window.SurgePresetDialog = {confirmDelete, create};
})();
