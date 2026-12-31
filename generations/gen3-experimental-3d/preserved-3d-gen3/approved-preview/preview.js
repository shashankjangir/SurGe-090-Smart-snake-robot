'use strict';

const stage = document.querySelector('#stage');
const sceneLayer = document.querySelector('#scene');
const blackout = document.querySelector('.blackout');
const image = document.querySelector('#dashboard-image');
const platformStatus = document.querySelector('#preview-status');
const transitionStatus = document.querySelector('#stage-status');
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
const demos = {
  gen21: {name: 'Gen 2.1', accent: 0xffad55, shell: 0xb86f31},
  gen3: {name: 'Gen 3', accent: 0x61e9ff, shell: 0x1785a4},
};
const screenshots = Object.fromEntries(Object.keys(demos).map(id => {
  const screenshot = new Image();
  screenshot.src = `assets/${id}.png`;
  return [id, screenshot];
}));

const phase = (time, start, finish) => Math.max(0, Math.min(1, (time - start) / (finish - start)));
const smooth = p => p * p * (3 - 2 * p);
const strikeStart = 1350;
const strikeEnd = 1580;
const revealTime = 1600;
const finishTime = 1830;
const setOpacity = (element, value) => { element.style.opacity = value; };
let renderer;
let frame;

function showDashboard(id) {
  image.src = screenshots[id].src;
  image.alt = `${demos[id].name} dashboard screenshot`;
  platformStatus.textContent = `Showing ${demos[id].name}`;
}

function glowTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 64;
  const ctx = canvas.getContext('2d');
  const glow = ctx.createRadialGradient(32, 32, 0, 32, 32, 31);
  glow.addColorStop(0, 'rgba(255,255,255,1)');
  glow.addColorStop(.16, 'rgba(255,255,255,.85)');
  glow.addColorStop(.45, 'rgba(255,255,255,.2)');
  glow.addColorStop(1, 'rgba(255,255,255,0)');
  ctx.fillStyle = glow;
  ctx.fillRect(0, 0, 64, 64);
  return new THREE.CanvasTexture(canvas);
}

