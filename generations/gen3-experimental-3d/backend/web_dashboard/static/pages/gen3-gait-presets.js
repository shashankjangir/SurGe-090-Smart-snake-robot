'use strict';

let presets = [];
let selectedPresetName = null;

// Presets Management
async function loadPresets() {
  const select = $('operate-preset');
  select.disabled = true;
  select.setAttribute('aria-busy', 'true');
  try {
    const data = await Gen3Records.loadGaitPresets();
    presets = data.presets || [];
    renderPresets();
  } finally {
    select.disabled = false;
    select.setAttribute('aria-busy', 'false');
  }
}

function matchesPresetSearch(preset, query) {
  const text = `${preset.name} ${preset.description || ''}`.toLowerCase().replaceAll('_', ' ');
  return query.toLowerCase().replaceAll('_', ' ').trim().split(/\s+/).every(word => text.includes(word));
}

function renderHardwarePresetOptions() {
  const select = $('operate-preset');
  const previous = select.value;
  const query = $('hardware-preset-search')?.value || '';
  const matches = presets.filter(p => !p.simulation_only && matchesPresetSearch(p, query));
  const placeholder = matches.length ? 'Choose a preset for the draft'
    : query.trim() ? 'No matching presets' : 'No Hardware presets yet';
  select.replaceChildren(new Option(placeholder, ''));
  for (const preset of matches) {
    select.add(new Option(preset.name, preset.name));
  }
  if (Array.from(select.options).some(option => option.value === previous && !option.disabled)) select.value = previous;
}

function filterRunsPresets() {
  const list = $('presets-list');
  const query = $('runs-preset-search')?.value || '';
  const cards = list.querySelectorAll(':scope > .preset-card');
  cards.forEach((card, index) => { card.hidden = !matchesPresetSearch(presets[index], query); });
  $('presets-no-results').hidden = !query.trim() || Array.from(cards).some(card => !card.hidden);
  list.scrollTop = 0;
  sizePresetList();
}

function renderPresets() {
  const list = $('presets-list');
  list.replaceChildren();
  renderHardwarePresetOptions();
  if (!presets.some(p => p.name === selectedPresetName)) selectedPresetName = null;

  presets.forEach(p => {
    const card = document.createElement('div');
    card.className = 'preset-card compact-preset-card';
    card.innerHTML = `
      <label class="preset-choice">
        <input type="radio" name="gait-preset-choice">
        <span class="preset-choice-content">
          <strong class="preset-name">${escapeHTML(p.name)}</strong>
          <span class="preset-specs-compact">Yaw ${escapeHTML(p.yaw)}° · Pitch ${escapeHTML(p.pitch)}° · ${escapeHTML(p.frequency)} Hz · ${escapeHTML(p.speed)} cnt/s</span>
          <span class="preset-description">${p.simulation_only ? 'Simulation only. ' : ''}${escapeHTML(p.description || '')}</span>
        </span>
      </label>
      <div class="preset-actions">
        <button class="btn-sm btn-danger btn-del" type="button">Delete</button>
      </div>
    `;
    const radio = card.querySelector('input');
    radio.value = p.name;
    radio.checked = p.name === selectedPresetName;
    radio.onchange = () => {
      selectedPresetName = p.name;
      updatePresetSelection();
    };
    card.querySelector('.btn-del').setAttribute('aria-label', `Delete preset ${p.name}`);
    card.querySelector('.btn-del').disabled = Boolean(p.training_candidate);
    card.querySelector('.btn-del').hidden = Boolean(p.training_candidate);
    const remove = () => action(async () => {
      await Gen3Records.deleteGaitPreset(p.name);
      window.SurgeGen3Effects?.toast(`Deleted ${p.name}.`);
      await window.SurgeGen3Effects?.collapse(card);
      await loadPresets();
    });
    card.querySelector('.btn-del').onclick = () => window.SurgePresetDialog.confirmDelete(p.name, remove);
    list.append(card);
  });
  initAnimatedBackground(list, { itemSelector: '.preset-card', enableHover: true });
  wireRunsSimulationGaitControls();
  updatePresetSelection();
  filterRunsPresets();
  window.SurgeSimulation?.syncPresets?.(presets);
}

