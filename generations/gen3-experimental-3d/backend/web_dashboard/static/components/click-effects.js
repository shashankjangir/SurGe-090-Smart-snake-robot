'use strict';

(() => {
  if (!window.gsap) return;

  // The default four-line burst and eight particles from Originkit's Click Effects.
  const svgNamespace = 'http://www.w3.org/2000/svg';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const duration = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--motion-click-duration')) || 0.36;
  const tapTolerance = 8;
  const arms = [0, 90, 180, 270];
  const angles = [30, 60, 120, 150, 210, 240, 300, 330];
  const artwork = document.createElementNS(svgNamespace, 'svg');
  artwork.classList.add('click-effect');
  artwork.setAttribute('aria-hidden', 'true');
  artwork.setAttribute('viewBox', '-45 -45 90 90');

  for (const angle of arms) {
    const arm = document.createElementNS(svgNamespace, 'line');
    arm.setAttribute('transform', 'rotate(' + angle + ')');
    arm.setAttribute('x1', '5');
    arm.setAttribute('x2', '23');
    artwork.append(arm);
  }
  for (const angle of angles) {
    const axis = document.createElementNS(svgNamespace, 'g');
    axis.setAttribute('transform', 'rotate(' + angle + ')');
    const square = document.createElementNS(svgNamespace, 'rect');
    square.setAttribute('x', '-1');
    square.setAttribute('y', '-1');
    square.setAttribute('width', '2');
    square.setAttribute('height', '2');
    axis.append(square);
    artwork.append(axis);
  }

  function play(x, y, originDialog) {
    const effect = artwork.cloneNode(true);
    let container = document.body;
    const dialog = originDialog?.open ? originDialog : document.querySelector('dialog[open]');
    const bounds = dialog?.getBoundingClientRect();
    if (bounds?.width && bounds.height && x >= bounds.left && x <= bounds.right && y >= bounds.top && y <= bounds.bottom) {
      effect.classList.add('click-effect-in-dialog');
      x = (x - bounds.left) * dialog.offsetWidth / bounds.width + dialog.scrollLeft - dialog.clientLeft;
      y = (y - bounds.top) * dialog.offsetHeight / bounds.height + dialog.scrollTop - dialog.clientTop;
      container = dialog;
    }
    effect.style.left = x + 'px';
    effect.style.top = y + 'px';
    container.append(effect);

    const timeline = gsap.timeline({ onComplete: () => effect.remove() });
    const lines = effect.querySelectorAll('line');
    const particles = effect.querySelectorAll('rect');
    timeline
      .to(lines, {
        attr: { x1: 46, x2: 46 }, duration, ease: 'power2.out',
      }, 0)
      .to(lines, { strokeWidth: 0, duration: duration * .4, ease: 'none' }, duration * .6)
      .to(particles, { x: 36, duration, ease: 'power2.out' }, 0)
      .to(particles, { scale: 0, duration: duration * .4, ease: 'none' }, duration * .6);
  }

  let press;
  // Use the browser's completed click for mouse and touch, with swipes and drops excluded.
  const capture = { capture: true, passive: true };
  document.addEventListener('pointerdown', event => {
    press = null;
    if (!event.isPrimary || event.button !== 0) return;
    if (reduced.matches || document.documentElement.classList.contains('has-entry')) return;
    press = { id: event.pointerId, x: event.clientX, y: event.clientY, released: false };
  }, capture);
  document.addEventListener('pointermove', event => {
    if (press?.id === event.pointerId && !press.released &&
        Math.hypot(event.clientX - press.x, event.clientY - press.y) > tapTolerance) press = null;
  }, capture);
  document.addEventListener('pointerup', event => {
    if (press?.id !== event.pointerId) return;
    if (Math.hypot(event.clientX - press.x, event.clientY - press.y) > tapTolerance) press = null;
    else press.released = true;
  }, capture);
  document.addEventListener('pointercancel', () => { press = null; }, capture);
  const haptic = pattern => {
    if (reduced.matches || typeof navigator?.vibrate !== 'function') return;
    try { navigator.vibrate(pattern); } catch {}
  };
  window.arenaHaptic = haptic;
  document.addEventListener('click', event => {
    const click = press;
    press = null;
    if (!event.isTrusted || !event.detail || !click?.released || reduced.matches) return;
    const { clientX: x, clientY: y } = event;
    if (Math.hypot(x - click.x, y - click.y) > tapTolerance) return;
    if (event.target.closest('button, a.pill, .genre-rail button, .booking-chips button, input[name="payMode"]')) {
      haptic(10);
    }
    const dialog = event.target.closest('dialog[open]');
    // Close buttons and method="dialog" forms can remove the top layer during this click.
    requestAnimationFrame(() => {
      if (!reduced.matches) play(x, y, dialog);
    });
  }, capture);
})();