function createScene() {
  const T = window.THREE;
  const world = new T.Scene();
  const camera = new T.PerspectiveCamera(33, 1, .04, 80);
  const engine = new T.WebGLRenderer({alpha: true, antialias: true});
  engine.setClearColor(0x000000, 0);
  engine.outputEncoding = T.sRGBEncoding;
  engine.toneMapping = T.ACESFilmicToneMapping;
  engine.toneMappingExposure = .95;
  camera.position.set(0, 0, 7);
  sceneLayer.append(engine.domElement);

  world.add(new T.HemisphereLight(0xd8f1ff, 0x394354, .78));
  function studioLight(color, intensity, position) {
    const light = new T.DirectionalLight(color, intensity);
    light.position.set(...position);
    world.add(light);
    return light;
  }
  studioLight(0xf4f9ff, 2.1, [-3, 5, 6]);
  studioLight(0xa2bddf, .65, [5, -2, 4]);
  const rim = studioLight(0x61e9ff, 2.1, [1, 2, -5]);

  const {shapes, parts, bodyDistances} = window.SurgePreviewModel;
  const geometry = Object.fromEntries(Object.entries(shapes).map(([id, shape]) => {
    const mesh = new T.BufferGeometry();
    mesh.setAttribute('position', new T.Float32BufferAttribute(shape.vertices, 3));
    mesh.setIndex(shape.faces);
    mesh.computeVertexNormals();
    return [id, mesh];
  }));
  const shell = new T.MeshStandardMaterial({roughness: .38, metalness: .36, side: T.DoubleSide});
  const metal = new T.MeshStandardMaterial({color: new T.Color(0x899bae).convertSRGBToLinear(), roughness: .45, metalness: .50, side: T.DoubleSide});
  const partMaterials = new Map([['#169fc2', shell], ['#adb8c5', metal]]);
  const body = bodyDistances.map(() => {
    const link = new T.Group();
    const cad = new T.Group();
    cad.rotation.x = -Math.PI / 2;
    cad.scale.setScalar(1 / .057);
    link.add(cad);
    world.add(link);
    return {link, cad};
  });
  for (const part of parts) {
    if (!partMaterials.has(part.color)) partMaterials.set(part.color, new T.MeshStandardMaterial({
      color: new T.Color(part.color).convertSRGBToLinear(), roughness: .55, side: T.DoubleSide,
    }));
    const mesh = new T.Mesh(geometry[part.shape], partMaterials.get(part.color));
    if (part.matrix) mesh.applyMatrix4(new T.Matrix4().set(...part.matrix, 0, 0, 0, 1));
    body[part.body].cad.add(mesh);
  }

  const glow = glowTexture();
  const graphite = new T.MeshStandardMaterial({color: new T.Color(0x25313d).convertSRGBToLinear(), roughness: .52, metalness: .24});
  const steel = new T.MeshStandardMaterial({color: new T.Color(0x8196a5).convertSRGBToLinear(), roughness: .28, metalness: .67});
  const opticalGlass = new T.MeshPhysicalMaterial({color: new T.Color(0x112b40).convertSRGBToLinear(), roughness: .12, clearcoat: 1,
    clearcoatRoughness: .10, reflectivity: .85});
  const lampMaterial = new T.MeshStandardMaterial({roughness: .25, emissiveIntensity: .55});
  const lampGlow = new T.SpriteMaterial({map: glow, transparent: true, depthWrite: false, opacity: .30,
    blending: T.AdditiveBlending, toneMapped: false});
  function facePart(topRadius, rearRadius, depth, material, x, y = 0, z = 0, detail = 36) {
    const part = new T.Mesh(new T.CylinderGeometry(topRadius, rearRadius, depth, detail), material);
    part.rotation.z = -Math.PI / 2;
    part.position.set(x, y, z);
    body[0].cad.add(part);
  }
  // The faceplate and sensor are preview parts seated inside the CAD head's front rim.
  facePart(.0178, .0193, .003, graphite, .0250);
  facePart(.0070, .0080, .0029, steel, .02725, 0, .0032);
  facePart(.00585, .00595, .0011, graphite, .02835, 0, .0032);
  const optic = new T.Mesh(new T.SphereGeometry(.0055, 28, 16), opticalGlass);
  optic.scale.x = .22;
  optic.position.set(.0283, 0, .0032);
  body[0].cad.add(optic);
  for (const y of [-.0105, .0105]) {
    for (const z of [-.0105, .0105]) {
      facePart(.00115, .00125, .00048, steel, .0268, y, z, 12);
      facePart(.00047, .00047, .00015, graphite, .02708, y, z, 6);
    }
    facePart(.00205, .0022, .001, steel, .02705, y, -.0038);
    facePart(.00128, .0014, .00055, lampMaterial, .02760, y, -.0038, 24);
    const shine = new T.Sprite(lampGlow);
    shine.position.set(.0281, y, -.0038);
    shine.scale.setScalar(.007);
    body[0].cad.add(shine);
  }

  const centerline = new T.CatmullRomCurve3([
    [-9, -2.2, -35], [-8.0, -2.05, -24], [-6.4, -1.95, -16], [-3.7, -1.82, -9],
    [.4, -1.65, -5.2], [2.2, -1.35, -2.0], [1.7, -.57, .04], [.44, .34, 1.35],
    [0, .09, 2.4], [0, 0, 7.6],
  ].map(point => new T.Vector3(...point)));
  const samplesPerSpan = 100;
  centerline.arcLengthDivisions = 9 * samplesPerSpan;
  const lengths = centerline.getLengths();
  const trailLength = lengths.at(-1);
  const distanceAt = index => lengths[index * samplesPerSpan];
  const entryDistance = Math.max(bodyDistances.at(-1) + .15, distanceAt(1));
  const forward = new T.Vector3();
  const up = new T.Vector3(0, 1, 0);
  const right = new T.Vector3();
  const localUp = new T.Vector3();
  const basis = new T.Matrix4();

  const motes = Array.from({length: 46}, (_, i) => {
    const material = new T.SpriteMaterial({map: glow, transparent: true, depthWrite: false,
      blending: T.AdditiveBlending, toneMapped: false});
    const mote = new T.Sprite(material);
    mote.scale.setScalar(.045 + (i % 7) * .025);
    world.add(mote);
    return mote;
  });

  return {
    start(destination) {
      const palette = demos[destination];
      shell.color.setHex(palette.shell).convertSRGBToLinear();
      rim.color.setHex(palette.accent).convertSRGBToLinear();
      lampGlow.color.setHex(palette.accent);
      lampMaterial.color.setHex(palette.accent).convertSRGBToLinear();
      lampMaterial.emissive.setHex(palette.accent).convertSRGBToLinear();
      motes.forEach(mote => mote.material.color.setHex(palette.accent));
    },
    draw(time) {
      const width = stage.clientWidth;
      const height = stage.clientHeight;
      if (camera.aspect !== width / height || this.width !== width || this.height !== height) {
        this.width = width;
        this.height = height;
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        engine.setPixelRatio(Math.min(devicePixelRatio, 1.5));
        engine.setSize(width, height, false);
      }
      const travel = smooth(phase(time, 30, 1120));
      const aim = smooth(phase(time, 1050, strikeStart));
      const charge = phase(time, strikeStart, strikeEnd);
      const headDistance = T.MathUtils.lerp(entryDistance, distanceAt(7), travel) +
        (distanceAt(8) - distanceAt(7)) * aim + (trailLength - distanceAt(8)) * charge ** 3;
      body.forEach(({link}, index) => {
        const positionOnTrail = (headDistance - bodyDistances[index]) / trailLength;
        centerline.getPointAt(positionOnTrail, link.position);
        centerline.getTangentAt(positionOnTrail, forward);
        right.crossVectors(forward, up).normalize();
        localUp.crossVectors(right, forward);
        link.quaternion.setFromRotationMatrix(basis.makeBasis(forward, localUp, right));
      });
      motes.forEach((mote, i) => {
        const radius = 1.0 + (i * .283 % 4.8);
        const angle = i * 2.39996 + time * .00010;
        const drift = radius * (1 + charge * .52);
        mote.position.set(Math.cos(angle) * drift, Math.sin(angle) * drift * .62 + time * .00022, -1 - (i % 8) * .55 + charge);
        mote.material.opacity = (.2 + i % 5 * .10) * (.82 + .18 * Math.sin(i + time * .004));
      });
      engine.render(world, camera);
    },
  };
}

