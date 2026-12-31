'use strict';
/* Gen 3 12-DOF Damped Least Squares Inverse Kinematics UI handler. */
(function () {
  let lastSolution = null;
  let simulationSolve = 0;
  let hardwareSolve = 0;

  async function solveHeadIK() {
    const statusEl = document.getElementById('ik-result-status');
    const previewEl = document.getElementById('ik-joints-preview');
    const runBtn = document.getElementById('btn-run-ik-sim');
    const attempt = ++simulationSolve;
    lastSolution = null;
    if (runBtn) runBtn.disabled = true;
    if (previewEl) previewEl.textContent = '';
    const payload = {
      x: Number(document.getElementById('ik-target-x')?.value || 0.65),
      y: Number(document.getElementById('ik-target-y')?.value || 0),
      z: Number(document.getElementById('ik-target-z')?.value || 0.18),
      anchor_tail_joints: Number(document.getElementById('ik-anchor-tail')?.value || 4),
    };
    if (statusEl) statusEl.textContent = 'Solving 12-DOF IK…';
    try {
      const data = await api('ik/solve', payload);
      if (attempt !== simulationSolve) return;
      lastSolution = data;
      const errMm = (Number(data.error_m) * 1000).toFixed(1);
      if (statusEl) {
        statusEl.textContent = `${data.converged ? 'Converged' : 'Best fit'} · err ${errMm} mm · ${data.iterations} iters · reached (${data.achieved_xyz.join(', ')})`;
      }
      if (previewEl && data.angles_deg) {
        previewEl.textContent = Object.entries(data.angles_deg)
          .map(([id, deg]) => `J${id}:${Number(deg).toFixed(1)}°`)
          .join(' ');
      }
      if (runBtn) runBtn.disabled = false;
    } catch (err) {
      if (attempt !== simulationSolve) return;
      if (statusEl) statusEl.textContent = err.message || 'IK solve failed';
      if (runBtn) runBtn.disabled = true;
    }
  }

  async function runIKInSimulation() {
    if (!lastSolution) return;
    const statusEl = document.getElementById('ik-result-status');
    try {
      const tracking = typeof window.getSimulationTracking === 'function'
        ? window.getSimulationTracking()
        : { tracking_error: 796, tracking_timeout: 2, verified: true };
      const speed = typeof window.getSimulationSpeed === 'function' ? window.getSimulationSpeed() : 2144;
      const pose = Object.fromEntries(
        Object.entries(lastSolution.angles_deg).map(([id, deg]) => [id, Number(deg)])
      );
      await api('start', {
        mode: 'pose',
        execution: 'simulation',
        expected_map_revision: lastSolution.map_revision,
        simulation_tracking: tracking,
        pose,
        duration: 8,
        ramp: 2,
        speed,
      });
      if (statusEl) statusEl.textContent = 'IK pose started in simulation.';
    } catch (err) {
      if (statusEl) statusEl.textContent = err.message || 'Connect simulation first.';
    }
  }

  async function solveHardwareIK() {
    const statusEl = document.getElementById('hw-ik-status');
    const attempt = ++hardwareSolve;
    const payload = {
      x: Number(document.getElementById('hw-ik-x')?.value || 0.52),
      y: Number(document.getElementById('hw-ik-y')?.value || 0),
      z: Number(document.getElementById('hw-ik-z')?.value || 0.14),
      anchor_tail_joints: Number(document.getElementById('hw-ik-anchor')?.value || 4),
    };
    if (statusEl) statusEl.textContent = 'Solving 12-DOF IK…';
    try {
      const data = await api('ik/solve', payload);
      if (attempt !== hardwareSolve) return;
      if (typeof mapRevision === 'string' && data.map_revision !== mapRevision) {
        throw new Error('Calibration changed; reload the map and solve again.');
      }
      const tbody = document.getElementById('joint-control-body');
      let clamped = false;
      if (tbody && data.angles_deg) {
        for (const tr of tbody.children) {
          const slider = tr.querySelector('.pose-slider');
          const out = tr.querySelector('.pose-value');
          if (!slider) continue;
          const deg = Number(data.angles_deg[tr.dataset.id] ?? 0);
          slider.value = String(Math.max(Number(slider.min), Math.min(Number(slider.max), deg)));
          clamped ||= Math.abs(Number(slider.value) - deg) > 1e-6;
          if (out) out.textContent = `${Number(slider.value).toFixed(2)}°`;
        }
      }
      const errMm = (Number(data.error_m) * 1000).toFixed(1);
      if (statusEl) {
        statusEl.textContent = clamped
          ? 'Loaded with joint limits applied. Endpoint error for the displayed pose is unknown.'
          : `${data.converged ? 'Converged' : 'Best fit'} · err ${errMm} mm · loaded into sliders. Click Move to Pose to run.`;
      }
    } catch (err) {
      if (attempt !== hardwareSolve) return;
      if (statusEl) statusEl.textContent = err.message || 'IK solve failed';
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    document.getElementById('btn-solve-ik')?.addEventListener('click', solveHeadIK);
    document.getElementById('btn-run-ik-sim')?.addEventListener('click', runIKInSimulation);
    document.getElementById('btn-hw-solve-ik')?.addEventListener('click', solveHardwareIK);
  });
})();
