/**
 * SURGE 090 — Gen 3 3D Simulation Frontend Controller
 * Alternating-axis spatial kinematics (6 pitch + 6 yaw joints, 13 links; IDs 11-12 added Nov 2026)
 * Interactive 3D perspective viewport, presets, physics tuning & telemetry
 */
(() => {
  'use strict';

  // Confirmed Gen 3 Hardware Calibration (joint_map.json / docs/GEN3_HANDOFF.md)
  // Pitch ID 1 = 1; Pitch IDs 3, 5, 7, 9 = -1; all Yaw IDs = 1. Neutral = 2048 counts.
  // IDs 11 (pitch, -1) and 12 (yaw, +1) are the 12-motor upgrade; marked calibrated on 10 November 2026.
  const JOINT_SPECS = [
    { id: 1, axis: 'pitch', sign: 1, zero: 2048, label: 'Pitch 1' },
    { id: 2, axis: 'yaw',   sign: 1, zero: 2048, label: 'Yaw 2' },
    { id: 3, axis: 'pitch', sign: -1, zero: 2048, label: 'Pitch 3' },
    { id: 4, axis: 'yaw',   sign: 1, zero: 2048, label: 'Yaw 4' },
    { id: 5, axis: 'pitch', sign: -1, zero: 2048, label: 'Pitch 5' },
    { id: 6, axis: 'yaw',   sign: 1, zero: 2048, label: 'Yaw 6' },
    { id: 7, axis: 'pitch', sign: -1, zero: 2048, label: 'Pitch 7' },
    { id: 8, axis: 'yaw',   sign: 1, zero: 2048, label: 'Yaw 8' },
    { id: 9, axis: 'pitch', sign: -1, zero: 2048, label: 'Pitch 9' },
    { id: 10, axis: 'yaw',  sign: 1, zero: 2048, label: 'Yaw 10' },
    { id: 11, axis: 'pitch', sign: -1, zero: 2048, label: 'Pitch 11' },
    { id: 12, axis: 'yaw',  sign: 1, zero: 2048, label: 'Yaw 12' }
  ];

  const COUNTS_PER_DEGREE = 4096.0 / 360.0; // 11.377 counts/deg

  // 3D Spatial Gait Presets. Sources and parameter mapping: docs/research/snake-gait-presets.md.
  // "Measured" = headless PyBullet, 20 s, ramp 2 s, run on 3 November 2026 (fwd = toward the head).
  const gait = (name, yaw, pitch, freq, lag, offset, bias, desc, extra = {}) => ({name, yaw, pitch, freq, lag, offset, bias, pitchFreqRatio: 1.0, desc, ...extra});
  const PRESETS = {
    // Controller-steered: the wave only propels; steering.py turns stick input into per-joint bends.
    motions_3d: {...gait('3D Motions · controller steered', 40, 0, 0.50, 90, 0, 0,
      'Hold LB + A with a controller. Left stick left/right sets the direction of travel; up/down raises or lowers the head (up to 30°, floor-limited). RT drives. The wave propels; your input bends each joint along the path.'), steer: true},
    lateral_undulation: gait('Lateral undulation · forward (trained)', 38.55, 0, 0.37, 58.08, 0, 0,
      'CEM-trained yaw-only serpenoid wave across 8 physical regimes (original archived in Progress).'),
    lateral_undulation_reverse: gait('Lateral undulation · reverse (trained)', 37.40, 0, -0.41, 70.53, 0, 0,
      'CEM-trained reverse wave across 8 physical regimes (original archived in Progress).'),
    lateral_undulation_curve: gait('Lateral undulation · curve', 45, 0, 0.50, 90, 0, 5,
      'Forward wave with a 5° yaw bias. Measured ~157 cm along a ~55° curve.'),
    pivot_turn: gait('Pivot turn (trained)', 27.95, 10.71, 0.42, 79.16, 90, 38.68,
      'CEM-trained biased yaw turn across 8 physical regimes (original archived in Progress).'),
    sidewinding: gait('Sidewinding · right (trained)', 34.55, 12.69, 0.28, 56.17, 90, 0,
      'CEM-trained right sidewinding across 8 physical regimes (original archived in Progress).'),
    sidewinding_mirror: gait('Sidewinding · left (trained)', 33.44, 8.95, 0.38, 72.82, -90, 0,
      'CEM-trained left sidewinding across 8 physical regimes (original archived in Progress).'),
    rolling: gait('Lateral rolling · right (trained)', 19.63, 24.94, 0.36, 0, 90, 0,
      'CEM-trained lateral rolling across 8 physical regimes (original archived in Progress).'),
    rolling_mirror: gait('Lateral rolling · left', 25, 25, 0.40, 0, -90, 0,
      'Offset −90° rolls the other way. Measured ~97 cm, less straight than the right roll.'),
    caterpillar: gait('Caterpillar crawl · forward (trained)', 0, 40.29, 0.33, 63.64, 0, 0,
      'CEM-trained pitch-only wave across 8 physical regimes (original archived in Progress).'),
    caterpillar_reverse: gait('Caterpillar crawl · reverse', 0, 25, 0.40, -72, 0, 0,
      'Lag −72° sends the wave the other way. Measured ~124 cm backward.'),
    serpenoid_3d: gait('3D Serpenoid · combined (trained)', 47.62, 15.58, 0.45, 102.98, 61.00, 0,
      'CEM-trained 3D serpenoid wave across 8 physical regimes (original archived in Progress).'),
    corkscrew: gait('Helix / corkscrew', 30, 30, 0.40, 108, 90, 0,
      'About 1.5 helical waves (Rollinson 2014). Meant for wrapping a pole or pipe; on flat ground it drifts ~63 cm sideways.'),
    sinus_lifting: gait('Lifted undulation (sinus-lifting approximation)', 25, 30, 0.40, 90, 0, 0,
      '1:1 frequency approximation. Measured ~100 cm, mostly sideways.'),
    sinus_lift_2_1: gait('Sinus-lifting 2:1 · isotropic forward', 38, 18, 0.35, 65, -90, 0,
      '2:1 pitch-to-yaw frequency lifts turning crests symmetrically to move forward on 1:1 isotropic floors.', { pitchFreqRatio: 2.0 }),
    tripod_caterpillar: gait('Tripod caterpillar · isotropic forward', 0, 24, 0.30, 85, 0, 0,
      'Pitch-only traveling arch for slick 1:1 isotropic floors (stays under 4 lifted links).'),
    rectilinear_creep: gait('Rectilinear low-profile creep', 0, 12, 0.20, 60, 0, 5,
      'Low-profile belly-scale peristaltic arch (Marvi et al. 2013) with 5° yaw stabilizing arc.'),
    rectilinear_high_arch: gait('Rectilinear high-arch progression', 0, 28, 0.25, 90, 0, 10,
      'Higher-clearance 1.5-wave vertical progression (Tesch 2009) with 10° yaw anti-tipping bias.'),
    diagonal_sidewind_right: gait('Diagonal sidewinding · right (45°)', 35, 20, 0.30, 72, 45, 0,
      '45° phase offset shifts sidewinding diagonally forward-and-right without stopping to turn.'),
    diagonal_sidewind_left: gait('Diagonal sidewinding · left (−45°)', 35, 20, 0.30, 72, -45, 0,
      '−45° phase offset shifts sidewinding diagonally forward-and-left without stopping to turn.'),
    high_wavenumber_slither: gait('High-wavenumber slithering (Hu 2009)', 35, 8, 0.35, 135, -90, 0,
      'Short-wavelength ~1.88-wave slithering with subtle 2:1 weight-lifting (Hu et al. PNAS 2009).', { pitchFreqRatio: 2.0 }),
    escape_undulation: gait('Fast S-wave escape undulation', 50, 0, 0.45, 72, 0, 0,
      'High-amplitude 1.0-wave rapid sprint/escape undulation (Jayne 2020) within 2144 cnt/s.'),
    sinus_lift_2_1_turn: gait('Sinus-lifting 2:1 · turning (12° bias)', 36, 16, 0.32, 65, -90, 12,
      '2:1 isotropic sinus-lifting with 12° yaw steering bias (Hu 2009 / Zhang 2021).', { pitchFreqRatio: 2.0 }),
    isotropic_tripod_arch: gait('Isotropic 3D tripod-arch crawl', 18, 26, 0.25, 90, 45, 0,
      '18° yaw wave at 45° offset adds a wide 3-point stance on slick 1:1 isotropic floors.'),
    channel_concertina: gait('Channel-brace concertina approx', 42, 15, 0.25, 108, 0, 0,
      'Continuous-wave channel-crawling approximation (Marvi & Hu 2012): lateral brace + pitch advance.'),
    custom: {
      name: 'Custom Spatial Parameterization',
      summary: 'User-specified 3D wave kinematics',
      desc: 'Direct parameter sliders tuning dual orthogonal spatial waves.'
    }
  };

  window.SurgeSimulationPresets = PRESETS;

  // Simulation-only defaults. The old PyBullet simulation at full throttle: 40°/25°/0.5 Hz travels
  // ~180 cm in 20 s; the hardware starting gait (5°/5°/0.1 Hz) travels ~6 cm.
  const DEFAULT_PARAMS = {
    slope: 0.0,
    massScale: 1.00,
    closedLoop: false,
    autoBrain: false,
    yaw: 40,
    pitch: 25,
    freq: 0.50,
    lag: 90,
    offset: 90,
    bias: 0,
    lowpower: false
  };

  // State
  let simRunning = false;
  let simulationState = 'unknown';
  let simulationBusy = false;
  let simulationAvailable = true;
  let connectionPending = false;
  let simulationSettingsDirty = false;
  let simulationLinks = null;
  let simulationPoses = null;
  let simulationHead = null;
  let routeDraft = [];
  let routeSnapshot = null;
  let routeDirty = false;
  let routeDrawing = false;
  let routeRun = null;
  let cameraMode = 'follow';
  let cadView = null;
  let sceneData = null;  // obstacles of the connected environment
  let cadLoading = false;
  let telemetryEls = [];
  let snapshotAvailable = false;
  let measuredSamples = Array(JOINT_SPECS.length).fill(null);
  let lastFrameTime = performance.now();
  let currentAngles = new Array(JOINT_SPECS.length).fill(0); // degrees

  // Physics parameters
  let activeParams = { ...DEFAULT_PARAMS };
  let simulationMotionPreset = null;
  let steering3d = false; // set by loading the 3D Motions preset; sent with controller runs

  // Loop control flags and visibility guards (Finding 20)
  let animFrameId = null;
  let isRenderRunning = false;
  let wasSimVisible = false;
  let needsRender = true;

  function isSimulationVisible() {
    if (typeof document === 'undefined') return true;
    if (document.hidden) return false;
    const panel = typeof $ === 'function' ? $('panel-simulation') : null;
    if (!panel) return true;
    return panel.classList && panel.classList.contains ? panel.classList.contains('active') : true;
  }

  // Camera Orbit Controls
  const camera = {
    yaw: 45 * Math.PI / 180,       // radians around Z
    pitch: -25 * Math.PI / 180,    // radians down from horizontal
    distance: 1.6,                 // distance from target (meters)
    target: { x: -0.5, y: 0, z: 0.1 },
    pan: { x: 0, y: 0 },
    isDragging: false,
    dragButton: 0,
    lastMouseX: 0,
    lastMouseY: 0
  };

  // Helper DOM selectors
  const $ = id => document.getElementById(id);

  // Initialize UI & Event Handlers
  function init() {
    initTelemetryGrid();
    fetch('/api/gen3/map').then(response => response.ok ? response.json() : Promise.reject()).then(data => {
      const joints = (data.config || data).joints;
      if (!Array.isArray(joints) || joints.length !== JOINT_SPECS.length) return;
      joints.forEach((joint, i) => Object.assign(JOINT_SPECS[i], joint));
      initTelemetryGrid();
    }).catch(() => { $('hud-sim-state').textContent = 'Could not load joint map'; });
    initSliders();
    initPresets();
    initActionButtons();
    initCanvas();
    initRouteControls();
    syncUIWithParams();
    syncSimulationActivity();
  }

  // 1. Telemetry Grid Initialization
  function initTelemetryGrid() {
    const grid = $('sim-telemetry-grid');
    if (!grid) return;
    grid.innerHTML = '';
    if (typeof telemetryEls !== 'undefined') telemetryEls = [];

    JOINT_SPECS.forEach((joint, i) => {
      const card = document.createElement('div');
      card.className = 'telem-box';
      card.id = `sim-telem-${joint.id}`;

      const isPitch = joint.axis === 'pitch';
      const headerBg = isPitch ? 'var(--color-mint-pop, #55db9c)' : 'var(--color-electric-blue, #4da2ff)';
      const headerColor = '#000000';

      card.innerHTML = `
        <div class="motor-header" style="background-color: ${headerBg}; color: ${headerColor}; font-weight: 700; display: flex; justify-content: space-between; align-items: center; min-width: 0; overflow: hidden;">
          <span style="overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">ID ${joint.id} · ${joint.axis.toUpperCase()}</span>
          <span style="font-size: 12px; opacity: 0.9; flex-shrink: 0;">Sign: ${joint.sign > 0 ? '+1' : '-1'}</span>
        </div>
        <div class="data-row">
          <span>Angle</span>
          <span id="sim-ang-${joint.id}" style="font-weight: 700;" title="Simulated angle">Neutral (not measured)</span>
        </div>
        <div class="data-row">
          <span>Counts</span>
          <span id="sim-cnt-${joint.id}" title="Simulated counts">-- (unsampled)</span>
        </div>
        <div class="data-row" id="sim-sample-${joint.id}">Not sampled</div>
        <div style="height: 6px; background: #e2e8f0; border-radius: 3px; overflow: hidden; margin-top: 4px;">
          <div id="sim-bar-${joint.id}" style="width: 50%; height: 100%; background: ${isPitch ? '#10b981' : '#06b6d4'}; transition: width 0.05s linear;"></div>
        </div>
      `;
      grid.appendChild(card);
      if (typeof telemetryEls !== 'undefined') {
        telemetryEls[i] = {
          angEl: $(`sim-ang-${joint.id}`),
          cntEl: $(`sim-cnt-${joint.id}`),
          barEl: $(`sim-bar-${joint.id}`),
          sampleEl: $(`sim-sample-${joint.id}`),
        };
      }
    });
  }

  // 2. Physics Tuning Sliders
  function initSliders() {
    const dynamicsFields = {slope: 'slope_deg', massScale: 'mass_scale'};
    function applyLive(binding) {
      const state = window.latestGen3State;
      if (!state?.busy || state.execution !== 'simulation' || !statusOnline) return;
      const dynamics = {};
      const fields = binding ? [binding] : sliderBindings;
      for (const field of fields) {
        const key = dynamicsFields[field.key];
        if (key) dynamics[key] = Number($(field.id).value);
      }
      if (Object.keys(dynamics).length) {
        void api('simulation/settings', {run_id: state.run_id, settings: dynamics}).catch(showError);
      }
      if (!state.active_settings?.motion_preset && (!binding || !dynamicsFields[binding.key])) {
        const {motion_preset, ...settings} = window.SurgeSimulation.draft();
        if (!motion_preset) queueLiveGait(state, settings);
      }
    }
    const sliderBindings = [
      { id: 'sim-param-slope',     valId: 'val-sim-slope',     key: 'slope',     format: v => Number(v).toFixed(1) },
      { id: 'sim-param-mass-scale',valId: 'val-sim-mass-scale',key: 'massScale', format: v => Number(v).toFixed(2) },
      { id: 'sim-param-yaw-amp',   valId: 'val-sim-yaw-amp',   key: 'yaw',       format: v => Math.round(v) },
      { id: 'sim-param-pitch-amp', valId: 'val-sim-pitch-amp', key: 'pitch',     format: v => Math.round(v) },
      { id: 'sim-param-freq',      valId: 'val-sim-freq',      key: 'freq',      format: v => Number(v).toFixed(2) },
      { id: 'sim-param-lag',       valId: 'val-sim-lag',       key: 'lag',       format: v => Math.round(v) },
      { id: 'sim-param-offset',    valId: 'val-sim-offset',    key: 'offset',    format: v => Math.round(v) },
      { id: 'sim-param-bias',      valId: 'val-sim-bias',      key: 'bias',      format: v => Math.round(v) }
    ];

    sliderBindings.forEach(binding => {
      const slider = $(binding.id);
      const valSpan = $(binding.valId);
      if (!slider || !valSpan) return;

      slider.addEventListener('input', () => {
        valSpan.textContent = binding.format(slider.value);
        simulationSettingsDirty = true;
      });
      slider.addEventListener('change', () => applyLive(binding));
    });

    const lowpower = $('sim-param-lowpower');
    if (lowpower) {
      lowpower.addEventListener('change', () => { simulationSettingsDirty = true; });
    }
    const closedLoopEl = $('sim-param-closed-loop');
    if (closedLoopEl) {
      closedLoopEl.addEventListener('change', () => { simulationSettingsDirty = true; });
    }

    const btnApply = $('btn-sim-apply-physics');
    if (btnApply) {
      // Simulation has no hardware risk, so settings apply directly without a confirmation pop-up.
      btnApply.addEventListener('click', () => {
        sliderBindings.forEach(b => {
          const s = $(b.id);
          if (s) activeParams[b.key] = Number(s.value);
        });
        if (lowpower) activeParams.lowpower = lowpower.checked;
        if (closedLoopEl) activeParams.closedLoop = closedLoopEl.checked;
        simulationSettingsDirty = false;
        applyLive();

        const pill = $('sim-physics-applied-pill');
        if (pill) {
          pill.style.display = 'block';
          clearTimeout(pill._timer);
          pill._timer = setTimeout(() => { pill.style.display = 'none'; }, 2200);
        }
      });
    }

    const btnReset = $('btn-sim-reset-physics');
    if (btnReset) {
      btnReset.addEventListener('click', () => {
        syncUIWithParams(DEFAULT_PARAMS);
        simulationSettingsDirty = true;
        activeParams.pitchFreqRatio = DEFAULT_PARAMS.pitchFreqRatio ?? 1;
        simulationMotionPreset = null;
        applyLive();

        const pill = $('sim-physics-applied-pill');
        if (pill) {
          pill.textContent = window.latestGen3State?.execution === 'simulation' && window.latestGen3State.busy
            ? 'Default settings requested for this simulation' : 'Defaults loaded for the next run';
          pill.style.display = 'block';
          clearTimeout(pill._timer);
          pill._timer = setTimeout(() => {
            pill.style.display = 'none';
            pill.textContent = 'Settings ready for next run';
          }, 2200);
        }
      });
    }
  }

  function syncUIWithParams(params = activeParams) {
    const map = {
      'sim-param-slope': [params.slope ?? 0.0, 'val-sim-slope', v => Number(v).toFixed(1)],
      'sim-param-mass-scale': [params.massScale ?? 1.00, 'val-sim-mass-scale', v => Number(v).toFixed(2)],
      'sim-param-yaw-amp': [params.yaw, 'val-sim-yaw-amp', v => Math.round(v)],
      'sim-param-pitch-amp': [params.pitch, 'val-sim-pitch-amp', v => Math.round(v)],
      'sim-param-freq': [params.freq, 'val-sim-freq', v => Number(v).toFixed(2)],
      'sim-param-lag': [params.lag, 'val-sim-lag', v => Math.round(v)],
      'sim-param-offset': [params.offset, 'val-sim-offset', v => Math.round(v)],
      'sim-param-bias': [params.bias, 'val-sim-bias', v => Math.round(v)]
    };
    const cl = $('sim-param-closed-loop');
    if (cl && params.closedLoop !== undefined) cl.checked = Boolean(params.closedLoop);

    Object.entries(map).forEach(([sliderId, [val, spanId, format]]) => {
      const s = $(sliderId);
      const span = $(spanId);
      if (s) s.value = val;
      if (span) span.textContent = format(val);
    });

    const lowpower = $('sim-param-lowpower');
    if (lowpower) lowpower.checked = Boolean(params.lowpower);
  }

  function syncHardwareMotionPresets(preferredKey) {
    const select = $('operate-spatial-preset');
    if (!select) return;
    const previous = preferredKey ?? select.value;
    for (const option of Array.from(select.options)) {
      if (option.dataset.motionPreset) option.remove();
    }
    for (const [key, preset] of Object.entries(PRESETS)) {
      if (!preset.motionPreset) continue;
      const option = new Option(preset.name, key);
      option.dataset.motionPreset = preset.motionPreset;
      select.add(option);
      if (key === previous) select.value = key;
    }
  }

  // 3. Preset Selector
  function initPresets() {
    const controlSelect = $('operate-spatial-preset');
    if (controlSelect) {
      for (const [key, preset] of Object.entries(PRESETS)) {
        if (key !== 'custom' && !preset.steer && !preset.motionPreset) controlSelect.add(new Option(preset.name, key));
      }
      controlSelect.addEventListener('change', () => {
        const preset = PRESETS[controlSelect.value];
        if (!preset || controlSelect.value === 'custom') return;
        selectHardwarePreset({name: preset.name, yaw: preset.yaw, pitch: preset.pitch,
          frequency: preset.freq, bias: preset.bias, lag: preset.lag, offset: preset.offset,
          pitch_freq_ratio: preset.pitchFreqRatio ?? 1.0,
          ...(preset.motionPreset ? {
            motion_preset: preset.motionPreset, speed: preset.speed, ramp: preset.ramp, duration: preset.duration
          } : {})});
      });
    }
    const sel = $('sim-3d-preset');
    const summary = $('sim-preset-summary');
    const desc = $('sim-preset-description');

    function populatePresetDropdowns() {
      if (controlSelect && typeof controlSelect.replaceChildren === 'function') {
        const prev = controlSelect.value;
        controlSelect.replaceChildren(new Option('Choose a 3D gait', ''));
        for (const [key, preset] of Object.entries(PRESETS)) {
          if (key !== 'custom' && !preset.steer && !preset.motionPreset) controlSelect.add(new Option(preset.name, key));
        }
        if (prev && PRESETS[prev]) controlSelect.value = prev;
        syncHardwareMotionPresets(prev);
      }
      if (sel) {
        const prevSim = sel.value;
        sel.replaceChildren();
        for (const [key, preset] of Object.entries(PRESETS)) {
          if (key !== 'custom') sel.add(new Option(preset.name, key));
        }
        sel.add(new Option(PRESETS.custom.name, 'custom'));
        if (prevSim && PRESETS[prevSim]) sel.value = prevSim;
      }
    }

    const STAGE_TO_SIM_KEY = {
      caterpillar_pitch: 'caterpillar',
      reverse_undulation: 'lateral_undulation_reverse',
      sidewinding_right: 'sidewinding',
      sidewinding_left: 'sidewinding_mirror',
      lateral_rolling: 'rolling',
      turning_yaw: 'pivot_turn'
    };

    function applyTrainedStagesToPresets(stages, lastTrainedStage = null) {
      if (!stages || typeof stages !== 'object') return;
      const ordered = Object.entries(stages)
        .map((entry, idx) => ({ stage: entry[0], rec: entry[1], idx }))
        .sort((a, b) => {
          const aLast = a.stage === lastTrainedStage ? 1 : 0;
          const bLast = b.stage === lastTrainedStage ? 1 : 0;
          if (aLast !== bLast) return bLast - aLast;
          const aTime = a.rec?.trained_at || '';
          const bTime = b.rec?.trained_at || '';
          if (aTime !== bTime) return bTime.localeCompare(aTime);
          return b.idx - a.idx;
        });
      const trainedEntries = {};
      for (const { stage, rec } of ordered) {
        if (stage === 'snake_caterpillar') continue;
        const p = rec?.params;
        if (!p || p.yaw === undefined) continue;
        const key = STAGE_TO_SIM_KEY[stage] || stage;
        const existing = PRESETS[key];
        const baseName = existing ? existing.name.replace(/\s*\(trained\)\s*$/i, '') : stage.replace(/_/g, ' ');
        const displayName = `${baseName.charAt(0).toUpperCase() + baseName.slice(1)} (trained)`;
        trainedEntries[key] = gait(
          displayName,
          Number(p.yaw || 0), Number(p.pitch || 0), Number(p.frequency || 0.35),
          Number(p.lag || 0), Number(p.offset || 0), Number(p.bias || 0),
          `CMA-ES trained ${stage} across all friction regimes (score ${Number(rec.bench_score || 0).toFixed(2)}).`,
          { pitchFreqRatio: Number(p.pitch_freq_ratio || 1.0) }
        );
      }
      const rest = Object.fromEntries(Object.entries(PRESETS).filter(([k]) => !(k in trainedEntries) && k !== 'custom'));
      const customPreset = PRESETS.custom;
      for (const k of Object.keys(PRESETS)) delete PRESETS[k];
      Object.assign(PRESETS, trainedEntries, rest, customPreset ? { custom: customPreset } : {});
      populatePresetDropdowns();
      if (typeof window !== 'undefined' && typeof window.loadPresets === 'function') {
        window.loadPresets().catch(() => {});
      }
    }

    populatePresetDropdowns();
    fetch('/api/gen3/ml/gaits').then(r => r.ok ? r.json() : null).then(d => {
      if (d?.available && d.stages) applyTrainedStagesToPresets(d.stages, d.last_trained_stage);
    }).catch(() => {});
    if (typeof window !== 'undefined') {
      window.addEventListener('surge-ml-gaits-updated', ev => {
        if (ev?.detail?.stages) applyTrainedStagesToPresets(ev.detail.stages, ev.detail.last_trained_stage);
      });
    }

    if (!sel) return;
    function updatePresetInfo(key) {
      const p = PRESETS[key] || PRESETS.custom;
      if (summary) summary.textContent = p.yaw === undefined ? p.summary
        : `Yaw ${p.yaw}° · Pitch ${p.pitch}° · Lag ${p.lag}° · Offset ${p.offset}° · Bias ${p.bias}° · ${p.freq.toFixed(2)} Hz`;
      if (desc) desc.textContent = p.desc || '';
    }

    function showPresetFeedback(message) {
      const pill = $('sim-physics-applied-pill');
      if (!pill) return;
      pill.textContent = message;
      pill.style.display = 'block';
      clearTimeout(pill._timer);
      pill._timer = setTimeout(() => { pill.style.display = 'none'; }, 5000);
    }

    async function applySelectedPreset(p) {
      syncUIWithParams({...activeParams, ...p});
      activeParams.pitchFreqRatio = p.pitchFreqRatio ?? 1;
      simulationMotionPreset = p.motionPreset ?? null;
      simulationSettingsDirty = true;
      steering3d = p.steer === true;
      renderSteering(null);

      const state = window.latestGen3State;
      if (!statusOnline || !state?.busy || state.execution !== 'simulation' || p.steer
          || p.motionPreset || state.active_settings?.motion_preset) {
        showPresetFeedback(`Loaded ${p.name} for the next run.`);
        return;
      }
      sel.disabled = true;
      try {
        const result = await requestGaitTransition(state, {
          yaw: p.yaw, pitch: p.pitch, bias: p.bias, frequency: p.freq,
          pitch_freq_ratio: activeParams.pitchFreqRatio, lag: p.lag, offset: p.offset
        });
        showPresetFeedback(`Blending to ${p.name} over ${result.transition_duration}s.`);
      } catch (err) {
        showPresetFeedback(`Preset switch refused: ${err.message}`);
      } finally {
        sel.disabled = false;
      }
    }

    sel.addEventListener('change', () => {
      updatePresetInfo(sel.value);
      if (sel.value !== 'custom' && PRESETS[sel.value]) void applySelectedPreset(PRESETS[sel.value]);
      else simulationMotionPreset = null;
    });

    const saveSelect = $('save-preset-pattern');
    const saveDetails = $('save-preset-pattern-details');
    if (saveSelect && saveDetails) {
      for (const [key, preset] of Object.entries(PRESETS)) {
        if (key !== 'custom' && !preset.steer && !preset.motionPreset) saveSelect.add(new Option(preset.name, key));
      }
      saveSelect.addEventListener('change', () => {
        const preset = PRESETS[saveSelect.value];
        saveDetails.textContent = saveSelect.value === 'custom'
          ? 'Uses the current Operate draft.' : `Yaw ${preset.yaw}° · Pitch ${preset.pitch}° · Lag ${preset.lag}° · Offset ${preset.offset}° · ${preset.desc}`;
      });
    }

    updatePresetInfo(sel.value || 'sidewinding');
  }

  function syncPresets(apiPresets) {
    const sel = $('sim-3d-preset');
    if (!sel || !Array.isArray(apiPresets)) return;
    for (const key of Object.keys(PRESETS)) if (key.startsWith('api:')) delete PRESETS[key];
    const existingNames = new Set(Object.values(PRESETS).map(p => p.name));
    for (const item of apiPresets) {
      if (!item || !item.name || existingNames.has(item.name)) continue;
      const key = `api:${item.name}`;
      PRESETS[key] = {
        name: item.name,
        yaw: Number(item.yaw) || 0,
        pitch: Number(item.pitch) || 0,
        bias: Number(item.bias) || 0,
        freq: Number(item.frequency) || 0.2,
        lag: Number(item.lag) || 0,
        offset: Number(item.offset) || 0,
        pitchFreqRatio: item.pitch_freq_ratio ?? 1,
        motionPreset: item.motion_preset ?? null,
        ...(item.motion_preset ? {speed: item.speed, ramp: item.ramp, duration: item.duration} : {}),
        desc: item.description || '',
      };
      existingNames.add(item.name);
    }
    syncHardwareMotionPresets();
    const prev = sel.value;
    const customOpt = new Option('Custom', 'custom');
    sel.replaceChildren();
    for (const [key, preset] of Object.entries(PRESETS)) {
      if (key !== 'custom') sel.add(new Option(preset.name, key));
    }
    sel.add(customOpt);
    sel.value = PRESETS[prev] ? prev : 'sidewinding';
    const active = PRESETS[sel.value] || PRESETS.custom;
    const summary = $('sim-preset-summary');
    const desc = $('sim-preset-description');
    if (summary) summary.textContent = active.yaw === undefined ? active.summary
      : `Yaw ${active.yaw}° · Pitch ${active.pitch}° · Lag ${active.lag}° · Offset ${active.offset}° · Bias ${active.bias}° · ${active.freq.toFixed(2)} Hz`;
    if (desc) desc.textContent = active.desc || '';
  }

  function updateSimulationControls() {
    const connect = $('btn-gen3-sim-connect');
    const start = $('btn-gen3-sim-start');
    if (!connect || !start) return;
    connect.textContent = simulationState === 'connected' || simulationState === 'running'
      ? 'Disconnect simulation' : simulationState === 'connecting' ? 'Connecting…'
      : simulationState === 'disconnecting' ? 'Disconnecting…' : 'Connect simulation';
    connect.disabled = !simulationAvailable || connectionPending || simulationState === 'unknown' ||
      simulationState === 'connecting' || simulationState === 'disconnecting' || (simulationBusy && simulationState !== 'running');
    // Connecting is the main action until the engine is up; then Start simulation takes over.
    const engineUp = simulationState === 'connected' || simulationState === 'running';
    connect.classList.toggle('btn-primary', !engineUp);
    connect.classList.toggle('btn-secondary', engineUp);
    connect.classList.toggle('btn-sm', engineUp);
    const routeTraining = Boolean(window.SurgeMLTraining?.isRunning());
    start.disabled = connectionPending || simulationBusy || simulationState !== 'connected' || routeTraining;
    for (const id of ['sim-route-line', 'sim-route-curve', 'sim-route-draw', 'sim-route-clear', 'sim-route-apply', 'sim-route-points']) if ($(id)) $(id).disabled = simulationBusy;
    const train = $('sim-route-train');
    if (train) train.disabled = simulationBusy || routeTraining;
    if (typeof renderMotionDock === 'function') renderMotionDock();
  }

  async function startRouteTraining() {
    if (simulationBusy || window.SurgeMLTraining?.isRunning()) return;
    try {
      if (!window.SurgeMLTraining) throw new Error('ML Training workspace is still loading. Try again.');
      await window.SurgeMLTraining.startAll();
      document.getElementById('tab-ml-training')?.click();
    } catch (error) {
      $('sim-route-training-status').textContent = error.message;
    }
  }

  // Simulation runs use the widest limits the server accepts (gen3.py start validation).
  // Hardware keeps the measured joint_map.json values; joint position limits still apply.
  const SIM_LIMITS = {speed: 3000, tracking_error: 796, tracking_timeout: 2};
  window.getSimulationSpeed = () => SIM_LIMITS.speed;
  window.getSimulationTracking = () => ({tracking_error: SIM_LIMITS.tracking_error, tracking_timeout: SIM_LIMITS.tracking_timeout, verified: true});

  // Rebuild the drawn obstacles when the environment changes or the CAD view is created again.
  function syncObstacles() {
    if (!cadView) return;
    if (cadView.obstacles) { cadView.scene.remove(cadView.obstacles.group); cadView.obstacles.dispose(); cadView.obstacles = null; }
    if (sceneData && window.SurgeObstacles) {
      cadView.obstacles = window.SurgeObstacles.build(window.THREE, sceneData);
      cadView.scene.add(cadView.obstacles.group);
    }
    requestRender();
  }

  window.SurgeSimulation = {
    syncPresets,
    setScene(scene) { sceneData = scene; syncObstacles(); },
    observeStatus,
    // Ease the view in from slightly further away. Camera only; the drawn robot pose is unchanged.
    settleCamera() { camera.settleFrom = performance.now(); requestRender(); },
    startPayload() {
      if (simulationBusy || simulationState !== 'connected') throw new Error('Connect an idle simulation engine first');
        if (simulationSettingsDirty) $('btn-sim-apply-physics')?.click();
        if (routeDraft.length === 1) throw new Error('Add a second route point or clear the route.');
        if (simulationMotionPreset && routeDraft.length) throw new Error('Clear the route to run the trained gait.');
        const tracking = window.getSimulationTracking();
        const goalPolicy = window.SurgeEnvironments?.policy() || null;
        if (goalPolicy && routeDraft.length) throw new Error('Clear the route to run a learned policy.');
        return { request_id: gen3RequestId(), mode: 'gait', execution: 'simulation',
          simulation_tracking: tracking,
          simulation_dynamics: {
            slope_deg: activeParams.slope ?? 0.0,
            mass_scale: activeParams.massScale ?? 1.00
          },
          ...(goalPolicy ? { goal_policy: goalPolicy } : {}),
          closed_loop: !goalPolicy && !simulationMotionPreset && Boolean(activeParams.closedLoop),
          autonomous_brain: routeDraft.length >= 2,
          pitch_freq_ratio: activeParams.pitchFreqRatio ?? 1.0,
          ...(routeDraft.length >= 2 ? { simulation_path: routeDraft } : {}),
          ...(simulationMotionPreset && !goalPolicy ? { motion_preset: simulationMotionPreset } : {}),
          yaw: activeParams.yaw, pitch: activeParams.pitch, frequency: activeParams.freq,
          lag: activeParams.lag, offset: activeParams.offset, bias: activeParams.bias,
          ramp: 2, speed: window.getSimulationSpeed() };
    },
    draft() {
      const values = Object.fromEntries(['yaw', 'pitch', 'frequency', 'lag', 'offset', 'bias'].map(key => {
        const ids = {yaw: 'yaw-amp', pitch: 'pitch-amp', frequency: 'freq'};
        return [key, Number($(`sim-param-${ids[key] || key}`).value)];
      }));
      return {...values, pitch_freq_ratio: activeParams.pitchFreqRatio ?? 1,
        ...(simulationMotionPreset ? { motion_preset: simulationMotionPreset } : {})};
    },
    loadDraft(draft) {
      activeParams.pitchFreqRatio = draft.pitch_freq_ratio ?? 1;
      simulationMotionPreset = draft.motion_preset ?? null;
      if (simulationMotionPreset) {
        const select = $('sim-3d-preset');
        const entry = Object.entries(PRESETS).find(([, preset]) => preset.motionPreset === simulationMotionPreset);
        if (select && entry) select.value = entry[0];
      }
      syncUIWithParams({...activeParams, ...draft, freq: draft.frequency ?? activeParams.freq});
      simulationSettingsDirty = true;
      steering3d = false;
      renderSteering(null);
    },
    steering() {
      return steering3d ? '3d' : null;
    }
  };

  // Start only a finite simulation; hardware remains in the commissioning controls.
  function initActionButtons() {
    const state = $('hud-sim-state');
    async function command(path, body) {
      const request = fetch('/api/gen3/' + path, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
      });
      const response = await (globalThis.SurgeBusy ? globalThis.SurgeBusy.track(request) : request);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.error || 'Request failed');
      return data;
    }
    $('btn-gen3-sim-connect').addEventListener('click', async () => {
      connectionPending = true;
      updateSimulationControls();
      try {
        const disconnect = simulationState === 'connected' || simulationState === 'running';
        const result = await command(`simulation/${disconnect ? 'disconnect' : 'connect'}`, disconnect ? {} : window.SurgeEnvironments?.selection() || {});
        simulationState = result.state;
        $('sim-connection-status').textContent = `Simulation ${simulationState}`;
      } catch (error) {
        $('sim-connection-status').textContent = `Simulation connection: ${error.message}`;
      } finally {
        connectionPending = false;
        updateSimulationControls();
      }
    });
    $('btn-gen3-sim-start').addEventListener('click', async () => {
      try {
        const request = window.SurgeSimulation.startPayload();
        connectionPending = true;
        updateSimulationControls();
        await command('start', request);
        routeDirty = false;
        routeDrawing = false;
        $('sim-route-draw').setAttribute('aria-pressed', 'false');
        state.textContent = 'Starting simulation';
        await poll(true);
      } catch (error) {
        state.textContent = `Start failed: ${error.message}`;
      } finally {
        connectionPending = false;
        updateSimulationControls();
      }
    });
    $('btn-gen3-sim-reset').addEventListener('click', () => {
      resetCamera();
    });
  }

  function observeStatus(status) {
    globalThis.SurgeEnvironments?.observe(status);
    simulationState = status?.simulation_state || 'unknown';
    simulationBusy = Boolean(status?.busy);
    if (status) {
      simulationAvailable = status.simulation_available !== false;
      renderSimulationStatus(status);
    } else {
      setText($('sim-connection-status'), 'Simulation status unavailable');
    }
    updateSimulationControls();
    if (!isSimulationVisible()) return;
    const state = $('hud-sim-state');
    const hadPose = snapshotAvailable;
    if (status) {
      setText($('simulation-workspace-status'), status.busy && status.execution !== 'simulation'
        ? 'Hardware run active; simulation start disabled. Stop the current job first.'
        : `MuJoCo ${simulationState}${status.simulation_paused ? ' · paused' : status.busy ? ' · running' : ''}`);
      if (status.execution === 'simulation') syncRouteStatus(status);
      const ownsView = status.execution === 'simulation' || (status.simulation_scene && !status.busy);
      if (ownsView && ['connected', 'running'].includes(simulationState) && (status.busy || status.simulation_links)) {
        simRunning = status.busy;
        simulationLinks = status.simulation_links || null;
        simulationPoses = status.simulation_poses || null;
        simulationHead = status.simulation_head || null;
        setText(state, status.status);
        snapshotAvailable = true;
        for (let i = 0; i < JOINT_SPECS.length; i++) {
          const joint = JOINT_SPECS[i];
          const row = status.telemetry?.[joint.id];
          const validPosition = row && Number.isFinite(row.position);
          measuredSamples[i] = validPosition ? { position: row.position, at: status.feedback_at, valid: row.valid !== false } : null;
          currentAngles[i] = validPosition ? (row.position - joint.zero) / (joint.sign * COUNTS_PER_DEGREE) : 0;
        }
      } else {
        simRunning = false;
        simulationLinks = null;
        simulationPoses = null;
        simulationHead = null;
        snapshotAvailable = false;
        setText(state, simulationState === 'error' ? status.simulation_error || status.status : 'No active simulation');
      }
      if (typeof MotionState !== 'undefined') {
        MotionState.render(['btn-gen3-sim-start'], MotionState.classify(status.status, Boolean(status.busy)));
      }
    } else {
      simRunning = false;
      setText($('simulation-workspace-status'), 'Dashboard offline · simulation status unknown');
      snapshotAvailable = false;
      simulationLinks = null; simulationPoses = null; simulationHead = null;
      setText(state, 'Simulation status unavailable');
      if (typeof MotionState !== 'undefined') {
        MotionState.render(['btn-gen3-sim-start'], 'unknown');
      }
    }
    if (!snapshotAvailable && hadPose) {
      measuredSamples.fill(null);
      currentAngles.fill(0);
    }
    updateTelemetryReadouts();
    if (snapshotAvailable || hadPose) requestRender();
  }
  // Engine availability and failures stay in the simulation context with a recovery step.
  function renderSimulationStatus(status) {
    renderSteering(status.execution === 'simulation' && status.busy ? status.controller?.steering : null);
    const el = $('sim-connection-status');
    if (!el) return;
    el.classList?.toggle('is-error', !simulationAvailable || Boolean(status.simulation_error));
    if (!simulationAvailable) {
      setText(el, 'Simulation unavailable: MuJoCo is not installed in the Python running this dashboard.');
    } else if (status.simulation_error) {
      setText(el, `Simulation stopped: ${status.simulation_error} Select Connect simulation to retry.`);
    } else {
      setText(el, simulationState === 'connected' ? 'Simulation engine ready'
        : simulationState === 'running' ? 'Simulation running' : `Simulation ${simulationState}`);
    }
  }

  // 3D Motions readout: where the player is steering versus where the body points now.
  function renderSteering(steer) {
    const el = $('hud-steer');
    if (!el?.parentElement) return;
    if (!steer) {
      el.parentElement.hidden = !steering3d;
      el.textContent = 'Ready · hold LB + A';
      return;
    }
    el.parentElement.hidden = false;
    const r = v => Math.round(v);
    el.textContent = `heading ${r(steer.heading)}° → ${r(steer.target_heading)}° · head ${r(steer.elevation)}° → ${r(steer.target_elevation)}°` +
      (steer.on_floor && steer.target_elevation === 0 ? ' · on floor' : '') + (steer.limited.length ? ' · at limit' : '');
  }

  function resetCamera() {
    camera.yaw = Math.PI / 4;
    camera.pitch = -25 * Math.PI / 180;
    camera.distance = 1.6;
    camera.target = { x: -0.5, y: 0, z: 0.1 };
    cameraMode = 'follow';
    $('sim-camera-mode').value = cameraMode;
    updateCameraHUD();
  }

  function setRouteDraft(points) {
    routeDraft = points; routeDirty = true; routeSnapshot = null;
    $('sim-route-points').value = points.map(p => p.map(v => v.toFixed(3)).join(', ')).join('\n');
    $('sim-route-status').textContent = points.length ? `Draft · ${points.length} points · simulation only` : 'No route · free gait run';
  }

  function overview() {
    const points = [...routeDraft, ...(simulationLinks || [[-.05, 0], [-1.05, 0]])];
    const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
    camera.target = {x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2, z: 0};
    camera.pitch = -1.4; camera.yaw = 0;
    const canvas = $('gen3SimCanvas');
    const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys), 2);
    camera.distance = Math.min(150, Math.max(3, 1.4 * span * 480 / Math.max(160, Math.min(canvas.clientWidth, canvas.clientHeight))));
    updateCameraHUD();
  }

  function initRouteControls() {
    $('sim-camera-mode').addEventListener('change', e => {
      cameraMode = e.target.value;
      if (cameraMode === 'overview') overview();
      updateCameraHUD();
    });
    $('sim-fullscreen-stop').addEventListener('click', () => stopGen3Motion());
    $('sim-fullscreen').addEventListener('click', async () => {
      try {
        if (document.fullscreenElement) await document.exitFullscreen();
        else await $('sim-canvas-hub').requestFullscreen();
      } catch (_) { $('sim-route-status').textContent = 'Fullscreen unavailable in this browser.'; }
    });
    document.addEventListener('fullscreenchange', () => {
      $('sim-fullscreen').textContent = document.fullscreenElement ? 'Exit fullscreen' : 'Fullscreen';
    });
    for (const shape of ['line', 'curve']) {
      $(`sim-route-${shape}`).addEventListener('click', () => {
        if (simulationBusy) return;
        const start = simulationHead?.position || [-.05, 0, .04], yaw = simulationHead?.yaw || 0;
        setRouteDraft(Array.from({length: 41}, (_, i) => {
          const x = i * .04, y = shape === 'curve' ? .1 * Math.sin(2 * Math.PI * i / 40) : 0;
          return [start[0] + x * Math.cos(yaw) - y * Math.sin(yaw), start[1] + x * Math.sin(yaw) + y * Math.cos(yaw)];
        }));
        overview();
      });
    }
    $('sim-route-clear').addEventListener('click', () => { if (!simulationBusy) setRouteDraft([]); });
    $('sim-route-train').addEventListener('click', startRouteTraining);
    $('sim-route-draw').addEventListener('click', () => {
      if (simulationBusy) return;
      routeDrawing = !routeDrawing;
      $('sim-route-draw').setAttribute('aria-pressed', String(routeDrawing));
      if (routeDrawing) {
        setRouteDraft([]); overview();
        cameraMode = 'free'; $('sim-camera-mode').value = cameraMode; updateCameraHUD();
        $('sim-route-status').textContent = 'Draw: click points or drag on the ground. Select Draw route again to finish.';
      }
    });
    $('sim-route-apply').addEventListener('click', () => {
      if (simulationBusy) return;
      try {
        const points = $('sim-route-points').value.trim().split(/\n/).filter(line => line.trim()).map(line => {
          const fields = line.trim().split(/[,\s]+/);
          if (fields.length !== 2 || fields.some(v => !Number.isFinite(Number(v)) || Math.abs(Number(v)) > 50)) throw new Error('Use x, y pairs within ±50 m.');
          return fields.map(Number);
        });
        if (points.length < 2 || points.length > 500) throw new Error('Enter 2–500 points.');
        setRouteDraft(points); overview();
      } catch (error) { $('sim-route-status').textContent = error.message; }
    });
  }

  function groundPoint(event, canvas) {
    const rect = canvas.getBoundingClientRect();
    const sx = (event.clientX - rect.left - rect.width / 2) / 480;
    const sy = -(event.clientY - rect.top - rect.height / 2) / 480;
    const cp = Math.cos(-camera.pitch), sp = Math.sin(-camera.pitch);
    const depth = (-camera.target.z - sp * camera.distance) / (-sp + cp * sy);
    if (!Number.isFinite(depth) || depth < .1) return null;
    const x = sx * depth, y = cp * (depth - camera.distance) + sp * sy * depth;
    const point = [camera.target.x + x * Math.cos(camera.yaw) - y * Math.sin(camera.yaw), camera.target.y + x * Math.sin(camera.yaw) + y * Math.cos(camera.yaw)];
    return point.every(v => Number.isFinite(v) && Math.abs(v) <= 50) ? point : null;
  }

  function syncRouteStatus(status) {
    if (routeRun !== status.run_id && !status.simulation_route && status.busy) {
      routeSnapshot = null; routeDraft = []; routeRun = status.run_id; routeDirty = false;
      $('sim-route-status').textContent = 'No route · free gait run';
    }
    for (const id of ['sim-route-line', 'sim-route-curve', 'sim-route-draw', 'sim-route-clear', 'sim-route-apply', 'sim-route-points']) $(id).disabled = Boolean(status.busy);
    if (status.simulation_route && (!routeDirty || status.busy)) {
      routeSnapshot = status.simulation_route;
      if (routeRun !== status.run_id) {
        routeRun = status.run_id; routeDirty = false; routeDraft = routeSnapshot.target_path;
        $('sim-route-points').value = routeDraft.map(p => p.join(', ')).join('\n');
      }
      const rejected = routeSnapshot.rejected_samples ? ` · ${routeSnapshot.rejected_samples} pose jumps rejected` : '';
      const gap = Number.isFinite(routeSnapshot.error_m) ? ` · deviation ${routeSnapshot.error_m.toFixed(2)} m` : '';
      $('sim-route-status').textContent = `${routeSnapshot.state} · ${(routeSnapshot.progress * 100).toFixed(0)}% ordered progress${gap}${rejected}`;
    }
  }

  function drawRouteOverlay(ctx, width, height) {
    function line(points, color, dashed) {
      ctx.strokeStyle = color; ctx.lineWidth = 3; ctx.setLineDash(dashed ? [8, 5] : []);
      ctx.beginPath(); let previous = false;
      for (const point of points) {
        const p = project3D(point[0], point[1], point[2] ?? .008, width, height);
        if (p) { if (previous) ctx.lineTo(p.u, p.v); else ctx.moveTo(p.u, p.v); }
        previous = Boolean(p);
      }
      ctx.stroke(); ctx.setLineDash([]);
    }
    line(routeDraft, '#4da2ff', true);
    if (routeSnapshot) line(routeSnapshot.actual_path, '#fb4903', false);
    for (const [point, color] of [[routeDraft.at(-1), '#4da2ff'], [routeSnapshot?.target, '#ffd731']]) {
      if (!point) continue;
      const p = project3D(point[0], point[1], .015, width, height);
      if (p) { ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = 2; ctx.arc(p.u, p.v, 7, 0, Math.PI * 2); ctx.stroke(); }
    }
  }

  let cadUnavailable = false;
  let cadFetch = null;
  let simEnvMode = 'lab';
  try { simEnvMode = localStorage.getItem('surge_gen3_env') || 'lab'; } catch (_) {}

  function makeCadTileTextures(T, renderer, baseHex, lineHex, grainAlpha, roughnessBase) {
    const size = 256;
    const cCan = document.createElement('canvas');
    const rCan = document.createElement('canvas');
    const bCan = document.createElement('canvas');
    cCan.width = rCan.width = bCan.width = size;
    cCan.height = rCan.height = bCan.height = size;
    const cCtx = cCan.getContext('2d'), rCtx = rCan.getContext('2d'), bCtx = bCan.getContext('2d');
    const rVal = Math.round(roughnessBase * 255);
    cCtx.fillStyle = baseHex; cCtx.fillRect(0, 0, size, size);
    rCtx.fillStyle = `rgb(${rVal},${rVal},${rVal})`; rCtx.fillRect(0, 0, size, size);
    bCtx.fillStyle = '#808080'; bCtx.fillRect(0, 0, size, size);
    let seed = 1337;
    const rand = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
    for (let i = 0; i < 1800; i++) {
      const x = rand() * size, y = rand() * size, w = 1 + rand() * 3;
      const b = rand() > 0.5 ? 255 : 0;
      cCtx.fillStyle = `rgba(${b},${b},${b},${grainAlpha})`; cCtx.fillRect(x, y, w, w);
      const rv = Math.max(40, Math.min(245, rVal + Math.round((rand() - 0.5) * 40)));
      rCtx.fillStyle = `rgb(${rv},${rv},${rv})`; rCtx.fillRect(x, y, w + 1, w + 1);
      const bv = Math.round(115 + rand() * 26);
      bCtx.fillStyle = `rgb(${bv},${bv},${bv})`; bCtx.fillRect(x, y, w, w);
    }
    if (lineHex) {
      cCtx.strokeStyle = lineHex; cCtx.lineWidth = 2; cCtx.strokeRect(1, 1, size - 2, size - 2);
      bCtx.strokeStyle = '#555555'; bCtx.lineWidth = 2; bCtx.strokeRect(1, 1, size - 2, size - 2);
    }
    const maxAniso = Math.min(4, renderer.capabilities.getMaxAnisotropy());
    const wrap = (canvas, isColor) => {
      const tex = new T.CanvasTexture(canvas);
      tex.wrapS = tex.wrapT = T.RepeatWrapping;
      tex.repeat.set(60, 60);
      if (isColor) tex.encoding = T.sRGBEncoding;
      tex.anisotropy = maxAniso;
      return tex;
    };
    return { map: wrap(cCan, true), roughnessMap: wrap(rCan, false), bumpMap: wrap(bCan, false) };
  }

  function makeCadSkyDome(T, topHex, horizonHex, bottomHex) {
    return new T.Mesh(
      new T.SphereGeometry(65, 24, 16),
      new T.ShaderMaterial({
        side: T.BackSide,
        depthWrite: false,
        uniforms: {
          uTop: { value: new T.Color(topHex) },
          uHorizon: { value: new T.Color(horizonHex) },
          uBottom: { value: new T.Color(bottomHex) }
        },
        vertexShader: `varying vec3 vWp; void main() { vec4 wp = modelMatrix * vec4(position, 1.0); vWp = wp.xyz; gl_Position = projectionMatrix * viewMatrix * wp; }`,
        fragmentShader: `uniform vec3 uTop, uHorizon, uBottom; varying vec3 vWp; void main() { float h = normalize(vWp).z; vec3 col = h >= 0.0 ? mix(uHorizon, uTop, pow(clamp(h, 0.0, 1.0), 0.55)) : mix(uHorizon, uBottom, pow(clamp(-h, 0.0, 1.0), 0.6)); gl_FragColor = vec4(col, 1.0); }`
      })
    );
  }

  function makeCadEnvMap(T, renderer, topHex, midHex, botHex) {
    const c = document.createElement('canvas'); c.width = 128; c.height = 64;
    const ctx = c.getContext('2d');
    const g = ctx.createLinearGradient(0, 0, 0, 64);
    g.addColorStop(0, topHex); g.addColorStop(0.5, midHex); g.addColorStop(1, botHex);
    ctx.fillStyle = g; ctx.fillRect(0, 0, 128, 64);
    ctx.fillStyle = 'rgba(255,255,255,0.85)';
    ctx.fillRect(20, 8, 28, 10); ctx.fillRect(78, 12, 24, 8);
    const tex = new T.CanvasTexture(c);
    tex.mapping = T.EquirectangularReflectionMapping;
    tex.encoding = T.sRGBEncoding;
    const pmrem = new T.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();
    const rt = pmrem.fromEquirectangular(tex);
    tex.dispose(); pmrem.dispose();
    return rt.texture;
  }

  function applyCadEnvironment(mode) {
    simEnvMode = ['lab', 'outdoor', 'grid'].includes(mode) ? mode : 'lab';
    try { localStorage.setItem('surge_gen3_env', simEnvMode); } catch (_) {}
    const sel = $('sim-env-mode');
    if (sel && sel.value !== simEnvMode) sel.value = simEnvMode;
    if (!cadView) return;
    const T = window.THREE;
    const { renderer, scene, grid, labGroup, outdoorGroup, hemi, keyLight, rimLight, labEnvMap, outdoorEnvMap } = cadView;
    const isGrid = simEnvMode === 'grid', isLab = simEnvMode === 'lab';
    grid.visible = isGrid;
    labGroup.visible = isLab;
    outdoorGroup.visible = !isGrid && !isLab;
    rimLight.visible = !isGrid;
    if (isGrid) {
      renderer.setClearColor(0x0f172a);
      renderer.toneMappingExposure = 1.0;
      scene.background = null; scene.fog = null; scene.environment = null;
      hemi.color.setHex(0xffffff); hemi.groundColor.setHex(0x36465b); hemi.intensity = 1.4;
      keyLight.color.setHex(0xffffff); keyLight.intensity = 1.1; keyLight.castShadow = false;
    } else if (isLab) {
      renderer.toneMappingExposure = 1.05;
      scene.background = new T.Color(0xcbd5e1);
      scene.fog = new T.FogExp2(0xcbd5e1, 0.045);
      scene.environment = labEnvMap;
      hemi.color.setHex(0xe2e8f0); hemi.groundColor.setHex(0x475569); hemi.intensity = 0.9;
      keyLight.color.setHex(0xfff5e8); keyLight.intensity = 2.4; keyLight.castShadow = true;
      rimLight.color.setHex(0x7dd3fc); rimLight.intensity = 0.9;
    } else {
      renderer.toneMappingExposure = 1.0;
      scene.background = new T.Color(0xcfe6ff);
      scene.fog = new T.FogExp2(0xcfe6ff, 0.025);
      scene.environment = outdoorEnvMap;
      hemi.color.setHex(0x93c5fd); hemi.groundColor.setHex(0x4d6b3f); hemi.intensity = 1.1;
      keyLight.color.setHex(0xfff1d6); keyLight.intensity = 3.0; keyLight.castShadow = true;
      rimLight.color.setHex(0xbae6fd); rimLight.intensity = 0.6;
    }
    requestRender();
  }

  async function loadCadVisuals() {
    if (cadView || cadLoading || cadUnavailable) return;
    cadLoading = true;
    cadFetch = new AbortController();
    const signal = cadFetch.signal;
    try {
      if (!window.THREE) throw new Error('3D library unavailable');
      const response = await fetch('/static/models/gen3-cad.json', {signal});
      if (!response.ok) throw new Error('CAD asset unavailable');
      const model = await response.json(), T = window.THREE;
      if (signal.aborted || !isSimulationVisible()) return;
      const renderer = new T.WebGLRenderer({antialias: true});
      renderer.outputEncoding = T.sRGBEncoding;
      renderer.toneMapping = T.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.05;
      renderer.physicallyCorrectLights = true;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = T.PCFSoftShadowMap;
      renderer.setClearColor(0x0f172a);
      renderer.domElement.className = 'sim-cad-layer';
      renderer.domElement.setAttribute('aria-hidden', 'true');
      $('gen3SimCanvas').before(renderer.domElement);
      const scene = new T.Scene();
      const grid = new T.GridHelper(10, 20, 0x50647e, 0x334155);
      grid.rotation.x = Math.PI / 2; scene.add(grid);
      const hemi = new T.HemisphereLight(0xe2e8f0, 0x475569, 0.9);
      scene.add(hemi);
      const keyLight = new T.DirectionalLight(0xfff5e8, 2.4);
      keyLight.position.set(2, -3, 5);
      keyLight.castShadow = true;
      keyLight.shadow.mapSize.set(2048, 2048);
      keyLight.shadow.camera.near = 0.5; keyLight.shadow.camera.far = 20;
      keyLight.shadow.camera.left = -2.5; keyLight.shadow.camera.right = 2.5;
      keyLight.shadow.camera.top = 2.5; keyLight.shadow.camera.bottom = -2.5;
      keyLight.shadow.bias = -0.0005;
      scene.add(keyLight); scene.add(keyLight.target);
      const rimLight = new T.DirectionalLight(0x7dd3fc, 0.9);
      rimLight.position.set(-4, 5, 3);
      scene.add(rimLight);

      const extraDisposables = [];
      // Z-up Lab environment: procedural tiled concrete floor + test arena frame + sky dome
      const labTex = makeCadTileTextures(T, renderer, '#d8dee6', 'rgba(71,85,105,0.22)', 0.035, 0.72);
      const labGroundGeo = new T.PlaneGeometry(100, 100);
      const labGroundMat = new T.MeshStandardMaterial({ map: labTex.map, roughnessMap: labTex.roughnessMap, bumpMap: labTex.bumpMap, bumpScale: 0.008, roughness: 1.0, metalness: 0.06 });
      const labGround = new T.Mesh(labGroundGeo, labGroundMat);
      labGround.position.z = -0.001; labGround.receiveShadow = true;
      const labGroup = new T.Group(); labGroup.add(labGround);
      const railMat = new T.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.55, metalness: 0.4 });
      const arenaHalf = 2.0, railH = 0.04, railT = 0.035;
      for (const [x, y, w, d] of [[0, -arenaHalf, arenaHalf * 2, railT], [0, arenaHalf, arenaHalf * 2, railT], [-arenaHalf, 0, railT, arenaHalf * 2], [arenaHalf, 0, railT, arenaHalf * 2]]) {
        const g = new T.BoxGeometry(w, d, railH);
        const rail = new T.Mesh(g, railMat);
        rail.position.set(x, y, railH / 2); rail.castShadow = true; rail.receiveShadow = true;
        labGroup.add(rail); extraDisposables.push(g);
      }
      const postMat = new T.MeshStandardMaterial({ color: 0xfb4903, roughness: 0.4, metalness: 0.2 });
      const postGeo = new T.CylinderGeometry(0.032, 0.038, 0.16, 16);
      postGeo.rotateX(Math.PI / 2);
      for (const sx of [-1, 1]) for (const sy of [-1, 1]) {
        const post = new T.Mesh(postGeo, postMat);
        post.position.set(sx * arenaHalf, sy * arenaHalf, 0.08); post.castShadow = true;
        labGroup.add(post);
      }
      const labSky = makeCadSkyDome(T, '#243447', '#cbd5e1', '#64748b');
      labGroup.add(labSky);
      scene.add(labGroup);

      // Z-up Outdoor environment: procedural grass terrain + horizon hills + daylight sky dome
      const outTex = makeCadTileTextures(T, renderer, '#5c7c47', null, 0.08, 0.92);
      const outGroundGeo = new T.PlaneGeometry(120, 120);
      const outGroundMat = new T.MeshStandardMaterial({ map: outTex.map, roughnessMap: outTex.roughnessMap, bumpMap: outTex.bumpMap, bumpScale: 0.025, roughness: 1.0, metalness: 0.0 });
      const outGround = new T.Mesh(outGroundGeo, outGroundMat);
      outGround.position.z = -0.001; outGround.receiveShadow = true;
      const outdoorGroup = new T.Group(); outdoorGroup.add(outGround);
      const hillMat = new T.MeshStandardMaterial({ color: 0x4b6344, roughness: 0.95, metalness: 0.0 });
      for (let i = 0; i < 12; i++) {
        const a = (i / 12) * Math.PI * 2, dist = 28 + (i % 3) * 8, r = 6 + (i % 4) * 2.5, h = 3 + (i % 3) * 2.2;
        const g = new T.ConeGeometry(r, h, 7); g.rotateX(Math.PI / 2);
        const hill = new T.Mesh(g, hillMat);
        hill.position.set(Math.cos(a) * dist, Math.sin(a) * dist, h / 2 - 0.5);
        outdoorGroup.add(hill); extraDisposables.push(g);
      }
      const outSky = makeCadSkyDome(T, '#2563eb', '#cfe6ff', '#5c7c47');
      outdoorGroup.add(outSky);
      scene.add(outdoorGroup);

      const labEnvMap = makeCadEnvMap(T, renderer, '#e2e8f0', '#94a3b8', '#334155');
      const outdoorEnvMap = makeCadEnvMap(T, renderer, '#60a5fa', '#e0f2fe', '#4d6b3f');
      extraDisposables.push(labTex.map, labTex.roughnessMap, labTex.bumpMap, labGroundGeo, labGroundMat, railMat, postMat, postGeo, labSky.geometry, labSky.material, outTex.map, outTex.roughnessMap, outTex.bumpMap, outGroundGeo, outGroundMat, hillMat, outSky.geometry, outSky.material, labEnvMap, outdoorEnvMap);

      const {bodies, geometries, metal} = window.SurgeRobotModel.build(T, model, renderer);
      extraDisposables.push(metal);
      scene.add(...bodies);
      cadView = {renderer, scene, bodies, geometries, grid, labGroup, outdoorGroup, hemi, keyLight, rimLight, labEnvMap, outdoorEnvMap, extraDisposables, camera: new T.PerspectiveCamera(50, 1, .05, 300)};
      applyCadEnvironment(simEnvMode);
      syncObstacles();
      renderer.domElement.addEventListener('webglcontextlost', event => {
        event.preventDefault();
        cadUnavailable = true;
        disposeCad();
        requestRender();
        $('sim-model-status').textContent = '3D context lost · simplified view available. Reload to restore CAD.';
      });
      $('sim-model-status').textContent = 'Ø64 mm body · 1 head + 11 middles + 1 tail · 12 motors · Waveshare bus servo driver + ESP32 in the tail. Not printed yet; fit, load, mass and contact are unvalidated.';
      requestRender();
    } catch (_) {
      if (signal.aborted) return;
      cadUnavailable = true;
      disposeCad();
      $('sim-model-status').textContent = 'CAD view unavailable · simplified model shown. Assembly, mass and contact remain illustrative.';
    } finally {
      cadLoading = false;
      cadFetch = null;
    }
  }

  function disposeCad() {
    if (!cadView) return;
    const view = cadView; cadView = null;
    view.obstacles?.dispose();
    for (const item of [...view.geometries, ...(view.extraDisposables || [])]) item.dispose?.();
    view.grid.geometry.dispose(); view.grid.material.dispose();
    view.renderer.dispose(); view.renderer.domElement.remove();
  }

  function renderCad(width, height, dpr) {
    const {renderer, scene, camera: view, bodies, keyLight} = cadView;
    if (cadView.width !== width || cadView.height !== height || cadView.dpr !== dpr) {
      renderer.setPixelRatio(Math.min(2, dpr)); renderer.setSize(width, height, false);
      cadView.width = width; cadView.height = height; cadView.dpr = dpr;
      view.fov = 2 * Math.atan(height / 960) * 180 / Math.PI;
      view.aspect = width / height; view.updateProjectionMatrix();
    }
    cadView.grid.position.set(Math.round(camera.target.x * 2) / 2, Math.round(camera.target.y * 2) / 2, 0);
    if (keyLight) {
      keyLight.target.position.set(camera.target.x, camera.target.y, 0);
      keyLight.position.set(camera.target.x + (simEnvMode === 'outdoor' ? 4 : 2), camera.target.y + (simEnvMode === 'outdoor' ? -4 : -3), simEnvMode === 'outdoor' ? 7 : 5);
    }
    const cp = Math.cos(-camera.pitch), sp = Math.sin(-camera.pitch), cy = Math.cos(camera.yaw), sy = Math.sin(camera.yaw);
    const distance = camera.distance * (camera.settle || 1);
    view.position.set(camera.target.x + sy * cp * distance, camera.target.y - cy * cp * distance, camera.target.z + sp * distance);
    view.up.set(-sy * sp, cy * sp, cp); view.lookAt(camera.target.x, camera.target.y, camera.target.z);
    bodies.forEach((body, i) => {
      const pose = simulationPoses?.[i];
      body.position.set(...(pose?.position || simulationLinks?.[i] || body.userData.neutralPosition));
      body.quaternion.set(...(pose?.quaternion || [0, 0, 0, 1]));
    });
    renderer.render(scene, view);
  }

  // Bind Environment dropdown inside Gen 3 toolbar
  const simEnvSelect = $('sim-env-mode');
  if (simEnvSelect) {
    simEnvSelect.value = simEnvMode;
    simEnvSelect.addEventListener('change', () => applyCadEnvironment(simEnvSelect.value));
  }

  // 6. Interactive 3D Perspective Canvas Engine
  function initCanvas() {
    const canvas = $('gen3SimCanvas');
    if (!canvas) return;

    const activePointers = new Map();
    let initialPointersDist = 0;
    let drawingPointer = null;
    let initialCameraDist = 2.2;

    // Keyboard controls for 3D Camera
    canvas.addEventListener('keydown', e => {
      if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', '+', '=', '-'].includes(e.key)) e.preventDefault();
      if (e.shiftKey && ['ArrowUp', 'ArrowDown'].includes(e.key)) {
        cameraMode = 'free'; $('sim-camera-mode').value = cameraMode;
      }
      if (['+', '='].includes(e.key)) camera.distance = Math.max(.8, camera.distance * .9);
      if (e.key === '-') camera.distance = Math.min(150, camera.distance * 1.1);
      if (e.key === 'ArrowLeft') {
        camera.yaw -= 0.05;
        updateCameraHUD();
      } else if (e.key === 'ArrowRight') {
        camera.yaw += 0.05;
        updateCameraHUD();
      } else if (e.key === 'ArrowUp') {
        if (e.shiftKey) {
          camera.target.x += 0.05;
        } else {
          camera.pitch = Math.min(0.2, camera.pitch + 0.05);
        }
        updateCameraHUD();
      } else if (e.key === 'ArrowDown') {
        if (e.shiftKey) {
          camera.target.x -= 0.05;
        } else {
          camera.pitch = Math.max(-1.4, camera.pitch - 0.05);
        }
        updateCameraHUD();
      } else if (e.key === 'Home') {
        resetCamera();
      }
      updateCameraHUD();
    });

    // Camera action buttons
    document.querySelectorAll('[data-camera]').forEach(btn => {
      btn.addEventListener('click', () => {
        const action = btn.dataset.camera;
        if (action === 'zoom-in') {
          camera.distance = Math.max(0.8, camera.distance * 0.9);
        } else if (action === 'zoom-out') {
          camera.distance = Math.min(150, camera.distance * 1.1);
        } else if (action === 'reset') {
          resetCamera();
        }
        updateCameraHUD();
      });
    });

    // Pointer events (unifies mouse and touch with pointer capture)
    canvas.addEventListener('pointerdown', e => {
      if (camera.settleFrom) endCameraSettle();
      if (routeDrawing && e.button === 0) {
        e.preventDefault();
        drawingPointer = e.pointerId;
        canvas.setPointerCapture?.(e.pointerId);
        const point = groundPoint(e, canvas);
        if (point && routeDraft.length < 500) setRouteDraft([...routeDraft, point]);
        return;
      }
      activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (typeof canvas.setPointerCapture === 'function') {
        canvas.setPointerCapture(e.pointerId);
      }
      if (activePointers.size === 1) {
        camera.isDragging = true;
        camera.dragButton = e.button;
        camera.lastMouseX = e.clientX;
        camera.lastMouseY = e.clientY;
        if (canvas.style) canvas.style.cursor = 'grabbing';
      } else if (activePointers.size === 2) {
        const pts = Array.from(activePointers.values());
        initialPointersDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        initialCameraDist = camera.distance;
      }
    });

    canvas.addEventListener('pointermove', e => {
      if (routeDrawing && drawingPointer === e.pointerId) {
        const point = groundPoint(e, canvas), last = routeDraft.at(-1);
        if (point && routeDraft.length < 500 && (!last || Math.hypot(point[0] - last[0], point[1] - last[1]) > .03)) setRouteDraft([...routeDraft, point]);
        return;
      }
      if (activePointers.has(e.pointerId)) {
        activePointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
      }
      if (activePointers.size === 2) {
        const pts = Array.from(activePointers.values());
        const currentDist = Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y);
        if (initialPointersDist > 0 && currentDist > 0) {
          camera.distance = Math.max(0.8, Math.min(150, initialCameraDist * (initialPointersDist / currentDist)));
          updateCameraHUD();
        }
        return;
      }
      if (!camera.isDragging || activePointers.size === 0) return;
      const dx = e.clientX - camera.lastMouseX;
      const dy = e.clientY - camera.lastMouseY;
      camera.lastMouseX = e.clientX;
      camera.lastMouseY = e.clientY;

      if (camera.dragButton === 0 && !e.shiftKey) {
        camera.yaw -= dx * 0.008;
        camera.pitch = Math.max(-1.4, Math.min(0.2, camera.pitch + dy * 0.008));
      } else {
        cameraMode = 'free'; $('sim-camera-mode').value = cameraMode;
        const cosY = Math.cos(camera.yaw);
        const sinY = Math.sin(camera.yaw);
        camera.target.x += (-sinY * dx + cosY * dy) * 0.002 * (camera.distance / 2);
        camera.target.y += (cosY * dx + sinY * dy) * 0.002 * (camera.distance / 2);
      }
      updateCameraHUD();
    });

    canvas.addEventListener('pointerup', e => {
      if (drawingPointer === e.pointerId) drawingPointer = null;
      if (typeof canvas.releasePointerCapture === 'function' && canvas.hasPointerCapture?.(e.pointerId)) {
        canvas.releasePointerCapture(e.pointerId);
      }
      activePointers.delete(e.pointerId);
      if (activePointers.size === 1) {
        camera.isDragging = true;
        const remaining = Array.from(activePointers.values())[0];
        camera.lastMouseX = remaining.x;
        camera.lastMouseY = remaining.y;
      } else if (activePointers.size === 0) {
        camera.isDragging = false;
        if (canvas.style) canvas.style.cursor = 'grab';
      }
    });

    function cancelCameraDrag(e) {
      drawingPointer = null;
      if (e && e.pointerId != null) {
        activePointers.delete(e.pointerId);
      } else {
        activePointers.clear();
      }
      if (activePointers.size === 1) {
        camera.isDragging = true;
        const remaining = Array.from(activePointers.values())[0];
        camera.lastMouseX = remaining.x;
        camera.lastMouseY = remaining.y;
      } else if (activePointers.size === 0) {
        camera.isDragging = false;
        if (canvas.style) canvas.style.cursor = 'grab';
      }
    }

    canvas.addEventListener('pointercancel', cancelCameraDrag);
    canvas.addEventListener('lostpointercapture', cancelCameraDrag);
    window.addEventListener('blur', () => {
      camera.isDragging = false;
      activePointers.clear();
      if (canvas.style) canvas.style.cursor = 'grab';
    });

    canvas.addEventListener('wheel', e => {
      e.preventDefault();
      const zoomFactor = e.deltaY > 0 ? 1.08 : 0.92;
      camera.distance = Math.max(0.8, Math.min(150, camera.distance * zoomFactor));
      updateCameraHUD();
    }, { passive: false });

    updateCameraHUD();
  }

  function endCameraSettle() { camera.settleFrom = 0; camera.settle = 1; }

  // Every camera change calls this, so it also ends the settle animation.
  function updateCameraHUD() {
    if (camera.settleFrom) endCameraSettle();
    const viewEl = $('hud-cam-view');
    if (viewEl) viewEl.textContent = cameraMode === 'follow' ? 'Follow ID 1 head' : cameraMode === 'overview' ? 'Route overview' : 'Free camera';
    const anglesEl = $('hud-cam-angles');
    if (anglesEl) {
      const yawDeg = Math.round(camera.yaw * 180 / Math.PI) % 360;
      const pitchDeg = Math.round(camera.pitch * 180 / Math.PI);
      const zoom = (1.6 / camera.distance).toFixed(1);
      anglesEl.textContent = `Yaw ${yawDeg}° | Pitch ${pitchDeg}° | Zoom ${zoom}x`;
    }
    if (typeof requestRender === 'function') requestRender();
  }

  // 3D Math & Projection
  function project3D(x, y, z, width, height) {
    // Translate relative to camera target
    const tx = x - camera.target.x;
    const ty = y - camera.target.y;
    const tz = z - camera.target.z;

    // Rotate by camera yaw around Z
    const cosY = Math.cos(-camera.yaw);
    const sinY = Math.sin(-camera.yaw);
    const x1 = tx * cosY - ty * sinY;
    const y1 = tx * sinY + ty * cosY;
    const z1 = tz;

    // Rotate by camera pitch around X
    const cosP = Math.cos(-camera.pitch);
    const sinP = Math.sin(-camera.pitch);
    const x2 = x1;
    const y2 = y1 * cosP - z1 * sinP;
    const z2 = y1 * sinP + z1 * cosP;

    // Camera offset along depth (Y2 is depth in standard OpenGL-ish view)
    const depth = y2 + camera.distance * (camera.settle || 1);
    if (depth < 0.1) return null; // behind camera

    // Perspective projection
    const fov = 480; // focal length in pixels
    const u = (x2 / depth) * fov + width / 2;
    const v = (-z2 / depth) * fov + height / 2;

    return { u, v, depth, scale: fov / depth };
  }

  function samplePresentation(sample, nowMs) {
    const isAvail = typeof snapshotAvailable !== 'undefined' ? snapshotAvailable : false;
    const nowSec = (nowMs != null ? nowMs : Date.now()) / 1000.0;
    if (!isAvail || !sample || sample.valid === false || !Number.isFinite(sample.at)) {
      return { label: 'Stale (no valid sample)', stale: true };
    }
    const age = Math.max(0, nowSec - sample.at);
    if (age > 1.0) {
      return { label: `Stale (${age.toFixed(1)} s old)`, stale: true };
    }
    return { label: `Sampled · ${age.toFixed(1)} s old`, stale: false };
  }

  // Main Render Loop
  // Rewriting identical text every frame still forces style work; write only on change.
  function setText(el, value) {
    if (String(el.textContent) !== String(value)) el.textContent = value;
  }

  function requestRender() {
    needsRender = true;
    if (!isRenderRunning && (typeof isSimulationVisible !== 'function' || isSimulationVisible())) {
      isRenderRunning = true;
      animFrameId = requestAnimationFrame(renderLoop);
    }
  }

  // Skip the canvas draw while it is scrolled out of view; telemetry keeps updating.
  let simCanvasOnScreen = true;
  function isCadViewportVisible() {
    const bounds = $('gen3SimCanvas').getBoundingClientRect();
    return bounds.height > 0 && bounds.top < innerHeight && bounds.bottom > 0;
  }
  if (typeof IntersectionObserver !== 'undefined' && typeof document !== 'undefined') {
    document.addEventListener('DOMContentLoaded', () => {
      const canvas = $('gen3SimCanvas');
      if (canvas) {
        new IntersectionObserver(([entry]) => {
          simCanvasOnScreen = entry.isIntersecting;
          if (simCanvasOnScreen && isSimulationVisible()) {
            void loadCadVisuals();
            requestRender();
          }
        }).observe(canvas);
        if (typeof ResizeObserver !== 'undefined') {
          new ResizeObserver(() => requestRender()).observe(canvas);
        }
      }
    });
  }

  function updateTelemetryReadouts() {
    const samples = typeof measuredSamples !== 'undefined' ? measuredSamples : [];
    const nowMs = Date.now();
    const cache = typeof telemetryEls !== 'undefined' ? telemetryEls : null;
    for (let i = 0; i < JOINT_SPECS.length; i++) {
      const joint = JOINT_SPECS[i];
      const els = cache && cache[i];
      const ang = currentAngles[i];
      const sample = samples[i];
      const angEl = els ? els.angEl : $(`sim-ang-${joint.id}`);
      const cntEl = els ? els.cntEl : $(`sim-cnt-${joint.id}`);
      const barEl = els ? els.barEl : $(`sim-bar-${joint.id}`);
      const sampleEl = els ? els.sampleEl : $(`sim-sample-${joint.id}`);
      if (angEl) {
        if (!sample) setText(angEl, 'Neutral (not measured)');
        else setText(angEl, `${ang >= 0 ? '+' : ''}${ang.toFixed(1)}°`);
      }
      if (cntEl) {
        if (!sample) setText(cntEl, '-- (unsampled)');
        else setText(cntEl, sample.position != null ? sample.position : Math.round(joint.zero + joint.sign * ang * COUNTS_PER_DEGREE));
      }
      if (barEl) {
        const pct = Math.max(0, Math.min(100, ((ang + 120) / 240) * 100));
        if (barEl.style.width !== `${pct}%`) barEl.style.width = `${pct}%`;
      }
      if (sampleEl) {
        setText(sampleEl, samplePresentation(sample, nowMs).label);
      }
    }
  }

  function renderLoop(now) {
    if (typeof isSimulationVisible === 'function' && !isSimulationVisible()) {
      if (typeof isRenderRunning !== 'undefined') isRenderRunning = false;
      if (typeof animFrameId !== 'undefined') animFrameId = null;
      return;
    }
    const dt = Math.min(0.1, (now - lastFrameTime) / 1000.0);
    lastFrameTime = now;

    // Fallback for isolated tests without cached telemetry elements.
    if (typeof telemetryEls === 'undefined') {
      updateTelemetryReadouts();
    }

    let following = false;
    if (cameraMode === 'follow' && (typeof routeDrawing === 'undefined' || !routeDrawing) && (typeof camera === 'undefined' || !camera.isDragging) && typeof simulationHead !== 'undefined' && simulationHead) {
      const p = simulationHead.position;
      const tz = Math.max(.08, p[2]);
      const dx = p[0] - camera.target.x, dy = p[1] - camera.target.y, dz = tz - camera.target.z;
      if (Math.abs(dx) > 0.0005 || Math.abs(dy) > 0.0005 || Math.abs(dz) > 0.0005) {
        const alpha = 1 - Math.exp(-8 * Math.max(0, dt));
        camera.target.x += dx * alpha;
        camera.target.y += dy * alpha;
        camera.target.z += dz * alpha;
        if (typeof needsRender !== 'undefined') needsRender = true;
        following = true;
      }
    }
    const settling = typeof camera !== 'undefined' && camera.settleFrom;
    if (settling) {
      const left = 1 - Math.min(1, Math.max(0, (now - camera.settleFrom) / 700));
      camera.settle = 1 + 0.065 * left ** 3;
      if (!left) camera.settleFrom = 0;
      needsRender = true;
    }
    if (simCanvasOnScreen && (typeof needsRender === 'undefined' || needsRender)) {
      if (typeof needsRender !== 'undefined') needsRender = false;
      draw3DScene();
    }

    const keepSpinning = simCanvasOnScreen && (following || settling ||
      (typeof camera !== 'undefined' && camera.isDragging) ||
      (typeof routeDrawing !== 'undefined' && routeDrawing));
    if (keepSpinning) {
      if (typeof isRenderRunning !== 'undefined') isRenderRunning = true;
      const id = requestAnimationFrame(renderLoop);
      if (typeof animFrameId !== 'undefined') animFrameId = id;
    } else {
      if (typeof isRenderRunning !== 'undefined') isRenderRunning = false;
      if (typeof animFrameId !== 'undefined') animFrameId = null;
    }
  }

  // Draw Scene on Canvas
  function draw3DScene() {
    const canvas = $('gen3SimCanvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // Canvas sizing (respect High-DPI)
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const width = rect.width;
    const height = rect.height;

    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }

    ctx.save();
    ctx.scale(dpr, dpr);

    ctx.clearRect(0, 0, width, height);
    if (!cadView) {
    ctx.fillStyle = '#0f172a';
    ctx.fillRect(0, 0, width, height);

    // Subtle vignette
    const grad = ctx.createRadialGradient(width / 2, height / 2, 80, width / 2, height / 2, width * 0.7);
    grad.addColorStop(0, 'rgba(30, 41, 59, 0.6)');
    grad.addColorStop(1, 'rgba(15, 23, 42, 0.95)');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, width, height);

    }
    if (cadView) renderCad(width, height, dpr);
    // 1. Draw 3D Ground Grid at Z = 0
    if (!cadView) drawGroundGrid(ctx, width, height);

    // The simulator publishes actual world-space link centers; neutral is shown before the first run.
    const positions = simulationLinks || cadView?.bodies.map(body => body.userData.neutralPosition) || Array.from({ length: JOINT_SPECS.length + 1 }, (_, i) => [-0.05 - i * 0.1, 0, 0.04]);
    const segments = positions.map((position, i) => ({
      index: i, isHead: i === 0, isDriver: i === positions.length - 1, joint: i ? JOINT_SPECS[i - 1] : null,
      x: position[0], y: position[1], z: position[2]
    }));

    drawRouteOverlay(ctx, width, height);
    // 3. Draw Ground Shadows
    ctx.fillStyle = 'rgba(0, 0, 0, 0.35)';
    for (let i = 0; !cadView && i < segments.length - 1; i++) {
      const p1 = project3D(segments[i].x, segments[i].y, 0.002, width, height);
      const p2 = project3D(segments[i + 1].x, segments[i + 1].y, 0.002, width, height);
      if (p1 && p2) {
        ctx.beginPath();
        ctx.lineWidth = Math.max(2, 10 * p1.scale / 480);
        ctx.strokeStyle = 'rgba(0, 0, 0, 0.4)';
        ctx.lineCap = 'round';
        ctx.moveTo(p1.u, p1.v);
        ctx.lineTo(p2.u, p2.v);
        ctx.stroke();
      }
    }

    // 4. Sort and Draw Robot Links & Joints in 3D Perspective (Painter's Algorithm)
    const drawElements = [];

    for (let i = 0; i < segments.length - 1; i++) {
      const s1 = segments[i];
      const s2 = segments[i + 1];
      const midX = (s1.x + s2.x) / 2;
      const midY = (s1.y + s2.y) / 2;
      const midZ = (s1.z + s2.z) / 2;
      const projMid = project3D(midX, midY, midZ, width, height);

      if (projMid) {
        drawElements.push({
          type: 'link',
          depth: projMid.depth,
          from: s1,
          to: s2,
          joint: s2.joint,
          index: i
        });
      }
    }

    // Also add joint markers
    for (let i = 0; i < segments.length; i++) {
      const s = segments[i];
      const proj = project3D(s.x, s.y, s.z, width, height);
      if (proj) {
        drawElements.push({
          type: 'joint',
          depth: proj.depth,
          segment: s
        });
      }
    }

    // Sort by depth descending (furthest first)
    drawElements.sort((a, b) => b.depth - a.depth);

    // Draw elements
    drawElements.forEach(el => {
      if (el.type === 'link' && !cadView) {
        drawLinkSegment(ctx, el.from, el.to, el.joint, width, height);
      } else if (el.type === 'joint' && (!cadView || el.segment.isHead || el.segment.isDriver)) {
        drawJointNode(ctx, el.segment, width, height);
      }
    });

    ctx.restore();
  }

  // Draw 3D Perspective Ground Grid
  function drawGroundGrid(ctx, width, height) {
    const gridRange = 5;
    const step = 0.5;
    const originX = Math.round(camera.target.x / step) * step;
    const originY = Math.round(camera.target.y / step) * step;

    ctx.lineWidth = 1;

    for (let a = -gridRange; a <= gridRange; a += step) {
      for (let b = -gridRange; b < gridRange; b += step) {
        for (const horizontal of [false, true]) {
          const p1 = project3D(originX + (horizontal ? b : a), originY + (horizontal ? a : b), 0, width, height);
          const p2 = project3D(originX + (horizontal ? b + step : a), originY + (horizontal ? a : b + step), 0, width, height);
          if (!p1 || !p2) continue;
          ctx.strokeStyle = 'rgba(148,163,184,0.18)';
          ctx.beginPath(); ctx.moveTo(p1.u, p1.v); ctx.lineTo(p2.u, p2.v); ctx.stroke();
        }
      }
    }
  }

  // Draw Link Segment Capsule
  function drawLinkSegment(ctx, s1, s2, joint, width, height) {
    const p1 = project3D(s1.x, s1.y, s1.z, width, height);
    const p2 = project3D(s2.x, s2.y, s2.z, width, height);
    if (!p1 || !p2) return;

    const isPitch = joint && joint.axis === 'pitch';
    const strokeColor = isPitch ? '#10b981' : '#06b6d4';
    const glowColor = isPitch ? 'rgba(16, 185, 129, 0.25)' : 'rgba(6, 182, 212, 0.25)';

    const avgScale = (p1.scale + p2.scale) / 2;
    const linkWidth = Math.max(4, 18 * avgScale / 480);

    // Glow outline
    ctx.beginPath();
    ctx.lineWidth = linkWidth + 4;
    ctx.strokeStyle = glowColor;
    ctx.lineCap = 'round';
    ctx.moveTo(p1.u, p1.v);
    ctx.lineTo(p2.u, p2.v);
    ctx.stroke();

    // Solid body
    ctx.beginPath();
    ctx.lineWidth = linkWidth;
    ctx.strokeStyle = strokeColor;
    ctx.lineCap = 'round';
    ctx.moveTo(p1.u, p1.v);
    ctx.lineTo(p2.u, p2.v);
    ctx.stroke();

    // Central core highlight
    ctx.beginPath();
    ctx.lineWidth = Math.max(1, linkWidth * 0.35);
    ctx.strokeStyle = '#ffffff';
    ctx.lineCap = 'round';
    ctx.moveTo(p1.u, p1.v);
    ctx.lineTo(p2.u, p2.v);
    ctx.stroke();
  }

  // Draw Joint Articulation Node
  function drawJointNode(ctx, s, width, height) {
    const p = project3D(s.x, s.y, s.z, width, height);
    if (!p) return;

    const radius = Math.max(3, (s.isHead ? 11 : 8) * p.scale / 480);

    ctx.beginPath();
    ctx.arc(p.u, p.v, radius, 0, Math.PI * 2);

    if (s.isHead) {
      ctx.fillStyle = '#fbbf24'; // amber/gold head
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = '#000000';
      ctx.stroke();
    } else if (s.isDriver) {
      ctx.fillStyle = '#55db9c'; ctx.fill();
      ctx.strokeStyle = '#000'; ctx.lineWidth = 2; ctx.stroke();
    } else {
      const isPitch = s.joint && s.joint.axis === 'pitch';
      ctx.fillStyle = isPitch ? '#059669' : '#0284c7';
      ctx.fill();
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = '#ffffff';
      ctx.stroke();

      // ID label if zoomed close
      if (p.scale > 380 && s.joint) {
        ctx.fillStyle = '#ffffff';
        ctx.font = 'bold 11px monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(s.joint.id, p.u, p.v);
      }
    }
  }

  function syncSimulationActivity() {
    const visible = isSimulationVisible();
    if (visible) {
      if (!wasSimVisible) {
        currentAngles.fill(0);
        const stateEl = $('hud-sim-state');
        if (stateEl) stateEl.textContent = 'Updating…';
      }
      if (simCanvasOnScreen && isCadViewportVisible()) void loadCadVisuals();
      if (typeof needsRender !== 'undefined') needsRender = true;
      if (!isRenderRunning) {
        isRenderRunning = true;
        animFrameId = requestAnimationFrame(renderLoop);
      }
    } else {
      if (animFrameId) {
        cancelAnimationFrame(animFrameId);
        animFrameId = null;
      }
      isRenderRunning = false;
    }
    wasSimVisible = visible;
  }

  if (typeof document !== 'undefined') {
    window.addEventListener('pagehide', () => { cadFetch?.abort(); disposeCad(); });
    window.addEventListener('pageshow', event => { if (event.persisted) syncSimulationActivity(); });
    document.addEventListener('visibilitychange', syncSimulationActivity);
    if (typeof window !== 'undefined') {
      window.addEventListener('hashchange', () => setTimeout(syncSimulationActivity, 0));
    }
    const simPanelEl = typeof $ === 'function' ? $('panel-simulation') : null;
    if (simPanelEl && typeof MutationObserver !== 'undefined') {
      const observer = new MutationObserver(() => syncSimulationActivity());
      observer.observe(simPanelEl, { attributes: true, attributeFilter: ['class', 'style', 'hidden'] });
    }
    document.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => setTimeout(syncSimulationActivity, 0));
    });
  }

  // Self-initialization when DOM is ready
  if (typeof document !== 'undefined') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', init);
    } else {
      init();
    }
  }
})();
