(() => {

const DPR_CAP = 2;
const LOOP_SECONDS = 14.0;
const PARAMS = {
  cornerRadius: 3,
  padding: 6,
  shadowEnabled: false,
  cardSize: 37,
  frontScale: 1.28,
  cardAspect: "1:1",
  ringSize: 131,
  tilt: 0,
  perspective: 55,
  backFade: 55,
  direction: "right",
  motion: "steps",
  offsetX: 0,
  offsetY: -6,
  backgroundType: "color",
  background: "rgba(0,0,0,0)",
};
const DRAG_PARAMS = { ...PARAMS, motion: "flow" };

function mount(container, canvas, images, photos) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const keys = container.querySelector(".halo-keys");
  const caption = container.querySelector(".halo-caption");
  const motion = matchMedia("(prefers-reduced-motion: reduce)");
  container.hidden = false;
  const resize = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, DPR_CAP);
    canvas.width = Math.round(canvas.clientWidth * dpr);
    canvas.height = Math.round(canvas.clientHeight * dpr);
  };
  let t = 0;
  let last = performance.now();
  let frame = 0;
  let autoplay = !motion.matches;
  let inView = true;
  let resumeTimer;
  let snapFrame = 0;
  let snapTarget;
  let trackpadTimer;
  let trackpadStart;
  let drag;
  let manualProgress;
  let visibleProgress = 0;
  let captionMotion;
  const photoCount = Math.max(4, photos.length);
  const draw = () => {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    const { front, progress } = vkHaloTemplate.render({
      ctx, t: manualProgress ?? t, width: canvas.width, height: canvas.height,
      params: manualProgress == null ? PARAMS : DRAG_PARAMS, images, background: null,
    });
    visibleProgress = progress;
    const text = images[front] ? photos[front].caption : "";
    if (caption.textContent === text) return;

    caption.textContent = text;
    captionMotion?.cancel();
    if (text && (frame || snapFrame) && !motion.matches) {
      captionMotion = caption.animate(
        [{ opacity: 0, transform: "translateY(5px)" }, { opacity: 1, transform: "translateY(0)" }],
        { duration: 220, easing: "ease-out" },
      );
    }
  };
  const tick = (now) => {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    t = (t + dt / LOOP_SECONDS) % 1;
    draw();
    frame = requestAnimationFrame(tick);
  };
  function setPlaying(playing) {
    cancelAnimationFrame(frame);
    if (!playing) captionMotion?.cancel();
    last = performance.now();
    frame = playing && inView ? requestAnimationFrame(tick) : 0;
    clearTimeout(resumeTimer);
  }
  function resumeAfterRest() {
    clearTimeout(resumeTimer);
    if (autoplay) {
      resumeTimer = setTimeout(() => {
        if (!drag) setPlaying(true);
      }, 1300);
    }
  }

  const nearestPhoto = progress => Math.round(progress * photoCount) / photoCount;
  const moveBy = pixels => (pixels * 3) / (canvas.clientWidth * photoCount);

  function stopSettling() {
    cancelAnimationFrame(snapFrame);
    clearTimeout(trackpadTimer);
    trackpadStart = undefined;
    snapFrame = 0;
    snapTarget = undefined;
  }

  function finishAt(progress) {
    stopSettling();
    t = ((progress % 1) + 1) % 1;
    manualProgress = undefined;
    draw();
    keys.textContent = caption.textContent;
    resumeAfterRest();
  }

  function settleAt(progress) {
    stopSettling();
    const from = visibleProgress;
    if (motion.matches || Math.abs(progress - from) < 0.0001) {
      finishAt(progress);
      return;
    }
    snapTarget = progress;
    const start = performance.now();
    const settle = (now) => {
      const phase = Math.min(1, (now - start) / 240);
      if (phase >= 1) {
        finishAt(progress);
        return;
      }
      const eased = phase * phase * (3 - 2 * phase);
      manualProgress = from + (progress - from) * eased;
      draw();
      snapFrame = requestAnimationFrame(settle);
    };
    snapFrame = requestAnimationFrame(settle);
  }

  function beginManual() {
    setPlaying(false);
    stopSettling();
    return visibleProgress;
  }

  canvas.addEventListener("pointerdown", event => {
    if (!event.isPrimary || event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener("pointermove", event => {
    if (drag?.id !== event.pointerId) return;
    const distance = event.clientX - drag.x;
    if (drag.start == null) {
      if (Math.abs(distance) < 8 || Math.abs(distance) < Math.abs(event.clientY - drag.y)) return;
      drag.start = beginManual();
    }
    manualProgress = drag.start + moveBy(distance);
    draw();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    canvas.addEventListener(type, event => {
      if (drag?.id !== event.pointerId) return;
      const { start, x, y } = drag;
      drag = undefined;
      if (start == null) {
        if (type === "pointerup" && Math.hypot(event.clientX - x, event.clientY - y) < 8) {
          const bounds = canvas.getBoundingClientRect();
          const fromCenter = x - bounds.left - bounds.width / 2;
          // shortcut: centered hit areas, use projected card bounds if the ring geometry changes.
          const frontHalfWidth = bounds.height * 0.3;
          if (fromCenter < -frontHalfWidth) stepPhoto(1);
          else if (fromCenter > frontHalfWidth) stepPhoto(-1);
          else toggleAutoplay();
        } else if (!frame && snapTarget == null && trackpadStart == null) {
          resumeAfterRest();
        }
        return;
      }
      const distance = event.clientX - x;
      settleGesture(start, type === "pointerup" && Math.abs(distance) >= 24);
    });
  }

  function settleGesture(start, advance) {
    const nearest = nearestPhoto(visibleProgress);
    const initial = nearestPhoto(start);
    const step = Math.sign(visibleProgress - start) / photoCount;
    settleAt(advance && nearest === initial ? initial + step : nearest);
  }

  canvas.addEventListener("wheel", event => {
    if (drag || event.ctrlKey || Math.abs(event.deltaX) <= Math.abs(event.deltaY)) return;
    event.preventDefault();
    const units = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16
      : event.deltaMode === WheelEvent.DOM_DELTA_PAGE ? canvas.clientWidth : 1;
    trackpadStart ??= beginManual();
    clearTimeout(trackpadTimer);
    manualProgress = visibleProgress - moveBy(event.deltaX * units);
    draw();
    trackpadTimer = setTimeout(() => {
      settleGesture(trackpadStart, Math.abs(visibleProgress - trackpadStart) >= moveBy(24));
    }, 140);
  }, { passive: false });

  function toggleAutoplay() {
    autoplay = !autoplay;
    if (autoplay && (manualProgress != null || snapTarget != null)) {
      finishAt(snapTarget ?? nearestPhoto(visibleProgress));
    }
    setPlaying(autoplay);
    keys.textContent = autoplay ? "Gallery playing" : "Gallery paused";
  }

  function stepPhoto(direction) {
    const start = snapTarget ?? nearestPhoto(visibleProgress);
    beginManual();
    settleAt(start + direction / photoCount);
  }

  container.addEventListener("keydown", event => {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      stepPhoto(event.key === "ArrowLeft" ? 1 : -1);
    } else if (event.key === " ") {
      event.preventDefault();
      if (event.repeat) return;
      toggleAutoplay();
    }
  });
  motion.addEventListener("change", event => {
    if (!event.matches) return;
    autoplay = false;
    setPlaying(false);
    if (snapTarget != null) finishAt(snapTarget);
    keys.textContent = "Gallery paused";
  });

  const resizeAndDraw = () => {
    resize();
    draw();
  };
  resizeAndDraw();
  new ResizeObserver(resizeAndDraw).observe(canvas);
  new IntersectionObserver(([entry]) => {
    inView = entry.isIntersecting;
    setPlaying(inView && autoplay && !drag && snapTarget == null && manualProgress == null);
  }).observe(canvas);
  return draw;
}

function initHaloStages() {
  const stages = document.querySelectorAll(".halo-stage[data-halo-photos]");
  stages.forEach((stage) => {
    const canvas = stage.querySelector("canvas");
    if (!canvas) return;

    let photos;
    try {
      photos = JSON.parse(stage.dataset.haloPhotos);
    } catch {
      return;
    }
    if (!photos.length) return;

    const images = new Array(photos.length);
    const redraw = mount(stage, canvas, images, photos);
    if (!redraw) return;

    photos.forEach(({ src }, index) => {
      const img = new Image();
      img.decoding = "async";
      img.onload = () => {
        images[index] = img;
        redraw();
      };
      img.src = src;
    });
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initHaloStages, { once: true });
} else {
  initHaloStages();
}
})();