// Show three presets at a time; the rest scroll inside the list instead of lengthening the page.
const PRESETS_VISIBLE = 3;
function sizePresetList() {
  const list = $('presets-list');
  if (!list) return;
  const cards = [...list.querySelectorAll(':scope > .preset-card:not([hidden])')];
  const scrolls = cards.length > PRESETS_VISIBLE;
  list.classList.toggle('is-scroll-list', scrolls);
  if (!scrolls) { list.style.maxHeight = ''; updatePresetListEnds(); return; }
  const last = cards[PRESETS_VISIBLE - 1];
  if (!last.offsetHeight) return; // Runs tab hidden; the observer below sizes it when shown.
  const top = cards[0].getBoundingClientRect().top;
  list.style.maxHeight = `${Math.ceil(last.getBoundingClientRect().bottom - top)}px`;
  updatePresetListEnds();
}
// Fade the bottom edge while more presets sit below, and the top edge once scrolled.
function updatePresetListEnds() {
  const list = $('presets-list');
  if (!list) return;
  list.classList.toggle('has-more-below', list.scrollTop + list.clientHeight < list.scrollHeight - 2);
  list.classList.toggle('has-more-above', list.scrollTop > 2);
}
document.addEventListener('DOMContentLoaded', () => {
  const hardwareSearch = $('hardware-preset-search');
  hardwareSearch?.addEventListener('input', renderHardwarePresetOptions);
  hardwareSearch?.addEventListener('keydown', event => {
    if (event.key === 'Enter') event.preventDefault();
  });
  $('runs-preset-search')?.addEventListener('input', filterRunsPresets);
  for (const search of document.querySelectorAll('[data-preset-search]')) {
    const select = $(search.dataset.presetSearch);
    if (!select) continue;
    search.setAttribute('aria-controls', select.id);
    const status = document.createElement('span');
    status.setAttribute('role', 'status');
    status.className = 'text-muted';
    status.hidden = true;
    status.textContent = 'No matching presets.';
    search.after(status);
    const filter = () => {
      let hasMatch = false;
      for (const option of select.options) {
        if (option.value === 'toggle-ignore') continue;
        if (!option.value) continue;
        option.hidden = !matchesPresetSearch({name: option.textContent}, search.value);
        hasMatch ||= !option.hidden;
      }
      status.hidden = !search.value.trim() || hasMatch;
    };
    search.addEventListener('input', filter);
    search.addEventListener('keydown', event => {
      if (event.key === 'Enter') event.preventDefault();
    });
    new MutationObserver(filter).observe(select, {childList: true});
    filter();
  }
  const list = $('presets-list');
  if (!list) return;
  list.addEventListener('scroll', updatePresetListEnds, { passive: true });
  if ('ResizeObserver' in window) new ResizeObserver(() => sizePresetList()).observe(list.parentElement);
});

function wireRunsSimulationGaitControls() {
  const runsYaw = $('runs-sim-yaw');
  const runsPitch = $('runs-sim-pitch');
  const runsFreq = $('runs-sim-freq');
  const runsLag = $('runs-sim-lag');
  const simYaw = $('sim-param-yaw-amp');
  const simPitch = $('sim-param-pitch-amp');
  const simFreq = $('sim-param-freq');
  const simLag = $('sim-param-lag');

  if (runsYaw && simYaw && !runsYaw._wired) {
    runsYaw._wired = true;
    const syncFromSim = () => {
      runsYaw.value = simYaw.value;
      if (runsPitch && simPitch) runsPitch.value = simPitch.value;
      if (runsFreq && simFreq) runsFreq.value = simFreq.value;
      if (runsLag && simLag) runsLag.value = simLag.value;
    };
    simYaw.addEventListener('input', syncFromSim);
    if (simPitch) simPitch.addEventListener('input', syncFromSim);
    if (simFreq) simFreq.addEventListener('input', syncFromSim);
    if (simLag) simLag.addEventListener('input', syncFromSim);
    syncFromSim();

    $('btn-runs-apply-sim')?.addEventListener('click', () => {
      simYaw.value = runsYaw.value;
      if (simPitch && runsPitch) simPitch.value = runsPitch.value;
      if (simFreq && runsFreq) simFreq.value = runsFreq.value;
      if (simLag && runsLag) simLag.value = runsLag.value;
      $('btn-sim-apply-physics')?.click();
      const pill = $('runs-sim-applied-pill');
      if (pill) {
        pill.style.display = 'block';
        setTimeout(() => { pill.style.display = 'none'; }, 2000);
      }
    });

    $('btn-runs-reset-sim')?.addEventListener('click', () => {
      $('btn-sim-reset-physics')?.click();
      syncFromSim();
    });
  }
}

