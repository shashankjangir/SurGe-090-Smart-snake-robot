(() => {
  const canvas = document.querySelector('.wave-background');
  const context = canvas?.getContext('2d');
  if (!context) return;

  const palette = getComputedStyle(canvas);
  const dots = palette.color;
  const ridge = palette.getPropertyValue('--wave-ridge').trim();
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const rows = 30;
  const halfColumns = 29;
  let width = 0;
  let height = 0;
  let pointer;
  let frame = 0;
  let previousTime;
  let phase = 0;

  function draw() {
    context.clearRect(0, 0, width, height);
    for (let row = 0; row < rows; row++) {
      const depth = (row + phase % 1) / rows;
      const perspective = 0.38 + depth * depth * 0.70;
      const ground = height * (0.04 + 1.04 * depth ** 1.4);
      const radius = (0.8 + perspective * 2.5) / 2;
      context.globalAlpha = (0.24 + depth * 0.58) * Math.min(1, depth * 16, (1 - depth) * 16);
      for (let column = -halfColumns; column <= halfColumns; column++) {
        const across = column / halfColumns;
        const x = width * (0.5 + across * perspective);
        const swell = Math.sin(across * 7 - depth * 8 + phase * 0.55);
        const lift = pointer
          ? Math.exp(-24 * (((x - pointer.x) / width) ** 2 + ((ground - pointer.y) / height) ** 2))
          : 0;
        const y = ground - height * perspective * (0.14 * swell + 0.18 * lift);
        context.fillStyle = swell > 0.65 ? ridge : dots;
        context.beginPath();
        context.arc(x, y, radius, 0, Math.PI * 2);
        context.fill();
      }
    }
    context.globalAlpha = 1;
  }

  function tick(now) {
    if (previousTime !== undefined) phase += Math.min(now - previousTime, 50) * 0.0015;
    previousTime = now;
    draw();
    frame = requestAnimationFrame(tick);
  }

  function syncPlayback() {
    cancelAnimationFrame(frame);
    previousTime = undefined;
    if (reducedMotion.matches) {
      phase = 0;
      pointer = undefined;
      draw();
    } else if (!document.hidden) {
      frame = requestAnimationFrame(tick);
    }
  }

  window.addEventListener('pointermove', event => {
    if (reducedMotion.matches || event.pointerType === 'touch') return;
    pointer = { x: event.clientX, y: event.clientY };
  }, { passive: true });
  document.documentElement.addEventListener('pointerleave', () => { pointer = undefined; });
  reducedMotion.addEventListener('change', syncPlayback);
  document.addEventListener('visibilitychange', syncPlayback);
  new ResizeObserver(() => {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    const ratio = Math.min(devicePixelRatio, 2);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    context.scale(ratio, ratio);
    draw();
  }).observe(canvas);
  syncPlayback();
})();