function play(destination, opener) {
  if (stage.open) return;
  showDashboard(destination === 'gen3' ? 'gen21' : 'gen3');
  const slowed = document.querySelector('#slow').checked;
  let use3D = !reduceMotion.matches;
  if (use3D) {
    try {
      renderer ??= createScene();
      renderer.start(destination);
    } catch (error) {
      console.info('The 3D preview could not start.', error);
      use3D = false;
    }
  }
  stage.dataset.destination = destination;
  stage.dataset.mode = use3D ? '3d' : reduceMotion.matches ? 'reduced-motion' : 'crossfade';
  transitionStatus.textContent = `Switching to ${demos[destination].name}`;
  setOpacity(transitionStatus, 1);
  stage.style.opacity = 0;
  setOpacity(sceneLayer, use3D ? 1 : 0);
  setOpacity(blackout, use3D ? 0 : 1);
  stage.showModal();

  const reveal = use3D ? revealTime : 175;
  const finish = use3D ? finishTime : 350;
  let start;
  let swapped = false;
  const onFrame = now => {
    start ??= now;
    const time = (now - start) * (slowed ? .5 : 1);
    if (time >= reveal && !swapped) {
      swapped = true;
      showDashboard(destination);
    }
    if (use3D && time < reveal) renderer.draw(time);
    if (use3D) {
      setOpacity(blackout, smooth(phase(time, 1545, reveal - 2)));
      setOpacity(transitionStatus, 1 - smooth(phase(time, 1480, reveal)));
    }
    stage.style.opacity = time < reveal ? smooth(phase(time, 0, use3D ? 95 : reveal))
      : 1 - smooth(phase(time, reveal, finish));
    if (time < finish) frame = requestAnimationFrame(onFrame);
    else stage.close();
  };

  const adjustMotion = () => { if (reduceMotion.matches) { showDashboard(destination); stage.close(); } };
  reduceMotion.addEventListener('change', adjustMotion);
  stage.addEventListener('close', () => {
    cancelAnimationFrame(frame);
    reduceMotion.removeEventListener('change', adjustMotion);
    if (!use3D && !reduceMotion.matches) platformStatus.textContent += ' · WebGL unavailable';
    opener.focus({preventScroll: true});
  }, {once: true});
  frame = requestAnimationFrame(onFrame);
}

for (const button of document.querySelectorAll('[data-destination]')) {
  button.addEventListener('click', () => play(button.dataset.destination, button));
}
