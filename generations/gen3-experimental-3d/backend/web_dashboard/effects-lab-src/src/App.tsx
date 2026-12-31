import { useEffect, useRef, useState, type ReactNode } from 'react';
import MarbleSprite from '../prototypes/animations/cobalt-sprite';
import GlossyLiquidLooking from '../prototypes/animations/glossy-liquid-looking';
import Spiral3DSlider from '../prototypes/animations/spiral-3d-slider';
import ScanEffect from '../prototypes/animations/scan-effect';
import LiquidGrid from '../prototypes/animations/liquid-grid';
import FluidSim from '../prototypes/animations/fluid-trail';
import FlexCarousel from '../prototypes/animations/FlexCarousel.jsx';
import LiquidDrag from '../prototypes/animations/LiquidDrag.jsx';
import HoloCard from '../prototypes/animations/HoloCard.jsx';
import DitherVeil from '../prototypes/animations/DitherVeil.jsx';
import ModelViewer from '../prototypes/animations/ModelViewer.jsx';
import Lanyard from '../prototypes/animations/Lanyard.jsx';
import TechText from '../prototypes/animations/TechText.jsx';
import ParticleText from '../prototypes/animations/ParticleText.jsx';
import StrokeText from '../prototypes/animations/StrokeText.jsx';
import EchoText from '../prototypes/animations/EchoText.jsx';
import ScrollFloat from '../prototypes/animations/ScrollFloat.jsx';
import CrystalizedBall from '../prototypes/animations/CrystalizedBall.jsx';
import MagicBento from '../prototypes/sections/MagicBento.jsx';
import ScrollStack, { ScrollStackItem } from '../prototypes/sections/ScrollStack.jsx';
import GlassSurface, { GlassGroup } from '../prototypes/ui/GlassSurface.jsx';
import PixelCard from '../prototypes/ui/PixelCard.jsx';
import FlipCard from '../prototypes/ui/FlipCard.jsx';
import ThoughtLine from '../prototypes/ui/ThoughtLine.jsx';
import FoldSend from '../prototypes/ui/FoldSend.jsx';
import ContactBlock from '../prototypes/sections/contact-block';
import { MorphingButton } from '../prototypes/ui/morphing-button';
import SplitButton from '../prototypes/ui/split-button';

// Raw scripts copied verbatim from local websites across this PC
import vkWaveFieldJs from '../prototypes/pc-effects/vk-wave-field.js?raw';
import vkMagnetLinesJs from '../prototypes/pc-effects/vk-magnet-lines.js?raw';
import vkHaloTemplateJs from '../prototypes/pc-effects/vk-halo-ring-template.js?raw';
import vkHaloRingJs from '../prototypes/pc-effects/vk-halo-ring.js?raw';
import pixelArenaClickJs from '../prototypes/pc-effects/pixel-arena-click-effects.js?raw';
import surgeFractalGridJs from '../prototypes/pc-effects/surge-canvas-fractal-grid.js?raw';
import surgeGridBeamJs from '../prototypes/pc-effects/surge-grid-beam.js?raw';
import surgeShaderLensBlurJs from '../prototypes/pc-effects/surge-shader-lens-blur.js?raw';
import surgePixelSnakeJs from '../prototypes/pc-effects/surge-pixel-snake-heading.js?raw';

interface ShowcasePage {
  id: string;
  title: string;
  file: string;
  hint: string;
  render: () => ReactNode;
}

function IframeEffect({ title, html }: { title: string; html: string }) {
  return (
    <iframe
      title={title}
      srcDoc={html}
      className="h-full w-full border-0 bg-black"
    />
  );
}

