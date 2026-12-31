/* eslint-disable */
// Spiral 3D Slider — Originkit

// Delivered by Originkit · stack: nextjs
"use client";

// Delivered by Originkit · stack: framer
// Paste into a Framer code component. Property controls included.
import * as React from "react"
import { useEffect, useRef } from "react"
/**
 * Spiral 3D Slider: photos wound onto a helix that drifts past the camera.
 * Each one swings round the spiral, turning away and shrinking as it goes,
 * and softens into a blur the further it is from the front. It turns on its
 * own; drag, scroll or use the arrow keys to take over, and it picks up again
 * once you let go.
 *
 * Based on Spiral 3D Slider from Componentry (componentry.dev) by Harsh Jadhav, MIT licensed.
 *
 * @framerSupportedLayoutWidth fixed
 * @framerSupportedLayoutHeight fixed
 * @framerIntrinsicWidth 480
 * @framerIntrinsicHeight 320
 */

interface Slide {
    image: string
    /** Which band of the cover crop shows: -250 bottom edge flush, 0 centred, 250 top edge flush. */
    offsetY?: number
    alt: string
}

interface Spiral3DSliderProps {
    items: Slide[]
    radius: number
    verticalGap: number
    cardWidth: number
    cardHeight: number
    autoRotate: boolean
    autoSpeed: number
    smoothing: number
    blur: number
    fov: number
    cornerRadius: number
    background: string
    style?: React.CSSProperties
}

const IMG = (id: string) => `https://images.unsplash.com/photo-${id}?auto=format&fit=crop&w=640&q=80`

const SAMPLE: Slide[] = [
    { image: IMG("1740848703674-82fc03bb7053"), offsetY: 0, alt: "A barn below a long ridge" },
    { image: IMG("1643804158865-df09560b2bcc"), offsetY: 0, alt: "A film camera on a wooden table" },
    { image: IMG("1609710689111-e514740f4647"), offsetY: 0, alt: "Dry hills fading into haze" },
    { image: IMG("1760402327535-85a771fb034c"), offsetY: 0, alt: "Two tall stoneware vases in warm light" },
    { image: IMG("1553670440-f4fa1dfeabf4"), offsetY: 0, alt: "Two people in sun hats on a beach" },
    { image: IMG("1758192261282-23491648a886"), offsetY: 0, alt: "Shelves of objects under a glowing lamp" },
    { image: IMG("1785582191986-163f02972269"), offsetY: 0, alt: "Bathers on a rocky cove in late sun" },
    { image: IMG("1760445529402-3accb85b4dfc"), offsetY: 0, alt: "Wooden shelves striped with evening sun" },
    { image: IMG("1692992258436-9e03ae4279ca"), offsetY: 0, alt: "Sunbathers on rocks by a blue sea" },
    { image: IMG("1793078479552-eb98223c2ad8"), offsetY: 0, alt: "A pour-over coffee maker in warm light" },
    { image: IMG("1618599919511-c0cd9e3625cd"), offsetY: 0, alt: "An orange house in afternoon sun" },
    { image: IMG("1755294527049-fa345d0ca99a"), offsetY: 0, alt: "A woman in a headscarf in a sunny garden" },
]

// Scene constants from the original three.js setup: camera at z = 10 looking at the origin.
const CAMERA_Z = 10
const DEPTH = 2.55 // spiral depth, in scene units
const ANGLE_STEP = 0.78 // radians between neighbours
const TWIST = 1.12 // how far cards turn to follow the spiral
const MIN_SLIDES = 16
const WHEEL_GAIN = 0.0024
const IDLE_MS = 450

// Card Width and Vertical Gap used to be capped at a share of the frame
// (min(value, frameWidth * 0.225) and min(value, frameHeight * 0.082)), so in a
// small frame the sliders stopped doing anything past ~115 / ~26. They now
// scale by that same share instead: at the original defaults (255 / 64) the
// result is exactly the old cap, and every value across the range moves the cards.
const REF_CARD_WIDTH = 255
const REF_GAP = 64
// Card Height shares Card Width's frame scale, so the card keeps its shape in a small frame.
const cardScale = (fw: number) => Math.min(1, (fw * 0.225) / REF_CARD_WIDTH)
const gapPx = (verticalGap: number, fh: number) => verticalGap * Math.min(1, (fh * 0.082) / REF_GAP)

function wrapped(value: number, length: number) {
    const w = ((value % length) + length) % length
    return w > length / 2 ? w - length : w
}

