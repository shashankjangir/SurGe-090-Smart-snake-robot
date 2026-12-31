/* SURGE 090 Design System — Live Tweakpane Token & Motion Inspector.
 * Opens automatically when ?ds=1 is in the URL or via window.SurgeDesignSystem.toggleInspector(). */
(function () {
  'use strict';

  const DEFAULTS = {
    radiusCards: 20,
    durBaseMs: 220,
    pressScale: 0.96,
    brandBlue: '#1d4ed8',
    glassAlpha: 0.42
  };

  let container = null;
  let pane = null;
  const tokenScope = () => container.closest('#ds-integrated-panel')?.style || document.documentElement.style;

  function applyTokens(state) {
    const root = tokenScope();
    root.setProperty('--radius-cards', `${state.radiusCards}px`);
    root.setProperty('--dur-base', `${state.durBaseMs}ms`);
    root.setProperty('--press-scale', String(state.pressScale));
    root.setProperty('--color-brand-blue', state.brandBlue);
    root.setProperty('--glass-bg', `rgba(255, 255, 255, ${state.glassAlpha.toFixed(2)})`);
  }

  function resetTokens(state) {
    Object.assign(state, DEFAULTS);
    const root = tokenScope();
    ['--radius-cards', '--dur-base', '--press-scale', '--color-brand-blue', '--glass-bg']
      .forEach((k) => root.removeProperty(k));
    if (pane && typeof pane.refresh === 'function') pane.refresh();
  }

  function mountFallback(host, state) {
    host.innerHTML = '';
    const title = document.createElement('div');
    title.textContent = 'SURGE 090 Tokens';
    title.style.cssText = 'font-weight:700;font-size:12px;margin-bottom:8px;color:var(--color-brand-dark);';
    host.appendChild(title);

    const rows = [
      ['Radius (px)', 'radiusCards', 8, 32, 2],
      ['Motion (ms)', 'durBaseMs', 90, 500, 10],
      ['Press Scale', 'pressScale', 0.92, 1.0, 0.01],
      ['Glass Alpha', 'glassAlpha', 0.1, 0.9, 0.02]
    ];
    rows.forEach(([label, key, min, max, step]) => {
      const row = document.createElement('label');
      row.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:8px;font-size:11px;margin:4px 0;';
      const span = document.createElement('span');
      span.textContent = label;
      const input = document.createElement('input');
      input.type = 'range';
      input.min = min;
      input.max = max;
      input.step = step;
      input.value = state[key];
      input.addEventListener('input', () => {
        state[key] = Number(input.value);
        applyTokens(state);
      });
      row.append(span, input);
      host.appendChild(row);
    });

    const resetBtn = document.createElement('button');
    resetBtn.type = 'button';
    resetBtn.textContent = 'Reset Tokens';
    resetBtn.style.cssText = 'margin-top:8px;width:100%;padding:6px 10px;border-radius:999px;border:1px solid var(--color-border-dark);background:var(--color-bg-light);font-size:11px;font-weight:600;cursor:pointer;';
    resetBtn.addEventListener('click', () => {
      resetTokens(state);
      host.querySelectorAll('input').forEach((input, index) => { input.value = state[rows[index][1]]; });
    });
    host.appendChild(resetBtn);
  }

  async function openInspector(targetEl) {
    if (container) {
      container.hidden = false;
      return;
    }
    const state = { ...DEFAULTS };
    container = targetEl || document.createElement('aside');
    container.classList.add('ds-tweakpane');
    container.setAttribute('aria-label', 'Design system token inspector');
    if (!targetEl) {
      container.style.cssText = 'position:fixed;top:76px;right:16px;z-index:var(--z-modal,1000);width:320px;background:var(--color-card-bg,#fff);border:1.5px solid var(--color-brand-dark,#0f172a);border-radius:var(--radius-cards-sm,12px);padding:12px;box-shadow:var(--shadow-elevated);';
      document.body.appendChild(container);
    }

    try {
      const mod = await import('https://cdn.jsdelivr.net/npm/tweakpane@4.0.5/dist/tweakpane.min.js');
      const Pane = mod.Pane || (mod.default && mod.default.Pane);
      if (!Pane) throw new Error('Tweakpane Pane export missing');
      pane = new Pane({ container, title: 'SURGE 090 Tokens' });
      pane.addBinding(state, 'radiusCards', { label: 'Card Radius', min: 8, max: 32, step: 2 }).on('change', () => applyTokens(state));
      pane.addBinding(state, 'durBaseMs', { label: 'Motion (ms)', min: 90, max: 500, step: 10 }).on('change', () => applyTokens(state));
      pane.addBinding(state, 'pressScale', { label: 'Press Scale', min: 0.92, max: 1.0, step: 0.01 }).on('change', () => applyTokens(state));
      pane.addBinding(state, 'brandBlue', { label: 'Brand Accent' }).on('change', () => applyTokens(state));
      pane.addBinding(state, 'glassAlpha', { label: 'Glass Alpha', min: 0.1, max: 0.9, step: 0.02 }).on('change', () => applyTokens(state));
      pane.addButton({ title: 'Reset Tokens' }).on('click', () => resetTokens(state));
    } catch (_) {
      mountFallback(container, state);
    }
  }

  function toggleInspector() {
    const panel = document.getElementById('ds-integrated-panel');
    const btn = document.getElementById('floating-ds-btn');
    if (panel) {
      const opening = panel.hidden;
      panel.hidden = !opening;
      if (btn) btn.setAttribute('aria-expanded', String(opening));
      if (opening && !container) {
        openInspector(document.getElementById('ds-panel-tweakpane-mount') || undefined);
      }
      if (opening) document.getElementById('ds-panel-close')?.focus();
      else btn?.focus();
      return;
    }
    if (!container) {
      openInspector();
      return;
    }
    container.hidden = !container.hidden;
  }

  window.SurgeDesignSystem = Object.assign(window.SurgeDesignSystem || {}, {
    openInspector,
    toggleInspector
  });

  document.addEventListener('DOMContentLoaded', () => {
    const btn = document.getElementById('floating-ds-btn');
    const panel = document.getElementById('ds-integrated-panel');
    const closeBtn = document.getElementById('ds-panel-close');
    if (btn && panel) {
      btn.addEventListener('click', toggleInspector);
      closeBtn?.addEventListener('click', toggleInspector);
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && !panel.hidden && (panel.contains(document.activeElement) || document.activeElement === btn)) toggleInspector();
      });
    }
    const params = new URLSearchParams(window.location.search);
    if (params.get('ds') === '1') {
      if (panel) toggleInspector();
      else openInspector();
    }
  });
})();