const HALO_PHOTOS = [
  ['#0ea5e9', '#1e3a8a', 'SURGE-090'],
  ['#10b981', '#064e3b', 'Line Follower'],
  ['#8b5cf6', '#312e81', 'Face Recog'],
  ['#f59e0b', '#78350f', 'Self-Balancing'],
  ['#ec4899', '#831843', 'VK Fitness'],
  ['#06b6d4', '#164e63', 'Pixel Arena'],
].map(([a, b, label], i) => ({
  caption: label,
  src: `data:image/svg+xml;utf8,${encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 512 512">
      <defs><linearGradient id="g${i}" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="${a}"/><stop offset="100%" stop-color="${b}"/>
      </linearGradient></defs>
      <rect width="512" height="512" rx="32" fill="url(#g${i})"/>
      <text x="256" y="250" text-anchor="middle" fill="white" font-family="system-ui,sans-serif" font-size="40" font-weight="700">${label}</text>
      <text x="256" y="298" text-anchor="middle" fill="rgba(255,255,255,0.75)" font-family="monospace" font-size="22">0${i + 1}</text>
    </svg>`
  )}`,
}));

const safeScript = (code: string) => code.replace(/<\/script/gi, '<\\/script');

const wrapHtml = (headCss: string, bodyHtml: string, scriptCode: string) => `<!doctype html>
<html><head><meta charset="utf-8"><style>
  html,body{margin:0;padding:0;width:100%;height:100%;overflow:hidden;background:#07080a;color:#fff;font-family:system-ui,-apple-system,sans-serif;}
  ${headCss}
</style></head><body>${bodyHtml}<script>${safeScript(scriptCode)}</script></body></html>`;

const HOLO_FRONT = `data:image/svg+xml;utf8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="630" height="880" viewBox="0 0 630 880">
    <defs>
      <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0b1220"/><stop offset="50%" stop-color="#172554"/><stop offset="100%" stop-color="#090d16"/>
      </linearGradient>
      <linearGradient id="frame" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#e2e8f0"/><stop offset="100%" stop-color="#64748b"/>
      </linearGradient>
    </defs>
    <rect width="630" height="880" rx="28" fill="url(#frame)"/>
    <rect x="24" y="24" width="582" height="832" rx="18" fill="url(#bg)"/>
    <rect x="52" y="54" width="526" height="440" rx="16" fill="#0f172a" stroke="#38bdf8" stroke-width="2" stroke-opacity="0.5"/>
    <circle cx="315" cy="274" r="128" fill="none" stroke="#38bdf8" stroke-width="3" stroke-opacity="0.65"/>
    <circle cx="315" cy="274" r="82" fill="none" stroke="#818cf8" stroke-width="2" stroke-opacity="0.8"/>
    <path d="M180 274 Q248 180 315 274 T450 274" fill="none" stroke="#e0f2fe" stroke-width="10" stroke-linecap="round"/>
    <text x="52" y="556" fill="#38bdf8" font-family="monospace" font-size="22" letter-spacing="4">SIL LAB · IIT DELHI</text>
    <text x="52" y="622" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="56" font-weight="800">SURGE-090</text>
    <text x="52" y="672" fill="#cbd5e1" font-family="system-ui,sans-serif" font-size="26">13-Segment Smart Snake Robot</text>
    <line x1="52" y1="716" x2="578" y2="716" stroke="#334155" stroke-width="2"/>
    <text x="52" y="766" fill="#94a3b8" font-family="monospace" font-size="20">PYTHON · ESP32 · RASPBERRY PI 5</text>
    <text x="52" y="806" fill="#94a3b8" font-family="monospace" font-size="20">ST3215 SERVOS · CAD</text>
  </svg>`
)}`;

const HOLO_BACK = `data:image/svg+xml;utf8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="630" height="880" viewBox="0 0 630 880">
    <rect width="630" height="880" rx="28" fill="#0f172a"/>
    <rect x="24" y="24" width="582" height="832" rx="18" fill="none" stroke="#38bdf8" stroke-width="2" stroke-opacity="0.45"/>
    <circle cx="315" cy="440" r="150" fill="none" stroke="#38bdf8" stroke-width="3" stroke-opacity="0.5"/>
    <text x="315" y="428" text-anchor="middle" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="40" font-weight="800">SHASHANK</text>
    <text x="315" y="476" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="22" letter-spacing="4">EE · IIT DELHI</text>
  </svg>`
)}`;

const HOLO_PRESETS = ['bursts', 'stars', 'shards', 'cosmos', 'rainbow', 'swirl', 'glitter', 'gold'] as const;

function HoloCardDemo() {
  const [preset, setPreset] = useState<(typeof HOLO_PRESETS)[number]>('bursts');
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-6 bg-neutral-950 p-6 pb-24">
      <HoloCard
        image={HOLO_FRONT}
        backImage={HOLO_BACK}
        alt="SURGE-090 holographic card"
        preset={preset}
        width={300}
      />
      <div className="flex flex-wrap items-center justify-center gap-1.5">
        {HOLO_PRESETS.map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => setPreset(p)}
            className={`cursor-pointer rounded-full px-3 py-1 text-xs font-medium capitalize transition-colors ${
              p === preset
                ? 'bg-white text-black'
                : 'border border-white/15 bg-white/5 text-zinc-300 hover:bg-white/15'
            }`}
          >
            {p}
          </button>
        ))}
      </div>
    </div>
  );
}

function FlexCarouselPlaceholder() {
  return (
    <div className="flex h-full w-full items-center justify-center bg-neutral-950 p-6">
      <div className="max-w-xl rounded-2xl border border-white/10 bg-neutral-900/80 p-8">
        <p className="mb-2 text-xs font-medium tracking-widest text-zinc-400 uppercase">
          Snippet Only
        </p>
        <h2 className="mb-3 text-2xl font-semibold tracking-tight">FlexCarousel</h2>
        <p className="mb-5 text-sm leading-relaxed text-zinc-400">
          This file only contains the usage JSX and imports{' '}
          <code className="rounded bg-white/10 px-1.5 py-0.5 text-zinc-200">
            ./FlexCarousel
          </code>
          . Paste the <code className="text-zinc-200">FlexCarousel</code> component source
          to render it live here.
        </p>
        <pre className="overflow-x-auto rounded-xl border border-white/10 bg-black p-4 text-xs leading-relaxed text-zinc-300">{`<FlexCarousel
  items={items}
  preset="liquid"
  intro="rise"
  cardHeight={0.5}
  gap={12}
  squeeze={0.2}
  focusOnClick
  captions