function __OriginkitBase_Spiral3DSlider(props: Partial<Spiral3DSliderProps>) {
    const {
        items,
        radius = 199,
        verticalGap = 160,
        cardWidth = 239,
        cardHeight = 159,
        autoRotate = true,
        autoSpeed = 0.13,
        smoothing = 0.065,
        blur = 1.65,
        fov = 44,
        cornerRadius = 19,
        background = "#00000000",
        style,
    } = props
    const list = items && items.length ? items : SAMPLE
    // The spiral needs enough cards to read as a helix, so short lists repeat.
    const slides = Array.from({ length: Math.max(list.length, MIN_SLIDES) }, (_, i) => list[i % list.length])

    const rootRef = useRef<HTMLDivElement>(null)
    const cardRefs = useRef<(HTMLDivElement | null)[]>([])
    const target = useRef(0)
    const progress = useRef(0)
    const lastInput = useRef(-Infinity)
    const resolvedProps: Spiral3DSliderProps = {
        items: list,
        radius,
        verticalGap,
        cardWidth,
        cardHeight,
        autoRotate,
        autoSpeed,
        smoothing,
        blur,
        fov,
        cornerRadius,
        background,
        style,
    }
    const settings = useRef(resolvedProps)
    settings.current = resolvedProps

    // One frame loop drives every card; it idles while the block is offscreen.
    useEffect(() => {
        const root = rootRef.current
        if (!root) return
        const motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)")
        let raf = 0
        let visible = true
        let last = performance.now()
        const filters: string[] = []

        const frame = (now: number) => {
            const dt = Math.min((now - last) / 1000, 0.05)
            last = now
            const s = settings.current
            const reduce = motionQuery.matches
            if (s.autoRotate && !reduce && now - lastInput.current > IDLE_MS) target.current += s.autoSpeed * dt

            // Held, the spiral stays under the finger; Smoothing eases everything a hand lets go of.
            const ease = reduce || drag.current ? 1 : 1 - Math.pow(1 - s.smoothing, Math.min(dt * 60, 3))
            progress.current += (target.current - progress.current) * ease

            const fw = root.clientWidth
            const fh = root.clientHeight
            // Pixels per scene unit at the focal plane, so the CSS camera matches the original fov.
            const factor = fh / (2 * CAMERA_Z * Math.tan((s.fov * Math.PI) / 360))
            const w = s.cardWidth * cardScale(fw)
            const h = s.cardHeight * cardScale(fw)
            const r = Math.min(s.radius, fw * 0.245)
            const gap = gapPx(s.verticalGap, fh)
            const depth = DEPTH * factor
            const count = cardRefs.current.length

            cardRefs.current.forEach((el, i) => {
                if (!el) return
                const pos = wrapped(i - progress.current, count)
                const angle = pos * ANGLE_STEP
                const near = (Math.cos(angle) + 1) / 2
                const distance = Math.min(Math.abs(pos) / (count * 0.43), 1)
                const scale = 0.74 + near * 0.26
                const softness = Math.pow(distance, 1.28) * s.blur

                el.style.width = `${w}px`
                el.style.height = `${h}px`
                // Rounded is a share of the largest radius the card can take (half its short side).
                el.style.borderRadius = `${((Math.min(w, h) / 2) * Math.max(0, Math.min(100, Number(s.cornerRadius) || 0)) / 100).toFixed(2)}px`
                el.style.margin = `${-h / 2}px 0 0 ${-w / 2}px`
                el.style.transform =
                    `translate3d(${(Math.sin(angle) * r).toFixed(2)}px, ${(pos * gap).toFixed(2)}px, ${(Math.cos(angle) * depth).toFixed(2)}px) ` +
                    `rotateY(${(-Math.sin(angle) * TWIST).toFixed(4)}rad) scale(${scale.toFixed(4)})`
                // Rounded so the filter only restyles when the blur visibly changes.
                const px = Math.round(softness * w * 0.008 * 10) / 10
                const f = `blur(${px}px) saturate(1.18) contrast(1.08) brightness(${(1.04 - Math.min(softness * 0.025, 0.07)).toFixed(3)})`
                if (filters[i] !== f) {
                    filters[i] = f
                    el.style.filter = f
                }
            })

            const stage = root.firstElementChild as HTMLElement | null
            if (stage) stage.style.perspective = `${(CAMERA_Z * factor).toFixed(1)}px`
            raf = visible ? requestAnimationFrame(frame) : 0
        }

        const io = new IntersectionObserver(([e]) => {
            visible = e.isIntersecting
            if (visible && !raf) {
                last = performance.now()
                raf = requestAnimationFrame(frame)
            }
        })
        io.observe(root)
        raf = requestAnimationFrame(frame)

        // Wheel needs a non-passive listener so the page doesn't scroll underneath.
        const onWheel = (e: WheelEvent) => {
            e.preventDefault()
            lastInput.current = performance.now()
            const d = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX
            target.current += Math.sign(d) * Math.min(Math.abs(d), 160) * WHEEL_GAIN
        }
        root.addEventListener("wheel", onWheel, { passive: false })

        return () => {
            cancelAnimationFrame(raf)
            io.disconnect()
            root.removeEventListener("wheel", onWheel)
        }
    }, [])

    // Drag along either axis: up or left pulls the next card forward.
    const drag = useRef<{ x: number; y: number; t: number; v: number; id: number; far: number; hit: number } | null>(null)
    const unitsPer = (dx: number, dy: number) => {
        const root = rootRef.current
        if (!root) return 0
        const r = Math.min(radius, root.clientWidth * 0.245)
        const gap = gapPx(verticalGap, root.clientHeight)
        return Math.abs(dx) > Math.abs(dy) ? -dx / (r * ANGLE_STEP) : -dy / gap
    }

    const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
        if (e.pointerType === "mouse" && e.button !== 0) return
        e.currentTarget.setPointerCapture(e.pointerId)
        // The card pressed, read before capture retargets the pointer.
        const hit = cardRefs.current.findIndex((el) => !!el && el.contains(e.target as Node))
        drag.current = { x: e.clientX, y: e.clientY, t: performance.now(), v: 0, id: e.pointerId, far: 0, hit }
        lastInput.current = performance.now()
    }

    const onPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
        const d = drag.current
        if (!d || d.id !== e.pointerId) return
        const now = performance.now()
        d.far += Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y)
        const delta = unitsPer(e.clientX - d.x, e.clientY - d.y)
        target.current += delta
        d.v = d.v * 0.6 + (delta / Math.max(now - d.t, 1)) * 0.4
        d.x = e.clientX
        d.y = e.clientY
        d.t = now
        lastInput.current = now
    }

    const onPointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
        const d = drag.current
        if (!d || d.id !== e.pointerId) return
        if (d.far < 5) {
            // A click on a card off the front brings it round to the front.
            if (d.hit >= 0) target.current = progress.current + wrapped(d.hit - progress.current, cardRefs.current.length)
        } else {
            // A flick carries on a little, about a fifth of a second of travel.
            target.current += Math.max(-3, Math.min(3, d.v * 200))
        }
        drag.current = null
        lastInput.current = performance.now()
    }

    const onKeyDown = (e: React.KeyboardEvent) => {
        const dir = e.key === "ArrowDown" || e.key === "ArrowRight" ? 1 : e.key === "ArrowUp" || e.key === "ArrowLeft" ? -1 : 0
        if (!dir) return
        e.preventDefault()
        lastInput.current = performance.now()
        target.current = Math.round(target.current) + dir
    }

    return (
        <div
            ref={rootRef}
            role="region"
            aria-roledescription="carousel"
            aria-label="Spiral image gallery"
            tabIndex={0}
            onKeyDown={onKeyDown}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
            style={{
                position: "relative",
                width: "100%",
                height: "100%",
                ...style,
                overflow: "hidden",
                background,
                cursor: "grab",
                touchAction: "none",
                userSelect: "none",
                outline: "none",
            }}
        >
            {/* The scene's own box sits at depth 0 and would catch clicks meant for the cards behind it. */}
            <div style={{ position: "absolute", inset: 0, transformStyle: "preserve-3d", perspective: 400, pointerEvents: "none" }}>
                {slides.map((slide, i) => (
                    <div
                        key={i}
                        ref={(el) => {
                            cardRefs.current[i] = el
                        }}
                        aria-hidden={i >= list.length}
                        style={{
                            position: "absolute",
                            top: "50%",
                            left: "50%",
                            width: 108,
                            height: 72,
                            margin: "-36px 0 0 -54px",
                            overflow: "hidden",
                            background: "#1c1c1e",
                            backfaceVisibility: "visible",
                            willChange: "transform, filter",
                            pointerEvents: "auto",
                        }}
                    >
                        {slide.image && (
                            <img
                                src={slide.image}
                                alt={i < list.length ? slide.alt : ""}
                                draggable={false}
                                decoding="async"
                                style={{
                                    width: "100%",
                                    height: "100%",
                                    objectFit: "cover",
                                    // A share of the crop overflow, not pixels, so every step moves the
                                    // picture whatever its proportions; 0 is the centred crop.
                                    objectPosition: `50% ${50 - (Math.max(-250, Math.min(250, Number(slide.offsetY) || 0)) / 250) * 50}%`,
                                    display: "block",
                                    pointerEvents: "none",
                                }}
                            />
                        )}
                    </div>
                ))}
            </div>
        </div>
    )
}

