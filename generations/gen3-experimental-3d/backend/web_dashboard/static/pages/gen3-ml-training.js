'use strict';
/* Gen 3 ML Training Workspace: 3b1b-inspired multi-gait MLP animator + CEM what-changed summary. */
(function () {
  const STORAGE_KEY = 'surge_gen3_ml_nn_v1';
  const LAYER_SIZES = [4, 6, 6, 4];
  const INPUT_LABELS = ['Stage', 'Friction μ', 'Latency τ', 'Speed'];
  const OUTPUT_LABELS = ['Yaw°', 'Pitch°', 'Freq Hz', 'Lag°'];
  const SNAKE_CATERPILLAR = 'snake_caterpillar';

  const BASELINE_PARAMS = {
    snake_caterpillar: { yaw: 35, pitch: 10, bias: 0, frequency: 0.30, lag: 60, offset: 30 },
    caterpillar_pitch: { yaw: 0, pitch: 25, bias: 0, frequency: 0.30, lag: 72, offset: 0 },
    caterpillar_reverse: { yaw: 0, pitch: 25, bias: 0, frequency: 0.35, lag: -72, offset: 0 },
    lateral_undulation: { yaw: 35, pitch: 0, bias: 0, frequency: 0.35, lag: 72, offset: 0 },
    lateral_undulation_curve: { yaw: 42, pitch: 0, bias: 5, frequency: 0.42, lag: 85, offset: 0 },
    reverse_undulation: { yaw: 35, pitch: 0, bias: 0, frequency: -0.35, lag: 72, offset: 0 },
    sidewinding_right: { yaw: 32, pitch: 14, bias: 0, frequency: 0.32, lag: 90, offset: 90 },
    sidewinding_left: { yaw: 32, pitch: 14, bias: 0, frequency: 0.32, lag: 90, offset: -90 },
    lateral_rolling: { yaw: 28, pitch: 28, bias: 0, frequency: 0.25, lag: 0, offset: 90 },
    rolling_mirror: { yaw: 25, pitch: 25, bias: 0, frequency: 0.35, lag: 0, offset: -90 },
    corkscrew: { yaw: 30, pitch: 30, bias: 0, frequency: 0.38, lag: 108, offset: 90 },
    sinus_lifting: { yaw: 25, pitch: 30, bias: 0, frequency: 0.38, lag: 90, offset: 0 },
    sinus_lift_2_1: { yaw: 38, pitch: 18, bias: 0, frequency: 0.35, lag: 65, offset: -90, pitch_freq_ratio: 2.0 },
    tripod_caterpillar: { yaw: 0, pitch: 24, bias: 0, frequency: 0.30, lag: 85, offset: 0 },
    rectilinear_creep: { yaw: 0, pitch: 12, bias: 5, frequency: 0.20, lag: 60, offset: 0 },
    rectilinear_high_arch: { yaw: 0, pitch: 28, bias: 10, frequency: 0.25, lag: 90, offset: 0 },
    diagonal_sidewind_right: { yaw: 35, pitch: 20, bias: 0, frequency: 0.30, lag: 72, offset: 45 },
    diagonal_sidewind_left: { yaw: 35, pitch: 20, bias: 0, frequency: 0.30, lag: 72, offset: -45 },
    high_wavenumber_slither: { yaw: 35, pitch: 8, bias: 0, frequency: 0.35, lag: 135, offset: -90, pitch_freq_ratio: 2.0 },
    escape_undulation: { yaw: 50, pitch: 0, bias: 0, frequency: 0.45, lag: 72, offset: 0 },
    sinus_lift_2_1_turn: { yaw: 36, pitch: 16, bias: 12, frequency: 0.32, lag: 65, offset: -90, pitch_freq_ratio: 2.0 },
    isotropic_tripod_arch: { yaw: 18, pitch: 26, bias: 0, frequency: 0.25, lag: 90, offset: 45 },
    channel_concertina: { yaw: 42, pitch: 15, bias: 0, frequency: 0.25, lag: 108, offset: 0 },
    self_learn_forward: { yaw: 40, pitch: 20, bias: 0, frequency: 0.35, lag: 70, offset: -90, pitch_freq_ratio: 2.0 },
    serpenoid_3d: { yaw: 35, pitch: 20, bias: 0, frequency: 0.38, lag: 72, offset: 90 },
    turning_yaw: { yaw: 30, pitch: 15, bias: 18, frequency: 0.35, lag: 72, offset: 90 },
    taper_overrides: { yaw: 35, pitch: 20, bias: 0, frequency: 0.38, lag: 72, offset: 90 },
    closed_loop_residual: { yaw: 38.55, pitch: 0, bias: 0, frequency: 0.37, lag: 58.08, offset: 0 },
  };

  const DEFAULT_TARGETS = {
    caterpillar_pitch: { yaw: 0, pitch: 40.29, frequency: 0.33, lag: 63.64, offset: 0, bias: 0, forward_m: 0.726 },
    caterpillar_reverse: { yaw: 0, pitch: 25.0, frequency: 0.40, lag: -72.0, offset: 0, bias: 0, forward_m: -1.24 },
    lateral_undulation: { yaw: 38.55, pitch: 0, frequency: 0.37, lag: 58.08, offset: 0, bias: 0, forward_m: 1.124 },
    lateral_undulation_curve: { yaw: 45.0, pitch: 0, frequency: 0.50, lag: 90.0, offset: 0, bias: 5.0, forward_m: 1.57 },
    reverse_undulation: { yaw: 37.40, pitch: 0, frequency: -0.41, lag: 70.53, offset: 0, bias: 0, forward_m: -0.995 },
    sidewinding_right: { yaw: 34.55, pitch: 12.69, frequency: 0.28, lag: 56.17, offset: 90, bias: 0, forward_m: -0.800 },
    sidewinding_left: { yaw: 33.44, pitch: 8.95, frequency: 0.38, lag: 72.82, offset: -90, bias: 0, forward_m: 0.939 },
    lateral_rolling: { yaw: 19.63, pitch: 24.94, frequency: 0.36, lag: 0, offset: 90, bias: 0, forward_m: 0.550 },
    rolling_mirror: { yaw: 25.0, pitch: 25.0, frequency: 0.40, lag: 0, offset: -90, bias: 0, forward_m: 0.97 },
    corkscrew: { yaw: 30.0, pitch: 30.0, frequency: 0.40, lag: 108.0, offset: 90, bias: 0, forward_m: 0.63 },
    sinus_lifting: { yaw: 25.0, pitch: 30.0, frequency: 0.40, lag: 90.0, offset: 0, bias: 0, forward_m: 1.00 },
    sinus_lift_2_1: { yaw: 38.0, pitch: 18.0, frequency: 0.35, lag: 65.0, offset: -90.0, bias: 0, pitch_freq_ratio: 2.0, forward_m: 0.65 },
    tripod_caterpillar: { yaw: 0.0, pitch: 24.0, frequency: 0.30, lag: 85.0, offset: 0.0, bias: 0, forward_m: 0.45 },
    rectilinear_creep: { yaw: 0.0, pitch: 12.0, frequency: 0.20, lag: 60.0, offset: 0.0, bias: 5.0, forward_m: 0.35 },
    rectilinear_high_arch: { yaw: 0.0, pitch: 28.0, frequency: 0.25, lag: 90.0, offset: 0.0, bias: 10.0, forward_m: 0.60 },
    diagonal_sidewind_right: { yaw: 35.0, pitch: 20.0, frequency: 0.30, lag: 72.0, offset: 45.0, bias: 0.0, forward_m: 0.70 },
    diagonal_sidewind_left: { yaw: 35.0, pitch: 20.0, frequency: 0.30, lag: 72.0, offset: -45.0, bias: 0.0, forward_m: 0.70 },
    high_wavenumber_slither: { yaw: 35.0, pitch: 8.0, frequency: 0.35, lag: 135.0, offset: -90.0, bias: 0.0, pitch_freq_ratio: 2.0, forward_m: 0.85 },
    escape_undulation: { yaw: 50.0, pitch: 0.0, frequency: 0.45, lag: 72.0, offset: 0.0, bias: 0.0, forward_m: 1.35 },
    sinus_lift_2_1_turn: { yaw: 36.0, pitch: 16.0, frequency: 0.32, lag: 65.0, offset: -90.0, bias: 12.0, pitch_freq_ratio: 2.0, forward_m: 0.55 },
    isotropic_tripod_arch: { yaw: 18.0, pitch: 26.0, frequency: 0.25, lag: 90.0, offset: 45.0, bias: 0.0, forward_m: 0.50 },
    channel_concertina: { yaw: 42.0, pitch: 15.0, frequency: 0.25, lag: 108.0, offset: 0.0, bias: 0.0, forward_m: 0.65 },
    self_learn_forward: { yaw: 40.0, pitch: 20.0, frequency: 0.35, lag: 70.0, offset: -90.0, bias: 0, pitch_freq_ratio: 2.0, forward_m: 0.80 },
    serpenoid_3d: { yaw: 47.62, pitch: 15.58, frequency: 0.45, lag: 102.98, offset: 61, bias: 0, forward_m: 0.241 },
    turning_yaw: { yaw: 27.95, pitch: 10.71, frequency: 0.42, lag: 79.16, offset: 90, bias: 38.68, forward_m: -0.854 },
    taper_overrides: { yaw: 47.62, pitch: 15.58, frequency: 0.45, lag: 102.98, offset: 61, bias: 0, forward_m: 0.331 },
    closed_loop_residual: { yaw: 38.55, pitch: 0, frequency: 0.37, lag: 58.08, offset: 0, bias: 0, forward_m: 1.124 },
  };

  const STAGE_NAMES = Object.keys(DEFAULT_TARGETS);
  let trainedStages = {};
  let untrained = new Set(STAGE_NAMES); // not trained in MuJoCo yet
  let activeTrainingStage = null;
  let lastTrainedStage = null;
  let latestCurricula = STAGE_NAMES;
  let latestArchivedOriginals = [];
  let handMade = {}; // the settings each calibration started from
  let hardcodedSet = new Set();
  let running = true; // the demo learns whenever its tab is open
  let backendRunning = false;
  const pipeline = document.querySelector('.ml-schematic-svg'); // its arrows flow while the trainer runs
  let converged = false;
  let epoch = 0;
  let phase = 'forward';
  let phaseT = 0;
  let lossHistory = [];
  let animHandle = null;
  let reducedMotion = false;
  let currentStage = 'lateral_undulation';
  let net = null;

  function xavier(rows, cols) {
    const scale = Math.sqrt(2 / (rows + cols));
    return Array.from({ length: rows }, () =>
      Array.from({ length: cols }, () => (Math.random() * 2 - 1) * scale)
    );
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({
        epoch,
        converged,
        lossHistory: lossHistory.slice(-140),
        weights: net.weights,
        biases: net.biases,
      }));
    } catch (_) { /* ignore quota */ }
  }

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return false;
      const saved = JSON.parse(raw);
      if (!Array.isArray(saved.weights) || saved.weights.length !== 3) return false;
      epoch = Number(saved.epoch) || 0;
      converged = Boolean(saved.converged);
      lossHistory = Array.isArray(saved.lossHistory) ? saved.lossHistory : [];
      net = {
        weights: saved.weights,
        biases: saved.biases,
        acts: LAYER_SIZES.map(n => new Array(n).fill(0)),
        deltas: LAYER_SIZES.map(n => new Array(n).fill(0)),
      };
      return true;
    } catch (_) {
      return false;
    }
  }

  function initNetwork(clearStorage = false) {
    if (clearStorage) {
      try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
    } else if (loadState()) {
      return;
    }
    epoch = 0;
    converged = false;
    phase = 'forward';
    phaseT = 0;
    lossHistory = [];
    net = {
      weights: [
        xavier(LAYER_SIZES[1], LAYER_SIZES[0]),
        xavier(LAYER_SIZES[2], LAYER_SIZES[1]),
        xavier(LAYER_SIZES[3], LAYER_SIZES[2]),
      ],
      biases: [
        new Array(LAYER_SIZES[1]).fill(0),
        new Array(LAYER_SIZES[2]).fill(0),
        new Array(LAYER_SIZES[3]).fill(0),
      ],
      acts: LAYER_SIZES.map(n => new Array(n).fill(0)),
      deltas: LAYER_SIZES.map(n => new Array(n).fill(0)),
    };
  }

  function targetVector(stage) {
    const src = trainedStages[stage]?.params || DEFAULT_TARGETS[stage] || BASELINE_PARAMS[stage] || DEFAULT_TARGETS.lateral_undulation;
    return [
      (Number(src.yaw) || 0) / 90,
      (Number(src.pitch) || 0) / 90,
      (Number(src.frequency) || 0.3) / 0.6,
      (Number(src.lag) || 60) / 180,
    ];
  }

  function inputVector(stage) {
    const idx = Math.max(0, STAGE_NAMES.indexOf(stage));
    return [
      idx / Math.max(1, STAGE_NAMES.length - 1),
      0.55,
      0.40,
      0.70,
    ];
  }

  function forwardOnly(stage) {
    net.acts[0] = inputVector(stage);
    for (let l = 0; l < 3; l++) {
      const W = net.weights[l];
      const b = net.biases[l];
      const prev = net.acts[l];
      const out = new Array(W.length);
      for (let i = 0; i < W.length; i++) {
        let sum = b[i];
        for (let j = 0; j < prev.length; j++) sum += W[i][j] * prev[j];
        out[i] = l < 2 ? Math.tanh(sum) : sum;
      }
      net.acts[l + 1] = out;
    }
    const yPred = net.acts[3];
    const yTrue = targetVector(stage);
    let mse = 0;
    for (let i = 0; i < yPred.length; i++) {
      const err = yPred[i] - yTrue[i];
      mse += 0.5 * err * err;
    }
    return mse / yPred.length;
  }

  function trainStep(lr) {
    // Multi-task step across all 9 curricula so switching gaits preserves learned weights.
    let totalMse = 0;
    for (const stage of STAGE_NAMES) {
      const yTrue = targetVector(stage);
      const mse = forwardOnly(stage);
      totalMse += mse;
      const yPred = net.acts[3];
      for (let i = 0; i < yPred.length; i++) {
        net.deltas[3][i] = yPred[i] - yTrue[i];
      }
      for (let l = 2; l >= 0; l--) {
        const W = net.weights[l];
        const dNext = net.deltas[l + 1];
        const aPrev = net.acts[l];
        if (l > 0) {
          const dPrev = new Array(aPrev.length).fill(0);
          for (let j = 0; j < aPrev.length; j++) {
            let sum = 0;
            for (let i = 0; i < dNext.length; i++) sum += W[i][j] * dNext[i];
            dPrev[j] = sum * (1 - aPrev[j] * aPrev[j]);
          }
          net.deltas[l] = dPrev;
        }
        for (let i = 0; i < W.length; i++) {
          net.biases[l][i] -= (lr / STAGE_NAMES.length) * dNext[i];
          for (let j = 0; j < aPrev.length; j++) {
            W[i][j] = Math.max(-2.5, Math.min(2.5, W[i][j] - (lr / STAGE_NAMES.length) * dNext[i] * aPrev[j]));
          }
        }
      }
    }

    const avgMse = totalMse / STAGE_NAMES.length;
    forwardOnly(currentStage);
    epoch += 1;
    lossHistory.push(avgMse);
    if (lossHistory.length > 140) lossHistory.shift();

    if (avgMse < 0.0005 && epoch >= 20) {
      converged = true;
      running = false;
      const toggleBtn = document.getElementById('ml-btn-toggle');
      if (toggleBtn) toggleBtn.textContent = 'Play Training';
    }
    if (epoch % 10 === 0 || converged) saveState();
    return avgMse;
  }

  function updateReadouts(mse) {
    const elEpoch = document.getElementById('ml-demo-epoch');
    const elLoss = document.getElementById('ml-metric-loss');
    const elPhase = document.getElementById('ml-demo-phase');
    const elFwd = document.getElementById('ml-metric-fwd');
    if (elLoss) elLoss.textContent = mse.toFixed(5);
    if (elEpoch) elEpoch.textContent = String(epoch);
    if (elPhase) {
      elPhase.textContent = converged ? 'Converged ✓' : (phase === 'forward' ? 'Forward Pass →' : '← Backprop ∇W');
    }
    if (backendRunning) return;
    const m = trainedStages[currentStage]?.bench_metrics;
    const isLat = currentStage.startsWith('sidewinding') || currentStage === 'lateral_rolling';
    const disp = m ? (isLat ? m.lateral_m : m.forward_m) : (DEFAULT_TARGETS[currentStage]?.forward_m ?? 0);
    if (elFwd) elFwd.textContent = `${Number(disp).toFixed(2)} m`;
  }

  function drawNetwork() {
    const canvas = document.getElementById('ml-nn-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const padX = 110;
    const padY = 48;
    const layerX = LAYER_SIZES.map((_, idx) => padX + (idx * (w - 2 * padX)) / (LAYER_SIZES.length - 1));
    const coords = LAYER_SIZES.map((count, l) => {
      const span = h - 2 * padY;
      return Array.from({ length: count }, (_, i) => ({
        x: layerX[l],
        y: padY + ((i + 0.5) * span) / count,
      }));
    });

    for (let l = 0; l < 3; l++) {
      const W = net.weights[l];
      for (let i = 0; i < W.length; i++) {
        for (let j = 0; j < W[i].length; j++) {
          const weight = W[i][j];
          const p0 = coords[l][j];
          const p1 = coords[l + 1][i];
          const alpha = Math.min(0.85, 0.12 + Math.abs(weight) * 0.48);
          ctx.strokeStyle = weight >= 0 ? `rgba(77, 162, 255, ${alpha})` : `rgba(251, 73, 3, ${alpha})`;
          ctx.lineWidth = Math.max(0.7, Math.min(3.4, Math.abs(weight) * 1.9));
          ctx.beginPath();
          ctx.moveTo(p0.x, p0.y);
          ctx.lineTo(p1.x, p1.y);
          ctx.stroke();

          if (!converged && Math.abs(weight) > 0.35 && ((i + j) % 2 === 0)) {
            const frac = phase === 'forward' ? (phaseT / 3 + l * 0.05) % 1 : 1 - ((phaseT / 3 + (2 - l) * 0.05) % 1);
            const px = p0.x + (p1.x - p0.x) * frac;
            const py = p0.y + (p1.y - p0.y) * frac;
            ctx.fillStyle = phase === 'forward' ? '#55db9c' : '#ffd731';
            ctx.beginPath();
            ctx.arc(px, py, 2.4, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
    }

    for (let l = 0; l < LAYER_SIZES.length; l++) {
      for (let i = 0; i < LAYER_SIZES[l]; i++) {
        const { x, y } = coords[l][i];
        const act = Math.max(-1, Math.min(1, net.acts[l][i] || 0));
        const glow = Math.abs(act);
        ctx.fillStyle = act >= 0 ? `rgba(77, 162, 255, ${0.25 + 0.7 * glow})` : `rgba(251, 73, 3, ${0.25 + 0.7 * glow})`;
        ctx.strokeStyle = '#e2e8f0';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(x, y, 13, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        ctx.fillStyle = '#f8fafc';
        ctx.font = '600 11px Inter, sans-serif';
        if (l === 0) {
          ctx.textAlign = 'right';
          ctx.fillText(INPUT_LABELS[i], x - 20, y + 4);
        } else if (l === 3) {
          ctx.textAlign = 'left';
          const scales = [90, 90, 0.6, 180];
          const val = (act * scales[i]).toFixed(i === 2 ? 2 : 1);
          ctx.fillText(`${OUTPUT_LABELS[i]}: ${val}`, x + 20, y + 4);
        }
      }
    }

    ctx.fillStyle = 'rgba(226, 232, 240, 0.78)';
    ctx.font = '500 12px monospace';
    ctx.textAlign = 'left';
    ctx.fillText('ŷ = W₃ · tanh(W₂ · tanh(W₁x + b₁) + b₂) + b₃', 18, 24);
    ctx.textAlign = 'right';
    ctx.fillText('W ← W − η ∇_W L(ŷ, y*)', w - 18, 24);
  }

  function drawLoss() {
    const canvas = document.getElementById('ml-loss-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    if (lossHistory.length < 2) return;
    const maxLoss = Math.max(0.05, ...lossHistory);
    ctx.strokeStyle = '#55db9c';
    ctx.lineWidth = 2;
    ctx.beginPath();
    lossHistory.forEach((val, idx) => {
      const x = (idx / (lossHistory.length - 1)) * (w - 16) + 8;
      const y = h - 10 - (val / maxLoss) * (h - 22);
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }

  // The network demo lives on the Old Training Methods tab.
  function isPanelVisible() {
    const panel = document.getElementById('panel-old-training');
    return Boolean(panel && panel.classList.contains('active') && !document.hidden);
  }

  function stopAnimLoop() {
    if (animHandle) {
      cancelAnimationFrame(animHandle);
      animHandle = null;
    }
  }

  function syncAnimLoop() {
    if (running && !converged && isPanelVisible() && !reducedMotion) {
      if (!animHandle) animHandle = requestAnimationFrame(tick);
    } else {
      stopAnimLoop();
    }
  }

  function tick() {
    if (!(running && !converged && isPanelVisible() && !reducedMotion)) {
      animHandle = null;
      return;
    }
    const lr = Number(document.getElementById('ml-lr-slider')?.value || 0.04);
    phaseT += 0.10;
    if (phaseT >= 1.0) {
      phaseT = 0;
      if (phase === 'forward') {
        phase = 'backward';
      } else {
        phase = 'forward';
        const mse = trainStep(lr);
        updateReadouts(mse);
      }
    }
    drawNetwork();
    drawLoss();
    if (running && !converged && isPanelVisible() && !reducedMotion) {
      animHandle = requestAnimationFrame(tick);
    } else {
      animHandle = null;
    }
  }

  function caterpillarCompleted(record = trainedStages[SNAKE_CATERPILLAR]) {
    return Boolean(record?.train_count > 0 && record?.bench_metrics?.valid === true);
  }

  function applyGaitToSimulation(params, stageName) {
    const localized = stageName === SNAKE_CATERPILLAR;
    if (localized && !caterpillarCompleted()) return;
    if (window.SurgeSimulation && typeof window.SurgeSimulation.loadDraft === 'function') {
      window.SurgeSimulation.loadDraft({
        yaw: Number(params.yaw || 0),
        pitch: Number(params.pitch || 0),
        pitchFreqRatio: Number(params.pitch_freq_ratio || 1.0),
        ...(localized ? {motion_preset: SNAKE_CATERPILLAR} : {}),
        frequency: Number(params.frequency || 0.35),
        lag: Number(params.lag || 72),
        offset: Number(params.offset || 0),
        bias: Number(params.bias || 0),
      });
    }
    const sel = document.getElementById('sim-3d-preset');
    if (sel && stageName) {
      const apiKey = `api:Trained: ${stageName}`;
      if ([...sel.options].some(o => o.value === apiKey)) {
        sel.value = apiKey;
      }
    }
    const simTab = document.getElementById('tab-simulation');
    if (simTab) simTab.click();
    const pill = document.getElementById('sim-physics-applied-pill');
    if (pill) {
      pill.textContent = `Loaded ${stageName || 'trained gait'}; it applies when you start`;
      pill.style.display = 'block';
      clearTimeout(pill._timer);
      pill._timer = setTimeout(() => { pill.style.display = 'none'; }, 2400);
    }
  }

  function sortStagesByRecency(names, stages) {
    return Array.from(names).sort((a, b) => {
      const aAct = a === activeTrainingStage ? 1 : 0;
      const bAct = b === activeTrainingStage ? 1 : 0;
      if (aAct !== bAct) return bAct - aAct;
      const aRec = stages?.[a];
      const bRec = stages?.[b];
      const aTrained = aRec ? 1 : 0;
      const bTrained = bRec ? 1 : 0;
      if (aTrained !== bTrained) return bTrained - aTrained;
      const aLast = a === lastTrainedStage ? 1 : 0;
      const bLast = b === lastTrainedStage ? 1 : 0;
      if (aLast !== bLast) return bLast - aLast;
      const aTime = aRec?.trained_at || '';
      const bTime = bRec?.trained_at || '';
      if (aTime !== bTime) return bTime.localeCompare(aTime);
      return 0;
    });
  }

  // The results box shows five motions and scrolls the rest under a pinned header.
  const resultsBody = document.getElementById('ml-summary-tbody');
  if (resultsBody && 'ResizeObserver' in window) new ResizeObserver(() => {
    const box = resultsBody.closest('.table-scroll');
    const fifth = resultsBody.rows[4];
    if (!fifth) { box.style.maxHeight = ''; return; }
    if (!fifth.offsetHeight) return; // tab hidden; runs again when shown
    const height = fifth.getBoundingClientRect().bottom - box.getBoundingClientRect().top + box.scrollTop;
    box.style.maxHeight = `${Math.ceil(height)}px`;
  }).observe(resultsBody);

  // Which floor types a calibrated gait does its job on.
  function works(record) {
    const floors = Object.entries(record.floors || {}), good = floors.filter(([, version]) => version.passed).map(([name]) => name);
    if (!good.length) return 'Does not work on this body';
    return good.length === floors.length ? 'Works on every floor' : `Works on ${good.join(' and ')} floors`;
  }

  // One row per motion: the preset it started from, the trained result, and what changed.
  function renderSummary(stages, curricula = latestCurricula) {
    const tbody = document.getElementById('ml-summary-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';
    const byStage = new Map((latestArchivedOriginals || []).map(o => [o.stage, o]));
    const allStages = sortStagesByRecency(
      new Set([...(curricula || []), ...byStage.keys(), ...Object.keys(stages || {})]),
      stages
    );
    const fmt = p => `Yaw ${Number(p.yaw || 0).toFixed(1)}° · Pitch ${Number(p.pitch || 0).toFixed(1)}° · ${Number(p.frequency || 0).toFixed(2)} Hz · Lag ${Number(p.lag || 0).toFixed(1)}°`;

    for (const stage of allStages) {
      const rec = stages?.[stage] || null;
      const baseP = handMade[stage] || BASELINE_PARAMS[stage] || {};
      const bestP = rec?.params || {};
      const orig = byStage.get(stage) || {
        original_name: `${stage} (baseline)`,
        replaced_by: `${stage.replace(/_/g, ' ')} (trained)`,
        ...baseP,
      };

      const diffs = [];
      for (const [key, label, unit] of [
        ['yaw', 'Yaw', '°'],
        ['pitch', 'Pitch', '°'],
        ['bias', 'Bias', '°'],
        ['frequency', 'Freq', ' Hz'],
        ['lag', 'Lag', '°'],
        ['offset', 'Offset', '°'],
      ]) {
        const bVal = Number(baseP[key] ?? 0);
        const pVal = Number(bestP[key] ?? 0);
        if (rec && Math.abs(pVal - bVal) > 0.005) {
          const digits = key === 'frequency' ? 2 : 1;
          diffs.push(`${label} ${bVal.toFixed(digits)}→${pVal.toFixed(digits)}${unit}`);
        }
      }
      if (bestP.head_gain !== undefined) {
        diffs.push(`Gain taper ${Number(bestP.head_gain).toFixed(2)}→${Number(bestP.tail_gain).toFixed(2)}`);
      }

      const isLat = stage.startsWith('sidewinding') || stage.startsWith('diagonal_sidewind') || stage === 'lateral_rolling' || stage === 'rolling_mirror';
      const baseDisp = isLat ? (rec?.baseline_metrics?.lateral_m ?? 0) : (rec?.baseline_metrics?.forward_m ?? 0);
      const bestDisp = isLat ? (rec?.bench_metrics?.lateral_m ?? 0) : (rec?.bench_metrics?.forward_m ?? 0);

      const isTrainingNow = stage === activeTrainingStage;
      const badgeHtml = isTrainingNow
        ? '<span class="ml-training-badge">Calibrating…</span>'
        : (stage === SNAKE_CATERPILLAR && !caterpillarCompleted(rec) ? '<span class="text-muted">Training only</span>'
          : (rec && untrained.has(stage) ? '<span class="text-muted">Other body or old score. Needs calibration.</span>'
            : rec ? `<span class="ml-hardcoded-badge">${works(rec)}</span>` : '<span class="text-muted">Pending sync</span>'));
      const notTrained = isTrainingNow ? 'Calibrating…' : 'Not calibrated yet';

      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${stage}</strong><br>${badgeHtml}</td>
        <td><strong>${orig.original_name}</strong><br>${fmt(orig)}</td>
        <td>${rec ? `<strong>${orig.replaced_by}</strong><br>${fmt(bestP)}<br><span class="text-muted">Changed: ${diffs.join(' · ') || 'nothing'}</span>` : notTrained}</td>
        <td>${rec ? `Score ${Number(rec.baseline_metrics?.score ?? 0).toFixed(2)} → <strong>${Number(rec.bench_score ?? 0).toFixed(2)}</strong><br>Moved ${Number(baseDisp).toFixed(2)} → <strong>${Number(bestDisp).toFixed(2)} m</strong>` : '—'}</td>
        <td class="progress-actions"></td>
      `;
      const cell = tr.querySelector('.progress-actions');
      const btnOrig = document.createElement('button');
      btnOrig.type = 'button';
      btnOrig.className = 'btn btn-secondary';
      btnOrig.textContent = 'Load Original';
      btnOrig.addEventListener('click', () => applyGaitToSimulation(orig, orig.original_name));
      const btnTrained = document.createElement('button');
      btnTrained.type = 'button';
      btnTrained.className = 'btn btn-primary';
      btnTrained.textContent = 'Load Calibrated';
      btnTrained.disabled = bestP.yaw === undefined;
      btnTrained.addEventListener('click', () => applyGaitToSimulation(bestP, stage));
      if (stage !== SNAKE_CATERPILLAR) cell.append(btnOrig, btnTrained);
      else if (caterpillarCompleted(rec)) cell.append(btnTrained);
      tbody.appendChild(tr);
    }
  }

  function renderCurricula(stages, curricula = STAGE_NAMES) {
    const grid = document.getElementById('ml-curricula-grid');
    if (!grid) return;
    grid.innerHTML = '';
    const allNames = Array.from(new Set([...(curricula || []), ...Object.keys(stages || {})]));
    if (!allNames.length) {
      grid.innerHTML = '<p class="text-muted">No curricula found.</p>';
      return;
    }
    for (const name of allNames) {
      const rec = stages?.[name];
      const localized = name === SNAKE_CATERPILLAR;
      const title = localized ? 'snake caterpillar' : name;
      const p = rec?.params || BASELINE_PARAMS[name] || {};
      const isLat = name.startsWith('sidewinding') || name === 'lateral_rolling' || name === 'rolling_mirror';
      const baseDisp = isLat ? (rec?.baseline_metrics?.lateral_m ?? 0) : (rec?.baseline_metrics?.forward_m ?? 0);
      const bestDisp = isLat ? (rec?.bench_metrics?.lateral_m ?? 0) : (rec?.bench_metrics?.forward_m ?? 0);
      const baseScore = rec?.baseline_metrics?.score ?? 0;
      const bestScore = rec?.bench_score ?? 0;
      const card = document.createElement('article');
      card.className = 'ml-curriculum-card';
      card.innerHTML = rec ? `
        <div class="ml-curriculum-head">
          <span class="ml-curriculum-name">${title} (trained)</span>
          <span class="ml-delta-badge">${baseScore.toFixed(2)} → ${bestScore.toFixed(2)}</span>
        </div>
        <div class="ml-curriculum-stats">
          <div>${localized ? 'Forward centre of mass' : isLat ? 'Lateral' : 'Forward'} (10s): <strong>${Number(baseDisp).toFixed(localized ? 3 : 2)} m → ${Number(bestDisp).toFixed(localized ? 3 : 2)} m</strong></div>
          <div>Yaw ${Number(p.yaw || 0).toFixed(1)}° · Pitch ${Number(p.pitch || 0).toFixed(1)}° · ${Number(p.frequency || 0).toFixed(2)} Hz · Lag ${Number(p.lag || 0).toFixed(1)}°</div>
        </div>
      ` : `
        <div class="ml-curriculum-head">
          <span class="ml-curriculum-name">${title}</span>
          <span class="ml-delta-badge" style="opacity: 0.65;">${localized ? 'Training only' : 'Pending sync'}</span>
        </div>
        <div class="ml-curriculum-stats">
          <div>Not trained yet · baseline ready</div>
          <div>Yaw ${Number(p.yaw || 0).toFixed(1)}° · Pitch ${Number(p.pitch || 0).toFixed(1)}° · ${Number(p.frequency || 0).toFixed(2)} Hz · Lag ${Number(p.lag || 0).toFixed(1)}°</div>
        </div>
      `;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'btn btn-secondary';
      btn.textContent = rec ? 'Load into Simulation' : 'Load Baseline';
      btn.addEventListener('click', () => applyGaitToSimulation(p, name));
      if (!localized || caterpillarCompleted(rec)) card.appendChild(btn);
      grid.appendChild(card);
    }
  }

  function syncStageSelect(curricula) {
    const sel = document.getElementById('ml-stage-select');
    if (!sel || !Array.isArray(curricula) || !curricula.length) return;
    const prev = sel.value;
    const existingLabels = new Map(Array.from(sel.options).map(o => [o.value, o.textContent]));
    sel.replaceChildren();
    const hiddenOpt = new Option('', 'toggle-ignore');
    hiddenOpt.hidden = true;
    sel.add(hiddenOpt);
    sel.add(new Option(existingLabels.get('all') || 'all gaits', 'all'));
    for (const name of curricula) {
      sel.add(new Option(existingLabels.get(name) || name, name));
    }
    if (prev && Array.from(sel.options).some(o => o.value === prev)) {
      sel.value = prev;
    }
  }

  async function loadGaits() {
    try {
      const res = await fetch('/api/gen3/ml/gaits');
      if (!res.ok) return;
      const data = await res.json();
      if (Array.isArray(data.curricula) && data.curricula.length) {
        latestCurricula = data.curricula;
        syncStageSelect(data.curricula);
      }
      lastTrainedStage = data.last_trained_stage || lastTrainedStage;
      latestArchivedOriginals = data.archived_originals || latestArchivedOriginals;
      hardcodedSet = new Set(data.hardcoded_presets || []);
      untrained = new Set(data.missing || []);
      handMade = data.starts || {};
      if (data.available && data.stages) {
        trainedStages = data.stages;
        for (const [sName, rec] of Object.entries(trainedStages)) {
          if (rec && rec.params && DEFAULT_TARGETS[sName]) {
            Object.assign(DEFAULT_TARGETS[sName], rec.params);
          }
        }
        const preferred = data.last_trained_stage || Object.keys(trainedStages)[0];
        if (preferred && BASELINE_PARAMS[preferred]) {
          currentStage = preferred;
          const stageSel = document.getElementById('ml-stage-select');
          if (stageSel && stageSel.value !== 'all') stageSel.value = preferred;
          const mse = forwardOnly(currentStage);
          updateReadouts(mse);
          drawNetwork();
          drawLoss();
        }
        renderSummary(trainedStages, data.curricula || STAGE_NAMES);
        renderCurricula(trainedStages, data.curricula || STAGE_NAMES);
        if (typeof CustomEvent === 'function') {
          window.dispatchEvent(new CustomEvent('surge-ml-gaits-updated', { detail: data }));
        }
      } else {
        renderSummary({}, data.curricula || STAGE_NAMES);
        renderCurricula({}, data.curricula || STAGE_NAMES);
      }
      const repEl = document.getElementById('ml-repertoire-summary');
      const trainMissingBtn = document.getElementById('ml-btn-train-missing');
      const allCur = data.curricula || STAGE_NAMES;
      const missingCount = untrained.size;
      if (repEl) {
        const syncedCount = allCur.length - missingCount;
        const cellCount = Object.keys(data.repertoire || {}).length;
        const hasRes = Boolean(data.residual_policy && data.residual_policy.weights);
        repEl.textContent = `Calibrated: ${syncedCount}/${allCur.length} · MAP-Elites: ${cellCount} niches · Closed-loop residual: ${hasRes ? 'trained' : 'untrained'}`;
      }
      const state = document.getElementById('ml-calibration-state');
      if (state) state.textContent = !missingCount ? 'Every gait is calibrated for this body.'
        : data.older_body ? `The body changed. ${data.older_body} gaits were calibrated for an older body and need calibrating again.`
          : `${missingCount} of ${allCur.length} gaits still need calibrating for this body.`;
      if (trainMissingBtn) {
        trainMissingBtn.textContent = missingCount > 0 ? `Calibrate all (${missingCount} left)` : 'Tune all further';
        trainMissingBtn.disabled = Boolean(document.getElementById('ml-btn-run-backend')?.disabled);
      }
    } catch (_) {
      renderSummary({});
      renderCurricula({});
    }
  }

  function init() {
    initNetwork(false);
    const stageSelect = document.getElementById('ml-stage-select');
    if (stageSelect) {
      stageSelect.addEventListener('change', () => {
        currentStage = stageSelect.value;
        const mse = forwardOnly(currentStage);
        updateReadouts(mse);
        drawNetwork();
      });
    }
    const lrSlider = document.getElementById('ml-lr-slider');
    const lrValue = document.getElementById('ml-lr-value');
    if (lrSlider && lrValue) {
      const syncLr = () => { lrValue.textContent = Number(lrSlider.value).toFixed(3); };
      lrSlider.addEventListener('input', syncLr);
      syncLr();
    }

    reducedMotion = Boolean(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    if (reducedMotion) running = false;
    const mse = forwardOnly(currentStage);
    updateReadouts(mse);
    drawNetwork();
    drawLoss();
    loadGaits();
    const runBackendBtn = document.getElementById('ml-btn-run-backend');
    const trainHardwareBtn = document.getElementById('ml-btn-train-hardware');
    const trainMissingBtn = document.getElementById('ml-btn-train-missing');
    const stopBackendBtn = document.getElementById('ml-btn-stop-backend');
    const previewStageBtn = document.getElementById('ml-btn-preview-stage');
    const syncGaitsBtn = document.getElementById('ml-btn-sync-gaits');
    const optimizerSelect = document.getElementById('ml-optimizer-select');
    const roundsInput = document.getElementById('ml-rounds-input');
    const workersInput = document.getElementById('ml-workers-input');
    const backendStatus = document.getElementById('ml-backend-status');
    let mlStatusTimer = null;
    let mlStatusInFlight = false;
    let wasBackendRunning = false;
    let lastBackendStage = null;
    const autoNextCheck = document.getElementById('ml-auto-next');

    function updatePreviewButtonState() {
      if (!previewStageBtn) return;
      const val = stageSelect ? stageSelect.value : currentStage;
      previewStageBtn.disabled = !val || val === 'all' || val === 'toggle-ignore'
        || (val === SNAKE_CATERPILLAR && !caterpillarCompleted());
    }
    if (stageSelect) {
      stageSelect.addEventListener('change', updatePreviewButtonState);
      window.addEventListener('surge-ml-gaits-updated', updatePreviewButtonState);
      updatePreviewButtonState();
    }

    function syncVisualStage(stageName) {
      if (!stageName || stageName === 'all' || !BASELINE_PARAMS[stageName]) return;
      currentStage = stageName;
      if (stageSelect && stageSelect.value !== 'all') stageSelect.value = stageName;
      const mse = forwardOnly(currentStage);
      updateReadouts(mse);
      drawNetwork();
    }

    function updateStatechartAndDiagram(phaseName) {
      const normalized = phaseName === 'Kept Best' ? 'Promoted'
        : (phaseName === 'Stopped' || phaseName === 'Stopping' ? 'Idle' : (phaseName || 'Idle'));
      document.querySelectorAll('#ml-statechart-strip [data-ml-state]').forEach(el => {
        const active = el.getAttribute('data-ml-state') === normalized;
        el.style.opacity = active ? '1' : '0.45';
        el.style.fontWeight = active ? '700' : '500';
      });
      const nodeMap = {
        'System-ID & Baseline': 'ml-node-sysid',
        'CMA-ES Eval': 'ml-node-cmaes',
        'Promoted': 'ml-node-gate',
        'Kept Best': 'ml-node-gate',
      };
      ['ml-node-sysid', 'ml-node-safety', 'ml-node-sim', 'ml-node-cmaes', 'ml-node-gate'].forEach(id => {
        const node = document.getElementById(id);
        if (!node) return;
        const active = nodeMap[phaseName] === id;
        node.setAttribute('stroke-width', active ? '3.5' : '1.75');
        node.setAttribute('stroke', active ? '#bf4520' : '#0f172a');
      });
    }

    function setAnimatorRunning(active) {
      running = Boolean(active);
      if (running && converged) converged = false;
      syncAnimLoop();
    }

    async function pollBackendStatus() {
      if (mlStatusTimer) { clearTimeout(mlStatusTimer); mlStatusTimer = null; }
      if (document.hidden || mlStatusInFlight) return;
      mlStatusInFlight = true;
      let nextPoll = 0;
      try {
        const res = await fetch('/api/gen3/ml/status', {signal: AbortSignal.timeout(2000)});
        if (!res.ok) throw new Error('Training status unavailable');
        const st = await res.json();
        backendRunning = Boolean(st.running);
        pipeline?.toggleAttribute('data-running', backendRunning);
        const nextActive = backendRunning ? (st.stage || (st.requested_stage !== 'all' ? st.requested_stage : null)) : null;
        if (nextActive !== activeTrainingStage) {
          activeTrainingStage = nextActive;
          renderSummary(trainedStages, latestCurricula);
        }
        if (st.running && !wasBackendRunning) setAnimatorRunning(true);
        if (runBackendBtn) runBackendBtn.disabled = backendRunning;
        if (trainHardwareBtn) trainHardwareBtn.disabled = backendRunning;
        if (trainMissingBtn && backendRunning) trainMissingBtn.disabled = true;
        if (stopBackendBtn) stopBackendBtn.disabled = !backendRunning;
        updateStatechartAndDiagram(st.phase);
        if (st.stage && st.stage !== lastBackendStage) {
          if (lastBackendStage !== null) await loadGaits();
          lastBackendStage = st.stage;
          syncVisualStage(st.stage);
        }
        if (st.running) {
          const epEl = document.getElementById('ml-metric-epoch');
          const phEl = document.getElementById('ml-metric-phase');
          const fwdEl = document.getElementById('ml-metric-fwd');
          const latest = st.history && st.history.length ? st.history[st.history.length - 1] : null;
          if (epEl) epEl.textContent = `${latest ? latest.round : (st.round || 0)}/${latest ? latest.rounds : (st.rounds || 0)}`;
          if (phEl) phEl.textContent = latest ? `${st.stage} · ${latest.status}` : `${st.stage || st.requested_stage} · ${st.phase || 'Running'}`;
          if (fwdEl && latest) fwdEl.textContent = `${Number(latest.fwd).toFixed(2)} m`;
        }
        if (backendStatus) {
          const lastLine = (st.lines && st.lines.length) ? st.lines[st.lines.length - 1] : 'Calibration idle';
          backendStatus.textContent = st.running ? `Running ${st.stage || st.requested_stage} (${st.round}/${st.rounds})… ${lastLine}` : (wasBackendRunning ? `Finished (exit ${st.exit_code}): ${lastLine}` : lastLine);
        }
        if (wasBackendRunning && !st.running) {
          await loadGaits();
          if (autoNextCheck?.checked && st.stage && st.requested_stage !== 'all') {
            const idx = STAGE_NAMES.indexOf(st.stage);
            const nextStage = STAGE_NAMES[(idx + 1) % STAGE_NAMES.length];
            syncVisualStage(nextStage);
          }
          lastBackendStage = null;
        }
        wasBackendRunning = Boolean(st.running);
        if (st.running) nextPoll = 1500;
      } catch (_) {
        if (backendStatus) backendStatus.textContent = 'Training status unknown · reconnecting';
        pipeline?.removeAttribute('data-running');
        nextPoll = 3000;
      } finally {
        mlStatusInFlight = false;
        if (nextPoll && !document.hidden) mlStatusTimer = setTimeout(pollBackendStatus, nextPoll);
      }
    }

    async function startBackendTraining(stageOverride = null, hardwareData = false) {
      const stage = stageOverride || (stageSelect ? stageSelect.value : 'lateral_undulation');
      const optimizer = optimizerSelect ? optimizerSelect.value : 'cmaes';
      const rounds = Math.max(1, Math.min(50, Number(roundsInput?.value || 12)));
      const workers = Math.max(1, Math.min(8, Number(workersInput?.value || 6)));
      const settings = { stage, rounds, workers, optimizer, hardware_data: hardwareData };
      try {
        if (typeof api === 'function') {
          await api('ml/train', settings);
        } else {
          const res = await fetch('/api/gen3/ml/train', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(settings),
          });
          if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || 'Failed');
        }
        backendRunning = true;
        wasBackendRunning = true;
        if (stage !== 'all') {
          activeTrainingStage = stage;
          renderSummary(trainedStages, latestCurricula);
        }
        setAnimatorRunning(true);
        pollBackendStatus();
      } catch (err) {
        if (backendStatus) backendStatus.textContent = err.message;
      }
    }

    window.SurgeMLTraining = {
      startAll: () => startBackendTraining('all'),
      isRunning: () => backendRunning,
    };

    if (runBackendBtn) {
      runBackendBtn.addEventListener('click', () => startBackendTraining(null));
    }
    trainHardwareBtn?.addEventListener('click', () => startBackendTraining(null, true));
    if (trainMissingBtn) {
      trainMissingBtn.addEventListener('click', () => startBackendTraining('all'));
    }
    if (previewStageBtn) {
      previewStageBtn.addEventListener('click', () => {
        const s = stageSelect ? stageSelect.value : currentStage;
        const p = trainedStages[s]?.params || DEFAULT_TARGETS[s] || BASELINE_PARAMS[s];
        if (p) applyGaitToSimulation(p, s);
      });
    }
    if (syncGaitsBtn) {
      syncGaitsBtn.addEventListener('click', async () => {
        const origLabel = syncGaitsBtn.textContent;
        syncGaitsBtn.disabled = true;
        syncGaitsBtn.classList.remove('is-sync-done');
        syncGaitsBtn.textContent = 'Syncing…';
        try {
          await loadGaits();
          syncGaitsBtn.textContent = 'Synced ✓';
          syncGaitsBtn.classList.add('is-sync-done');
          clearTimeout(syncGaitsBtn._syncTimer);
          syncGaitsBtn._syncTimer = setTimeout(() => {
            syncGaitsBtn.classList.remove('is-sync-done');
            syncGaitsBtn.textContent = origLabel;
          }, 1600);
        } finally {
          syncGaitsBtn.disabled = false;
        }
      });
    }
    if (stopBackendBtn) {
      stopBackendBtn.addEventListener('click', async () => {
        stopBackendBtn.disabled = true;
        if (backendStatus) backendStatus.textContent = 'Stopping trainer…';
        try {
          if (typeof api === 'function') await api('ml/stop', {});
          else await fetch('/api/gen3/ml/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
          pollBackendStatus();
        } catch (err) {
          if (backendStatus) backendStatus.textContent = err.message;
        }
      });
    }
    document.addEventListener('visibilitychange', syncAnimLoop);
    document.addEventListener('visibilitychange', pollBackendStatus);
    document.getElementById('tab-ml-training')?.addEventListener('click', pollBackendStatus);
    const demoPanel = document.getElementById('panel-old-training');
    if (demoPanel && typeof MutationObserver === 'function') {
      new MutationObserver(syncAnimLoop).observe(demoPanel, { attributes: true, attributeFilter: ['class'] });
    }
    pollBackendStatus();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