/>`}</pre>
      </div>
    </div>
  );
}

function MorphingButtonDemo() {
  const [lastEmail, setLastEmail] = useState<string | null>(null);
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-4 bg-neutral-950">
      <MorphingButton
        buttonText="Notify Me"
        placeholder="Email"
        onSubmit={(email) => setLastEmail(email)}
      />
      {lastEmail && (
        <p className="text-sm text-zinc-400">
          Submitted: <span className="text-white">{lastEmail}</span>
        </p>
      )}
    </div>
  );
}

const PAGES: ShowcasePage[] = [
  {
    id: 'cobalt-sprite',
    title: 'Cobalt Sprite',
    file: 'prototypes/animations/cobalt-sprite.tsx',
    hint: 'Move cursor to look · click & hold to squint',
    render: () => <MarbleSprite follow="page" />,
  },
  {
    id: 'glossy-liquid',
    title: 'Glossy Liquid Looking',
    file: 'prototypes/animations/glossy-liquid-looking.tsx',
    hint: 'Move cursor across canvas to pinch the contours',
    render: () => (
      <GlossyLiquidLooking
        style={{ width: '100%', height: '100%', minWidth: 0, minHeight: 0 }}
      />
    ),
  },
  {
    id: 'spiral-3d-slider',
    title: 'Spiral 3D Slider',
    file: 'prototypes/animations/spiral-3d-slider.tsx',
    hint: 'Drag, scroll, or click a card to bring it forward',
    render: () => (
      <div className="h-full w-full bg-neutral-950">
        <Spiral3DSlider background="#0a0a0b" />
      </div>
    ),
  },
  {
    id: 'scan-effect',
    title: 'Scan Effect',
    file: 'prototypes/animations/scan-effect.tsx',
    hint: 'Move cursor for depth parallax · loads remote sample image & depth map',
    render: () => <ScanEffect />,
  },
  {
    id: 'liquid-grid',
    title: 'Liquid Grid',
    file: 'prototypes/animations/liquid-grid.tsx',
    hint: 'Move cursor to ripple · click for a splash',
    render: () => <LiquidGrid mode="dots" />,
  },
  {
    id: 'fluid-trail',
    title: 'Fluid Trail',
    file: 'prototypes/animations/fluid-trail.tsx',
    hint: 'Drag cursor across the black canvas to paint fluid',
    render: () => (
      <div className="h-full w-full bg-black">
        <FluidSim color="#66FF9C" trailDuration={5} />
      </div>
    ),
  },
  {
    id: 'flex-carousel',
    title: 'Flex Carousel',
    file: 'prototypes/animations/FlexCarousel.jsx',
    hint: 'Drag, scroll, or click a card to focus it · liquid glass bend via OGL',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-neutral-950">
        <div className="relative h-[560px] w-full">
          <FlexCarousel
            preset="liquid"
            intro="rise"
            cardHeight={0.5}
            gap={12}
            squeeze={0.2}
            focusOnClick
            captions
          />
        </div>
      </div>
    ),
  },
  {
    id: 'contact-block',
    title: 'Contact Block',
    file: 'prototypes/sections/contact-block.tsx',
    hint: 'Responsive 4-card contact layout section',
    render: () => (
      <div className="flex h-full w-full items-center overflow-y-auto bg-[#0a0a0b] pb-24">
        <ContactBlock />
      </div>
    ),
  },
  {
    id: 'morphing-button',
    title: 'Morphing Button',
    file: 'prototypes/ui/morphing-button.tsx',
    hint: 'Click Notify Me to expand into an email input',
    render: () => <MorphingButtonDemo />,
  },
  {
    id: 'split-button',
    title: 'Split Button',
    file: 'prototypes/ui/split-button.tsx',
    hint: 'Click New Project to split into options',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-neutral-950">
        <SplitButton />
      </div>
    ),
  },
  // ── Discovered across local websites on this PC ──────────────────────────
  {
    id: 'vk-wave-field',
    title: 'Wave Field (VK Fitness)',
    file: 'prototypes/pc-effects/vk-wave-field.js',
    hint: '3D perspective dot-wave field · move cursor to lift waves',
    render: () => (
      <IframeEffect
        title="Wave Field"
        html={wrapHtml(
          `.wave-background{position:fixed;inset:0;width:100%;height:100%;color:rgba(255,255,255,0.65);--wave-ridge:#38bdf8;}`,
          `<canvas class="wave-background"></canvas>`,
          vkWaveFieldJs
        )}
      />
    ),
  },
  {
    id: 'vk-magnet-lines',
    title: 'Magnet Lines (VK Fitness)',
    file: 'prototypes/pc-effects/vk-magnet-lines.js',
    hint: 'Move cursor across the frame to pull the magnetic needle lattice',
    render: () => (
      <IframeEffect
        title="Magnet Lines"
        html={wrapHtml(
          `.magnet-lines-overlay{position:fixed;inset:0;pointer-events:none;}.magnet-lines-canvas{display:block;width:100%;height:100%;}`,
          `<div style="position:fixed;inset:0;display:flex;align-items:center;justify-content:center;color:rgba(255,255,255,0.3);font-size:14px;letter-spacing:0.12em;text-transform:uppercase;">Move cursor anywhere</div>`,
          vkMagnetLinesJs
        )}
      />
    ),
  },
  {
    id: 'vk-halo-ring',
    title: 'Halo Ring (VK Fitness)',
    file: 'prototypes/pc-effects/vk-halo-ring.js',
    hint: '3D canvas photo ring · drag, click sides to step, click center to pause',
    render: () => (
      <IframeEffect
        title="Halo Ring"
        html={wrapHtml(
          `.halo-stage{position:fixed;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;outline:none;}
           .halo-stage canvas{width:100%;height:100%;display:block;cursor:grab;}
           .halo-caption{position:fixed;bottom:84px;left:50%;transform:translateX(-50%);font-size:13px;letter-spacing:0.1em;text-transform:uppercase;color:rgba(255,255,255,0.75);}
           .halo-keys{position:fixed;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);}`,
          `<div class="halo-stage" tabindex="0" data-halo-photos='${JSON.stringify(HALO_PHOTOS)}'><canvas></canvas><div class="halo-caption"></div><div class="halo-keys" aria-live="polite"></div></div>`,
          `${vkHaloTemplateJs}\n${vkHaloRingJs}`
        )}
      />
    ),
  },
  {
    id: 'pixel-arena-click',
    title: 'Click Burst (Pixel Arena)',
    file: 'prototypes/pc-effects/pixel-arena-click-effects.js',
    hint: 'Click anywhere inside the canvas to trigger the 4-line + 8-particle burst',
    render: () => (
      <IframeEffect
        title="Click Effects"
        html={`<!doctype html><html><head><meta charset="utf-8"><style>
          :root{--motion-click-duration:0.42s;}
          html,body{margin:0;height:100%;overflow:hidden;background:#0a0a0c;color:rgba(255,255,255,0.45);display:flex;align-items:center;justify-content:center;font-family:system-ui,sans-serif;cursor:crosshair;user-select:none;}
          .click-effect{position:fixed;width:90px;height:90px;margin:-45px 0 0 -45px;pointer-events:none;z-index:99;}
          .click-effect line{stroke:#38bdf8;stroke-width:2;stroke-linecap:round;}
          .click-effect rect{fill:#f4f4f5;}
        </style></head><body><span style="letter-spacing:.14em;text-transform:uppercase;font-size:13px;">Click anywhere</span>
        <script src="${import.meta.env.BASE_URL}vendor/gsap.min.js"></script>
        <script>${safeScript(pixelArenaClickJs)}</script></body></html>`}
      />
    ),
  },
  {
    id: 'surge-fractal-grid',
    title: 'Fractal Grid (SurGe 090)',
    file: 'prototypes/pc-effects/surge-canvas-fractal-grid.js',
    hint: 'Serpenoid traveling wave across a glowing dot matrix',
    render: () => (
      <IframeEffect
        title="Canvas Fractal Grid"
        html={wrapHtml(
          `#canvas-fractal-grid{position:fixed;inset:0;width:100%;height:100%;display:block;}`,
          `<canvas id="canvas-fractal-grid"></canvas>`,
          surgeFractalGridJs
        )}
      />
    ),
  },
  {
    id: 'surge-grid-beam',
    title: 'Grid Beam (SurGe 090)',
    file: 'prototypes/pc-effects/surge-grid-beam.js',
    hint: 'Animated glowing light beams traveling along 2×3 grid dividers',
    render: () => (
      <IframeEffect
        title="Grid Beam"
        html={wrapHtml(
          `.grid-beam-container{position:fixed;inset:0;display:grid;grid-template-columns:repeat(3,1fr);grid-template-rows:repeat(2,1fr);}
           .grid-cell{border:1px solid rgba(255,255,255,0.06);}
           .grid-beam-canvas{position:fixed;inset:0;width:100%;height:100%;pointer-events:none;}`,
          `<div class="grid-beam-container"><div class="grid-cell"></div><div class="grid-cell"></div><div class="grid-cell"></div><div class="grid-cell"></div><div class="grid-cell"></div><div class="grid-cell"></div></div>`,
          surgeGridBeamJs
        )}
      />
    ),
  },
  {
    id: 'surge-shader-lens-blur',
    title: 'Shader Lens Blur (SurGe 090)',
    file: 'prototypes/pc-effects/surge-shader-lens-blur.js',
    hint: 'WebGL SDF ring lens blur · move cursor across canvas',
    render: () => (
      <IframeEffect
        title="Shader Lens Blur"
        html={wrapHtml(
          `.hero-section{position:fixed;inset:0;}#shader-lens-blur-canvas{width:100%;height:100%;display:block;}`,
          `<div class="hero-section"><canvas id="shader-lens-blur-canvas"></canvas></div>`,
          surgeShaderLensBlurJs
        )}
      />
    ),
  },
  {
    id: 'surge-pixel-snake-heading',
    title: 'Pixel Snake Heading (SurGe 090)',
    file: 'prototypes/pc-effects/surge-pixel-snake-heading.js',
    hint: 'Hover near the headline for serpentine motion and pixel-glyph blinks',
    render: () => (
      <IframeEffect
        title="Pixel Snake Heading"
        html={wrapHtml(
          `body{display:flex;align-items:center;justify-content:center;}
           .display-headline{font-size:clamp(3rem,10vw,8rem);font-weight:800;letter-spacing:-0.02em;color:#f4f4f5;margin:0;user-select:none;}
           .display-headline span{display:inline-block;will-change:transform;}`,
          `<h1 class="display-headline">SURGE 090</h1>`,
          surgePixelSnakeJs
        )}
      />
    ),
  },
  {
    id: 'liquid-drag',
    title: 'Liquid Drag',
    file: 'prototypes/animations/LiquidDrag.jsx',
    hint: 'Drag horizontally or use arrows for the liquid edge wipe & dispersion',
    render: () => (
      <div className="h-full w-full">
        <LiquidDrag draggable keyboard showArrows loop />
      </div>
    ),
  },
  {
    id: 'holo-card',
    title: 'Holo Card',
    file: 'prototypes/animations/HoloCard.jsx',
    hint: 'Move cursor to tilt & shimmer · click card to flip · switch foil presets below',
    render: () => <HoloCardDemo />,
  },
  {
    id: 'dither-veil',
    title: 'Dither Veil',
    file: 'prototypes/animations/DitherVeil.jsx',
    hint: 'Move cursor to reveal color through the dither · click for a shockwave burst',
    render: () => (
      <DitherVeil
        pattern="floyd"
        pixelSize={2}
        inkColor="#120f17"
        paperColor="#f4f1ea"
        revealRadius={200}
        softness={0.6}
        linger={1}
        clickBurst
      />
    ),
  },
  {
    id: 'magic-bento',
    title: 'Magic Bento',
    file: 'prototypes/sections/MagicBento.jsx',
    hint: 'Hover for border glow, spotlight, stars & tilt · click any card for a shockwave & replay',
    render: () => (
      <div className="flex h-full w-full items-center justify-center overflow-y-auto bg-[#0a0a0b] p-6 pt-24 pb-24">
        <div className="w-full max-w-5xl">
          <MagicBento
            columns={4}
            rowHeight={200}
            gap={12}
            radius={20}
            enableBorderGlow
            enableSpotlight
            spotlightRadius={300}
            enableStars
            enableTilt
            enableMagnetism
            clickEffect
          />
        </div>
      </div>
    ),
  },
  {
    id: 'scroll-stack',
    title: 'Scroll Stack',
    file: 'prototypes/sections/ScrollStack.jsx',
    hint: 'Scroll inside the stage to stack your project cards with scale, tilt & dim',
    render: () => (
      <div className="h-full w-full bg-[#0a0a0b] text-white">
        <ScrollStack
          itemDistance={120}
          itemStackDistance={26}
          stackPosition="16%"
          itemScale={0.04}
          tiltAmount={4}
          blurAmount={0.5}
          dimAmount={0.22}
          holdDistance={240}
        >
          {[
            { tag: '01 · Robotics', title: 'SURGE-090 Snake Robot', desc: '13-segment bio-inspired snake robot at SIL Lab, IIT Delhi — Python, ESP32, Raspberry Pi 5 & ST3215 servos.', bg: 'linear-gradient(135deg,#0f172a,#1e3a8a)' },
            { tag: '02 · Control', title: 'Autonomous Line Follower', desc: 'Arduino Uno controller with 3-channel calibrated sensing, PD steering, adaptive compensation & telemetry.', bg: 'linear-gradient(135deg,#052e16,#065f46)' },
            { tag: '03 · Vision', title: 'Real-Time Face Recognition', desc: 'Raspberry Pi 5 pipeline with OpenCV recognition, enrollment, Flask dashboard & SQLite logging.', bg: 'linear-gradient(135deg,#1e1b4b,#4c1d95)' },
            { tag: '04 · Web App', title: 'Pixel Arena', desc: 'Booking & rewards web app with Supabase, Cloudflare Workers, QR check-in & Playwright tests.', bg: 'linear-gradient(135deg,#27272a,#18181b)' },
            { tag: '05 · Client Site', title: 'VK Fitness', desc: 'Gym website & member portals with custom canvas motion fields and interactive cards.', bg: 'linear-gradient(135deg,#451a03,#78350f)' },
          ].map((item) => (
            <ScrollStackItem
              key={item.title}
              style={{ background: item.bg, color: '#f8fafc', maxWidth: 820, marginInline: 'auto' }}
            >
              <p className="font-mono text-xs tracking-widest text-white/60 uppercase">{item.tag}</p>
              <h2 className="mt-3 text-3xl font-bold tracking-tight">{item.title}</h2>
              <p className="mt-3 max-w-xl text-base leading-relaxed text-white/80">{item.desc}</p>
            </ScrollStackItem>
          ))}
        </ScrollStack>
      </div>
    ),
  },
  {
    id: 'glass-surface',
    title: 'Glass Surface',
    file: 'prototypes/ui/GlassSurface.jsx',
    hint: 'Press & pull the glass pills to stretch · real optical refraction & GlassGroup merge',
    render: () => (
      <div
        className="relative flex h-full w-full flex-col items-center justify-center gap-8 overflow-hidden"
        style={{
          background:
            'radial-gradient(circle at 20% 25%, #38bdf8 0%, transparent 45%), radial-gradient(circle at 80% 30%, #a855f7 0%, transparent 45%), radial-gradient(circle at 50% 80%, #f97316 0%, transparent 48%), #09090b',
        }}
      >
        <p className="pointer-events-none absolute top-1/2 -translate-y-1/2 text-center text-[clamp(3.5rem,11vw,9rem)] font-black tracking-tighter text-white/25 select-none">
          REFRACTION
        </p>

        <GlassSurface
          width={320}
          height={72}
          borderRadius={36}
          tint="auto"
          tintOpacity={0.22}
          frost={4}
          refraction={1.2}
          depth={24}
          dispersion={0.4}
          shine={1.2}
          elasticity={1}
          followPointer
        >
          <span className="text-sm font-semibold tracking-wide">Press &amp; Pull Glass</span>
        </GlassSurface>

        <GlassGroup merge={20} frost={6} refraction={1.1} dispersion={0.25} style={{ display: 'flex', gap: 14 }}>
          <GlassSurface width={220} height={64} borderRadius={32} tint="auto" tintOpacity={0.2}>
            <span className="text-sm font-medium">Merged Nav Pill</span>
          </GlassSurface>
          <GlassSurface width={64} height={64} borderRadius={32} tint="auto" tintOpacity={0.2}>
            <span className="text-lg">↗</span>
          </GlassSurface>
        </GlassGroup>
      </div>
    ),
  },
  {
    id: 'pixel-card',
    title: 'Pixel Card',
    file: 'prototypes/ui/PixelCard.jsx',
    hint: 'Hover to reveal pixel shimmer · click for a ripple pulse across 4 variants',
    render: () => (
      <div className="flex h-full w-full flex-wrap items-center justify-center gap-5 overflow-y-auto bg-[#0a0a0b] p-6 pt-24 pb-24">
        {(['default', 'blue', 'yellow', 'pink'] as const).map((variant, i) => (
          <PixelCard
            key={variant}
            variant={variant}
            introDelay={i * 120}
            style={{ width: 220, height: 290 }}
          >
            <div className="text-center">
              <p className="font-mono text-xs tracking-widest text-zinc-400 uppercase">{variant}</p>
              <p className="mt-1 text-lg font-semibold text-white">Hover me</p>
            </div>
          </PixelCard>
        ))}
      </div>
    ),
  },
  {
    id: 'flip-card',
    title: 'Flip Card',
    file: 'prototypes/ui/FlipCard.jsx',
    hint: 'Click, drag or flick to flip · hover to tilt with glare (Y-axis & X-axis)',
    render: () => (
      <div className="flex h-full w-full flex-wrap items-center justify-center gap-8 overflow-y-auto bg-[#0a0a0b] p-6 pt-24 pb-24">
        <FlipCard
          axis="y"
          width={290}
          height={380}
          front={
            <div className="flex h-full flex-col justify-between bg-gradient-to-br from-sky-500/20 via-zinc-900 to-indigo-950 p-7">
              <span className="font-mono text-xs tracking-widest text-sky-300 uppercase">Axis · Y</span>
              <div>
                <h3 className="text-2xl font-semibold tracking-tight text-white">SURGE-090</h3>
                <p className="mt-2 text-sm text-zinc-300">Smart articulated snake robot. Drag sideways or click to flip.</p>
              </div>
            </div>
          }
          back={
            <div className="flex h-full flex-col justify-between bg-zinc-900 p-7">
              <span className="font-mono text-xs tracking-widest text-zinc-400 uppercase">Specs</span>
              <div className="space-y-3 text-sm text-zinc-300">
                <p><strong className="text-white">Role:</strong> Hardware &amp; control</p>
                <p><strong className="text-white">Motion:</strong> Multi-segment articulated gait</p>
                <p><strong className="text-white">Repo:</strong> SurGe-090-Smart-snake-robot</p>
              </div>
              <span className="font-mono text-xs text-zinc-500">Drag back →</span>
            </div>
          }
        />
        <FlipCard
          axis="x"
          width={290}
          height={380}
          front={
            <div className="flex h-full flex-col justify-between bg-gradient-to-br from-emerald-500/20 via-zinc-900 to-teal-950 p-7">
              <span className="font-mono text-xs tracking-widest text-emerald-300 uppercase">Axis · X</span>
              <div>
                <h3 className="text-2xl font-semibold tracking-tight text-white">Line Follower</h3>
                <p className="mt-2 text-sm text-zinc-300">Autonomous sensor-guided robot. Drag vertically or click to flip.</p>
              </div>
            </div>
          }
          back={
            <div className="flex h-full flex-col justify-between bg-zinc-900 p-7">
              <span className="font-mono text-xs tracking-widest text-zinc-400 uppercase">Details</span>
              <div className="space-y-3 text-sm text-zinc-300">
                <p><strong className="text-white">Role:</strong> Embedded systems &amp; PID</p>
                <p><strong className="text-white">Track:</strong> Autonomous path following</p>
                <p><strong className="text-white">Repo:</strong> autonomous-line-following-robot</p>
              </div>
              <span className="font-mono text-xs text-zinc-500">Drag vertically ↕</span>
            </div>
          }
        />
      </div>
    ),
  },
  {
    id: 'thought-line',
    title: 'Thought Line',
    file: 'prototypes/ui/ThoughtLine.jsx',
    hint: 'Streaming status line with live timer & collapsible step trace — toggle working/settled',
    render: () => <ThoughtLineDemo />,
  },
  {
    id: 'fold-send',
    title: 'Fold Send',
    file: 'prototypes/ui/FoldSend.jsx',
    hint: 'Click to fold paper plane & take off · right button tests failed/retry state',
    render: () => (
      <div className="flex h-full w-full flex-wrap items-center justify-center gap-6 bg-[#0a0a0b] p-6 pt-24 pb-24">
        <FoldSend
          onSend={() => new Promise((resolve) => setTimeout(resolve, 650))}
          label="Send message"
          pendingLabel="Sending"
          successLabel="Sent"
        />
        <FoldSend
          onSend={() =>
            new Promise((_, reject) =>
              setTimeout(() => reject(new Error('Simulated failure')), 650)
            )
          }
          label="Test failure"
          pendingLabel="Sending"
          retryLabel="Try again"
        />
      </div>
    ),
  },
  {
    id: 'model-viewer',
    title: 'Model Viewer',
    file: 'prototypes/animations/ModelViewer.jsx',
    hint: 'Drag to rotate · Ctrl/Cmd + scroll to zoom · double-click to reset',
    render: () => (
      <div className="flex h-full w-full flex-col items-center justify-center bg-[radial-gradient(circle_at_50%_40%,#1e293b_0%,#09090b_70%)] p-6 pt-20 pb-24">
        <ModelViewer
          url={`${import.meta.env.BASE_URL}assets/3d/showcase-model.obj`}
          width="100%"
          height={480}
          environment="studio"
          autoRotate
          hoverTilt={0.2}
          style={{ maxWidth: 680 }}
        />
        <p className="mt-2 font-mono text-[11px] text-zinc-500">
          Sample OBJ loaded from public/assets/3d/showcase-model.obj — swap url for any .glb/.gltf/.fbx/.obj
        </p>
      </div>
    ),
  },
  {
    id: 'lanyard',
    title: 'Lanyard',
    file: 'prototypes/animations/Lanyard.jsx',
    hint: 'Drag, stretch & throw the badge · click to flip (holographic finish)',
    render: () => (
      <div className="h-full w-full bg-[radial-gradient(circle_at_50%_20%,#18181b_0%,#09090b_70%)]">
        <Lanyard
          frontImage={LANYARD_FRONT}
          backImage={LANYARD_BACK}
          finish="holographic"
          cardColor="#0f172a"
          strapColor="#18181b"
          metal="silver"
        />
      </div>
    ),
  },
  {
    id: 'tech-text',
    title: 'Tech Text',
    file: 'prototypes/animations/TechText.jsx',
    hint: 'Hover to outline letters · drag off the baseline · click to kick ripple',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-[#0a0a0b] p-6 pt-20 pb-24 text-white">
        <div className="h-[480px] w-full max-w-5xl">
          <TechText
            text="SHASHANK"
            fontWeight={600}
            fontSize={150}
            color="#f4f4f5"
            accentColor="#38bdf8"
            reveal="letter"
            dashLength={4}
            dashGap={2}
            specks={15}
            intro="metrics"
            introDuration={2}
            clickKick
            guides
          />
        </div>
      </div>
    ),
  },
  {
    id: 'particle-text',
    title: 'Particle Text',
    file: 'prototypes/animations/ParticleText.jsx',
    hint: 'Move pointer to repel particles · click anywhere for a spring burst',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-[#0a0a0b] p-6 pt-20 pb-24 text-white">
        <div className="h-[420px] w-full max-w-5xl">
          <ParticleText
            text="SHASHANK"
            particleSize={2}
            density={4}
            color="#f4f4f5"
            highlightColor="#ff5a36"
            highlightMode="motion"
            shape="circle"
            intro="gather"
            scatter={180}
            gatherDuration={1600}
            stagger={420}
            clickBurst
            burstStrength={1}
            pointerRepel={40}
            repelRadius={120}
            idleDrift={0.7}
            trigger="mount"
            fontSize="clamp(3.5rem, 12vw, 8.5rem)"
            fontWeight={800}
            glow
          />
        </div>
      </div>
    ),
  },
  {
    id: 'stroke-text',
    title: 'Stroke Text',
    file: 'prototypes/animations/StrokeText.jsx',
    hint: 'Draws SVG outlines then wipes fill in · hover to redraw the stroke',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-[#0a0a0b] p-6 pt-20 pb-24 text-white">
        <div className="w-full max-w-5xl">
          <StrokeText
            text="Draw Attention"
            strokeColor="#A78BFA"
            strokeStyle="solid"
            strokeWidth={1.4}
            dashLength={10}
            drawDuration={1.6}
            fillDelay={0.2}
            stagger={0.05}
            ease="power2.out"
            trigger="mount"
            fillMode="wipe"
            wipeFrom="left"
            fontSize={128}
            fontWeight={800}
            letterSpacing={-4}
            hoverRedraw
          />
        </div>
      </div>
    ),
  },
  {
    id: 'echo-text',
    title: 'Echo Text',
    file: 'prototypes/animations/EchoText.jsx',
    hint: 'Move cursor around text for trailing echoes · click for an expanding burst',
    render: () => (
      <div className="flex h-full w-full items-center justify-center bg-[#0a0a0b] p-6 pt-20 pb-24 text-white">
        <EchoText
          text="Motion Echo"
          echoes={12}
          lag={0.24}
          offset={36}
          direction="right"
          fade={0.72}
          blur={3}
          tint="#7dd3fc"
          echoStyle="solid"
          echoScale={1}
          mode="both"
          trail="pointer"
          clickBurst
          cursorRadius={320}
          duration={900}
          ease="ease-out"
          fontSize="clamp(3rem, 9vw, 7rem)"
          fontWeight={800}
        />
      </div>
    ),
  },
  {
    id: 'scroll-float',
    title: 'Scroll Float',
    file: 'prototypes/animations/ScrollFloat.jsx',
    hint: 'Scroll inside this page to preview all 5 effects (float, flip, scatter, blur, wave)',
    render: () => <ScrollFloatDemo />,
  },
  {
    id: 'crystalized-ball',
    title: 'Crystalized Ball',
    file: 'prototypes/animations/CrystalizedBall.jsx',
    hint: 'Move cursor to heat the rim & swirl dust · click to shake the sphere',
    render: () => (
      <div className="h-full w-full bg-black">
        <CrystalizedBall
          preset="plasma"
          color="#F25BD0"
          size={0.7}
          crackle={0.85}
          fill={0.5}
          interactive
          hoverStrength={0.7}
        />
      </div>
    ),
  },
];