Spiral3DSlider.defaultProps = {
    items: [{"alt":"A barn below a long ridge","image":"https://images.unsplash.com/photo-1771926011257-833cdebd429a?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":250},{"alt":"A film camera on a wooden table","image":"https://images.unsplash.com/photo-1640951613773-54706e06851d?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":16},{"alt":"Dry hills fading into haze","image":"https://images.unsplash.com/photo-1718962984316-78a814ac1ded?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":38},{"alt":"Two tall stoneware vases in warm light","image":"https://images.unsplash.com/photo-1637154044866-f5114507b80b?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":250},{"alt":"Two people in sun hats on a beach","image":"https://images.unsplash.com/photo-1610686544711-8f16ba676d31?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":118},{"alt":"Shelves of objects under a glowing lamp","image":"https://images.unsplash.com/photo-1669475535925-a011d7c31d45?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":-108},{"alt":"Bathers on a rocky cove in late sun","image":"https://images.unsplash.com/photo-1640960543409-dbe56ccc30e2?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":0},{"alt":"Wooden shelves striped with evening sun","image":"https://images.unsplash.com/photo-1669475576662-af6f022dad1a?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":250},{"alt":"Sunbathers on rocks by a blue sea","image":"https://images.unsplash.com/photo-1587923242494-79fd69abf6ad?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D"},{"alt":"A pour-over coffee maker in warm light","image":"https://images.unsplash.com/photo-1760327197867-ac213d3801b8?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D"},{"alt":"An orange house in afternoon sun","image":"https://images.unsplash.com/photo-1787656235601-d0c3b837ed33?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":47},{"alt":"A woman in a headscarf in a sunny garden","image":"https://images.unsplash.com/photo-1612317248613-c1236be97f6f?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D","offsetY":21}],
    radius: 235,
    verticalGap: 64,
    cardWidth: 255,
    cardHeight: 170,
    autoRotate: true,
    autoSpeed: 0.13,
    smoothing: 0.065,
    blur: 1.65,
    fov: 44,
    cornerRadius: 0,
    background: "#00000000",
}

