/* --- arena-mascot-shader.js --- */
// Glass renderer adapted from the user-provided Cobalt Sprite (Originkit).
window.arenaMascotShaders = { vertex: `
attribute vec2 aPos;
void main() {
    gl_Position = vec4(aPos, 0.0, 1.0);
}
`, fragment: `
uniform vec2  uCenter;   // capsule centre, device px
uniform float uRadius;   // capsule radius, device px
uniform vec3  uSeamN;    // seam plane normal, view space, toward the clear half
uniform float uSeamD;
uniform float uRi;       // inner radius of the shell
uniform float uLip;      // inner radius of the seam lip
uniform vec3  uBallC;
uniform float uBallR;
uniform mat3  uRot;      // sprite local -> view
uniform vec4  uEye;      // half gap, half segment length, half width (rad), openness
uniform float uFace;
uniform vec3  uBall;
uniform vec3  uEyeCol;
uniform vec3  uBg;
uniform float uFrost;    // 0 clear, 1 the reference, 2 near opaque milk
uniform float uGloss;
uniform float uGlow;
uniform float uGrain;
uniform vec2  uLight;    // cos, sin of the studio's roll
uniform float uDpr;
uniform float uTime;

const float IOR = 1.5;

float hash13(vec3 p) {
    p = fract(p * 0.1031);
    p += dot(p, p.zyx + 31.32);
    return fract((p.x + p.y) * p.z);
}

/* ------------------------------------------------------------ studio */

// A soft stadium in mirror-ball space. blur widens it for rough
// surfaces and lowers its peak so the energy stays about the same.
float stad(vec2 m, vec2 c, float a, float hl, float hw, float blur) {
    vec2 d = m - c;
    float ca = cos(a), sa = sin(a);
    vec2 q = vec2(ca * d.x + sa * d.y, -sa * d.x + ca * d.y);
    q.x = max(abs(q.x) - hl, 0.0);
    float w = hw + blur;
    float k = length(q) / w;
    // a crisp core with a bloom skirt, as a photographed window reads
    float v = smoothstep(1.0, 0.6, k) * 0.8 + exp(-k * k * 0.9) * 0.2;
    return v * (hw / w) * ((hl + hw) / (hl + w));
}

vec2 polar(float r, float deg) {
    float a = radians(deg);
    return r * vec2(cos(a), sin(a));
}

/* The reference's studio, painted where its reflections land on the
   front of a unit sphere: each light's centre, half length and half
   width are the measured blob, in shell radii (widened by the blur the
   picture's bloom put on them). ring scales the bright surround, upper
   the three lights along the top; mz pulls the map in toward the centre
   (see shadeBall). */
vec3 env(vec3 R, float blur, float ring, float mz, float upper) {
    vec3 h = R + vec3(0.0, 0.0, 1.0);
    float lh = length(h);
    vec2 m = lh > 1e-4 ? h.xy / lh : normalize(R.xy + 1e-6);
    m *= mz;
    m = vec2(uLight.x * m.x + uLight.y * m.y, -uLight.y * m.x + uLight.x * m.y);
    float rm = length(m);

    // All five lights sit in the top right, inside x > -0.25, y > 0.25;
    // 0.3 past that their bloom is below a thousandth of a level, so most
    // directions skip the lot
    vec3 c = vec3(0.0);
    float mg = 0.3 + blur * 3.0;
    if (m.x > -0.25 - mg && m.y > 0.25 - mg) {
        float s = 0.0;
        s += stad(m, polar(0.884, 92.7), radians(161.0), 0.040, 0.024, blur) * upper;
        s += stad(m, polar(0.839, 73.1), radians(149.0), 0.130, 0.040, blur) * upper;
        s += stad(m, polar(0.892, 61.1), radians(144.0), 0.145, 0.033, blur) * upper;
        s += stad(m, polar(0.884, 33.4), radians(120.0), 0.160, 0.036, blur) * 0.9;
        s += stad(m, polar(0.825, 34.2), radians(116.0), 0.105, 0.040, blur);
        c = vec3(1.0, 0.99, 0.98) * 30.0 * s;
    }

    // the bright surround behind the capsule: every grazing view of the
    // glass picks it up, which is the white rim all round the reference
    c += vec3(0.93, 0.95, 1.0) * 3.2 * smoothstep(0.982, 0.999, rm) * ring;
    // a broad dim softbox overhead, so the dark dome is never a hole
    c += vec3(0.9, 0.93, 1.0) * 0.05 * smoothstep(-0.2, 0.9, m.y) * (1.0 - rm * rm * 0.5);
    return c;
}

float fres(float c) {
    c = clamp(c, 0.0, 1.0);
    return 0.04 + 0.96 * pow(1.0 - c, 5.0);
}

/* ------------------------------------------------------------ frost */

// How brightly the frosted half glows at P, a point on its wall. It is
// a lampshade: lit from outside, it glows where the lights are behind it.
// The key sits low on the left in front (ext weights it - the far wall
// barely sees it), a second light low on the right behind. A third, up
// by the camera, comes in through the clear dome, and the sprite stands
// in its way: the navy crescent tucked under its lower right.
float frostLight(vec3 P, float ext) {
    vec3 n = normalize(P);
    float kl = max(dot(n, normalize(vec3(-0.95, -0.15, 0.30))), 0.0);
    float kb = max(dot(n, normalize(vec3(0.55, -0.60, -0.60))), 0.0);
    vec3 Lo = normalize(vec3(-0.10, 0.15, 0.98));
    vec3 oc = uBallC - P;
    float tc = max(dot(oc, Lo), 0.0);
    float dist = length(oc - Lo * tc);
    float shade = smoothstep(uBallR * 0.95, uBallR * 1.12, dist);
    return 0.02 + ext * 1.1 * kl * kl * kl + (0.85 * kb * kb + 0.05) * shade;
}

/* -------------------------------------------------------------- ball */

vec2 sphereHit(vec3 ro, vec3 rd, vec3 c, float r) {
    vec3 oc = ro - c;
    float b = dot(oc, rd);
    float h = b * b - (dot(oc, oc) - r * r);
    if (h < 0.0) return vec2(-1.0);
    h = sqrt(h);
    return vec2(-b - h, -b + h);
}

// One pill in the sprite's local frame: q is east/north in radians
// round its centre. Returns coverage and the outward bend of the normal.
vec4 pill(vec2 q, float px) {
    float open = max(uEye.w, 0.12);
    float hl = uEye.y * open;
    float hw = uEye.z * mix(0.7, 1.0, open);
    vec2 a = vec2(q.x, max(abs(q.y) - hl, 0.0) * sign(q.y));
    // a closing pill squashes into a flat dash, not a shrinking one
    a.y /= mix(0.45, 1.0, open);
    float dd = length(a);
    float cov = smoothstep(hw + px, hw - px, dd);
    float hgt = sqrt(max(hw * hw - dd * dd, 0.0));
    vec2 dir = dd > 1e-5 ? a / dd : vec2(0.0);
    return vec4(cov, dir * dd, hgt);
}

vec3 shadeBall(vec3 P, vec3 rd, float px) {
    vec3 N = normalize(P - uBallC);
    vec3 nl = N * uRot;
    vec3 albedo = uBall;
    float eye = 0.0;
    vec3 Ns = N;

    // only the cap round the face can hold a pill: skip the trig elsewhere
    if (uFace > 0.5 && nl.z > cos(min(uEye.x + uEye.y + uEye.z + 0.05, 3.0))) {
        float lon = atan(nl.x, nl.z);
        float lat = asin(clamp(nl.y, -1.0, 1.0));
        float cl = cos(lat);
        float pa = px / uBallR * 1.2;
        float side = lon < 0.0 ? -1.0 : 1.0;
        vec2 q = vec2((lon - side * uEye.x) * cl, lat);
        vec4 e = pill(q, pa);
        float mouthLat = lat + 0.23 - 0.55 * lon * lon;
        float mouthDist = length(vec2(max(abs(lon * cl) - 0.12, 0.0), mouthLat));
        float mouthCov = smoothstep(0.036 + pa, 0.036 - pa, mouthDist);
        if (e.x > 0.0 || mouthCov > 0.0) {
            // east and north on the sphere, in local space
            vec3 tu = vec3(cos(lon), 0.0, -sin(lon));
            vec3 tv = vec3(-sin(lat) * sin(lon), cl, -sin(lat) * cos(lon));
            if (e.x >= mouthCov) {
                vec3 bent = normalize(nl * max(e.w, 1e-4) + (tu * e.y + tv * e.z) * 0.85);
                Ns = normalize(uRot * bent);
                eye = e.x;
            } else {
                float mh = sqrt(max(0.036 * 0.036 - mouthDist * mouthDist, 0.0));
                vec3 bent = normalize(nl * max(mh, 1e-4) + (tu * clamp(lon * cl, -0.02, 0.02) + tv * mouthLat) * 0.85);
                Ns = normalize(uRot * bent);
                eye = mouthCov;
            }
            albedo = mix(albedo, uEyeCol, eye);
        }
    }

    vec3 n = normalize(mix(N, Ns, eye));
    // Flat, heavily wrapped diffuse: the frosted bowl fills the shadow
    // side, so the reference's sprite only drops to ~0.8 of its mid tone
    vec3 Lk = normalize(vec3(0.62, 0.62, 0.48));
    float d = clamp((dot(n, Lk) + 0.6) / 1.6, 0.0, 1.0);
    vec3 c = albedo * (0.80 + 0.30 * d);
    // satin sheen: the reference's sprite is saturated straight on and
    // whitens toward its rim on the lit side (up and right), not across
    // the middle - a grazing-angle lift, as velvety plastic does
    float rimLift = pow(1.0 - clamp(n.z, 0.0, 1.0), 1.6) *
                    smoothstep(-0.5, 0.7, dot(n.xy, vec2(0.55, 0.83)));
    c += vec3(0.30, 0.31, 0.29) * rimLift * (1.0 - eye);
    // and the big softbox up and right washes that whole side pale
    float wash = pow(max(dot(n, normalize(vec3(0.62, 0.62, 0.35))), 0.0), 1.5);
    c += vec3(0.45, 0.46, 0.42) * wash * (1.0 - eye);
    // the pills keep a broad lobe: they are glossier than the body
    c += vec3(0.30) * pow(max(dot(n, normalize(vec3(0.58, 0.50, 0.64))), 0.0), 2.2) * eye;
    // studio reflection, blurred by the satin's roughness
    vec3 R = reflect(rd, n);
    float F = 0.04 + 0.96 * pow(1.0 - max(dot(-rd, n), 0.0), 5.0);
    // The reference's highlights sit at 0.75 of the sprite's radius, not
    // at the 0.86 an orthographic mirror would put them: its camera is
    // perspective, close enough that the sprite sees the studio wider.
    // And only the right-hand pair shows on it, as two soft streaks by
    // the right eye; the top three are lost in its pale lit crown.
    c += env(R, mix(0.06, 0.04, eye), 0.10, 1.15, 0.15) * mix(F * 1.2, F * 1.8 + 0.03, eye) * uGloss;
    // the pills are pale but not paper: their shade side cools to lilac
    c = mix(c, c * vec3(0.86, 0.87, 1.0), eye * (1.0 - d));
    return c;
}

/* --------------------------------------------------------- back wall */

vec3 backWall(vec3 Pw, vec3 rd, float px) {
    vec3 Nin = -Pw / uRi;
    float side = dot(uSeamN, Pw) - uSeamD;
    float fm = smoothstep(0.012, -0.012, side) * min(uFrost, 1.0);

    // clear: the room behind the capsule, plus the inner surface's own
    // concave reflection of the studio
    float F = fres(dot(-rd, Nin));
    vec3 clear = uBg * 0.85 + env(reflect(rd, Nin), 0.02, 0.4, 1.0, 1.0) * F * 0.55 * uGloss;
    // smoky toward the rim: the far wall seen ever more edge on
    float g = smoothstep(0.25, 0.8, 1.0 - abs(dot(rd, Nin)));
    clear += vec3(0.003, 0.0035, 0.005) + vec3(0.040, 0.042, 0.052) * g * g;

    // frosted: seen from inside, lit as the rest of the bowl is
    if (fm <= 0.0) return clear;
    vec3 frosted = vec3(0.84, 0.88, 0.97) * 0.42 * frostLight(Pw, 0.25);
    return mix(clear, frosted, fm);
}

/* -------------------------------------------------------------- seam */

// The lip of the seam: an annulus on the cut plane from uLip out to the
// shell. s runs 0 at its inner edge to 1 at the shell's outer surface.
vec4 seamBand(vec2 p, float px) {
    if (abs(uSeamN.z) < 1e-3) return vec4(0.0, 0.0, -9.0, 0.0);
    float zp = (uSeamD - uSeamN.x * p.x - uSeamN.y * p.y) / uSeamN.z;
    vec3 P = vec3(p, zp);
    float rp = length(P);
    if (rp < uLip - 0.02 || rp > 1.0) return vec4(0.0, 0.0, zp, 0.0);
    vec2 g = (P.xy - P.z * uSeamN.xy / uSeamN.z) / max(rp, 1e-4);
    float sw = 1.0 - uLip;
    float s = (rp - uLip) / sw;
    float ds = length(g) * px / sw; // s per device pixel
    float body = smoothstep(-ds, ds, s) * smoothstep(1.0 + ds, 1.0 - ds, s);
    // the glass edges: bright where the faces meet, a dark refracted
    // line beside each
    float w = max(1.3 * ds, 0.07);
    float lines = 0.0;
    lines += 1.00 * smoothstep(max(1.8 * ds, 0.14), 0.0, abs(s - 0.90));
    lines += 0.70 * smoothstep(w, 0.0, abs(s - 0.50));
    lines += 0.85 * smoothstep(w, 0.0, abs(s - 0.08));
    float dark = 0.0;
    dark += smoothstep(w * 1.3, 0.0, abs(s - 0.70));
    dark += smoothstep(w * 1.1, 0.0, abs(s - 0.29));
    return vec4(body, clamp(lines, 0.0, 1.0), zp, clamp(dark, 0.0, 1.0));
}

/* -------------------------------------------------------------- main */

float tone(float x) {
    return x < 0.8 ? x : 0.8 + 0.2 * (1.0 - exp(-(x - 0.8) / 0.2));
}

float alienMask(vec2 p) {
    vec2 cell = floor((p + vec2(1.0, 0.83333)) * 6.0);
    float x = cell.x, y = 9.0 - cell.y;
    if (x < 0.0 || x >= 12.0 || y < 0.0 || y >= 10.0) return 0.0;
    if (y == 0.0) return float(x == 2.0 || x == 9.0);
    if (y == 1.0) return float(x == 3.0 || x == 8.0);
    if (y == 2.0) return float(x >= 2.0 && x <= 9.0);
    if (y == 3.0) return float(x >= 1.0 && x <= 10.0);
    if (y <= 5.0) return 1.0;
    if (y <= 7.0) return float(x == 0.0 || x == 11.0 || (x >= 2.0 && x <= 9.0));
    return float(y == 8.0 && (x == 2.0 || x == 3.0 || x == 8.0 || x == 9.0));
}
void main() {
    float px = 1.0 / uRadius;
    vec2 p = (gl_FragCoord.xy - uCenter) * px;
    float r = length(p);
    vec3 rd = vec3(0.0, 0.0, -1.0);

    // bloom round the silhouette, measured off the reference: a tight
    // core and a wider skirt
    float x = max(r - 1.0, 0.0);
    vec3 halo = vec3(0.92, 0.95, 1.0) * (0.11 * exp(-x / 0.006) + 0.03 * exp(-x / 0.02)) * uGlow;

    vec3 col = uBg;
    float cov = 1.0 - smoothstep(1.0 - px, 1.0 + px, r);
    if (cov > 0.0) {
        float rr = min(r, 0.99999);
        vec3 P0 = vec3(p, sqrt(1.0 - rr * rr));
        vec3 N0 = P0;
        float Fo = fres(N0.z);
        vec3 refl = env(reflect(rd, N0), 0.0, 1.0, 1.0, 1.0) * Fo * uGloss;
        float frontSide = dot(uSeamN, P0) - uSeamD;
        float fm = smoothstep(0.012, -0.012, frontSide) * min(uFrost, 1.0);
        // past the reference the frost thickens: milk spreads inward
        float thick = max(uFrost - 1.0, 0.0);

        vec3 r1 = refract(rd, N0, 1.0 / IOR);
        vec2 hi = sphereHit(P0, r1, vec3(0.0), uRi);
        vec3 Pi = P0 + r1 * hi.x;
        vec3 Ni = Pi / uRi;
        vec3 r2 = refract(r1, Ni, IOR);
        vec3 inner;
        float ballZ = -9.0;
        float tir = 1.0 - step(0.0, hi.x) * step(1e-4, dot(r2, r2));

        if (tir < 0.5) {
            // into the cavity: the sprite, or the far wall
            vec2 hb = sphereHit(Pi, r2, uBallC, uBallR);
            vec3 localOrigin = (Pi - uBallC) * uRot;
            vec3 localRay = r2 * uRot;
            float planeT = (0.18 - localOrigin.z) / min(localRay.z, -0.001);
            vec2 spriteP = (localOrigin.xy + localRay.xy * planeT) / uBallR;
            float mask = alienMask(spriteP);
            if (planeT > 0.0 && mask > 0.5) {
                ballZ = (Pi + r2 * planeT).z;
                float eyeBand = step(abs(spriteP.y - 0.04), 0.12 * max(0.18, uEye.w));
                float eyes = eyeBand * step(abs(abs(spriteP.x) - 0.35), 0.14);
                float lighting = 0.85 + 0.28 * (spriteP.y + 1.0) * 0.5;
                inner = mix(uBall * lighting + vec3(0.12), uEyeCol, eyes);
            } else {
                vec2 hw = sphereHit(Pi, r2, vec3(0.0), uRi);
                inner = backWall(Pi + r2 * hw.y, r2, px);
            }
            // glass tint through two walls
            inner *= vec3(0.96, 0.975, 0.985);

            // frosted front: the cavity blurs into a soft glow
            if (fm > 0.0) {
                vec3 oc = uBallC - Pi;
                float tc = max(dot(oc, r2), 0.0);
                float dist = length(oc - r2 * tc);
                float bc = smoothstep(uBallR + 0.24, uBallR - 0.22, dist);
                vec3 behind = mix(inner * 0.35, uBall * 0.60, bc);
                // straight on, frost only softens; toward the rim the path
                // through it grows and it turns to milk - measured, it
                // climbs from a tenth to full between r 0.78 and 0.97
                float milk = pow(smoothstep(0.80 + 0.2 * thick, 0.22, N0.z), 1.8 - 1.0 * thick);
                float sharp = smoothstep(0.75, 0.95, N0.z) * (1.0 - thick);
                behind = mix(behind, inner, sharp * 0.3);
                // the milk glows all round the bowl's rim, the lights only
                // tint how brightly
                float scatter = (0.55 + frostLight(P0, 0.85)) * (0.02 + 0.98 * milk);
                vec3 frosted = behind * (1.0 - milk * 0.8) + vec3(0.88, 0.90, 0.97) * scatter;
                inner = mix(inner, frosted, fm);
            }
        } else {
            // totally internally reflected inside the wall: the ray runs
            // round the glass and leaves through the outer surface
            vec3 rt = reflect(r1, normalize(Pi));
            if (hi.x <= 0.0) rt = r1;
            vec2 ho = sphereHit(P0 + r1 * max(hi.x, 0.0), rt, vec3(0.0), 1.0);
            vec3 P2 = P0 + r1 * max(hi.x, 0.0) + rt * ho.y;
            vec3 r3 = refract(rt, -normalize(P2), IOR);
            if (dot(r3, r3) < 1e-4) r3 = rt;
            // clear: a smoky grey band with a bright line where it
            // starts - the inner surface seen edge on
            float b = (r - uRi) / (1.0 - uRi);
            vec3 clearRim = uBg * 0.6 + env(r3, 0.03, 0.05, 1.0, 1.0) * 0.20 + vec3(0.040, 0.042, 0.052) * (0.8 + 0.6 * b);
            // the line is brightest where the overhead softbox feeds it
            clearRim += vec3(0.9, 0.93, 1.0) * 0.6 * exp(-pow(b / 0.12, 2.0)) * smoothstep(-0.1, 0.8, p.y);
            inner = clearRim;
            if (fm > 0.0) {
                vec3 frostRim = vec3(0.88, 0.90, 0.97) * (0.55 + frostLight(P0, 0.85)) * 1.15;
                inner = mix(clearRim, frostRim, fm);
            }
        }

        col = inner * (1.0 - Fo) + refl;

        // the seam's lip, in front of or behind the sprite
        vec4 sb = seamBand(p, px);
        if (sb.x > 0.0 && sb.z > ballZ) {
            float hidden = sb.z < 0.0 ? fm * 0.85 : 0.0;
            float a = sb.x * (1.0 - hidden);
            vec3 edge = vec3(0.95, 0.97, 1.0) * 1.6;
            // the lip is the cut face of the glass - milky where it is
            // the frosted half's - so it reads as a pale solid body
            vec3 c2 = col * 0.62 + vec3(0.12, 0.125, 0.15) * (0.6 + 0.6 * min(uFrost, 1.0));
            c2 = mix(c2, c2 * 0.35, sb.w * 0.8);
            c2 = mix(c2, edge, sb.y);
            col = mix(col, c2, a);
        }
    }

    col = mix(uBg + halo, col, cov);

    col = vec3(tone(col.r), tone(col.g), tone(col.b));
    col = pow(clamp(col, 0.0, 1.0), vec3(1.0 / 2.2));
    // film grain at a fixed size in CSS pixels, like the reference's
    vec2 gp = floor(gl_FragCoord.xy / max(uDpr, 1.0));
    col += (hash13(vec3(gp, uTime)) - 0.5) * (4.0 / 255.0) * uGrain;
    gl_FragColor = vec4(col, cov);
}
` };