const LANYARD_FRONT = `data:image/svg+xml;utf8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="900" viewBox="0 0 640 900">
    <defs>
      <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0%" stop-color="#0f172a"/>
        <stop offset="55%" stop-color="#1e293b"/>
        <stop offset="100%" stop-color="#020617"/>
      </linearGradient>
      <linearGradient id="acc" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0%" stop-color="#38bdf8"/>
        <stop offset="100%" stop-color="#a78bfa"/>
      </linearGradient>
    </defs>
    <rect width="640" height="900" fill="url(#bg)"/>
    <circle cx="320" cy="360" r="145" fill="none" stroke="url(#acc)" stroke-width="3" opacity="0.5"/>
    <circle cx="320" cy="360" r="110" fill="#1e293b" stroke="#334155" stroke-width="2"/>
    <text x="320" y="388" text-anchor="middle" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="78" font-weight="700" letter-spacing="-2">SJ</text>
    <text x="320" y="135" text-anchor="middle" fill="#94a3b8" font-family="monospace" font-size="22" letter-spacing="6">IIT DELHI · EE</text>
    <text x="320" y="595" text-anchor="middle" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="48" font-weight="700">Shashank Jangir</text>
    <text x="320" y="645" text-anchor="middle" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="24">Hardware · Robotics · Web</text>
    <rect x="190" y="705" width="260" height="4" rx="2" fill="url(#acc)"/>
    <text x="320" y="785" text-anchor="middle" fill="#64748b" font-family="monospace" font-size="20" letter-spacing="3">ID · 2026</text>
  </svg>`
)}`;

const LANYARD_BACK = `data:image/svg+xml;utf8,${encodeURIComponent(
  `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="900" viewBox="0 0 640 900">
    <rect width="640" height="900" fill="#09090b"/>
    <rect x="44" y="44" width="552" height="812" rx="28" fill="none" stroke="#27272a" stroke-width="2"/>
    <text x="320" y="210" text-anchor="middle" fill="#71717a" font-family="monospace" font-size="20" letter-spacing="5">PORTFOLIO PASS</text>
    <text x="320" y="340" text-anchor="middle" fill="#f4f4f5" font-family="system-ui,sans-serif" font-size="30" font-weight="600">Selected Works</text>
    <text x="320" y="405" text-anchor="middle" fill="#a1a1aa" font-family="monospace" font-size="22">SURGE-090 Snake Robot</text>
    <text x="320" y="450" text-anchor="middle" fill="#a1a1aa" font-family="monospace" font-size="22">Autonomous Line Follower</text>
    <text x="320" y="495" text-anchor="middle" fill="#a1a1aa" font-family="monospace" font-size="22">Real-Time Face Recognition</text>
    <text x="320" y="540" text-anchor="middle" fill="#a1a1aa" font-family="monospace" font-size="22">Self-Balancing Robot</text>
    <text x="320" y="690" text-anchor="middle" fill="#38bdf8" font-family="monospace" font-size="20">github.com/shashankjangir</text>
    <text x="320" y="730" text-anchor="middle" fill="#71717a" font-family="monospace" font-size="18">ee1241048@ee.iitd.ac.in</text>
  </svg>`
)}`;

const THOUGHT_STEPS = [
  'Reading the question',
  'Searching your notes',
  'Drafting an answer',
];

function ThoughtLineDemo() {
  const [working, setWorking] = useState(true);
  const [stepCount, setStepCount] = useState(1);

  useEffect(() => {
    if (!working) return;
    setStepCount(1);
    const t1 = setTimeout(() => setStepCount(2), 1100);
    const t2 = setTimeout(() => setStepCount(3), 2200);
    const t3 = setTimeout(() => setWorking(false), 3600);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
    };
  }, [working]);

  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-8 bg-[#0a0a0b] p-6 pt-24 pb-24">
      <div className="min-h-[160px] w-full max-w-md rounded-2xl border border-white/10 bg-zinc-950/80 p-8">
        <ThoughtLine
          working={working}
          steps={THOUGHT_STEPS.slice(0, stepCount)}
          label="Thinking…"
          doneLabel="Thought for"
          glyph="sparkle"
          glyphColor="#38bdf8"
          fontSize={16}
          collapsible
          collapseOnSettle
          showTimer
        />
      </div>
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => setWorking(true)}
          className="cursor-pointer rounded-full border border-white/15 bg-white/10 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-white/20"
        >
          Replay
        </button>
        <button
          type="button"
          onClick={() => setWorking((w) => !w)}
          className="cursor-pointer rounded-full border border-white/15 bg-zinc-900 px-4 py-2 text-xs font-medium text-zinc-300 transition-colors hover:bg-zinc-800 hover:text-white"
        >
          {working ? 'Settle now' : 'Start working'}
        </button>
      </div>
    </div>
  );
}

function ScrollFloatDemo() {
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const effects = [
    { effect: 'float', label: 'Float Effect', color: '#38bdf8' },
    { effect: 'flip', label: 'Flip Drum', color: '#a78bfa' },
    { effect: 'scatter', label: 'Scatter In', color: '#f472b6' },
    { effect: 'blur', label: 'Blur Focus', color: '#34d399' },
    { effect: 'wave', label: 'Wave Swell', color: '#fbbf24' },
  ] as const;

  return (
    <div
      ref={scrollerRef}
      className="h-full w-full overflow-y-auto bg-[#0a0a0b] px-6 text-center text-white"
    >
      <div className="flex h-[85vh] flex-col items-center justify-center">
        <p className="font-mono text-xs tracking-widest text-zinc-500 uppercase">Scroll down</p>
        <p className="mt-2 text-sm text-zinc-400">↓ All 5 ScrollFloat presets linked to this container</p>
      </div>
      {effects.map(({ effect, label, color }) => (
        <section
          key={effect}
          className="flex min-h-[75vh] flex-col items-center justify-center"
        >
          <span className="mb-2 font-mono text-xs tracking-widest text-zinc-500 uppercase">
            effect=&quot;{effect}&quot;
          </span>
          <ScrollFloat
            scrollContainerRef={scrollerRef}
            effect={effect}
            fromColor={color}
            animationDuration={1}
            ease="back.inOut(2)"
            scrollStart="center bottom+=50%"
            scrollEnd="bottom bottom-=40%"
            stagger={0.03}
          >
            {label}
          </ScrollFloat>
        </section>
      ))}
      <div className="h-[35vh]" />
    </div>
  );
}

export default function App() {
  const [index, setIndex] = useState(0);
  const page = PAGES[index];

  const prev = () => setIndex((i) => (i - 1 + PAGES.length) % PAGES.length);
  const next = () => setIndex((i) => (i + 1) % PAGES.length);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA')) return;
      if (e.key === 'ArrowRight') next();
      if (e.key === 'ArrowLeft') prev();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <div className="relative h-[100dvh] w-screen overflow-hidden bg-[#03070e] text-[#f8fafc]">
      {/* Only mount the active effect so we keep one WebGL/canvas loop running at a time */}
      <main key={page.id} className="h-full w-full">
        {page.render()}
      </main>

      {/* Top-left page label — SurGe 090 glass pill */}
      <header className="pointer-events-none fixed top-4 left-4 z-50 max-w-md rounded-2xl border border-[#4da2ff]/30 bg-[#03070e]/75 px-4 py-3 shadow-lg backdrop-blur-md">
        <div className="flex items-center gap-2">
          <span className="inline-block h-2 w-2 rounded-full bg-[#55db9c]" aria-hidden="true" />
          <span className="font-mono text-[10px] font-semibold tracking-widest text-[#4da2ff] uppercase">
            SURGE 090 · Effects Lab
          </span>
          <span className="ml-auto font-mono text-xs text-slate-400 tabular-nums">
            {String(index + 1).padStart(2, '0')} / {String(PAGES.length).padStart(2, '0')}
          </span>
        </div>
        <h1 className="surge-lab-title mt-1 text-sm font-semibold tracking-tight text-white">
          {page.title}
        </h1>
        <p className="mt-0.5 text-xs text-slate-300">{page.hint}</p>
        <p className="mt-0.5 font-mono text-[11px] text-slate-500">{page.file}</p>
      </header>

      {/* Top-right console links */}
      <div className="fixed top-4 right-4 z-50 flex items-center gap-2">
        <a
          href="/design-system"
          className="inline-flex min-h-[36px] items-center rounded-full border border-white/15 bg-[#03070e]/75 px-3.5 text-xs font-semibold text-[#dceeff] backdrop-blur-md transition-colors hover:border-[#4da2ff]/60 hover:text-white active:scale-[0.96]"
        >
          ← Design System
        </a>
        <a
          href="/gen3"
          className="inline-flex min-h-[36px] items-center rounded-full border border-[#4da2ff]/40 bg-[#4da2ff]/15 px-3.5 text-xs font-semibold text-[#dceeff] backdrop-blur-md transition-colors hover:bg-[#4da2ff]/25 hover:text-white active:scale-[0.96]"
        >
          Gen 3 Console
        </a>
      </div>

      {/* Bottom navigation dock */}
      <nav
        aria-label="Effects navigation"
        className="fixed bottom-4 left-1/2 z-50 flex max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-2 rounded-full border border-[#4da2ff]/25 bg-[#03070e]/80 px-2 py-2 shadow-xl backdrop-blur-md"
      >
        <button
          type="button"
          onClick={prev}
          className="min-h-[34px] cursor-pointer rounded-full px-3 py-1.5 text-xs font-semibold whitespace-nowrap text-slate-200 transition-colors hover:bg-[#4da2ff]/20 hover:text-white active:scale-[0.96]"
        >
          ← Prev
        </button>

        <div className="flex items-center gap-1 overflow-x-auto px-1">
          {PAGES.map((p, i) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setIndex(i)}
              title={p.title}
              aria-current={i === index ? 'page' : undefined}
              className={`min-h-[32px] cursor-pointer rounded-full px-2.5 py-1 text-xs font-semibold whitespace-nowrap tabular-nums transition-colors active:scale-[0.96] ${
                i === index
                  ? 'bg-[#4da2ff] text-[#03070e]'
                  : 'text-slate-400 hover:bg-white/10 hover:text-white'
              }`}
            >
              {String(i + 1).padStart(2, '0')}
            </button>
          ))}
        </div>

        <button
          type="button"
          onClick={next}
          className="min-h-[34px] cursor-pointer rounded-full px-3 py-1.5 text-xs font-semibold whitespace-nowrap text-slate-200 transition-colors hover:bg-[#4da2ff]/20 hover:text-white active:scale-[0.96]"
        >
          Next →
        </button>
      </nav>
    </div>
  );
}