// Control order arranged in the builder.


// Defaults from your tweaks in the Originkit inspector.
Spiral3DSlider.defaultProps = {
    ...Spiral3DSlider.defaultProps,
    ...{
    "radius": 199,
    "verticalGap": 160,
    "cardWidth": 239,
    "cardHeight": 159,
    "cornerRadius": 19,
    "theme": "light"
},
}

const __originkitPresetProps = {
  "background": "#00000000",
  "items": [
    {
      "alt": "A barn below a long ridge",
      "image": "https://images.unsplash.com/photo-1771926011257-833cdebd429a?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 250
    },
    {
      "alt": "A film camera on a wooden table",
      "image": "https://images.unsplash.com/photo-1640951613773-54706e06851d?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 16
    },
    {
      "alt": "Dry hills fading into haze",
      "image": "https://images.unsplash.com/photo-1718962984316-78a814ac1ded?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 38
    },
    {
      "alt": "Two tall stoneware vases in warm light",
      "image": "https://images.unsplash.com/photo-1637154044866-f5114507b80b?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 250
    },
    {
      "alt": "Two people in sun hats on a beach",
      "image": "https://images.unsplash.com/photo-1610686544711-8f16ba676d31?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 118
    },
    {
      "alt": "Shelves of objects under a glowing lamp",
      "image": "https://images.unsplash.com/photo-1669475535925-a011d7c31d45?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": -108
    },
    {
      "alt": "Bathers on a rocky cove in late sun",
      "image": "https://images.unsplash.com/photo-1640960543409-dbe56ccc30e2?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 0
    },
    {
      "alt": "Wooden shelves striped with evening sun",
      "image": "https://images.unsplash.com/photo-1669475576662-af6f022dad1a?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 250
    },
    {
      "alt": "Sunbathers on rocks by a blue sea",
      "image": "https://images.unsplash.com/photo-1587923242494-79fd69abf6ad?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D"
    },
    {
      "alt": "A pour-over coffee maker in warm light",
      "image": "https://images.unsplash.com/photo-1760327197867-ac213d3801b8?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D"
    },
    {
      "alt": "An orange house in afternoon sun",
      "image": "https://images.unsplash.com/photo-1787656235601-d0c3b837ed33?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 47
    },
    {
      "alt": "A woman in a headscarf in a sunny garden",
      "image": "https://images.unsplash.com/photo-1612317248613-c1236be97f6f?w=600&auto=format&fit=crop&q=60&ixlib=rb-4.1.0&ixid=NHwxMjA3fDA%3D",
      "offsetY": 21
    }
  ]
};

export default function Spiral3DSlider(props: Record<string, unknown>) {
  return <__OriginkitBase_Spiral3DSlider {...(__originkitPresetProps as Record<string, unknown>)} {...props} />;
}
