(() => {
  const DEFAULTS = {
    gap: 34,
    reach: 190,
    lineLength: 9,
    ease: 0.12,
    color: '#FFFFFF',
    interactiveSelector: 'a, button, input',
  };

  /**
   * Mounts the Magnet Lines field-class cursor overlay onto a container.
   * Respects reduced motion and coarse/touch pointer media queries.
   */
  function createMagnetLines(userOptions = {}) {
    const config = { ...DEFAULTS, ...userOptions };
    const container = config.container || document.body;
    const isFullViewport = container === document.body || container === document.documentElement;

    const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    const pointerQuery = window.matchMedia('(hover: hover) and (pointer: fine)');

    let overlay = null;
    let canvas = null;
    let ctx = null;
    let resizeObserver = null;
    let rafId = 0;
    let isMounted = false;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let points = [];

    let pointerActive = false;
    let hasMoved = false;
    let targetX = 0;
    let targetY = 0;
    let easedX = 0;
    let easedY = 0;
    let activeStrength = 0;
    let interactiveTarget = 0;
    let interactiveStrength = 0;

    function shouldEnable() {
      return !motionQuery.matches && pointerQuery.matches;
    }

    function buildLattice() {
      points = [];
      if (width <= 0 || height <= 0) return;

      const gap = config.gap;
      const cols = Math.floor(width / gap) + 1;
      const rows = Math.floor(height / gap) + 1;
      const offsetX = (width - (cols - 1) * gap) * 0.5;
      const offsetY = (height - (rows - 1) * gap) * 0.5;

      for (let r = 0; r < rows; r += 1) {
        const y = offsetY + r * gap;
        for (let c = 0; c < cols; c += 1) {
          points.push({ x: offsetX + c * gap, y });
        }
      }
    }

    function resize() {
      if (!overlay || !canvas || !ctx) return;

      const rect = isFullViewport
        ? { width: window.innerWidth, height: window.innerHeight }
        : container.getBoundingClientRect();

      width = Math.max(0, Math.round(rect.width));
      height = Math.max(0, Math.round(rect.height));
      dpr = Math.min(window.devicePixelRatio || 1, 2);

      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      buildLattice();
      if (activeStrength > 0.001) {
        renderFrame();
      }
    }

    function updatePointerCoords(clientX, clientY) {
      if (isFullViewport) {
        targetX = clientX;
        targetY = clientY;
      } else {
        const rect = overlay.getBoundingClientRect();
        targetX = clientX - rect.left;
        targetY = clientY - rect.top;
      }
    }

    function onPointerMove(event) {
      updatePointerCoords(event.clientX, event.clientY);
      if (!hasMoved) {
        easedX = targetX;
        easedY = targetY;
        hasMoved = true;
      }
      pointerActive = true;

      const targetEl = event.target instanceof Element ? event.target : null;
      interactiveTarget = targetEl && targetEl.closest(config.interactiveSelector) ? 1 : 0;

      startLoop();
    }

    function onPointerLeave() {
      pointerActive = false;
      interactiveTarget = 0;
    }

    function renderFrame() {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);

      if (activeStrength <= 0.001 || points.length === 0) return;

      const reach = config.reach;
      const halfLen = (config.lineLength + interactiveStrength * 2) * 0.5;
      const baseAlpha = 0.05 * activeStrength;
      const peakAlpha = (0.78 + interactiveStrength * 0.17) * activeStrength;

      ctx.strokeStyle = config.color;
      ctx.lineWidth = 1.25 + interactiveStrength * 0.45;
      ctx.lineCap = 'round';

      for (let i = 0; i < points.length; i += 1) {
        const pt = points[i];
        const dx = easedX - pt.x;
        const dy = easedY - pt.y;
        const dist = Math.hypot(dx, dy);

        const t = dist < reach ? 1 - dist / reach : 0;
        const falloff = t * t * (3 - 2 * t);
        const alpha = baseAlpha + (peakAlpha - baseAlpha) * falloff;

        if (alpha <= 0.005) continue;

        const angle = dist > 0.001 ? Math.atan2(dy, dx) : 0;
        const cos = Math.cos(angle) * halfLen;
        const sin = Math.sin(angle) * halfLen;

        ctx.globalAlpha = alpha;
        ctx.beginPath();
        ctx.moveTo(pt.x - cos, pt.y - sin);
        ctx.lineTo(pt.x + cos, pt.y + sin);
        ctx.stroke();
      }

      ctx.globalAlpha = 1;
    }

    function tick() {
      rafId = 0;

      const ease = config.ease;
      easedX += (targetX - easedX) * ease;
      easedY += (targetY - easedY) * ease;

      const targetStrength = pointerActive ? 1 : 0;
      activeStrength += (targetStrength - activeStrength) * ease;
      interactiveStrength += (interactiveTarget - interactiveStrength) * ease;

      renderFrame();

      const stillSettling =
        pointerActive ||
        activeStrength > 0.002 ||
        Math.abs(targetX - easedX) > 0.1 ||
        Math.abs(targetY - easedY) > 0.1;

      if (stillSettling && isMounted) {
        rafId = window.requestAnimationFrame(tick);
      } else if (!pointerActive && ctx) {
        activeStrength = 0;
        ctx.clearRect(0, 0, width, height);
      }
    }

    function startLoop() {
      if (!isMounted || rafId) return;
      rafId = window.requestAnimationFrame(tick);
    }

    function mount() {
      if (isMounted || !shouldEnable()) return;
      isMounted = true;

      overlay = document.createElement('div');
      overlay.className = isFullViewport
        ? 'magnet-lines-overlay'
        : 'magnet-lines-overlay magnet-lines-overlay--contained';
      overlay.setAttribute('aria-hidden', 'true');

      canvas = document.createElement('canvas');
      canvas.className = 'magnet-lines-canvas';
      overlay.appendChild(canvas);
      container.appendChild(overlay);

      ctx = canvas.getContext('2d');
      resize();

      window.addEventListener('pointermove', onPointerMove, { passive: true });
      document.addEventListener('pointerleave', onPointerLeave, { passive: true });
      window.addEventListener('blur', onPointerLeave, { passive: true });
      window.addEventListener('resize', resize, { passive: true });

      if (!isFullViewport && typeof ResizeObserver === 'function') {
        resizeObserver = new ResizeObserver(resize);
        resizeObserver.observe(container);
      }
    }

    function unmount() {
      if (!isMounted) return;
      isMounted = false;

      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }

      window.removeEventListener('pointermove', onPointerMove);
      document.removeEventListener('pointerleave', onPointerLeave);
      window.removeEventListener('blur', onPointerLeave);
      window.removeEventListener('resize', resize);

      if (resizeObserver) {
        resizeObserver.disconnect();
        resizeObserver = null;
      }

      if (overlay && overlay.parentNode) {
        overlay.parentNode.removeChild(overlay);
      }

      overlay = null;
      canvas = null;
      ctx = null;
      points = [];
      pointerActive = false;
      hasMoved = false;
      activeStrength = 0;
      interactiveTarget = 0;
      interactiveStrength = 0;
    }

    function onEnvironmentChange() {
      if (shouldEnable()) {
        mount();
      } else {
        unmount();
      }
    }

    motionQuery.addEventListener('change', onEnvironmentChange);
    pointerQuery.addEventListener('change', onEnvironmentChange);

    if (shouldEnable()) {
      mount();
    }

    return {
      destroy() {
        motionQuery.removeEventListener('change', onEnvironmentChange);
        pointerQuery.removeEventListener('change', onEnvironmentChange);
        unmount();
      },
      resize,
    };
  }

  window.MagnetLines = { create: createMagnetLines };

  const autoMount = () => {
    if (document.body && document.body.hasAttribute('data-magnet-lines')) createMagnetLines();
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', autoMount, { once: true });
  } else {
    autoMount();
  }
})();