;
/* --- arena-guide.js --- */
'use strict';

// The guide uses real interface events for immediate hints and Needle 3 to route
// free-text questions to bounded public-site actions and help topics.
(() => {
  const isAdmin = document.body.classList.contains('operator-app') || location.pathname.startsWith('/admin') || location.pathname.startsWith('/operator');
  if (window.self !== window.top || location.pathname === '/design-selector') return;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.documentElement;
  const guide = document.createElement('aside');
  guide.className = 'arena-guide';
  guide.id = 'pixel-help';
  if (isAdmin) guide.dataset.mode = 'admin';
  guide.setAttribute('aria-label', isAdmin ? 'Pixel Admin guide' : 'Pixel Arena guide');
  guide.hidden = true;
  guide.innerHTML = `
    <div class="arena-guide-bubble">
      <div class="arena-guide-header">
        <span class="arena-guide-badge">${isAdmin ? 'Pixel Admin' : 'Pixel Guide'}</span>
        <div class="arena-guide-header-actions">
          <button type="button" class="arena-guide-clear" aria-label="Clear chat history" hidden>Clear</button>
          <button type="button" class="arena-guide-close" aria-label="Dismiss guide message">&times;</button>
        </div>
      </div>
      <p class="arena-guide-context" hidden></p>
      <div class="arena-guide-stepper" hidden aria-label="Guided walkthrough">
        <div class="arena-guide-stepper-head">
          <span class="arena-guide-stepper-progress"></span>
        </div>
        <p class="arena-guide-stepper-label"></p>
        <div class="arena-guide-stepper-actions">
          <button type="button" class="arena-guide-step-next">Next step</button>
          <button type="button" class="arena-guide-step-exit">Exit guide</button>
        </div>
      </div>
      <div class="arena-guide-thread" role="log" aria-live="polite" hidden aria-label="Recent messages"></div>
      <p class="arena-guide-message" role="status" aria-live="polite"></p>
      <div class="arena-guide-card" hidden>
        <div class="arena-guide-card-info">
          <span class="arena-guide-card-title"></span>
          <span class="arena-guide-card-meta"></span>
        </div>
        <button type="button" class="arena-guide-card-btn"></button>
      </div>
      <div class="arena-guide-confirmation" hidden>
        <button type="button" class="arena-guide-confirm">Confirm booking</button>
        <button type="button" class="arena-guide-cancel">Cancel</button>
      </div>
      <div class="arena-guide-actions" data-empty>
        <a class="arena-guide-link" hidden></a>
        <button type="button" class="arena-guide-ask-more">Ask Pixel</button>
      </div>
      <div class="arena-guide-dialog" hidden>
        <form class="arena-guide-form">
          <input aria-label="${isAdmin ? 'Ask Pixel Admin' : 'Ask about Pixel Arena'}" maxlength="240" placeholder="${isAdmin ? 'Try: Floor summary, approve bookings, or add Aman (2) to queue' : 'Try: Book GTA 6 for 3 people for 1 hour'}" autocomplete="off" required>
          <button type="submit">Ask</button>
        </form>
        <div class="arena-guide-quick"></div>
        <p class="arena-guide-model">Needle 3 · loads on demand</p>
      </div>
    </div>
    <button type="button" class="arena-guide-ask" aria-label="Ask Pixel for help" aria-controls="pixel-help" aria-expanded="false">Ask Pixel</button>`;
  document.body.append(guide);

  const thread = guide.querySelector('.arena-guide-thread');
  const clearBtn = guide.querySelector('.arena-guide-clear');
  const contextEl = guide.querySelector('.arena-guide-context');
  const stepperEl = guide.querySelector('.arena-guide-stepper');
  const stepProgressEl = guide.querySelector('.arena-guide-stepper-progress');
  const stepLabelEl = guide.querySelector('.arena-guide-stepper-label');
  const stepNextBtn = guide.querySelector('.arena-guide-step-next');
  const stepExitBtn = guide.querySelector('.arena-guide-step-exit');
  const message = guide.querySelector('.arena-guide-message');
  const card = guide.querySelector('.arena-guide-card');
  const cardTitle = guide.querySelector('.arena-guide-card-title');
  const cardMeta = guide.querySelector('.arena-guide-card-meta');
  const cardBtn = guide.querySelector('.arena-guide-card-btn');
  const actionsRow = guide.querySelector('.arena-guide-actions');
  const link = guide.querySelector('.arena-guide-link');
  const panel = guide.querySelector('.arena-guide-dialog');
  const form = guide.querySelector('form');
  const input = form.querySelector('input');
  const submit = form.querySelector('button');
  const quickRow = guide.querySelector('.arena-guide-quick');
  const modelStatus = guide.querySelector('.arena-guide-model');
  const launcher = guide.querySelector('.arena-guide-ask');
  if (isAdmin) {
    const mastActions = document.querySelector('.mast-actions');
    const signout = mastActions?.querySelector('.signout');
    if (mastActions) mastActions.insertBefore(launcher, signout || null);
  } else {
    document.querySelector('.home-nav')?.prepend(launcher);
  }

  let manual = false, compact = true, hovered = false, busy = false;
  let session, modelPromise, requestController, idleTimer = 0, lastKey = '', lastAt = 0;
  let currentRoute = isAdmin ? (window.arenaOperator?.view() || 'floor') : (location.hash.slice(1).split('/')[0] || 'home');
  let guideBounds = null;
  let bookingDraft = null, pendingBooking = null, submittingBooking = false;
  let adminDraft = null;
  let activeQuestion = null;
  let cardAction = null;
  const storageKey = isAdmin ? 'pixel_arena_admin_chat_v1' : 'pixel_arena_guide_chat_v1';
  const history = (() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(storageKey) || '[]');
      return Array.isArray(saved) ? saved.filter(t => t && (t.user || t.bot)).slice(-20) : [];
    } catch { return []; }
  })();
  function saveHistory() {
    try { sessionStorage.setItem(storageKey, JSON.stringify(history.slice(-20))); } catch {}
  }

  // Upgrade 2: Live page context awareness
  function readLiveContext() {
    const playersInput = document.querySelector('#book-players, #qb-players, [name="players"]');
    const players = playersInput ? Math.max(1, Math.min(12, Math.floor(Number(playersInput.value) || 1))) : null;
    const stationSelect = document.querySelector('#book-station, #qb-station, [name="station"]');
    const stationLabel = stationSelect?.selectedOptions?.[0]?.textContent?.split('·')?.[0]?.trim() || '';
    const priceText = (document.querySelector('#booking-price, #qb-estimate')?.textContent || '').trim();
    const cartBadge = document.querySelector('[data-cart-count], #cart-count, .cart-count');
    const cartCount = cartBadge ? Number(cartBadge.textContent) : document.querySelectorAll('#selected-games-basket .basket-chip, #selected-games li, .selected-game-item').length;
    const signedIn = Boolean(document.querySelector('#booking-member-card:not([hidden]), #member-home:not([hidden])'));
    return { route: currentRoute, players, stationLabel, priceText, cartCount: Number.isFinite(cartCount) ? cartCount : 0, signedIn };
  }

  function updateContextPill() {
    if (!contextEl || isAdmin) return;
    const ctx = readLiveContext();
    const parts = [];
    if (ctx.route) parts.push(ctx.route.charAt(0).toUpperCase() + ctx.route.slice(1));
    if (ctx.players) parts.push(ctx.players + (ctx.players === 1 ? ' player' : ' players'));
    if (ctx.stationLabel) parts.push(ctx.stationLabel);
    if (ctx.cartCount > 0) parts.push(ctx.cartCount + (ctx.cartCount === 1 ? ' game' : ' games'));
    parts.push(ctx.signedIn ? 'Signed in' : 'Guest');
    contextEl.textContent = parts.join(' · ');
    contextEl.hidden = !manual;
  }

  // Upgrade 3: Spotlight / visual pointer guidance
  let activeSpotlight = null;
  let spotlightTimer = 0;
  function clearSpotlight() {
    clearTimeout(spotlightTimer);
    if (activeSpotlight) {
      activeSpotlight.classList.remove('arena-guide-spotlight');
      activeSpotlight = null;
    }
  }
  function spotlightElement(selector, ms = 6000) {
    clearSpotlight();
    const target = typeof selector === 'string' ? document.querySelector(selector) : selector;
    if (!target) return false;
    activeSpotlight = target;
    target.classList.add('arena-guide-spotlight');
    target.scrollIntoView({ behavior: reduced.matches ? 'auto' : 'smooth', block: 'center' });
    const removeOnce = () => { clearSpotlight(); target.removeEventListener('pointerdown', removeOnce); };
    target.addEventListener('pointerdown', removeOnce, { once: true });
    spotlightTimer = window.setTimeout(clearSpotlight, ms);
    return true;
  }

  // Upgrade 1: Interactive step-by-step booking guide
  const bookingSteps = [
    { label: 'Browse #games and add the game(s) you want to play.', hash: '#games', selector: '#game-search, #games' },
    { label: 'Set your party size (players) — price scales per player.', hash: '#book', selector: '#book-players, [name="players"]' },
    { label: 'Choose your rig — prices adjust by screen type.', hash: '#book', selector: '#book-station, [name="station"]' },
    { label: 'Review your total breakdown, pick payment, and confirm!', hash: '#book', selector: '#booking-submit, #booking-price' },
  ];
  let guideStepIndex = -1;
  function renderStep() {
    if (!stepperEl) return;
    if (guideStepIndex < 0 || guideStepIndex >= bookingSteps.length) {
      stepperEl.hidden = true;
      return;
    }
    const step = bookingSteps[guideStepIndex];
    stepperEl.hidden = false;
    stepProgressEl.textContent = `Step ${guideStepIndex + 1} of ${bookingSteps.length}`;
    stepLabelEl.textContent = step.label;
    stepNextBtn.textContent = guideStepIndex === bookingSteps.length - 1 ? 'Done' : 'Next step';
    if (step.hash && location.hash !== step.hash && !isAdmin) location.hash = step.hash;
    window.setTimeout(() => spotlightElement(step.selector), 120);
  }
  function startGuidedTour() {
    if (isAdmin) return;
    guideStepIndex = 0;
    renderStep();
    setAnswer('Follow the highlighted steps below. Tap Next step as you go, or press Esc anytime to exit.');
  }
  stepNextBtn?.addEventListener('click', () => {
    if (guideStepIndex < bookingSteps.length - 1) {
      guideStepIndex++;
      renderStep();
    } else {
      guideStepIndex = -1;
      clearSpotlight();
      renderStep();
      setAnswer('You are all set! Ask me anytime if you need help with check-in or rewards.');
    }
  });
  stepExitBtn?.addEventListener('click', () => {
    guideStepIndex = -1;
    clearSpotlight();
    renderStep();
  });

  // Upgrade 4: Dynamic follow-up chips & live quote card
  function setFollowUpChips(chips) {
    if (!Array.isArray(chips) || !chips.length) return;
    quickRow.replaceChildren(...chips.map(([label, question]) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.question = question;
      btn.textContent = label;
      return btn;
    }));
  }
  function showQuoteCard() {
    const ctx = readLiveContext();
    if (!ctx.priceText && !ctx.players) return;
    cardTitle.textContent = ctx.priceText || `${ctx.players || 1} player booking`;
    cardMeta.textContent = [ctx.stationLabel || 'Choose a rig', 'Game price × players'].join(' · ');
    cardBtn.textContent = 'Open booking';
    cardAction = () => {
      if (!isAdmin) location.hash = '#book';
      window.setTimeout(() => spotlightElement('#booking-breakdown, #booking-price, #book-players'), 120);
    };
    card.hidden = false;
  }

  const confirmation = guide.querySelector('.arena-guide-confirmation');
  const confirmButton = guide.querySelector('.arena-guide-confirm');
  const cancelButton = guide.querySelector('.arena-guide-cancel');

  function setModelLabel(text) {
    if (modelStatus.textContent !== text) modelStatus.textContent = text;
  }

  const sectionChips = {
    home: [
      ['Guide me', 'Guide me through booking'],
      ['Games', 'How do I choose a game?'],
      ['Prices', 'How does pricing work?'],
      ['Rewards', 'How do I earn rewards?'],
    ],
    experience: [
      ['Booking', 'How do I book a station?'],
      ['Prices', 'What are the prices?'],
      ['Games', 'How do I choose a game?'],
    ],
    games: [
      ['Open cart', 'Open my game cart'],
      ['Flip card', 'Flip the selected game card'],
      ['Booking', 'How do I book a station?'],
    ],
    book: [
      ['Prices', 'What are the prices?'],
      ['Check-in', 'How does check-in work?'],
      ['Games', 'How do I choose a game?'],
    ],
    member: [
      ['Rewards', 'How do I earn rewards?'],
      ['Check-in', 'How does check-in work?'],
      ['Booking', 'How do I book a station?'],
    ],
    visit: [
      ['Show map', 'Show me the location map'],
      ['Prices', 'What are the prices?'],
      ['Booking', 'How do I book a station?'],
    ],
    floor: [
      ['Summary', 'Floor summary'],
      ['Add walk-in', 'Open add walk-in'],
      ['Scan QR', 'Open QR scanner'],
    ],
    bookings: [
      ['Pending', 'Show pending bookings'],
      ['Approve next', 'Approve next pending booking'],
      ['Manual booking', 'Open manual booking'],
    ],
    memberships: [
      ['Pending', 'Show pending memberships'],
      ['Approve next', 'Approve next membership'],
      ['Summary', 'Floor summary'],
    ],
    catalogue: [
      ['Add game', 'Open add game'],
      ['Pending prices', 'Show games with pending prices'],
      ['Summary', 'Floor summary'],
    ],
    history: [
      ['Unpaid', 'Show unpaid sessions'],
      ['Export CSV', 'Export session ledger CSV'],
      ['Summary', 'Floor summary'],
    ],
  };

  function renderChips(route) {
    const chips = sectionChips[route] || (isAdmin ? sectionChips.floor : sectionChips.home);
    quickRow.replaceChildren(...chips.map(([label, question]) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.dataset.question = question;
      btn.textContent = label;
      return btn;
    }));
  }

  function renderThread() {
    if (clearBtn) clearBtn.hidden = history.length === 0;
    if (!history.length) {
      thread.hidden = true;
      thread.replaceChildren();
      return;
    }
    thread.hidden = false;
    const nodes = [];
    for (const turn of history) {
      if (turn.user) {
        const u = document.createElement('div');
        u.className = 'arena-guide-turn arena-guide-turn-user';
        u.textContent = turn.user;
        nodes.push(u);
      }
      if (turn.bot) {
        const b = document.createElement('div');
        b.className = 'arena-guide-turn arena-guide-turn-bot';
        b.textContent = turn.bot;
        nodes.push(b);
      }
    }
    thread.replaceChildren(...nodes);
    thread.scrollTop = thread.scrollHeight;
    saveHistory();
  }

  function clearCard() {
    card.hidden = true;
    cardAction = null;
  }

  function showGameCard(game) {
    if (!game) { clearCard(); return; }
    cardTitle.textContent = game.name;
    const priceLabel = Number.isFinite(game.price) ? '₹' + game.price : 'Price pending';
    cardMeta.textContent = [game.genre, priceLabel].filter(Boolean).join(' · ');
    const canAdd = Number.isFinite(game.price) && game.available !== false;
    cardBtn.textContent = canAdd ? 'Add to cart' : 'View game';
    cardAction = () => {
      const reply = executeGameAction(canAdd ? 'add' : 'open', game.name);
      setAnswer(reply);
    };
    card.hidden = false;
  }

  cardBtn.addEventListener('click', () => { if (cardAction) cardAction(); });

  const tools = {
    guide_games: { description: 'Explain discovering games, selecting genres, searching, browsing or flipping a game card, and saving games.', triggers: ['game', 'games', 'genre', 'catalogue', 'list', 'trailer', 'preview'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_cart: { description: 'Explain viewing the game cart, removing a selected game, prices pending, total selected games and starting a booking from the cart.', triggers: ['cart', 'basket', 'selected games', 'saved'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_booking: { description: 'Explain reserving a gaming station (55" Pro or 65" Flagship), choosing a priced game, date, time, players, duration, UPI/Card auto-confirm vs Pay at desk, and cancellation policy.', triggers: ['book', 'booking', 'reserve', 'slot', 'cancel', 'refund', 'reschedule', 'policy', 'quick book'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_checkin: { description: 'Explain instant PA1. QR pass for UPI/Card and Arena Token bookings, pending approval for Pay at desk, and check-in at the front desk.', triggers: ['check in', 'checkin', 'qr', 'pass', 'approve', 'approval', 'arrive'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_rewards: { description: 'Explain Arena Token Wallet packs (1 Token = ₹1), Monthly/Yearly Membership Passes, visit points, loyalty streaks, and redeeming rewards.', triggers: ['reward', 'rewards', 'point', 'points', 'streak', 'token', 'tokens', 'wallet', 'pack', 'packs', 'membership', 'pass', 'discount'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_account: { description: 'Explain creating an account, signing in, finding member reservations and managing membership.', triggers: ['account', 'sign in', 'login', 'register', 'profile', 'my bookings'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_visit: { description: 'Explain where Pixel Arena is located (Lalkothi, Jaipur), daily opening hours (10:00 AM - 11:00 PM IST), phone/WhatsApp (+91 76909 95599), email (support@pixelarena.co.in), and directions.', triggers: ['where', 'location', 'address', 'jaipur', 'lalkothi', 'open', 'hours', 'timing', 'phone', 'whatsapp', 'contact', 'email', 'instagram', 'directions', 'map'], inputSchema: { type: 'object', properties: {}, required: [] } },
    guide_price: { description: 'Explain game-based pricing with per-screen surcharges set by admin, payment methods (UPI/Card, Arena Tokens, Pay at desk), and booking estimates.', triggers: ['price', 'prices', 'cost', 'rate', 'how much', 'charge', 'fee', '65', '55', 'surcharge', 'pay'], inputSchema: { type: 'object', properties: {}, required: [] } },
    prepare_booking: { description: 'Prepare a booking draft using only details the visitor provides. Valid stations: screen65 (Arena 65" Flagship, per-screen surcharge applies), screen55 (Arena 55" Pro, base). Never submit or confirm it.', inputSchema: { type: 'object', properties: {
      games: { type: 'array', items: { type: 'string' } }, players: { type: 'integer' }, minutes: { type: 'integer' },
      name: { type: 'string' }, starts: { type: 'string', description: 'Explicit Jaipur local date and time YYYY-MM-DDTHH:mm' },
      station: { type: 'string' }
    }, required: [] } },
    game_action: { description: 'Do a requested game, cart or hover action.', inputSchema: { type: 'object', properties: {
      action: { type: 'string', enum: ['open','hover','add','remove','flip','cart'] }, game: { type: 'string' }
    }, required: ['action'] } },
  };

  const adminTools = {
    desk_command: {
      description: 'Translate a staff request into a supported desk command using only details in the request. Valid stations include Arena 65" Flagship (screen65) and Arena 55" Pro (screen55). Examples: floor summary; open bookings; show pending memberships; manual booking for 3 people tomorrow at 7 pm under the name Aman; start session on screen65 for 60 minutes; approve booking for Aman; add Aman (3) to queue; extend station screen55 by 30 minutes; end session on screen65; set GTA 6 price to 200; mark Aman paid via UPI; search game GTA 6; export ledger. Never confirm an action or invent names, payment methods, prices, or amounts.',
      inputSchema: { type: 'object', properties: { command: { type: 'string' } }, required: ['command'] }
    },
  };

  function topic(name) {
    const isOpen = document.getElementById('home')?.dataset.opening === 'open';
    const answers = {
      guide_games: ['Open Games, choose a genre or search for a title. Tap a card to inspect details, watch its preview video, and add it to your cart.', '#games', 'Explore games'],
      guide_cart: ['Open the game cart to review your selections and prices. Remove games with pending prices before booking the list.', '#games', 'View games'],
      guide_booking: ['Select at least one priced game, then pick your screen, players, Jaipur start time, and duration. Prices update automatically for each screen. Cancel 2h+ ahead for a full refund; <2h is 50%; >15m no-show forfeits.', '#book', 'Book a station'],
      guide_checkin: ['UPI/Card (Razorpay) and Arena Token bookings auto-confirm instantly with a PA1. QR pass. Only Pay at desk waits for staff approval. Show your QR pass when you arrive.', '#member', 'See reservations'],
      guide_rewards: ['Arena Token Wallet (1 Token = ₹1): Starter ₹500→600, 7d Sprint ₹399→450, 14d Squad ₹749→900, 30d Pro ₹1,399→1,750. Membership Passes: Monthly ₹499–₹1,399 (10–20% off) & Yearly ₹4,999–₹13,999 (20–30% off), plus visit points & streaks.', '#member', 'See rewards'],
      guide_account: ['Create a member account or sign in with your registered email or mobile number to view bookings, QR passes, token wallet, and rewards.', '#member', 'Member area'],
      guide_visit: ['Pixel Arena is in Lalkothi, Jaipur 302015. Open daily 10:00 AM – 11:00 PM IST. Phone/WhatsApp: +91 76909 95599 · support@pixelarena.co.in · @pixel_arena_lalkothi.', '#visit', 'Plan a visit'],
      guide_price: ['Pricing is game-based × players, adjusted by each screen’s configured surcharge (see live booking estimate). Pay online via UPI/Card, Arena Tokens (Quick Book), or at the desk.', '#games', 'Check prices'],
    };
    return answers[name];
  }

  const gameAliases = [
    [/\bgta\s*6\b|\bgta\s*vi\b|grand theft auto/i, 'Grand Theft Auto VI'],
    [/\bfc\s*27\b|\bfifa\b|ea sports fc/i, 'EA Sports FC 27'],
    [/\bwwe\b/i, 'WWE 2K'],
    [/\btekken\b/i, 'Tekken 8'],
    [/\bforza\b|\bfh5\b/i, 'Forza Horizon 5'],
    [/\brocket\b/i, 'Rocket League'],
    [/\bnfs\b|need for speed/i, 'Need for Speed Heat'],
    [/\bminecraft\b/i, 'Minecraft'],
    [/\bstardew\b/i, 'Stardew Valley'],
    [/\bdota\b/i, 'Dota 2'],
    [/\bnba\b/i, 'NBA 2K27'],
    [/\bgran turismo\b|\bgt7\b/i, 'Gran Turismo 7'],
  ];

  function findGameQuery(text) {
    const hit = gameAliases.find(([re]) => re.test(text));
    return hit ? hit[1] : null;
  }

  function scrollToSection(id) {
    const target = document.getElementById(id);
    if (!target) return;
    window.arenaPublic.navigate('/#' + id, { focus: false, smooth: !reduced.matches });
  }

  function resolveGame(title) {
    if (!title) return null;
    const normalized = title.trim().toLowerCase();
    const canonical = findGameQuery(title)?.toLowerCase() || normalized;
    return window.arenaCatalogue?.list().find(game => game.name.toLowerCase() === canonical)
      || window.arenaCatalogue?.list().find(game => game.name.toLowerCase() === normalized);
  }

  function executeGameAction(action, title) {
    const catalogue = window.arenaCatalogue;
    if (!catalogue) return 'The game catalogue is still loading. Try again in a moment.';
    if (action === 'cart') { clearCard(); catalogue.cart(); return 'Opened your game cart.'; }
    if (action === 'flip') { clearCard(); return catalogue.flip() ? 'Flipped the selected game card.' : 'Choose a game first, then I can flip it.'; }
    const game = resolveGame(title);
    if (!game) { clearCard(); return 'I could not find that title in the current catalogue.'; }
    showGameCard(game);
    if (action === 'add' || action === 'remove') {
      if (window.arenaPublic.current.section !== 'games') window.arenaPublic.navigate('/#games', { focus: false, smooth: false });
      const adding = action === 'add';
      if (!catalogue.setSaved(game.id, adding)) return game.name + ' is currently unavailable.';
      return (adding ? 'Added ' : 'Removed ') + game.name + (adding ? ' to your cart.' : ' from your cart.');
    }
    if (!catalogue.open(game.id, action === 'hover')) return game.name + ' is currently unavailable.';
    return action === 'hover' ? 'Highlighted ' + game.name + '.' : 'Opened ' + game.name + '.';
  }

  function openGameByTitle(title) { return executeGameAction('open', title); }

  const numberWords = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12 };
  const asNumber = value => numberWords[value?.toLowerCase()] ?? Number(value);
  const dateInJaipur = time => new Date(time + 330 * 60000).toISOString().slice(0, 10);

  function parseBooking(question) {
    const draft = {};
    const names = gameAliases.filter(([pattern]) => pattern.test(question)).map(([, name]) => name);
    const catalogue = isAdmin ? window.arenaOperator?.state()?.catalogue : window.arenaCatalogue?.list();
    const exactGame = catalogue?.find(game => question.toLowerCase().includes(game.name.toLowerCase()));
    if (exactGame && !names.includes(exactGame.name)) names.push(exactGame.name);
    if (names.length) draft.games = names;
    const numbers = '(\\d+(?:\\.\\d+)?|' + Object.keys(numberWords).join('|') + ')';
    const players = question.match(new RegExp('\\b' + numbers + '\\s*(?:people|persons?|players?|friends?|pax)\\b', 'i'));
    const length = question.match(new RegExp('\\b' + numbers + '\\s*(hours?|hrs?|h|minutes?|mins?|m)\\b', 'i'));
    if (players) draft.players = asNumber(players[1]);
    if (length) draft.minutes = Math.round(asNumber(length[1]) * (/^h/i.test(length[2]) ? 60 : 1));
    const name = question.match(/\b(?:my name is|party name is|under the name|under name|name:)\s+([^,;.!?]+?)(?=\s+(?:at|on|today|tomorrow|for)\b|[,;.!?]|$)/i);
    if (name) draft.name = name[1].trim().slice(0, 48);
    const station = question.match(/\b(?:ps[- ]?\d+|pc[- ]?\d+|playstation|gaming pc|pc|simulator)\b/i);
    if (station) draft.station = /^ps5$/i.test(station[0]) ? 'PlayStation' : /^gaming pc$/i.test(station[0]) ? 'PC' : station[0];
    const iso = question.match(/\b(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}))?\b/);
    const today = dateInJaipur(Date.now());
    const explicitDay = iso?.[1] || (/\btomorrow\b/i.test(question) ? dateInJaipur(Date.now() + 86400000) : /\btoday\b/i.test(question) ? today : null);
    if (explicitDay) draft.date = explicitDay;
    const time = question.match(/\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b/i) || question.match(/\bat\s+(\d{1,2}):(\d{2})\b/i);
    let clock = iso?.[2];
    if (time) {
      let hour = Number(time[1]);
      const minute = Number(time[2] || 0);
      if (time[3] && hour >= 1 && hour <= 12) hour = hour % 12 + (time[3].toLowerCase() === 'pm' ? 12 : 0);
      if (hour < 24 && minute < 60) clock = String(hour).padStart(2, '0') + ':' + String(minute).padStart(2, '0');
    }
    if (clock) {
      let day = explicitDay || today;
      if (!explicitDay && Date.parse(day + 'T' + clock + ':00+05:30') < Date.now()) day = dateInJaipur(Date.now() + 86400000);
      draft.starts = day + 'T' + clock;
    }
    return draft;
  }

  function displayReview(review) {
    clearCard();
    pendingBooking = review?.ready ? review : null;
    confirmation.hidden = !bookingDraft;
    confirmButton.textContent = 'Confirm booking';
    confirmButton.hidden = !pendingBooking;
    if (!review) { setAnswer('The booking page is no longer open. Ask me again when you are ready.'); return; }
    const suggestion = review.suggestedTime ? ' I selected the earliest available time as a suggestion.' : '';
    setAnswer(review.ready
      ? 'Review your booking: ' + review.summary + '.' + suggestion + ' Confirm to send the request.'
      : 'I prepared: ' + review.summary + '.' + suggestion + ' I still need ' + review.missing.join(', ') + '.');
  }

  async function prepareDraft(details, signal) {
    bookingDraft = { ...(bookingDraft || {}), ...details };
    const names = bookingDraft.games || [];
    const resolved = names.map(resolveGame);
    if (names.length && resolved.some(game => !game)) {
      setAnswer('I could not match every requested game to the live catalogue. Please check the game name.');
      return;
    }
    const url = names.length ? '/?games=' + resolved.map(game => game.id).join(',') + '#book' : '/#book';
    window.arenaPublic.navigate(url, { focus: false, smooth: false });
    const review = await window.arenaBooking?.prepare(bookingDraft, signal);
    if (!signal?.aborted) displayReview(review);
  }

  async function confirmDraft() {
    if (isAdmin) {
      if (!adminDraft || submittingBooking) return;
      const draft = adminDraft;
      adminDraft = null;
      confirmation.hidden = true;
      submittingBooking = true;
      try {
        for (const action of draft.actions) await window.arenaOperator.runAction(action);
        setAnswer(draft.result);
      } catch (error) { setAnswer(error.message || "Desk action could not be completed. Check the current desk before retrying."); }
      finally { submittingBooking = false; }
      return;
    }
    if (!pendingBooking || submittingBooking) return;
    if (!window.arenaBooking?.submitPrepared(pendingBooking.signature)) {
      displayReview(window.arenaBooking?.review());
      return;
    }
    submittingBooking = true;
    pendingBooking = null;
    confirmButton.hidden = true;
    setAnswer('Sending your confirmed booking request…');
  }

  function cancelDraft() {
    if (isAdmin) { adminDraft = null; confirmation.hidden = true; setAnswer("Desk action cancelled."); return; }
    bookingDraft = pendingBooking = null;
    confirmation.hidden = true;
    setAnswer('Booking draft cancelled. No request was sent.');
  }

  async function handleAction(question, signal) {
    const text = question.trim();
    const parsed = parseBooking(text);
    if (/^(?:confirm|yes|yes,? confirm|submit(?: the)? booking|book it|yes,? book it)[.!]?$/i.test(text) && bookingDraft) {
      if (pendingBooking) confirmDraft();
      else setAnswer('Complete the missing booking details before confirming.');
      return true;
    }
    if (/^(?:cancel(?: my booking| draft)?|start over)[.!]?$/i.test(text) && bookingDraft) { cancelDraft(); return true; }
    if (/\b(?:membership|member pass|profile)\b/i.test(text) && /\b(?:request|renew|apply|edit|change|show|open)\b/i.test(text)) {
      window.arenaPublic.navigate('/#member', { focus: false });
      for (let attempt = 0; attempt < 60 && !signal?.aborted; attempt++) {
        if (!document.getElementById('member-home').hidden || !document.getElementById('member-auth').hidden) break;
        await new Promise(resolve => setTimeout(resolve, 50));
      }
      if (signal?.aborted) return true;
      if (document.getElementById('member-home').hidden) { setAnswer('Sign in to your member account first.'); return true; }
      if (/\b(?:edit|change)\b.*\bprofile\b/i.test(text)) {
        document.getElementById('edit-profile').click();
        setAnswer('Opened your profile editor. Review and save any changes.');
      } else if (/\bqr\b/i.test(text)) {
        const button = document.getElementById('membership-open');
        if (button.hidden) setAnswer('An active membership is required for a member QR.');
        else { button.click(); setAnswer('Opened your member verification QR.'); }
      } else if (/\b(?:request|renew|apply)\b/i.test(text)) {
        const term = /\b(?:yearly|annual)\b/i.test(text) ? 'yearly' : /\bmonthly\b/i.test(text) ? 'monthly' : null;
        const group = parsed.players || Number(text.match(/\bgroup of (\d+)\b/i)?.[1]);
        const plan = document.getElementById('membership-plan-fields');
        if (plan.hidden) { setAnswer('Your membership request is already awaiting approval.'); return true; }
        if (term) document.getElementById('membership-term').value = term;
        if ([1,2,4].includes(group)) document.getElementById('membership-group').value = String(group);
        document.getElementById('membership-group').dispatchEvent(new Event('change', { bubbles: true }));
        plan.scrollIntoView({ block: 'center', behavior: reduced.matches ? 'instant' : 'smooth' });
        setAnswer('Prepared the membership plan. Review the term and group size, then press Request pass or Request renewal to confirm.');
      } else {
        document.getElementById('membership-title').scrollIntoView({ block: 'center' });
        setAnswer('Opened your membership details.');
      }
      return true;
    }
    const bookingIntent = /\b(?:book|reserve|schedule|booking|reservation)\b/i.test(text) &&
      (!/^(?:how|show|view|check|where|what|can|do|does|is|are|when|why)\b/i.test(text));
    if (bookingIntent || (bookingDraft && !/^(?:show|open|view|help|go|what|how|where|why|add|remove|flip|hover|highlight)\b/i.test(text) && (Object.keys(parsed).some(key => key !== 'games') || (!pendingBooking && /^[\p{L}][\p{L} .'-]{1,47}$/u.test(text))))) {
      if (bookingDraft && !Object.keys(parsed).length && pendingBooking === null && /^[\p{L}][\p{L} .'-]{1,47}$/u.test(text) && !/^(?:show|open|help|go|what|how|where|why)\b/i.test(text)) parsed.name = text;
      await prepareDraft(parsed, signal);
      return true;
    }
    const title = parsed.games?.[0];
    if (/\b(?:remove|delete|take out)\b/i.test(text) && title) { setAnswer(executeGameAction('remove', title)); return true; }
    if (/\b(?:add|save|put)\b/i.test(text) && title) { setAnswer(executeGameAction('add', title)); return true; }
    if (/\b(?:flip|turn over|play preview|play trailer)\b/i.test(text) && !title) { setAnswer(executeGameAction('flip')); return true; }
    if (/\b(?:show|open|view|check)\b.*\bcart\b/i.test(text) && !title) { setAnswer(executeGameAction('cart')); return true; }
    if (title && /\b(?:flip|preview|trailer)\b/i.test(text)) { executeGameAction('open', title); setAnswer(executeGameAction('flip')); return true; }
    if (title) { setAnswer(executeGameAction(/\bhover|highlight\b/i.test(text) ? 'hover' : 'open', title)); return true; }
    if (/\b(?:show|open|view)\b.*\b(?:map|directions)\b/i.test(text)) {
      clearCard();
      window.arenaPublic.navigate('/#visit', { focus: false });
      const map = document.getElementById('footer-map-trigger');
      if (map && document.getElementById('footer-map').hidden) map.click();
      setAnswer('Opened the café location map.');
      return true;
    }
    if (/\b(?:show|open|view|go to|check)\b.*\b(?:rewards?|points|membership|account|profile|my bookings?|qr pass)\b/i.test(text)) {
      window.arenaPublic.navigate('/#member', { focus: false });
      setAnswer('Opened your account, bookings and rewards. Sign in if needed.');
      return true;
    }
    if (/\b(?:show|open|view|go to)\b.*\b(?:games|catalogue|stations|experience|home)\b/i.test(text)) {
      const route = /home/i.test(text) ? 'home' : /stations|experience/i.test(text) ? 'experience' : 'games';
      window.arenaPublic.navigate('/#' + route, { focus: false });
      setAnswer('Opened ' + route + '.'); return true;
    }
    return false;
  }

  function performGuideAction(toolName, question = '') {
    const gameTitle = findGameQuery(question);
    if (gameTitle && toolName !== 'guide_price') {
      openGameByTitle(gameTitle);
      return `Taking you to ${gameTitle} — you can inspect, flip for its video, or add it to your cart.`;
    }
    if (toolName === 'guide_games' || toolName === 'guide_price') {
      scrollToSection('games');
      return null;
    }
    if (toolName === 'guide_cart') {
      if (window.arenaPublic.current.section !== 'games') scrollToSection('games');
      window.arenaCatalogue?.cart();
      return null;
    }
    if (toolName === 'guide_booking') {
      window.arenaPublic.navigate('/#book', { focus: false, smooth: !reduced.matches });
      setTimeout(() => {
        document.querySelector('#booking-form input, #booking-form select')?.focus();
      }, 180);
      return null;
    }
    if (toolName === 'guide_rewards' || toolName === 'guide_account' || toolName === 'guide_checkin') {
      scrollToSection('member');
      return null;
    }
    if (toolName === 'guide_visit') {
      scrollToSection('visit');
      return null;
    }
    return null;
  }

  function setAnswer(text, href = null, label = null) {
    message.textContent = text;
    link.hidden = !href;
    if (href) {
      link.href = href;
      link.textContent = label || 'Continue';
    }
    actionsRow.toggleAttribute('data-empty', !href && manual);
  }

  function place() {
    if (guide.hidden) return;
    const vv = window.visualViewport;
    const viewW = vv ? vv.width : innerWidth;
    const viewH = vv ? vv.height : innerHeight;
    const offsetX = vv ? vv.offsetLeft : 0;
    const offsetY = vv ? vv.offsetTop : 0;
    const box = guide.getBoundingClientRect();
    const width = box.width || 308;
    const height = box.height || 120;
    const keyboardOpen = vv && vv.height < innerHeight - 100;
    const bottomGap = keyboardOpen ? 12 : 92;
    const left = Math.max(offsetX + 12, Math.min(offsetX + viewW - width - 12, offsetX + viewW - width - 12));
    const top = Math.max(offsetY + 12, Math.min(offsetY + viewH - height - 12, offsetY + viewH - bottomGap - height));
    guideBounds = { left, top, width, height };
    guide.style.setProperty('--guide-x', left + 'px');
    guide.style.setProperty('--guide-y', top + 'px');
  }

  function setCompact(value) {
    compact = value;
    guide.toggleAttribute('data-compact', value);
    launcher.setAttribute('aria-expanded', String(!value));
    actionsRow.toggleAttribute('data-empty', link.hidden && !value);
    place();
  }

  function close(restoreFocus = true) {
    if (requestController) requestController.abort();
    clearSpotlight();
    manual = false;
    hovered = false;
    if (contextEl) contextEl.hidden = true;
    guide.removeAttribute('data-open');
    guide.removeAttribute('role');
    guide.removeAttribute('aria-modal');
    panel.hidden = true;
    setCompact(true);
    if (restoreFocus) launcher.focus({ preventScroll: true });
  }

  function emitActivity(type) {
    window.dispatchEvent(new CustomEvent('arena:guide-activity', { detail: { type } }));
  }

  function guideWithNeedle(key, activity, fallbackText, href = null, label = null, reaction = 'browse') {
    const now = performance.now();
    if (manual || root.classList.contains('has-entry') || document.querySelector('dialog[open]')) return;
    if (key === lastKey && now - lastAt < 3500) return;
    lastKey = key;
    lastAt = now;
    emitActivity(reaction);
    if (!compact) setAnswer(fallbackText, href, label);
  }

  function hint(key, text, href, label) {
    guideWithNeedle(key, text, text, href, label);
  }

  function routeHint(route) {
    const definitions = {
      home: ['Hey! I’m Pixel. Explore the games, then reserve a station when you’re ready.', '#games', 'Explore games'],
      experience: ['Check the available stations here. Pick one to see booking times.', '#book', 'See booking'],
      games: ['Spin the game cards or use Search. Open one to add it to your game cart.', null, null],
      visit: ['Find the café location and opening information here. You can also call the desk.', null, null],
      book: ['Choose your station, party size, start time and duration. I’ll help as you go.', null, null],
      member: ['Sign in or create an account to keep track of bookings, QR passes and rewards.', null, null],
    };
    const details = definitions[route];
    const reaction = route === 'book' ? 'booking' : route === 'member' ? 'member' : 'browse';
    renderChips(route);
    if (details) guideWithNeedle('route:' + route, 'Visitor is viewing the ' + route + ' section.', ...details, reaction);
  }

  function stageAdmin(actions, description, result) {
    adminDraft = { actions: Array.isArray(actions) ? actions : [actions], result };
    confirmButton.textContent = 'Confirm action';
    confirmButton.hidden = false;
    confirmation.hidden = false;
    setAnswer('Review: ' + description + '. Confirm to apply.');
  }

  function fillDeskForm(values) {
    const form = document.querySelector('#editor[open] #editor-form');
    if (!form) return false;
    for (const [name, value] of Object.entries(values)) {
      const field = form.elements.namedItem(name);
      if (!field || value == null) continue;
      if (field.multiple) {
        for (const option of field.options) option.selected = value.map(String).includes(option.value);
      } else field.value = String(value);
      field.dispatchEvent(new Event('change', { bubbles: true }));
    }
    return true;
  }

  async function handleAdminAction(text) {
    const op = window.arenaOperator;
    const desk = op?.state();
    if (!op || !desk) { setAnswer('Sign in to the admin console first so I can run desk actions.'); return true; }

    if (/^(?:confirm|yes|approve it|do it)[.!]?$/i.test(text) && adminDraft) { await confirmDraft(); return true; }
    if (/^(?:cancel|cancel draft|start over)[.!]?$/i.test(text) && adminDraft) { cancelDraft(); return true; }
    if (adminDraft) { adminDraft = null; confirmation.hidden = true; }
    const stationMatch = query => desk.stations.find(st => st.name.toLowerCase() === query.toLowerCase() || st.id.toLowerCase() === query.toLowerCase());
    const gameMatch = query => {
      const alias = gameAliases.find(([pattern]) => pattern.test(query))?.[1] || query;
      return desk.catalogue.find(game => game.name.toLowerCase() === alias.toLowerCase());
    };
    const setFilter = (id, value) => {
      const field = document.getElementById(id);
      if (!field) return;
      field.value = value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      field.dispatchEvent(new Event('change', { bubbles: true }));
    };
    const booking = parseBooking(text);
    const search = text.match(/^(?:find|search for|search) (game|member) (.+)$/i);
    if (search) {
      const game = search[1].toLowerCase() === 'game';
      op.navigate(game ? 'catalogue' : 'memberships');
      setFilter(game ? 'game-filter' : 'membership-filter', search[2]);
      setAnswer('Showing matching ' + search[1].toLowerCase() + ' records.');
      return true;
    }
    const seat = text.match(/^seat (.+?)(?: on (.+))?$/i);
    if (seat) {
      const parties = desk.queue.filter(party => party.name.toLowerCase() === seat[1].trim().toLowerCase());
      const station = seat[2] ? stationMatch(seat[2].trim()) : null;
      if (parties.length !== 1 || (seat[2] && !station)) { setAnswer('Specify the queued party and an available station name.'); return true; }
      op.navigate('floor');
      const button = Array.from(document.querySelectorAll('[data-action="queue-seat"]')).find(item => item.dataset.id === parties[0].id);
      button?.click();
      setAnswer(fillDeskForm({ station: station?.id }) ? 'Seating form ready. Review and confirm Start session.' : 'No station is available to seat this party.');
      return true;
    }
    const manual = /\b(?:manual booking|new booking|reserve|book)\b/i.test(text) && !/\b(?:approve|cancel|pending|show|check)\b/i.test(text);
    if (manual) {
      op.navigate('bookings');
      op.openUi('booking-add');
      const station = booking.station && stationMatch(booking.station);
      const games = (booking.games || []).map(gameMatch).filter(Boolean);
      const values = { name: booking.name, players: booking.players, minutes: booking.minutes, starts: booking.starts, station: station?.id, games: games.map(game => game.id) };
      setAnswer(fillDeskForm(values) ? 'I opened and filled the manual reservation. Review its details and press Reserve station to confirm.' : 'No station is available for a manual booking.');
      return true;
    }
    const start = text.match(/\bstart (?:a )?session (?:on|at) (.+?)(?=\s+for\b|\s+with\b|$)/i);
    if (start) {
      const station = stationMatch(start[1].trim());
      if (!station || station.session || station.maintenance) { setAnswer('Choose an available station by its exact name.'); return true; }
      op.navigate('floor');
      op.selectStation(station.id);
      op.openUi('session-start');
      const game = booking.games?.length && gameMatch(booking.games[0]);
      setAnswer(fillDeskForm({ guest: booking.name, minutes: booking.minutes, game: game?.id }) ? 'Session draft is ready. Review and press Start session to confirm.' : 'A session cannot be started on this station.');
      return true;
    }
    const select = text.match(/^(?:select|inspect|open) station (.+)$/i);
    if (select) {
      const station = stationMatch(select[1].trim());
      if (!station) { setAnswer('Station name was not found.'); return true; }
      op.navigate('floor'); op.selectStation(station.id); setAnswer('Selected ' + station.name + '.'); return true;
    }
    const decline = text.match(/^(?:decline|reject) membership for (.+)$/i);
    if (decline) {
      const matches = desk.memberships.filter(item => item.status === 'pending' && item.name.toLowerCase().includes(decline[1].toLowerCase()));
      if (matches.length !== 1) { setAnswer('Please specify one pending membership by name.'); return true; }
      stageAdmin({ type: 'membership.decline', id: matches[0].id }, 'Decline membership for ' + matches[0].name, 'Membership declined.');
      return true;
    }
    const removeGame = text.match(/^remove game (.+)$/i);
    if (removeGame) {
      const game = gameMatch(removeGame[1]);
      if (!game) { setAnswer('I could not match that game.'); return true; }
      stageAdmin({ type: 'catalogue.remove', id: game.id }, 'Remove ' + game.name + ' from the library', 'Game removed.');
      return true;
    }
    const editStation = text.match(/^(?:edit|remove) station (.+)$/i);
    if (editStation) {
      const station = stationMatch(editStation[1].trim());
      if (!station) { setAnswer('Station name was not found.'); return true; }
      op.navigate('floor'); op.selectStation(station.id);
      if (/^remove/i.test(text)) stageAdmin({ type: 'station.remove', station: station.id }, 'Remove ' + station.name, 'Station removed.');
      else { op.openUi('station-edit'); setAnswer('Opened the station editor.'); }
      return true;
    }
    if (/\b(?:summary|status|overview|how'?s the floor|floor summary)\b/i.test(text)) {
      const free = desk.stations.filter(s => !s.session && !s.maintenance).length;
      const playing = desk.stations.filter(s => Boolean(s.session)).length;
      const maint = desk.stations.filter(s => s.maintenance).length;
      const pendingB = desk.bookings.filter(b => b.status === 'pending').length;
      const pendingM = desk.memberships.filter(m => m.status === 'pending').length;
      const unpaid = desk.history.filter(h => h.payment?.status !== 'paid' && h.charge > 0).length;
      setAnswer(`Floor: ${free} free, ${playing} playing, ${maint} maintenance. Queue: ${desk.queue.length}. Pending: ${pendingB} bookings, ${pendingM} memberships. Unpaid sessions: ${unpaid}.`);
      return true;
    }

    const nav = text.match(/\b(?:go to|open|show|switch to)\s+(?:the\s+)?(floor|stations|bookings?|reservations?|memberships?|members?|catalogue|library|games?|history|ledger)\b/i);
    if (nav) {
      const raw = nav[1].toLowerCase();
      const target = raw.startsWith('station') || raw === 'floor' ? 'floor'
        : raw.startsWith('book') || raw.startsWith('reserv') ? 'bookings'
        : raw.startsWith('member') ? 'memberships'
        : raw.startsWith('hist') || raw === 'ledger' ? 'history'
        : 'catalogue';
      op.navigate(target);
      setAnswer(`Switched to ${target}.`);
      return true;
    }

    if (/\b(?:scan\s*qr|qr\s*scanner|open\s*scanner)\b/i.test(text)) {
      op.openUi('scan-open');
      setAnswer('Opened the QR check-in scanner.');
      return true;
    }
    if (/\b(?:manual\s*booking|new\s*booking)\b/i.test(text)) {
      op.navigate('bookings');
      op.openUi('booking-add');
      setAnswer('Opened the manual booking form.');
      return true;
    }
    if (/\badd\s+station\b/i.test(text)) {
      op.navigate('floor');
      op.openUi('station-add');
      const name = text.match(/\b(?:named|called)\s+(.+?)(?=\s+(?:platform|rate|for|at)\b|$)/i)?.[1];
      const platform = text.match(/\b(PlayStation|PC|Xbox|Switch|Simulator)\b/i)?.[1];
      const rate = text.match(/\b(?:rate|at)\s*₹?\s*(\d+)/i)?.[1];
      fillDeskForm({ name, platform: platform && ['PlayStation','PC','Xbox','Switch','Simulator'].find(item => item.toLowerCase() === platform.toLowerCase()), rate });
      setAnswer('Opened the add station form. Review the details and confirm in the form.');
      return true;
    }
    if (/\bopen\s+add\s+walk-?in\b/i.test(text) || /^add\s+walk-?in(?:\s+party)?$/i.test(text)) {
      op.navigate('floor');
      op.openUi('queue-add');
      setAnswer('Opened the walk-in queue form.');
      return true;
    }
    if (/\b(?:open\s+)?add\s+game\b/i.test(text)) {
      op.navigate('catalogue');
      op.openUi('game-add');
      const name = text.match(/\b(?:named|called)\s+(.+?)(?=\s+(?:genre|category|price)\b|$)/i)?.[1];
      const genre = text.match(/\bgenre\s+(.+?)(?=\s+(?:category|price)\b|$)/i)?.[1];
      const group = text.match(/\bcategory\s+(Sports|Arena|Racing|Adventure)\b/i)?.[1];
      const price = text.match(/\bprice\s+₹?\s*(\d+)/i)?.[1];
      fillDeskForm({ name, genre, group: group && ['Sports','Arena','Racing','Adventure'].find(item => item.toLowerCase() === group.toLowerCase()), price, availability: price !== undefined ? 'available' : undefined });
      setAnswer('Opened the game editor. Complete any remaining fields and confirm Add game.');
      return true;
    }
    if (/\bexport\b.*\b(?:csv|ledger|history)\b/i.test(text)) {
      op.navigate('history');
      op.openUi('history-export');
      setAnswer('Exported the session ledger CSV.');
      return true;
    }

    if (/\bshow\s+pending\s+bookings?\b/i.test(text)) {
      op.navigate('bookings');
      const pending = desk.bookings.filter(b => b.status === 'pending');
      setAnswer(pending.length ? `${pending.length} pending booking(s): ${pending.slice(0, 4).map(b => b.name).join(', ')}.` : 'No pending bookings right now.');
      return true;
    }
    if (/\bapprove\s+all\s+pending\s+bookings?\b/i.test(text)) {
      const pending = desk.bookings.filter(b => b.status === 'pending');
      if (!pending.length) { setAnswer('No pending bookings to approve.'); return true; }
      stageAdmin(pending.map(b => ({ type: 'booking.approve', id: b.id })), `Approve ${pending.length} pending bookings`, `Approved ${pending.length} bookings.`);
      return true;
    }
    const approveBook = text.match(/\bapprove\s+(?:next\s+(?:pending\s+)?)?booking(?:\s+for\s+(.+))?$/i);
    if (approveBook) {
      const q = approveBook[1]?.trim().toLowerCase();
      const pending = desk.bookings.filter(b => b.status === 'pending');
      const matches = q ? pending.filter(b => b.name.toLowerCase().includes(q)) : pending.slice(0, 1);
      if (q && matches.length > 1) { setAnswer(`Multiple pending bookings match "${approveBook[1].trim()}": ${matches.slice(0, 4).map(b => b.name).join(', ')}. Be more specific.`); return true; }
      const target = matches[0];
      if (!target) { setAnswer(q ? `No pending booking found for "${approveBook[1].trim()}".` : 'No pending bookings right now.'); return true; }
      stageAdmin({ type: 'booking.approve', id: target.id }, `Approved booking for ${target.name}`, `Approved booking for ${target.name}. QR pass is ready.`);
      return true;
    }
    const cancelBook = text.match(/\bcancel\s+booking\s+(?:for\s+)?(.+)$/i);
    if (cancelBook) {
      const q = cancelBook[1].trim().toLowerCase();
      const matches = desk.bookings.filter(b => ['pending', 'confirmed'].includes(b.status) && b.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple active bookings match "${cancelBook[1].trim()}": ${matches.slice(0, 4).map(b => b.name).join(', ')}. Be more specific.`); return true; }
      const target = matches[0];
      if (!target) { setAnswer(`No active booking found for "${cancelBook[1].trim()}".`); return true; }
      stageAdmin({ type: 'booking.cancel', id: target.id }, `Cancelled booking for ${target.name}`, `Cancelled booking for ${target.name}.`);
      return true;
    }

    const queueAdd = text.match(/\badd\s+(?:walk-?in\s+)?(.+?)(?:\s*\((\d+)\)|\s+for\s+(\d+)(?:\s+players?)?)?\s+to\s+(?:the\s+)?queue\b/i);
    if (queueAdd) {
      const name = queueAdd[1].trim().slice(0, 48);
      const players = Math.max(1, Math.min(12, Number(queueAdd[2] || queueAdd[3] || 2)));
      stageAdmin({ type: 'queue.add', name, players }, `Added ${name} (${players}) to queue`, `Added ${name} (${players} players) to the walk-in queue.`);
      return true;
    }
    const queueRem = text.match(/\bremove\s+(.+?)\s+from\s+(?:the\s+)?queue\b/i);
    if (queueRem) {
      const q = queueRem[1].trim().toLowerCase();
      const matches = desk.queue.filter(p => p.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple queue parties match "${queueRem[1].trim()}": ${matches.slice(0, 4).map(p => p.name).join(', ')}. Be more specific.`); return true; }
      const party = matches[0];
      if (!party) { setAnswer(`No party matching "${queueRem[1].trim()}" in the queue.`); return true; }
      stageAdmin({ type: 'queue.remove', id: party.id }, `Removed ${party.name} from queue`, `Removed ${party.name} from the walk-in queue.`);
      return true;
    }

    const maint = text.match(/\bmaintenance\s+(on|off)\s+(?:station\s+)?(.+)$/i);
    if (maint) {
      const enabled = maint[1].toLowerCase() === 'on';
      const q = maint[2].trim().toLowerCase();
      const exact = desk.stations.find(s => s.name.toLowerCase() === q || s.id.toLowerCase() === q);
      const matches = exact ? [exact] : desk.stations.filter(s => s.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple stations match "${maint[2].trim()}": ${matches.map(s => s.name).join(', ')}. Be more specific.`); return true; }
      const st = matches[0];
      if (!st) { setAnswer(`Could not find station "${maint[2].trim()}".`); return true; }
      stageAdmin({ type: 'station.maintenance', station: st.id, enabled }, `${st.name} maintenance ${enabled ? 'enabled' : 'cleared'}`, `${st.name} is now ${enabled ? 'in maintenance' : 'available'}.`);
      return true;
    }

    const extend = text.match(/\bextend\s+(?:station\s+)?(.+?)\s+(?:by\s+)?(\d+)\s*(?:min|mins|minutes?)?\b/i);
    if (extend) {
      const q = extend[1].trim().toLowerCase();
      const mins = Math.max(5, Math.min(120, Number(extend[2])));
      const exact = desk.stations.find(s => s.name.toLowerCase() === q || s.id.toLowerCase() === q);
      const matches = exact ? [exact] : desk.stations.filter(s => s.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple stations match "${extend[1].trim()}": ${matches.map(s => s.name).join(', ')}. Be more specific.`); return true; }
      const st = matches[0];
      if (!st?.session) { setAnswer(`No active session on "${extend[1].trim()}".`); return true; }
      stageAdmin({ type: 'session.extend', station: st.id, session: st.session.id, minutes: mins }, `Extended ${st.name} by ${mins} min`, `Extended ${st.name} (${st.session.name}) by ${mins} minutes.`);
      return true;
    }

    const endSess = text.match(/\bend\s+session\s+(?:on\s+)?(?:station\s+)?(.+)$/i);
    if (endSess) {
      const q = endSess[1].trim().toLowerCase();
      const exact = desk.stations.find(s => s.name.toLowerCase() === q || s.id.toLowerCase() === q);
      const matches = exact ? [exact] : desk.stations.filter(s => s.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple stations match "${endSess[1].trim()}": ${matches.map(s => s.name).join(', ')}. Be more specific.`); return true; }
      const st = matches[0];
      if (!st?.session) { setAnswer(`No active session on "${endSess[1].trim()}".`); return true; }
      stageAdmin({ type: 'session.end', station: st.id, session: st.session.id }, `Ended session on ${st.name}`, `Ended session on ${st.name}. Record payment in the session ledger.`);
      return true;
    }

    if (/\bshow\s+pending\s+memberships?\b/i.test(text)) {
      op.navigate('memberships');
      const pending = desk.memberships.filter(m => m.status === 'pending');
      setAnswer(pending.length ? `${pending.length} pending membership(s): ${pending.slice(0, 4).map(m => m.name).join(', ')}.` : 'No pending membership requests.');
      return true;
    }
    const approveMem = text.match(/\bapprove\s+(?:next\s+(?:pending\s+)?)?membership(?:\s+for\s+(.+))?$/i);
    if (approveMem) {
      const q = approveMem[1]?.trim().toLowerCase();
      const pending = desk.memberships.filter(m => m.status === 'pending');
      const matches = q ? pending.filter(m => m.name.toLowerCase().includes(q)) : pending.slice(0, 1);
      if (q && matches.length > 1) { setAnswer(`Multiple pending memberships match "${approveMem[1].trim()}": ${matches.slice(0, 4).map(m => m.name).join(', ')}. Be more specific.`); return true; }
      const target = matches[0];
      if (!target) { setAnswer(q ? `No pending membership for "${approveMem[1].trim()}".` : 'No pending membership requests.'); return true; }
      stageAdmin({ type: 'membership.approve', id: target.id }, `Approved membership for ${target.name}`, `Approved membership for ${target.name}.`);
      return true;
    }

    if (/\bshow\s+games?\s+with\s+pending\s+prices?\b|\bpending\s+prices?\b/i.test(text)) {
      op.navigate('catalogue');
      const pending = desk.catalogue.filter(g => g.price == null);
      setAnswer(pending.length ? `${pending.length} game(s) with pending prices: ${pending.slice(0, 5).map(g => g.name).join(', ')}.` : 'All games in the library have listed prices.');
      return true;
    }

    const setPrice = text.match(/\bset\s+(.+?)\s+(?:price\s+)?to\s+₹?\s*(\d+)\b/i);
    if (setPrice) {
      const q = setPrice[1].trim().toLowerCase();
      const price = Math.max(0, Math.min(10000, Number(setPrice[2])));
      const game = gameMatch(q) || desk.catalogue.find(g => g.name.toLowerCase().includes(q));
      if (!game) { setAnswer(`Could not find "${setPrice[1].trim()}" in the game library.`); return true; }
      stageAdmin({ type: 'catalogue.pricing', id: game.id, availability: 'available', price }, `Set ${game.name} to ₹${price}`, `Updated ${game.name} to ₹${price} (available).`);
      return true;
    }

    const toggleVis = text.match(/\b(hide|show)\s+(.+)$/i);
    if (toggleVis && !/\b(pending|unpaid|map|bookings?|memberships?|floor|ledger|catalogue)\b/i.test(toggleVis[2])) {
      const visible = toggleVis[1].toLowerCase() === 'show';
      const q = toggleVis[2].trim().toLowerCase();
      const game = gameMatch(q) || desk.catalogue.find(g => g.name.toLowerCase().includes(q));
      if (game) {
        stageAdmin({ type: 'catalogue.visibility', id: game.id, visible }, `${game.name} is now ${visible ? 'visible' : 'hidden'}`, `${game.name} is now ${visible ? 'visible in' : 'hidden from'} the public selector.`);
        return true;
      }
    }

    if (/\bshow\s+unpaid\b|\bunpaid\s+sessions?\b/i.test(text)) {
      op.navigate('history');
      const unpaid = desk.history.filter(h => h.payment?.status !== 'paid' && h.charge > 0);
      setAnswer(unpaid.length ? `${unpaid.length} unpaid session(s): ${unpaid.slice(0, 4).map(h => h.name).join(', ')}.` : 'All completed sessions are paid.');
      return true;
    }

    const markPaid = text.match(/\b(?:mark|record)\s+(.+?)\s+(?:as\s+)?paid(?:\s+(?:via|by|with)\s+(cash|upi|card))?/i);
    if (markPaid) {
      const q = markPaid[1].trim().toLowerCase();
      if (!markPaid[2]) { setAnswer('Which payment method was received: cash, UPI or card? Use “mark ' + markPaid[1] + ' paid via UPI” for example.'); return true; }
      const method = markPaid[2].toLowerCase();
      const matches = desk.history.filter(h => h.payment?.status !== 'paid' && h.name.toLowerCase().includes(q));
      if (matches.length > 1) { setAnswer(`Multiple unpaid sessions match "${markPaid[1].trim()}": ${matches.slice(0, 4).map(h => h.name).join(', ')}. Be more specific.`); return true; }
      const item = matches[0];
      if (!item) { setAnswer(`No unpaid session found for "${markPaid[1].trim()}".`); return true; }
      stageAdmin({ type: 'session.payment', id: item.id, status: 'paid', method }, `Marked ${item.name} paid (${method})`, `Marked ${item.name} as paid via ${method.toUpperCase()}.`);
      return true;
    }

    return false;
  }

  function show() {
    if (isAdmin) {
      const ready = Boolean(window.arenaOperator?.isReady());
      if (!ready) {
        if (manual) close(false);
        adminDraft = null; confirmation.hidden = true;
        guide.hidden = true;
        launcher.hidden = true;
        return;
      }
      launcher.hidden = false;
      guide.hidden = false;
      guide.dataset.ready = '';
      currentRoute = window.arenaOperator.view() || 'floor';
      if (!manual) {
        setCompact(true);
        renderChips(currentRoute);
      }
      place();
      return;
    }
    if (root.classList.contains('has-entry')) {
      if (manual) close(false);
      hovered = false;
      guide.hidden = true;
      return;
    }
    guide.hidden = false;
    guide.dataset.ready = '';
    if (!manual) {
      setCompact(true);
      routeHint(currentRoute);
    }
    place();
  }

  let openingFocus = false;
  function open() {
    if (guide.hidden) show();
    if (guide.hidden) return;
    manual = true;
    guide.dataset.open = '';
    guide.setAttribute('role', 'dialog');
    guide.removeAttribute('aria-modal');
    panel.hidden = false;
    renderThread();
    updateContextPill();
    renderChips(currentRoute);
    setCompact(false);
    if (!message.textContent) setAnswer(isAdmin
      ? 'Ask me for a floor summary, to approve bookings or memberships, update game prices, manage the queue, or export the ledger.'
      : 'Ask me how to choose games, book a station, check in or earn rewards.');
    openingFocus = true;
    input.focus({ preventScroll: true });
    openingFocus = false;
    place();
    // Load Needle 3 only when a free-text question requires LLM inference.
  }

  async function loadModel(signal) {
    if (session) return session;
    if (!modelPromise) {
      modelPromise = (async () => {
        const { createNeedle, DEFAULT_MODEL } = await import('/needle/dist/browser/index.js');
        const agent = await createNeedle({
          tools: isAdmin ? adminTools : tools, system: `You are Pixel, the assistant for Pixel Arena Gaming Cafe in Lalkothi, Jaipur (302015). Date: ${new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata' }).format(new Date())} (Asia/Kolkata). Open daily 10:00 AM-11:00 PM IST. Contact: +91 76909 95599, support@pixelarena.co.in. Screens: screen55 (Arena 55" Pro), screen65 (Arena 65" Flagship); per-screen surcharge percentages are configured dynamically in admin—never hardcode or invent a percentage. Pricing scales by number of players (game price × screen multiplier × players). 1 Arena Token = ₹1; sessions auto-refresh with a 30-day refresh cookie. Only call tools; never invent prices or booking details.`, model: DEFAULT_MODEL.url,
          workerUrl: '/needle/dist/browser/worker.js',
          wasmUrl: '/needle/vendor/needle.wasm',
          maxOutputTokens: 96,
          abortSignal: signal,
          onDownloadProgress(progress) {
            const percent = Number.isFinite(progress.percentage) ? Math.round(progress.percentage) : null;
            setModelLabel(percent === null ? 'Loading Needle 3 on your device…' : 'Loading Needle 3 · ' + percent + '%');
          },
        });
        session = agent;
        setModelLabel('Needle 3 · on-device');
        return agent;
      })().catch(error => {
        setModelLabel('Needle 3 unavailable · quick help');
        throw error;
      }).finally(() => { modelPromise = null; });
    }
    return modelPromise;
  }

  async function ask(question) {
    const clean = question.trim();
    if (busy || !clean) return;
    if (activeQuestion && message.textContent && message.textContent !== 'Let me work that out…') {
      history.push({ user: activeQuestion, bot: message.textContent });
      if (history.length > 20) history.shift();
      renderThread();
    }
    activeQuestion = clean;
    clearCard();
    busy = true;
    guide.dataset.thinking = '';
    submit.disabled = true;
    submit.setAttribute('aria-busy', 'true');
    requestController = new AbortController();
    const signal = requestController.signal;
    setAnswer('Let me work that out…');
    updateContextPill();
    try {
      if (!isAdmin && /\b(guide me|walk me through|step by step|booking guide|show me how to book|help me book)\b/i.test(clean)) {
        startGuidedTour();
        setFollowUpChips([['Prices', 'How does pricing work?'], ['65" screen', 'Where do I choose the screen?'], ['Check-in QR', 'How does check-in work?']]);
        return;
      }
      if (!isAdmin && /\b(where.*player|how many player|change player|party size)\b/i.test(clean)) {
        if (location.hash !== '#book') location.hash = '#book';
        window.setTimeout(() => spotlightElement('#book-players, [name="players"]'), 120);
        setAnswer('I highlighted the Players field! Your booking total updates live as game price × players.');
        showQuoteCard();
        setFollowUpChips([['Guide me', 'Guide me through booking'], ['Choose screen', 'Where do I choose the screen?']]);
        return;
      }
      if (!isAdmin && /\b(where.*screen|choose.*screen|65"|55"|change station)\b/i.test(clean)) {
        if (location.hash !== '#book') location.hash = '#book';
        window.setTimeout(() => spotlightElement('#book-station, [name="station"]'), 120);
        setAnswer('I highlighted the station picker. Live prices adjust automatically for the screen you select.');
        showQuoteCard();
        setFollowUpChips([['Players', 'Where do I change players?'], ['Guide me', 'Guide me through booking']]);
        return;
      }
      if (!isAdmin && /\b(how does pricing work|player pricing|price breakdown|quote|my total)\b/i.test(clean)) {
        setAnswer('Pricing scales per player: game price × players. Arena 65" Flagship adds +30%, and 1 Arena Token = ₹1 off eligible bookings.', '#book', 'Open booking');
        showQuoteCard();
        setFollowUpChips([['Guide me', 'Guide me through booking'], ['Rewards', 'How do I earn rewards?']]);
        return;
      }
      if (isAdmin ? await handleAdminAction(clean) : await handleAction(clean, signal)) return;
      if (isAdmin) {
        const fallback = 'Try “start session on PS-01 for 1 hour”, “manual booking for 3 people tomorrow at 7 pm”, “approve next booking”, “add Aman (3) to queue”, “set GTA 6 price to 200” or “show unpaid sessions”.';
        try {
          const agent = await loadModel(signal);
          await agent.reset();
          const result = await agent.complete(clean, { abortSignal: signal, maxNewTokens: 96 });
          const command = result.success && result.function_calls?.find(call => call.name === 'desk_command')?.arguments?.command;
          if (!signal.aborted && typeof command === 'string' && /^(?:floor|open|show|manual|new|start|approve|decline|reject|cancel booking|add|seat|extend|end|maintenance|set|mark|record|search|find|select|inspect|edit|remove|hide|export)\b/i.test(command) && await handleAdminAction(command.slice(0, 240))) return;
        } catch (error) {
          if (signal.aborted) { await session?.close().catch(() => {}); session = null; return; } await session?.close().catch(() => {}); session = null;
        }
        if (!signal.aborted) setAnswer(fallback);
        return;
      }
      const quickTopic = {
        'How do I choose a game?': 'guide_games',
        'How do I book a station?': 'guide_booking',
        'How do I earn rewards?': 'guide_rewards',
        'What are the prices?': 'guide_price',
        'How does check-in work?': 'guide_checkin',
      }[clean];
      if (quickTopic) {
        performGuideAction(quickTopic, clean);
        setAnswer(...topic(quickTopic));
        return;
      }
      const agent = await loadModel(signal);
      setModelLabel('Needle 3 · on-device');
      // Each question is independent. No account or form values are sent to the model.
      await agent.reset();
      const result = await Promise.race([agent.complete(clean.slice(0, 240), { abortSignal: signal, maxNewTokens: 96 }), new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), 20000))]);
      const call = result.success && result.function_calls?.find(item => Object.hasOwn(tools, item.name));
      if (call?.name === 'prepare_booking') {
        const args = call.arguments || {};
        const draft = parseBooking(clean);
        if (!draft.games && Array.isArray(args.games)) draft.games = args.games.filter(value => typeof value === 'string').slice(0, 12);
        for (const field of ['players','minutes']) if (draft[field] === undefined && Number.isInteger(args[field])) draft[field] = args[field];
        for (const field of ['name','starts','station']) if (!draft[field] && typeof args[field] === 'string') draft[field] = args[field].slice(0, 48);
        await prepareDraft(draft, signal);
        return;
      }
      if (call?.name === 'game_action') {
        const args = call.arguments || {};
        if (['open','hover','add','remove','flip','cart'].includes(args.action)) setAnswer(executeGameAction(args.action, typeof args.game === 'string' ? args.game : '')); else setAnswer('I can help open, hover, flip, add, or remove a game, or open your cart.');
        return;
      }
      const answer = call && topic(call.name);
      if (!answer) {
        setAnswer('I can help with games, bookings, check-in, prices and rewards. Try asking about one of those.');
      } else {
        const actionMsg = performGuideAction(call.name, clean);
        setAnswer(actionMsg || answer[0], actionMsg ? null : answer[1], actionMsg ? null : answer[2]);
      }
    } catch (error) {
      if (signal.aborted) { await session?.close().catch(() => {}); session = null; return; }
      await session?.close().catch(() => {});
      session = null;
      setModelLabel('Needle 3 unavailable · quick help');
      const normalized = clean.toLowerCase();
      if (/player|per person|how is price|pricing work|price calc|calculate/i.test(normalized)) {
        setAnswer('Pricing scales by number of players: game price × players. Arena 65" Flagship adds a +30% screen surcharge; Arena 55" Pro is base price.', '#book', 'Open booking');
      } else if (/hour|timing|when.*open|close/i.test(normalized)) {
        setAnswer('Pixel Arena is open daily from 10:00 AM to 11:00 PM IST in Lalkothi, Jaipur.', '#visit', 'Visit details');
      } else if (/phone|call|number|email|contact/i.test(normalized)) {
        setAnswer('Reach the front desk at +91 76909 95599 or support@pixelarena.co.in.', '#visit', 'Visit details');
      } else if (/stay.*log|log.*out|session|remember me/i.test(normalized)) {
        setAnswer('Your session now refreshes automatically using a secure 30-day refresh cookie, so you stay signed in across visits.', '#member', 'Member area');
      } else {
        const match = [['guide_checkin', /qr|check.?in|confirm|receipt/], ['guide_rewards', /reward|point|streak|discount|membership|token/], ['guide_price', /price|cost|hour|rupee|pay|charge|rate/], ['guide_cart', /cart|basket/], ['guide_booking', /book|reserve|station|slot/], ['guide_account', /account|sign.?in|login|register|sign up/], ['guide_visit', /where|visit|location|address|map|direction/], ['guide_games', /game|play|search|take/]].find(([, pattern]) => pattern.test(normalized));
        if (match) {
          const actionMsg = performGuideAction(match[0], clean);
          const fallback = topic(match[0]);
          setAnswer(actionMsg || fallback[0], actionMsg ? null : fallback[1], actionMsg ? null : fallback[2]);
        } else {
          setAnswer('I can help with pricing (scaled by players), games, bookings, check-in, hours, location, and rewards. Ask anything or pick a quick topic below.');
        }
      }
    } finally {
      busy = false;
      delete guide.dataset.thinking;
      submit.disabled = false;
      submit.removeAttribute('aria-busy');
      requestController = null;
      place();
    }
  }

  guide.addEventListener('pointerenter', () => { hovered = true; });
  guide.addEventListener('pointerleave', () => { hovered = false; });
  guide.addEventListener('pointercancel', () => { hovered = false; });
  window.addEventListener('blur', () => { hovered = false; });
  launcher.addEventListener('click', () => manual ? close() : open());
  confirmButton.addEventListener('click', confirmDraft);
  cancelButton.addEventListener('click', cancelDraft);
  window.addEventListener('arena:booking-result', event => {
    if (!submittingBooking) return;
    submittingBooking = false;
    if (event.detail.ok) {
      bookingDraft = pendingBooking = null;
      confirmation.hidden = true;
      setAnswer('Your request was sent. Your private booking receipt is open.');
    } else {
      pendingBooking = null;
      confirmation.hidden = false;
      confirmButton.hidden = true;
      setAnswer(event.detail.message || 'The booking could not be sent. Review the form and try again.');
    }
  });

  guide.querySelector('.arena-guide-ask-more').addEventListener('click', open);
  guide.querySelector('.arena-guide-close').addEventListener('click', () => close());
  clearBtn?.addEventListener('click', () => {
    history.length = 0;
    activeQuestion = null;
    try { sessionStorage.removeItem(storageKey); } catch {}
    guideStepIndex = -1;
    clearSpotlight();
    renderStep();
    clearCard();
    renderThread();
    setAnswer(isAdmin
      ? 'Chat cleared. Ask me about floor status, bookings, queue, or prices.'
      : 'Chat cleared. Ask me about games, player pricing, bookings, hours, or rewards.');
    input.focus({ preventScroll: true });
  });
  document.addEventListener('pointerdown', event => {
    if (!manual && compact) return;
    if (guide.contains(event.target) || launcher.contains(event.target) || event.target.closest?.('.arena-guide-spotlight')) return;
    close(false);
  });
  document.addEventListener('keydown', event => {
    if (event.key !== 'Escape') return;
    if (manual || !compact) {
      event.stopPropagation();
      close();
    }
  });
  // Needle 3 loads lazily on submit, not on focus.
  form.addEventListener('submit', event => {
    event.preventDefault();
    const val = input.value;
    input.value = '';
    ask(val);
  });
  quickRow.addEventListener('click', event => {
    const question = event.target.closest('button')?.dataset.question;
    if (question) ask(question);
  });
  link.addEventListener('click', () => close(false));
  guide.addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.stopPropagation(); close(); return; }
    if (event.key !== 'Tab' || !guide.hasAttribute('data-open') || document.querySelector('.arena-guide-spotlight')) return;
    const focusables = [...guide.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])')]
      .filter(el => !el.hidden && !el.closest('[hidden]') && el.offsetParent !== null);
    if (!focusables.length) { event.preventDefault(); return; }
    const first = focusables[0], last = focusables[focusables.length - 1];
    if (event.shiftKey) {
      if (document.activeElement === first || !guide.contains(document.activeElement)) { event.preventDefault(); last.focus(); }
    } else if (document.activeElement === last || !guide.contains(document.activeElement)) {
      event.preventDefault();
      first.focus();
    }
  });
  window.addEventListener('arena:navigate', event => {
    currentRoute = event.detail.section;
    if (event.detail.receipt) guideWithNeedle('receipt', 'Visitor opened a private booking link.', 'Keep this private booking link. Your confirmation and QR pass appear here when the desk approves it.');
    else routeHint(currentRoute);
  });
  window.addEventListener('arena:game-selected', event => {
    const { game, pricePending } = event.detail;
    if (game) guideWithNeedle('game:' + game, 'Visitor selected the game ' + game + (pricePending ? ' which has a pending price.' : '.'), pricePending ? game + ' has a pending price. You can browse it, but wait for a listed price before booking.' : 'You can review ' + game + ', flip the card or add it to your game cart.', null, null, 'select');
  });
  window.addEventListener('arena:cart-change', event => {
    const { added, count, pricePending } = event.detail;
    if (added === undefined) return;
    guideWithNeedle('cart:' + added + ':' + count + ':' + event.detail.game, added ? 'Visitor added a game to the cart.' : 'Visitor removed a game from the cart.', added ? pricePending ? 'Game saved. Its price is pending, so it cannot be booked yet.' : 'Game saved! Open the cart to review your list and start a station booking.' : 'Game removed. Your cart total updates immediately.', null, null, added ? 'cart-add' : 'cart-remove');
  });
  window.addEventListener('arena:booking-confirmed', () => guideWithNeedle('confirmed', 'Visitor confirmed a station booking.', 'Booking confirmed! Show your QR pass at the desk during your reserved time.', null, null, 'confirmed'));
  document.addEventListener('input', event => {
    const field = event.target;
    if (field.matches('#game-search, #game-filter')) {
      guideWithNeedle('search:' + field.value.trim().slice(0, 16), 'Visitor is searching for a game.', 'Pick a matching title from the list to inspect it or add it to your cart.', null, null, 'search');
    }
  });
  document.addEventListener('click', event => {
    if (event.target.closest('#games button, #games [data-genre], .genre-filter button')) {
      guideWithNeedle('games-filter', 'Visitor is filtering games by genre or browsing the catalogue.', 'Browse the filtered titles, flip a card for details or drag it to your cart.');
    }
  });
  const sectionObserver = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting || entry.intersectionRatio < .45) continue;
      const id = entry.target.id;
      if (id && id !== currentRoute && ['home', 'experience', 'games', 'visit'].includes(id)) {
        currentRoute = id;
        routeHint(id);
      }
    }
  }, { threshold: .45 });
  for (const id of ['home', 'experience', 'games', 'visit']) {
    const section = document.getElementById(id);
    if (section) sectionObserver.observe(section);
  }
  function noteActivity() {
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      if (!manual && !hovered && !guide.hidden) routeHint(currentRoute);
    }, 14000);
  }
  for (const type of ['scroll', 'keydown', 'click']) window.addEventListener(type, noteActivity, { passive: true });
  document.addEventListener('focusin', event => {
    const field = event.target;
    if (!field.closest('#booking-form')) return;
    const hints = {
      name: 'Enter the party name the front desk should use for the reservation.',
      players: 'Choose how many people will be playing.',
      station: 'Pick one of the stations that is currently bookable.',
      starts: 'Choose a start time in Jaipur time (IST). Booked slots appear below.',
      minutes: 'Choose your play duration. The estimate updates as you make changes.',
      points: 'If you have available points, the form shows how many you can redeem.',
    };
    if (hints[field.name]) hint('field:' + field.name, hints[field.name]);
  });
  const receiptStatus = document.getElementById('receipt-status');
  if (receiptStatus) new MutationObserver(() => {
    const status = receiptStatus.dataset.bookingStatus;
    if (status === 'pending') hint('status:pending', 'Your request is pending. Keep this private link and refresh later to check for approval.');
    if (status === 'checked-in') hint('status:checked-in', 'You’re checked in. Enjoy your session!');
    if (status === 'cancelled' || status === 'expired') hint('status:' + status, 'This reservation is no longer active. You can request a new booking.', '#book', 'New booking');
  }).observe(receiptStatus, { attributes: true, attributeFilter: ['data-booking-status'] });

  const memberHome = document.getElementById('member-home');
  if (memberHome) new MutationObserver(() => {
    if (!memberHome.hidden && currentRoute === 'member') hint('account:ready', 'You’re signed in. Check your reservations, available points or member pass here.');
  }).observe(memberHome, { attributes: true, attributeFilter: ['hidden'] });

  const shelfPanel = document.getElementById('shelf');
  if (shelfPanel) new MutationObserver(show).observe(shelfPanel, { attributes: true, attributeFilter: ['hidden'] });
  new MutationObserver(show).observe(root, { attributes: true, attributeFilter: ['class'] });
  new ResizeObserver(place).observe(guide);
  window.addEventListener('resize', place);
  window.visualViewport?.addEventListener('resize', place);
  window.visualViewport?.addEventListener('scroll', place);
  reduced.addEventListener('change', place);

  window.arenaGuide = {
    position() {},
    open,
    isDocked() { return !guide.hidden && manual; },
    dockTarget(diameter) {
      const radius = diameter / 2;
      const bounds = guideBounds;
      if (!bounds) return { x: innerWidth - radius - 24, y: innerHeight * .48 };
      if (bounds.left > diameter + 42) {
        return { x: bounds.left - radius - 30, y: bounds.top + Math.min(bounds.height * .45, 90) };
      }
      return { x: innerWidth - radius - 24, y: bounds.top - radius - 30 };
    },
  };
  if (isAdmin) {
    window.addEventListener('arena:operator-state', event => {
      if (event.detail?.view) currentRoute = event.detail.view;
      show();
    });
    window.addEventListener('hashchange', () => {
      if (window.arenaOperator?.isReady()) {
        currentRoute = window.arenaOperator.view() || 'floor';
        renderChips(currentRoute);
      }
    });
  }
  show();
})();

