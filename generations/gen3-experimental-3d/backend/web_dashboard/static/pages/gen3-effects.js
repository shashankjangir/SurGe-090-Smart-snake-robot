'use strict';

// Gen 3 presentation effects only. This file never sends a request or changes robot state.
// Styles are in the "Gen 3 effects" block of gen3.css.
// Do not use document.startViewTransition here: it makes the STOP dock unclickable while it plays.
(() => {
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
  const attributeTimers = new WeakMap();
  let lastSample = null;

  // Created before the first message so screen readers already watch it.
  const toasts = document.createElement('div');
  toasts.className = 'gen3-toasts';
  toasts.setAttribute('role', 'status');
  document.body.append(toasts);

  // Set an attribute that starts a CSS animation, restarting it when it is already playing.
  function play(element, name, value, ms) {
    clearTimeout(attributeTimers.get(element));
    element.removeAttribute(name);
    void element.offsetWidth;
    element.setAttribute(name, value);
    attributeTimers.set(element, setTimeout(() => element.removeAttribute(name), ms));
  }

  function linkUp() {
    if (!reducedMotion.matches) {
      const overlay = document.createElement('div');
      overlay.className = 'sim-link-up';
      overlay.setAttribute('aria-hidden', 'true');
      document.querySelector('.sim-3d-canvas-wrapper').append(overlay);
      setTimeout(() => overlay.remove(), 480);
      window.SurgeSimulation?.settleCamera?.();
    }
  }

  window.SurgeGen3Effects = {
    // The attribute outlives the panel's own animation so its first rows can follow.
    tabChanged(panel, direction) {
      play(panel, 'data-enter', direction, 600);
    },

    // Fold a row away before its list redraws. The timer covers background tabs, where
    // animations can pause and would leave the caller waiting.
    async collapse(element) {
      if (reducedMotion.matches || !element.isConnected) return;
      const { height, paddingTop, paddingBottom, marginTop, marginBottom } = getComputedStyle(element);
      element.style.overflow = 'hidden';
      element.style.minHeight = '0';
      const fold = element.animate([
        { opacity: 1, height, paddingTop, paddingBottom, marginTop, marginBottom },
        { opacity: 0, height: '0px', paddingTop: '0px', paddingBottom: '0px', marginTop: '0px', marginBottom: '0px' }
      ], { duration: 210, easing: 'cubic-bezier(0.16, 1, 0.3, 1)', fill: 'forwards' });
      await Promise.race([fold.finished.catch(() => {}), wait(300)]);
    },

    // Confirms a saved record. Errors stay in the persistent #error banner.
    toast(text) {
      const toast = document.createElement('div');
      toast.className = 'gen3-toast';
      toast.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5 10 17.5 19 7"/></svg><span></span>';
      toast.querySelector('span').textContent = text;
      toasts.append(toast);
      while (toasts.children.length > 2) toasts.firstElementChild.remove();
      setTimeout(() => toast.remove(), 3400);
    },

    // Called with every status sample; null means the connection was lost.
    observe(state) {
      const before = lastSample;
      lastSample = state && { busy: Boolean(state.busy), simulation: state.simulation_state };
      document.getElementById('telemetry-body').closest('.table-scroll').classList.toggle('is-stale', !state);
      if (!before || !lastSample) return;
      if (before.busy !== lastSample.busy) play(document.querySelector('.status-primary'), 'data-tick', '', 400);
      if (lastSample.simulation === 'connected' && !['connected', 'running'].includes(before.simulation)) linkUp();
    }
  };
})();