function updatePresetSelection() {
  const selected = presets.find(p => p.name === selectedPresetName);
  $('load-selected-preset').disabled = !selected || Boolean(selected.simulation_only);
  $('load-preset-simulation').disabled = !selected;
  $('preset-selection-status').textContent = selected
    ? selected.simulation_only ? `${selected.name} is available in Simulation.` : `${selected.name} selected. Choose a workspace to load the draft.`
    : presets.length ? 'Select a preset to compare its settings.' : 'No saved presets. Save the current draft to create one.';
}

const loadPresetBtn = $('load-selected-preset');
if (loadPresetBtn) {
  loadPresetBtn.onclick = () => {
    const selected = presets.find(p => p.name === selectedPresetName);
    if (selected) loadPresetToDraft(selected);
  };
}

function loadPresetToDraft(p) {
  if (p.simulation_only) return;
  draftMotionPreset = p.motion_preset ?? null;
  const trainedNote = $('hardware-trained-preset-note');
  if (trainedNote) trainedNote.hidden = !draftMotionPreset;
  draftPitchRatio = p.pitch_freq_ratio ?? 1;
  selectedPresetName = presets.some(saved => saved.name === p.name) ? p.name : null;
  document.querySelectorAll('input[name="gait-preset-choice"]').forEach(radio => {
    radio.checked = radio.value === p.name;
  });
  $('operate-preset').value = selectedPresetName || '';
  if ($('hardware-preset')) $('hardware-preset').value = selectedPresetName ? `operate-preset|${selectedPresetName}` : '';
  updatePresetSelection();
  if (p.yaw !== undefined) $('yaw').value = p.yaw;
  if (p.pitch !== undefined) $('pitch').value = p.pitch;
  if (p.bias !== undefined) $('bias').value = p.bias;
  if (p.frequency !== undefined) {
    $('frequency').value = Math.abs(p.frequency);
    $('direction').value = p.frequency < 0 ? '-1' : '1';
  }
  if (p.lag !== undefined) $('lag').value = p.lag;
  if (p.offset !== undefined) $('offset').value = p.offset;
  if (p.speed !== undefined) $('speed').value = p.speed;
  if (p.ramp !== undefined) $('ramp').value = p.ramp;
  if (p.duration !== undefined && $('duration')) $('duration').value = p.duration;

  if (p.yaw > 0 && p.pitch === 0) $('btn-mode-yaw').click();
  else if (p.pitch > 0 && p.yaw === 0) $('btn-mode-pitch').click();
  else $('btn-mode-combined').click();

  updateSpeedDemand();
  document.getElementById('tab-operate').click();
  $('yaw').focus({ preventScroll: true });
}

function selectHardwarePreset(preset) {
  loadPresetToDraft(preset);
  const state = window.latestGen3State;
  if (preset.motion_preset || state?.active_settings?.motion_preset) return;
  if (!state?.busy || !['hardware', 'preview'].includes(state.execution)) return;
  const draft = getDraftSettings();
  const settings = Object.fromEntries(LIVE_GAIT_FIELDS.filter(key => key !== 'speed').map(key => [key, draft[key]]));
  void action(() => requestGaitTransition(state, settings));
}