;
/* --- arena-mascot.js --- */
'use strict';

(() => {
  const root = document.documentElement;
  const intro = document.getElementById('site-intro');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  const coarse = matchMedia('(pointer: coarse)');
  const isAdmin = document.body.classList.contains('operator-app') || location.pathname.startsWith('/admin') || location.pathname.startsWith('/operator');
  const brandMark = document.querySelector('.home-mascot, .brand-mark svg');
  if (!brandMark || !window.gsap) return;

  const settings = {
    size: 112, color: isAdmin ? '#0e0e12' : getComputedStyle(root).getPropertyValue('--color-arcade-link').trim(),
    frost: 0.36, speed: 1, distance: 106, stiffness: 58, damping: 14,
    hover: 13, curve: 1, duration: 1.68, trail: 12,
  };
  const sprite = document.createElement('div');
  sprite.className = 'arena-sprite';
  if (isAdmin) sprite.dataset.mode = 'admin';
  sprite.setAttribute('aria-hidden', 'true');
  const fallback = document.createElement('div');
  fallback.className = 'arena-sprite-fallback';
  const mark = brandMark.cloneNode(true);
  mark.removeAttribute('class');
  const mouth = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  mouth.setAttribute('class', 'home-mascot-mouth');
  mouth.setAttribute('d', 'M14 20h8v2h-8z');
  mark.append(mouth);
  fallback.append(mark);
  const canvas = document.createElement('canvas');
  const faceSvg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  faceSvg.setAttribute('class', 'arena-sprite-face');
  faceSvg.setAttribute('viewBox', '0 0 36 30');
  const faceMouth = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  faceMouth.setAttribute('class', 'arena-face-mouth');
  faceMouth.setAttribute('d', 'M13 20 Q18 23.2 23 20');
  const tearL = document.createElementNS('http://www.w3.org/2000/svg', 'ellipse');
  tearL.setAttribute('class', 'arena-tear arena-tear-l');
  tearL.setAttribute('cx', '11.5'); tearL.setAttribute('cy', '16.5'); tearL.setAttribute('rx', '1.4'); tearL.setAttribute('ry', '2.1');
  const tearR = document.createElementNS('http://www.w3.org/2000/svg', 'ellipse');
  tearR.setAttribute('class', 'arena-tear arena-tear-r');
  tearR.setAttribute('cx', '24.5'); tearR.setAttribute('cy', '16.5'); tearR.setAttribute('rx', '1.4'); tearR.setAttribute('ry', '2.1');
  faceSvg.append(faceMouth, tearL, tearR);
  sprite.append(fallback, canvas, faceSvg);
  document.body.append(sprite);
  const trail = document.createElement('div');
  trail.className = 'arena-sprite-trail';
  if (isAdmin) trail.dataset.mode = 'admin';
  trail.setAttribute('aria-hidden', 'true');
  const particles = Array.from({ length: 24 }, () => trail.appendChild(document.createElement('i')));
  const history = [];
  let trailIntensity = 0;
  const fluidCanvas = document.createElement('canvas');
  fluidCanvas.className = 'arena-fluid-canvas';
  fluidCanvas.setAttribute('aria-hidden', 'true');
  fluidCanvas.hidden = true;
  document.body.append(fluidCanvas);
  let fluid, fluidUnavailable = false, fluidActive = false, fluidUntil = -Infinity, fluidDrawAt = 0;
  let travel = null;

  let gl, program, uniforms, lost = false;
  let x = innerWidth * .78, y = innerHeight * .32, vx = 0, vy = 0;
  let gazeX = 0, gazeY = 0, clock = 0, last = 0, raf = 0, lastDraw = -1;
  let pointer = null, pointerTime = -Infinity, entry = false, section = location.hash.slice(1) || 'home';
  let entryTween = null;
  let lastOcclusionCheck = -Infinity, overContent = false;
  let dragged = false;
  let pointerStart = null;
  let spriteDrag = null;
  let manualPosition = null;
  let manualUntil = 0;
  let mood = { until: 0, type: 'idle', scale: 1, tilt: 0 };
  const minY = radius => Math.max(radius + 36, innerHeight * .25 + radius);
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const rotMat = new Float32Array(9);
  const ballColor = new Float32Array(3);
  let lastBallHex = '';
  let lastMouthD = '';
  let lastTint = '', lastEyeX = '', lastEyeY = '', lastEyeOpen = '';
  let lastLayoutCheck = -Infinity, cachedCartRect = null, cachedDialogOpen = false;
  function updateBallColor(hex) {
    if (hex === lastBallHex) return ballColor;
    lastBallHex = hex;
    ballColor[0] = Math.pow(parseInt(hex.slice(1, 3), 16) / 255, 2.2);
    ballColor[1] = Math.pow(parseInt(hex.slice(3, 5), 16) / 255, 2.2);
    ballColor[2] = Math.pow(parseInt(hex.slice(5, 7), 16) / 255, 2.2);
    return ballColor;
  }
  function invalidateLayoutCache() { lastLayoutCheck = -Infinity; }
  window.addEventListener('resize', invalidateLayoutCache, { passive: true });
  window.addEventListener('scroll', invalidateLayoutCache, { passive: true });
  window.addEventListener('arena:navigate', invalidateLayoutCache, { passive: true });

  function compile(type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
      const message = gl.getShaderInfoLog(shader);
      gl.deleteShader(shader);
      throw new Error(message);
    }
    return shader;
  }

  function initGL() {
    if (!window.arenaMascotShaders || lost) return;
    try {
      gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false, antialias: false, depth: false });
      if (!gl) return;
      const vertex = compile(gl.VERTEX_SHADER, window.arenaMascotShaders.vertex);
      const fragment = compile(gl.FRAGMENT_SHADER, 'precision highp float;\n' + window.arenaMascotShaders.fragment);
      program = gl.createProgram();
      gl.attachShader(program, vertex);
      gl.attachShader(program, fragment);
      gl.linkProgram(program);
      gl.deleteShader(vertex);
      gl.deleteShader(fragment);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      gl.useProgram(program);
      const buffer = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
      const position = gl.getAttribLocation(program, 'aPos');
      gl.enableVertexAttribArray(position);
      gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
      uniforms = {};
      for (const name of ['uCenter','uRadius','uSeamN','uSeamD','uRi','uLip','uBallC','uBallR','uRot','uEye','uFace','uBall','uEyeCol','uBg','uFrost','uGloss','uGlow','uGrain','uLight','uDpr','uTime']) {
        uniforms[name] = gl.getUniformLocation(program, name);
      }
      sprite.dataset.webgl = '';
    } catch (error) {
      console.warn('Pixel Arena mascot uses its glass fallback:', error.message);
      program = null;
      delete sprite.dataset.webgl;
    }
  }

  function size() {
    return Math.min(settings.size, coarse.matches ? 66 : 132, innerWidth * .24);
  }

  function draw(now) {
    const diameter = size();
    const blinkPhase = clock % 4.8;
    const open = blinkPhase < 4.6 ? 1 : Math.max(.14, Math.abs(blinkPhase - 4.7) * 10);
    const eyeX = (gazeX * 5) + 'px';
    const eyeY = (gazeY * 4) + 'px';
    const eyeOpen = String(open);
    if (settings.color !== lastTint) { lastTint = settings.color; sprite.style.setProperty('--sprite-tint', lastTint); }
    if (eyeX !== lastEyeX) { lastEyeX = eyeX; sprite.style.setProperty('--sprite-eye-x', eyeX); }
    if (eyeY !== lastEyeY) { lastEyeY = eyeY; sprite.style.setProperty('--sprite-eye-y', eyeY); }
    if (eyeOpen !== lastEyeOpen) { lastEyeOpen = eyeOpen; sprite.style.setProperty('--sprite-eye-open', eyeOpen); }
    if (!program || lost || now - lastDraw < 32) return;
    lastDraw = now;
    const pixels = Math.round(diameter * Math.min(devicePixelRatio, 1.6));
    if (canvas.width !== pixels || canvas.height !== pixels) {
      canvas.width = canvas.height = pixels;
      gl.viewport(0, 0, pixels, pixels);
    }
    const yaw = gazeX * .42, pitch = -gazeY * .32;
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    rotMat[0] = cy; rotMat[1] = 0; rotMat[2] = -sy;
    rotMat[3] = -sy * sp; rotMat[4] = cp; rotMat[5] = -cy * sp;
    rotMat[6] = sy * cp; rotMat[7] = sp; rotMat[8] = cy * cp;
    const u = uniforms;
    gl.uniform2f(u.uCenter, pixels / 2, pixels / 2);
    gl.uniform1f(u.uRadius, pixels * .48);
    gl.uniform3f(u.uSeamN, .46 + gazeX * .08, .74, .49);
    gl.uniform1f(u.uSeamD, -.16);
    gl.uniform1f(u.uRi, .955);
    gl.uniform1f(u.uLip, .89);
    gl.uniform3f(u.uBallC, 0, .05, 0);
    gl.uniform1f(u.uBallR, .63);
    gl.uniformMatrix3fv(u.uRot, false, rotMat);
    gl.uniform4f(u.uEye, .3, .1, .1, open);
    gl.uniform1f(u.uFace, 1);
    gl.uniform3fv(u.uBall, updateBallColor(settings.color));
    if (isAdmin) gl.uniform3f(u.uEyeCol, .92, .92, .96);
    else gl.uniform3f(u.uEyeCol, .011, .004, .008);
    gl.uniform3f(u.uBg, .015, .009, .018);
    gl.uniform1f(u.uFrost, settings.frost);
    gl.uniform1f(u.uGloss, .85);
    gl.uniform1f(u.uGlow, 0);
    gl.uniform1f(u.uGrain, 0);
    gl.uniform2f(u.uLight, 1, 0);
    gl.uniform1f(u.uDpr, 1);
    gl.uniform1f(u.uTime, clock);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  function place(scale = 1, rotation = 0) {
    const diameter = size();
    const baseSize = innerWidth <= 760 ? 82 : 112;
    const half = baseSize * 0.5;
    window.arenaGuide?.position(x, y, diameter * scale);
    sprite.style.transform = 'translate3d(' + (x - half) + 'px,' + (y - half) + 'px,0) rotate(' + rotation + 'deg) scale(' + (diameter / baseSize * scale) + ')';
  }

  // The original SurGe fluid solver is driven by the mascot's positions, and only runs for fast movement.
  function fluidFrame(now, dt, moving) {
    if (coarse.matches || reduce.matches || fluidUnavailable || document.body.classList.contains('detail') || (['book','member'].includes(section) && !entry) || !window.arenaEffects?.settings.fluid) {
      fluidCanvas.hidden = true;
      fluidActive = false;
      return;
    }
    if (moving) fluidUntil = now + 450;
    if (now > fluidUntil) {
      if (fluidActive) { fluidCanvas.hidden = true; fluidActive = false; }
      return;
    }
    if (!fluidActive) {
      fluidCanvas.hidden = false;
      if (!fluid) {
        fluid = window.createArenaFluidTrail?.(fluidCanvas);
        if (!fluid) { fluidUnavailable = true; fluidCanvas.hidden = true; return; }
      } else fluid.clear();
      fluidActive = true;
      fluidDrawAt = 0;
    }
    if (now - fluidDrawAt < 32) return;
    const elapsed = fluidDrawAt ? Math.min(.033, (now - fluidDrawAt) / 1000) : dt;
    fluidDrawAt = now;
    fluid.advance({ x, y }, innerWidth, innerHeight, elapsed, clock);
  }

  function startTravel(targetX, targetY) {
    if (entry || reduce.matches || !window.arenaEffects?.settings.travel || spriteDrag) return;
    const radius = size() / 2 + 12;
    const floorY = minY(radius);
    const endX = clamp(targetX, radius, innerWidth - radius);
    const endY = clamp(targetY, floorY, innerHeight - radius);
    travel = { started: performance.now(), fromX: x, fromY: y, endX, endY,
      controlX: (x + endX) / 2, controlY: Math.max(floorY, Math.min(y, endY) - Math.min(140, innerHeight * .18)) };
    history.length = 0;
    document.body.append(trail);
  }

  function visitTarget(target, offset = 90) {
    if (!target?.getClientRects().length) return;
    const box = target.getBoundingClientRect();
    const direction = box.left + box.width / 2 > innerWidth / 2 ? -1 : 1;
    startTravel(box.left + box.width / 2 + direction * offset, box.top + box.height / 2 - 36);
  }

  let trailCleared = false;
  function updateTrail(intensity = 1) {
    if (!entry && !travel && intensity <= 0.02 && history.length === 0) {
      if (trailCleared) return;
      trailCleared = true;
    } else {
      trailCleared = false;
    }
    if (!entry && !trail.isConnected) document.body.append(trail);
    if (intensity > 0.02 || entry || travel) {
      history.unshift({ x, y });
      history.length = Math.min(history.length, particles.length);
    } else if (history.length) {
      history.pop();
    }
    const maxCount = Math.max(1, settings.trail);
    const activeCount = (entry || travel)
      ? maxCount
      : Math.max(1, Math.round(maxCount * (0.2 + 0.8 * intensity)));
    const peakOpacity = (entry || travel) ? 0.65 : (0.14 + 0.62 * intensity);
    const scaleBoost = (entry || travel) ? 1 : (0.65 + 0.55 * intensity);
    particles.forEach((particle, index) => {
      const point = history[index];
      const visible = index < activeCount && point && (entry || travel || intensity > 0.02 || history.length > 0);
      particle.style.opacity = visible ? ((1 - index / activeCount) * peakOpacity * ((entry || travel) ? 1 : Math.max(0.15, intensity))) : 0;
      if (visible) {
        const s = (1 - index / activeCount * 0.65) * scaleBoost;
        particle.style.transform = 'translate3d(' + point.x + 'px,' + point.y + 'px,0) scale(' + s.toFixed(3) + ')';
      }
    });
  }

  function finishEntry() {
    entry = false;
    delete sprite.dataset.entry;
    document.body.append(trail, fluidCanvas, sprite);
    fluidUntil = performance.now() + 350;
    history.length = 0;
    vx = vy = 0;
    if (!reduce.matches) sprite.dataset.ready = '';
  }

  function addEntrance(timeline, lockup) {
    if (reduce.matches) return;
    entry = true;
    travel = null;
    intro.append(fluidCanvas, trail, sprite);
    sprite.dataset.entry = 'back';
    sprite.dataset.ready = '';
    sprite.style.visibility = 'visible';
    history.length = 0;
    x = innerWidth / 2; y = innerHeight / 2;
    sprite.style.translate = "none";
    sprite.style.opacity = "1";
    place(.46);
    const flight = { progress: 0 };
    const duration = settings.duration;
    timeline.fromTo(flight, { progress: 0 }, {
      progress: 1, duration, ease: 'sine.inOut', onUpdate() {
        const p = flight.progress;
        const rect = lockup.getBoundingClientRect();
        const cx = innerWidth / 2, cy = innerHeight / 2;
        const rx = Math.min(innerWidth * .43, rect.width * .50 + size() * .28) * settings.curve;
        const ry = Math.min(innerHeight * .34, rect.height * .68 + size() * .7) * settings.curve;
        const angle = -Math.PI / 2 + Math.max(0, (p - .12) / .88) * Math.PI * 2;
        const rise = Math.min(1, p / .12);
        x = cx + Math.cos(angle) * rx * rise;
        y = cy + Math.sin(angle) * ry * rise;
        sprite.dataset.entry = p > .48 ? 'front' : 'back';
        gazeX = Math.cos(angle + Math.PI / 2);
        gazeY = Math.sin(angle + Math.PI / 2);
        place(.46 + .84 * Math.sin(Math.PI * p), Math.cos(angle) * 14);
        updateTrail();
      },
    }, .05);
    entryTween = timeline;
  }

  function frame(now) {
    raf = 0;
    if (document.hidden || reduce.matches) return;
    const dt = Math.min(.035, Math.max(.001, (now - (last || now - 16)) / 1000));
    last = now;
    clock += dt * settings.speed;
    const prevX = x, prevY = y;
    if (entry && !root.classList.contains('has-entry')) {
      entryTween?.kill();
      finishEntry();
    }
    if (!entry && travel) {
      const p = Math.min(1, (now - travel.started) / 640);
      const t = 1 - Math.pow(1 - p, 3);
      const u = 1 - t;
      const priorX = x, priorY = y;
      x = u * u * travel.fromX + 2 * u * t * travel.controlX + t * t * travel.endX;
      y = u * u * travel.fromY + 2 * u * t * travel.controlY + t * t * travel.endY;
      gazeX = clamp((x - priorX) / 12, -1, 1);
      gazeY = clamp((y - priorY) / 12, -1, 1);
      sprite.style.opacity = '1';
      sprite.style.translate = 'none';
      place(.95 + Math.sin(Math.PI * p) * .22, gazeX * 12);
      updateTrail();
      if (p === 1) {
        travel = null;
        vx = vy = 0;
      }
    } else if (!entry) {
      if (spriteDrag) {
        vx = vy = 0;
        place(1, 0);
        const dragSpeed = Math.hypot(x - prevX, y - prevY) / dt;
        trailIntensity += (clamp((dragSpeed - 6) / 480, 0, 1) - trailIntensity) * Math.min(1, dt * 14);
        updateTrail(trailIntensity);
        fluidFrame(now, dt, dragSpeed > 45);
        if (lost) {
          sprite.style.setProperty('--sprite-eye-x', (gazeX * 5).toFixed(2) + 'px');
          sprite.style.setProperty('--sprite-eye-y', (gazeY * 4).toFixed(2) + 'px');
          sprite.style.setProperty('--sprite-eye-open', '1');
        } else draw(now);
        raf = requestAnimationFrame(frame);
        return;
      }
      const radius = size() / 2 + 14;
      const floorY = minY(radius);
      const guideDock = window.arenaGuide?.isDocked();
      const safeMinX = guideDock ? radius + 12 : coarse.matches ? innerWidth - radius - 16 : Math.max(radius, innerWidth - radius - 110);
      const safeMaxX = innerWidth - radius - 14;
      const homeDesktop = section === 'home' && !coarse.matches;
      const safeMinY = Math.max(floorY + 16, innerHeight * (guideDock ? .25 : homeDesktop ? .22 : coarse.matches ? .68 : .56));
      if (now - lastLayoutCheck > 250) {
        lastLayoutCheck = now;
        const shelfEl = document.getElementById('shelf');
        const cartEl = shelfEl?.hidden === false ? shelfEl : document.getElementById('saved');
        cachedCartRect = cartEl && getComputedStyle(cartEl.parentElement || cartEl).visibility !== 'hidden' ? cartEl.getBoundingClientRect() : null;
        cachedDialogOpen = !!document.querySelector('dialog[open]');
      }
      const cartRect = cachedCartRect;
      const bottomReserve = cartRect && cartRect.height > 0 && cartRect.top < innerHeight ? Math.max(86, innerHeight - cartRect.top + 20) : 86;
      const safeMaxY = Math.max(safeMinY, innerHeight - radius - bottomReserve);
      const inDetail = document.body.classList.contains('detail');
      const protectedFlow = section.startsWith('book') || section.startsWith('member') || inDetail || cachedDialogOpen || dragged || document.activeElement?.matches('input, textarea, select');
      if (manualPosition && now > manualUntil) manualPosition = null;
      let tx = manualPosition ? manualPosition.x + 5 * Math.sin(clock * 2.1) : (safeMinX + safeMaxX) * .5 + Math.min(28, (safeMaxX - safeMinX) * .45) * Math.sin(clock * .22);
      let ty = manualPosition ? manualPosition.y + 7 * Math.cos(clock * 1.6) : homeDesktop ? innerHeight * .30 + 12 * Math.cos(clock * .18) : (safeMinY + safeMaxY) * .5 + Math.min(34, (safeMaxY - safeMinY) * .45) * Math.cos(clock * .18);
      if (guideDock && !manualPosition) {
        const dock = window.arenaGuide.dockTarget(size());
        // Keep Pixel in motion around the guide without moving the interactive panel.
        tx = dock.x + (coarse.matches ? 8 : 14) * Math.sin(clock * 1.8);
        ty = dock.y + 12 * Math.cos(clock * 1.55);
      } else if (protectedFlow && !manualPosition) {
        tx = safeMaxX - 5 - 4 * Math.sin(clock * 1.6);
        ty = safeMaxY - 8 - 7 * Math.cos(clock * 1.45);
      }
      tx = clamp(tx, safeMinX, safeMaxX);
      ty = clamp(ty, safeMinY, safeMaxY);
      // The capsule follows a damped spring even on hover and during guide inference.
      vx += ((tx - x) * settings.stiffness - vx * settings.damping) * dt;
      vy += ((ty - y) * settings.stiffness - vy * settings.damping) * dt;
      x = clamp(x + vx * dt, safeMinX, safeMaxX);
      y = clamp(y + vy * dt, safeMinY, safeMaxY);
      const reacting = now < mood.until;
      const progress = reacting ? clamp((now - (mood.started || now)) / Math.max(1, mood.until - (mood.started || now)), 0, 1) : 1;
      const impact = Math.sin(Math.PI * progress);
      const celebration = reacting && ['cart-add', 'confirmed'].includes(mood.type);
      const pose = celebration && progress < .18
        ? 1 - .08 * Math.sin(Math.PI * progress / .18)
        : 1 + (mood.scale - 1) * (celebration ? Math.sin(Math.PI * (progress - .18) / .82) : impact);
      const reactionScale = reacting ? pose : 1;
      const reactionTilt = reacting ? mood.tilt * impact : 0;
      const activeMood = reacting ? mood.type : 'idle';
      if (activeMood === 'cry' || activeMood === 'cart-remove') {
        sprite.dataset.mood = activeMood === 'cry' ? 'cry' : 'sad';
      } else {
        delete sprite.dataset.mood;
      }
      const speakWave = now < speakingUntil ? Math.abs(Math.sin(now * 0.022)) * 2.4 : 0;
      const curveOffset = activeMood === 'cry' || activeMood === 'cart-remove'
        ? 18.2 - Math.sin(now * 0.018) * 0.6
        : activeMood === 'cart-add' || activeMood === 'confirmed'
          ? 25.5 + speakWave
          : 23.0 + (pointer ? 1.0 : 0) + speakWave;
      const yBase = activeMood === 'cry' || activeMood === 'cart-remove' ? 22.5 : 20.0;
      const mx = (gazeX * 1.1).toFixed(2);
      const my = (gazeY * 0.7).toFixed(2);
      const dStr = `M${(13 + Number(mx)).toFixed(1)} ${(yBase + Number(my)).toFixed(1)} Q${(18 + Number(mx)).toFixed(1)} ${(curveOffset + Number(my)).toFixed(1)} ${(23 + Number(mx)).toFixed(1)} ${(yBase + Number(my)).toFixed(1)}`;
      if (dStr !== lastMouthD) {
        lastMouthD = dStr;
        faceMouth.setAttribute('d', dStr);
        mouth.setAttribute('d', dStr);
      }
      gazeX = clamp((pointer ? pointer.x - x : vx) / 140, -1, 1);
      gazeY = reacting && mood.type === 'cart-remove' ? .85 : clamp((pointer ? pointer.y - y : vy) / 140, -1, 1);
      const movingForOcclusion = Math.hypot(x - prevX, y - prevY) > 0.5 || Math.hypot(vx, vy) > 4;
      if (movingForOcclusion && now - lastOcclusionCheck > 150) {
        lastOcclusionCheck = now;
        const content = document.elementsFromPoint(x, y).find(element => element !== sprite && !sprite.contains(element));
        overContent = !!content?.closest('a, button, input, label, h1, h2, h3, p, .card, .surface');
      }
      place((guideDock ? .85 : protectedFlow ? .70 : 1) * reactionScale, clamp(vx / 45, -12, 12) + reactionTilt);
      sprite.style.opacity = '1';
      sprite.style.pointerEvents = overContent ? 'none' : '';
      sprite.style.visibility = 'visible';
      // Keep a tiny independent hovering rhythm, even after the spring settles.
      sprite.style.translate = '0 ' + (Math.sin(clock * 2.2) * settings.hover * .45) + 'px';
    }
    const moveSpeed = Math.hypot(x - prevX, y - prevY) / dt;
    const targetIntensity = (entry || travel) ? 1 : clamp((moveSpeed - 8) / 480, 0, 1);
    trailIntensity += (targetIntensity - trailIntensity) * Math.min(1, dt * 12);
    if (!entry && !travel) updateTrail(trailIntensity);
    fluidFrame(now, dt, entry || !!travel || (moveSpeed > 45 && !overContent && !['book','member'].includes(section)));
    if (!entry && section === 'home') window.arenaWordmark?.reactAt(x, y);
    draw(now);
    raf = requestAnimationFrame(frame);
  }

  function sync() {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    if (reduce.matches || document.hidden || (isAdmin && !window.arenaOperator?.isReady())) {
      root.classList.remove('arena-sprite-active');
      delete sprite.dataset.ready;
      sprite.style.visibility = 'hidden';
      fluidCanvas.hidden = true;
      fluidActive = false;
      travel = null;
      if (!entry) trail.remove();
      return;
    }
    root.classList.add('arena-sprite-active');
    sprite.dataset.ready = '';
    sprite.style.visibility = 'visible';
    last = 0;
    raf = requestAnimationFrame(frame);
  }

  sprite.addEventListener('pointerdown', event => {
    if (entry || !event.isPrimary || (event.pointerType === 'mouse' && event.button !== 0)) return;
    event.preventDefault();
    event.stopPropagation();
    sprite.setPointerCapture?.(event.pointerId);
    sprite.dataset.dragging = '';
    spriteDrag = { id: event.pointerId, offsetX: x - event.clientX, offsetY: y - event.clientY, startX: event.clientX, startY: event.clientY, moved: false };
    vx = vy = 0;
    travel = null;
  });
  window.addEventListener('pointermove', event => {
    if (spriteDrag?.id === event.pointerId) {
      if (Math.hypot(event.clientX - spriteDrag.startX, event.clientY - spriteDrag.startY) > 6) spriteDrag.moved = true;
      const radius = size() / 2 + 14;
      x = clamp(event.clientX + spriteDrag.offsetX, radius, innerWidth - radius);
      y = clamp(event.clientY + spriteDrag.offsetY, minY(radius), innerHeight - radius);
      manualPosition = { x, y };
      manualUntil = performance.now() + 2500;
      place(1, 0);
      return;
    }
    if (event.pointerType === 'touch') {
      if (pointerStart && Math.hypot(event.clientX - pointerStart.x, event.clientY - pointerStart.y) > 12) dragged = true;
      return;
    }
    pointer = { x: event.clientX, y: event.clientY };
    pointerTime = performance.now();
  }, { passive: true });
  window.addEventListener('pointerdown', event => {
    pointerStart = { x: event.clientX, y: event.clientY };
    dragged = false;
  }, { passive: true });
  function releaseSprite(event, allowLaunch = false) {
    if (!spriteDrag || (event && spriteDrag.id !== event.pointerId)) return;
    const drag = spriteDrag;
    delete sprite.dataset.dragging;
    spriteDrag = null;
    if (sprite.hasPointerCapture?.(drag.id)) sprite.releasePointerCapture(drag.id);
    if (allowLaunch && !drag.moved) {
      manualPosition = null;
      const radius = size() / 2 + 12;
      startTravel(Math.max(radius + 20, x - (coarse.matches ? 30 : 75)),
        clamp(y - 85, minY(radius) + 16, innerHeight - radius - 20));
      window.arenaGuide?.open();
    } else {
      manualUntil = performance.now() + 1200;
    }
  }
  window.addEventListener('pointerup', event => {
    releaseSprite(event, true);
    if (event.pointerType === 'touch' && !dragged) {
      pointer = { x: event.clientX, y: event.clientY };
      pointerTime = performance.now();
    }
    pointerStart = null;
    dragged = false;
  }, { passive: true });
  window.addEventListener('pointercancel', event => {
    releaseSprite(event);
    dragged = false;
    pointerStart = null;
  }, { passive: true });
  sprite.addEventListener('lostpointercapture', event => releaseSprite(event));
  window.addEventListener('blur', () => releaseSprite());
  window.addEventListener('arena:navigate', event => {
    const previous = section;
    section = event.detail.section;
    pointer = null;
    if (!event.detail.previousSection || previous === section) return;
    const r = size() / 2 + 14;
    startTravel(innerWidth - r - 18, clamp(innerHeight * .70, minY(r) + 24, innerHeight - r - 86));
  });
  window.addEventListener('arena:game-selected', () => {
    const r = size() / 2 + 14;
    startTravel(innerWidth - r - 18, clamp(innerHeight * .68, minY(r) + 24, innerHeight - r - 86));
  });
  window.addEventListener('arena:cart-change', event => {
    visitTarget(event.detail.target, 85);
    if (event.detail.added === false) {
      vy += 60;
      window.dispatchEvent(new CustomEvent('arena:mascot-speak', { detail: { mood: 'cry' } }));
    }
  });
  let speakingUntil = 0;
  window.addEventListener('arena:booking-confirmed', event => {
    visitTarget(event.detail.target, 100);
  });
  window.addEventListener('arena:mascot-speak', event => {
    speakingUntil = performance.now() + 900;
    if (event.detail?.mood === 'cry') {
      const now = performance.now();
      mood = { started: now, until: now + 1800, type: 'cry', scale: .92, tilt: -8 };
    }
  });
  function playReaction(type) {
    if (reduce.matches || document.hidden || entry) return;
    sprite.removeAttribute('data-reaction');
    requestAnimationFrame(() => { if (!reduce.matches && !document.hidden) sprite.dataset.reaction = type; });
  }
  sprite.addEventListener('animationend', event => {
    if (event.animationName === 'arena-mascot-pixel-ring' || event.animationName === 'arena-mascot-glance-ring') delete sprite.dataset.reaction;
  });
  window.addEventListener('arena:guide-activity', event => {
    const type = event.detail?.type || 'browse';
    const now = performance.now();
    speakingUntil = now + 750;
    if (type === 'cart-add' || type === 'confirmed') {
      vy -= 180;
      playReaction('success');
      mood = { started: now, until: now + 900, type, scale: 1.17, tilt: 12 };
      window.dispatchEvent(new CustomEvent('arena:mascot-speak', { detail: { mood: 'happy' } }));
    } else if (type === 'search' || type === 'select') {
      vy -= 90;
      playReaction('glance');
      mood = { started: now, until: now + 750, type, scale: 1.08, tilt: 7 };
      window.dispatchEvent(new CustomEvent('arena:mascot-speak', { detail: { mood: 'curious' } }));
    } else if (type === 'booking' || type === 'member') {
      mood = { started: now, until: now + 700, type, scale: .96, tilt: 0 };
    }
  });
  window.addEventListener('pointerout', event => { if (!event.relatedTarget) pointer = null; });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { delete sprite.dataset.reaction; releaseSprite(); }
    sync();
  });
  reduce.addEventListener('change', () => { delete sprite.dataset.reaction; sync(); });
  fluidCanvas.addEventListener('webglcontextlost', event => { event.preventDefault(); fluidUnavailable = true; fluidCanvas.hidden = true; fluidActive = false; });
  canvas.addEventListener('webglcontextlost', event => {
    event.preventDefault();
    lost = true;
    delete sprite.dataset.webgl;
  });
  canvas.addEventListener('webglcontextrestored', () => { lost = false; initGL(); });
  initGL();
  if (isAdmin) window.addEventListener('arena:operator-state', sync);
  if (!root.classList.contains('has-entry')) sync();
  else {
    sprite.style.visibility = 'hidden';
    // Wait for the same timeline as the wordmark without exposing the sprite early.
    root.classList.add('arena-sprite-active');
    const watcher = new MutationObserver(() => {
      if (!root.classList.contains('has-entry')) {
        watcher.disconnect();
        if (entry) {
          entryTween?.kill();
          finishEntry();
        }
        sync();
      }
    });
    watcher.observe(root, { attributes: true, attributeFilter: ['class'] });
  }
  window.arenaMascot = {
    addEntrance(timeline, lockup) { addEntrance(timeline, lockup); sync(); },
    finishEntry,
    tune(pane, replay) {
      const folder = pane.addFolder({ title: 'Flying mascot' });
      folder.addBinding(settings, 'color', { view: 'color' });
      for (const [key, min, max, step] of [
        ['size', 64, 132, 1], ['frost', 0, 1.5, .05], ['speed', .3, 2, .05],
        ['distance', 65, 180, 1], ['stiffness', 25, 120, 1], ['damping', 7, 24, 1],
        ['hover', 0, 25, 1], ['curve', .65, 1.15, .05], ['duration', 1, 2.1, .05], ['trail', 0, 24, 1],
      ]) folder.addBinding(settings, key, { min, max, step });
      folder.addButton({ title: 'Replay full entrance' }).on('click', replay);
    },
    get duration() { return settings.duration; },
  };
})();


