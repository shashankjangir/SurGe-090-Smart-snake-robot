/* SURGE 090 Design System — GSAP Staged Choreography (gsap-core).
 * Runs only when window.gsap is loaded and respects prefers-reduced-motion. */
(function () {
  'use strict';

  function runStagger(selector) {
    if (!window.gsap) return;
    const targets = document.querySelectorAll(selector || '.t-gsap-stagger');
    if (!targets.length) return;

    const mm = window.gsap.matchMedia();
    mm.add('(prefers-reduced-motion: no-preference)', () => {
      window.gsap.fromTo(
        targets,
        { y: 12, autoAlpha: 0 },
        {
          y: 0,
          autoAlpha: 1,
          duration: 0.42,
          stagger: 0.06,
          ease: 'power3.out',
          clearProps: 'transform,opacity,visibility'
        }
      );
    });
  }

  window.SurgeDesignSystem = Object.assign(window.SurgeDesignSystem || {}, {
    runStagger
  });

  document.addEventListener('DOMContentLoaded', () => runStagger('.t-gsap-stagger'));
})();