$('operate-preset').onchange = () => {
  const p = presets.find(x => !x.simulation_only && x.name === $('operate-preset').value);
  if (!p) return;
  selectHardwarePreset(p);
};

const savePresetForm = $('save-preset-form');
if (savePresetForm) {
  savePresetForm.onsubmit = e => {
    e.preventDefault();
    $('preset-save-status').textContent = '';
    if (!statusOnline) { $('preset-save-status').textContent = 'Dashboard offline; reconnect before saving.'; return; }
    if (draftMotionPreset && $('save-preset-pattern').value === 'custom') {
      $('preset-save-status').textContent = 'The trained gait is already saved. Select a different gait for a custom preset.';
      return;
    }
    action(async () => {
      const draft = getDraftSettings();
      const pattern = $('save-preset-pattern').value;
      const selected = window.SurgeSimulationPresets?.[pattern];
      if (pattern !== 'custom') {
        if (!selected) throw new Error('Gait patterns are unavailable; reload this page');
        Object.assign(draft, {yaw: selected.yaw, pitch: selected.pitch, bias: selected.bias,
          frequency: selected.freq, lag: selected.lag, offset: selected.offset, pitch_freq_ratio: selected.pitchFreqRatio ?? 1});
      }
      const newPreset = {
        name: $('preset-name').value.trim(),
        description: $('preset-desc').value.trim(),
        ...draft
      };
      const previous = presets.find(p => p.name === newPreset.name) || null;
      if (previous && !window.confirm(`Replace the saved preset “${newPreset.name}”?`)) return;
      try {
        await Gen3Records.saveGaitPreset(newPreset, previous);
      } catch (error) {
        $('preset-save-status').textContent = error.message;
        throw error;
      }
      $('preset-name').value = '';
      $('preset-desc').value = '';
      $('preset-save-status').textContent = `Saved ${newPreset.name}.`;
      window.SurgeGen3Effects?.toast(`Saved ${newPreset.name}.`);
      await loadPresets();
    });
  };
}

function copySimulationDraft() {
  const draft = window.SurgeSimulation.draft();
  loadPresetToDraft(draft.motion_preset ? {...draft, speed: window.getSimulationSpeed()} : draft);
}
$('copy-to-hardware').onclick = copySimulationDraft;
$('copy-from-simulation').onclick = copySimulationDraft;
$('load-preset-simulation').onclick = () => {
  const selected = presets.find(p => p.name === selectedPresetName);
  if (!selected) return;
  window.SurgeSimulation.loadDraft(selected);
  $('tab-simulation').click();
};

async function syncAllPresets(triggerBtn = null) {
  const origLabel = triggerBtn ? triggerBtn.textContent : '';
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.classList.remove('is-sync-done');
    triggerBtn.textContent = 'Syncing…';
  }
  try {
    await loadPresets();
    window.SurgeSimulation?.syncPresets?.(presets);
    const msg = `Synced ${presets.length} presets across Simulation, Hardware & Runs.`;
    const statusEl = $('preset-selection-status');
    if (statusEl) statusEl.textContent = msg;
    window.SurgeGen3Effects?.toast(msg);
    const simPill = $('sim-physics-applied-pill');
    if (simPill) {
      simPill.textContent = msg;
      simPill.style.display = 'block';
      clearTimeout(simPill._timer);
      simPill._timer = setTimeout(() => { simPill.style.display = 'none'; }, 2200);
    }
    if (triggerBtn) {
      triggerBtn.textContent = 'Synced ✓';
      triggerBtn.classList.add('is-sync-done');
      clearTimeout(triggerBtn._syncTimer);
      triggerBtn._syncTimer = setTimeout(() => {
        triggerBtn.classList.remove('is-sync-done');
        triggerBtn.textContent = origLabel;
      }, 1600);
    }
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}

$('btn-sync-sim-presets')?.addEventListener('click', e => { syncAllPresets(e.currentTarget).catch(showError); });
$('btn-sync-runs-presets')?.addEventListener('click', e => { syncAllPresets(e.currentTarget).catch(showError); });