// Creative CRT / Pixel Matrix loading screen controller
(() => {
  if (window.arenaLoader) return;
  const tips = [
    "Warming up the 65\" rigs…",
    "Checking station slots in IST…",
    "Syncing your Arena Tokens…",
    "Connecting securely with Pixel Arena…",
    "Polishing the DualSense grips…",
  ];
  const el = document.createElement("div");
  el.className = "arena-loader";
  el.id = "arena-loader";
  el.setAttribute("role", "status");
  el.setAttribute("aria-live", "polite");
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = `
    <div class="arena-loader-card">
      <div class="arena-loader-beam" aria-hidden="true"></div>
      <div class="arena-loader-bento">
        <div class="arena-loader-tile is-wide">
          <p class="arena-loader-title">Loading Pixel Arena…</p>
          <p class="arena-loader-sub">Warming up the 65" rigs…</p>
        </div>
        <div class="arena-loader-tile" aria-hidden="true">
          <div class="arena-loader-tile-bar"></div>
          <div class="arena-loader-tile-bar is-short"></div>
        </div>
        <div class="arena-loader-tile" aria-hidden="true">
          <div class="arena-loader-tile-bar"></div>
          <div class="arena-loader-tile-bar is-short"></div>
        </div>
        <div class="arena-loader-tile is-wide" aria-hidden="true">
          <div class="arena-loader-tile-bar" style="width:72%;margin:2px 0 4px"></div>
          <div class="arena-loader-tile-bar is-short" style="width:44%;margin:0"></div>
        </div>
      </div>
    </div>`;
  document.body.append(el);
  const titleEl = el.querySelector(".arena-loader-title");
  const subEl = el.querySelector(".arena-loader-sub");
  let tipTimer = 0;
  let tipIndex = 0;
  let safetyTimer = 0;
  let stickyLoad = false;

  function show(title = "Loading Pixel Arena…", subtitle = "", opts = {}) {
    if (opts?.sticky) stickyLoad = true;
    if (titleEl) titleEl.textContent = title;
    if (subEl) subEl.textContent = subtitle || tips[tipIndex % tips.length];
    el.setAttribute("data-active", "");
    el.setAttribute("aria-hidden", "false");
    clearInterval(tipTimer);
    tipTimer = window.setInterval(() => {
      tipIndex = (tipIndex + 1) % tips.length;
      if (subEl) subEl.textContent = tips[tipIndex];
    }, 2400);
    clearTimeout(safetyTimer);
    safetyTimer = window.setTimeout(() => hide(true), 25000);
  }

  function hide(force = true) {
    if (!force && stickyLoad) return;
    stickyLoad = false;
    clearInterval(tipTimer);
    clearTimeout(safetyTimer);
    el.removeAttribute("data-active");
    el.setAttribute("aria-hidden", "true");
  }

  window.arenaLoader = { show, hide };

  const tabLabels = {
    home: ["Opening Pixel Arena…", "Loading the showcase"],
    experience: ["Opening Experience…", "Preparing stations & specs"],
    games: ["Opening Games…", "Loading covers & trailers"],
    book: ["Opening Book Station…", "Checking live slots in IST"],
    member: ["Opening Your Account…", "Syncing pass & Arena Tokens"],
    visit: ["Opening Visit…", "Loading location & timings"],
  };
  let tabTimer = 0;
  window.addEventListener("arena:navigate", event => {
    const sec = event.detail?.section;
    const prev = event.detail?.previousSection;
    if (!sec || !prev || sec === prev || sec === "member" || stickyLoad) return;
    const [title, sub] = tabLabels[sec] || ["Loading Pixel Arena…", "Preparing view…"];
    show(title, sub);
    clearTimeout(tabTimer);
    tabTimer = window.setTimeout(() => hide(false), 440);
  });

  document.addEventListener("click", event => {
    const googleLink = event.target.closest("a[href^=\"/api/auth/google\"]");
    if (googleLink) { show("Linking Google account…", "Opening secure sign-in"); return; }
    const navLink = event.target.closest("a[href]");
    if (!navLink || navLink.target === "_blank" || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const href = navLink.getAttribute("href") || "";
    const pageMap = {
      "/book": tabLabels.book,
      "/member": tabLabels.member,
      "/quick-book": ["Opening Quick Book…", "Checking available rigs"],
      "/policy": ["Opening Policy…", "Loading café guidelines"],
      "/pay": ["Opening Checkout…", "Preparing secure payment"],
      "/operator": ["Opening Operator Desk…", "Loading floor controls"],
    };
    const match = Object.keys(pageMap).find(p => href === p || href.startsWith(p + "?"));
    if (match && location.pathname !== match) {
      show(pageMap[match][0], pageMap[match][1]);
      clearTimeout(tabTimer);
      tabTimer = window.setTimeout(hide, 4000);
    }
  });
})();
