const container = document.getElementById('canvas-container');
const statusText = document.getElementById('status-text');
const statusDot = document.getElementById('status-dot');
const btnResetCam = document.getElementById('btn-reset-cam');
const pathMessage = document.getElementById('path-message');
const pathCount = document.getElementById('path-count');
const backLink = document.getElementById('viewer-back');
if (backLink && window.opener && !window.opener.closed) {
    backLink.textContent = 'Close viewer';
    backLink.addEventListener('click', event => {
        window.close();
        if (window.closed) event.preventDefault();
    });
}

// Setup Scene — Sky Wash pastel background
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xdceeff);

// Setup Camera
const camera = new THREE.PerspectiveCamera(55, container.clientWidth / container.clientHeight, 0.01, 100);
const DEFAULT_CAM_POS = new THREE.Vector3(0, 1.6, 2.2);
camera.position.copy(DEFAULT_CAM_POS);

// Setup Renderer
let renderer = null;
let controls = null;
try {
    renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setSize(container.clientWidth, container.clientHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    container.appendChild(renderer.domElement);
    renderer.domElement.style.touchAction = 'none';

    // Setup Controls
    controls = new THREE.OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.target.set(0, 0, 0);
} catch (e) {
    renderer = null;
    controls = null;
    console.warn('3D Viewer: WebGL unavailable', e);
    if (statusText) statusText.textContent = '3D Viewer: WebGL unavailable';
}
let following = true;
let drawing = false;
let pointer = null;
let draft = [];
let savingPath = false;
const drawButton = document.getElementById('btn-draw');
const useButton = document.getElementById('btn-use-path');
const cancelButton = document.getElementById('btn-cancel-path');
const followButton = document.getElementById('btn-follow');
const waypointInput = document.getElementById('waypoint-input');
if (!controls) {
    for (const button of [drawButton, useButton, cancelButton, followButton, btnResetCam,
                          document.getElementById('add-waypoint')]) {
        if (button) button.disabled = true;
    }
}
followButton.addEventListener('click', () => {
    following = !following;
    followButton.setAttribute('aria-pressed', String(following));
    followButton.textContent = `Follow head: ${following ? 'on' : 'off'}`;
});

if (btnResetCam) {
    btnResetCam.addEventListener('click', () => {
        camera.position.copy(DEFAULT_CAM_POS);
        if (controls) controls.target.set(0, 0, 0);
        requestRender();
    });
}

// Lighting for soft pastel aesthetic
const ambientLight = new THREE.AmbientLight(0xffffff, 1.2);
scene.add(ambientLight);

const dirLight = new THREE.DirectionalLight(0xffffff, 0.8);
dirLight.position.set(5, 12, 6);
dirLight.castShadow = true;
scene.add(dirLight);

// Ground Plane — Crisp cartoon grid on paper white ground
const gridHelper = new THREE.GridHelper(100, 200, 0x000000, 0xc0d8f0);
gridHelper.position.y = 0;
scene.add(gridHelper);

const groundGeo = new THREE.PlaneGeometry(100, 100);
const groundMat = new THREE.MeshBasicMaterial({ color: 0xf5f9ff });
const groundMesh = new THREE.Mesh(groundGeo, groundMat);
groundMesh.rotation.x = -Math.PI / 2;
groundMesh.position.y = -0.001;
scene.add(groundMesh);

// Setup Paths
const targetMaterial = new THREE.LineBasicMaterial({ color: 0xffd731, linewidth: 3, depthTest: false });
const targetLine = new THREE.Line(new THREE.BufferGeometry(), targetMaterial);
targetLine.renderOrder = 1;
targetLine.frustumCulled = false;
scene.add(targetLine);

const actualMaterial = new THREE.LineBasicMaterial({ color: 0xfb4903, linewidth: 2, depthTest: false });
const actualLine = new THREE.Line(new THREE.BufferGeometry(), actualMaterial);
actualLine.renderOrder = 2;
actualLine.frustumCulled = false;
scene.add(actualLine);

const draftLine = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({color: 0x55db9c, depthTest: false}));
scene.add(draftLine);
const previewLine = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({color: 0x5c4ade, depthTest: false}));
scene.add(previewLine);
const raycaster = new THREE.Raycaster();
const groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
function updateDraft(message = '') {
    pathMessage.textContent = message;
    const count = `${draft.length} ${draft.length === 1 ? 'point' : 'points'}`;
    if (pathCount.textContent !== count) pathCount.textContent = count;
    updatePath(draftLine, draft);
}

function setDrawing(value) {
    if (!controls || savingPath) return;
    drawing = value;
    controls.enabled = !value;
    drawButton.setAttribute('aria-pressed', String(value));
    drawButton.textContent = value ? 'Drawing on ground' : 'Draw path';
    useButton.hidden = !value;
    cancelButton.hidden = !value;
    waypointInput.hidden = !value;
    pathCount.hidden = !value;
    if (!value) { pointer = null; draft = []; }
    updateDraft();
}
drawButton.addEventListener('click', () => setDrawing(!drawing));
cancelButton.addEventListener('click', () => { setDrawing(false); drawButton.focus(); });
waypointInput.addEventListener('submit', event => {
    event.preventDefault();
    if (savingPath) return;
    const x = document.getElementById('waypoint-x').valueAsNumber;
    const y = document.getElementById('waypoint-y').valueAsNumber;
    if (!Number.isFinite(x) || !Number.isFinite(y) || Math.abs(x) > 100 || Math.abs(y) > 100) {
        pathMessage.textContent = 'Enter X and Y coordinates between −100 and 100 m.';
        return;
    }
    if (draft.length >= 5000) {
        pathMessage.textContent = 'The draft already has 5,000 points.';
        return;
    }
    draft.push([x, y]);
    updateDraft();
});
useButton.addEventListener('click', async () => {
    if (savingPath) return;
    if (draft.length < 2) { pathMessage.textContent = 'Add at least two points.'; return; }
    savingPath = true;
    useButton.disabled = true;
    pathMessage.textContent = 'Saving path…';
    try {
        const response = await fetch('/api/set_path', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({path: draft}), signal: AbortSignal.timeout(5000)});
        const result = await response.json();
        if (!response.ok || !result.success) throw new Error(result.error || 'Path rejected');
        savingPath = false;
        setDrawing(false);
        drawButton.focus();
        pathMessage.textContent = 'Path saved.';
        refreshPoll();
    } catch (error) {
        pathMessage.textContent = error.name === 'TimeoutError' ? 'Save unconfirmed. Check the dashboard before retrying.' : error.message;
    } finally {
        savingPath = false;
        useButton.disabled = false;
    }
});
function addDraftPoint(event) {
    if (!renderer || savingPath) return;
    const rect = renderer.domElement.getBoundingClientRect();
    const coord = new THREE.Vector2(2 * (event.clientX - rect.left) / rect.width - 1, 1 - 2 * (event.clientY - rect.top) / rect.height);
    raycaster.setFromCamera(coord, camera);
    const point = new THREE.Vector3();
    if (!raycaster.ray.intersectPlane(groundPlane, point) || Math.abs(point.x) > 100 || Math.abs(point.z) > 100) return;
    const next = [point.x, -point.z];
    const last = draft[draft.length - 1];
    if (!last || Math.hypot(next[0] - last[0], next[1] - last[1]) >= 0.05) {
        if (draft.length < 5000) draft.push(next);
        updateDraft();
    }
}
if (renderer) {
    const canvas = renderer.domElement;
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label', '3D snake view');
    canvas.setAttribute('aria-describedby', 'camera-help');
    canvas.addEventListener('keydown', event => {
        const {key, shiftKey} = event;
        if (drawing || !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '=', '-', 'Home'].includes(key)) return;
        event.preventDefault();
        if (key === 'Home') { btnResetCam.click(); return; }
        const offset = camera.position.clone().sub(controls.target);
        if (shiftKey && (key === 'ArrowUp' || key === 'ArrowDown')) {
            const pan = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion)
                .multiplyScalar(key === 'ArrowUp' ? 0.05 : -0.05);
            camera.position.add(pan);
            controls.target.add(pan);
        } else {
            const orbit = new THREE.Spherical().setFromVector3(offset);
            if (key === 'ArrowLeft') orbit.theta -= 0.08;
            if (key === 'ArrowRight') orbit.theta += 0.08;
            if (key === 'ArrowUp') orbit.phi -= 0.08;
            if (key === 'ArrowDown') orbit.phi += 0.08;
            if (['+', '=', '-'].includes(key)) orbit.radius = THREE.MathUtils.clamp(orbit.radius * (key === '-' ? 1.1 : 0.9), 0.25, 50);
            camera.position.copy(offset.setFromSpherical(orbit.makeSafe()).add(controls.target));
        }
        requestRender();
    });
    canvas.addEventListener('pointerdown', event => {
        if (!drawing || savingPath || pointer !== null || event.button !== 0) return;
        draft = []; updateDraft(); pointer = event.pointerId;
        renderer.domElement.setPointerCapture(pointer);
        addDraftPoint(event);
    });
    renderer.domElement.addEventListener('pointermove', event => { if (drawing && event.pointerId === pointer) addDraftPoint(event); });
    renderer.domElement.addEventListener('pointerup', event => { if (event.pointerId === pointer) { addDraftPoint(event); pointer = null; } });
    canvas.addEventListener('pointercancel', event => {
        if (event.pointerId !== pointer) return;
        pointer = null;
        draft = [];
        updateDraft();
    });
    canvas.addEventListener('lostpointercapture', event => { if (event.pointerId === pointer) pointer = null; });
}
window.addEventListener('blur', () => { pointer = null; });
window.addEventListener('message', event => {
    if (event.origin !== location.origin || event.source !== window.parent) return;
    if (event.data?.type === 'reset-view') {
        setDrawing(false); updatePath(previewLine, []); camera.position.copy(DEFAULT_CAM_POS); if (controls) controls.target.set(0, 0, 0); firstFrame = true; requestRender();
    } else if (event.data?.type === 'preview-path' && Array.isArray(event.data.path) && event.data.path.length <= 5000 &&
        event.data.path.every(p => Array.isArray(p) && p.length === 2 && p.every(v => Number.isFinite(v) && Math.abs(v) <= 100))) {
        updatePath(previewLine, event.data.path);
    }
});

function updatePath(line, path) {
    const count = path?.length >= 2 ? path.length : 0;
    let positions = line.geometry.getAttribute('position');
    if (!positions && count === 0) return;
    if (!positions || positions.count !== count) {
        line.geometry.dispose();
        line.geometry = new THREE.BufferGeometry();
        positions = new THREE.BufferAttribute(new Float32Array(count * 3), 3);
        line.geometry.setAttribute('position', positions);
        line.frustumCulled = false;
    } else if ((count === 0 || path.every(([x, y], i) =>
        positions.getX(i) === Math.fround(x) && positions.getZ(i) === Math.fround(-y)))) return;
    for (let i = 0; i < count; i++) positions.setXYZ(i, path[i][0], 0.015, -path[i][1]);
    positions.needsUpdate = true;
    requestRender();
}

// Snake Segments Array
const segments = [];
let previousHeadPos = new THREE.Vector3(0, 0, 0);
let firstFrame = true;

// Slush Inflatable Ribbon styling for snake segment meshes
function createSegmentMesh(isHead) {
    // Rounded box geometry roughly 40x40x80 mm
    const geometry = new THREE.BoxGeometry(0.045, 0.045, 0.085);

    // Slush Electric Blue (#4da2ff) body, Ember (#fb4903) head
    const material = new THREE.MeshStandardMaterial({
        color: isHead ? 0xfb4903 : 0x4da2ff,
        roughness: 0.35,
        metalness: 0.05
    });
    const mesh = new THREE.Mesh(geometry, material);
    mesh.castShadow = true;
    mesh.receiveShadow = true;

    // Black outline effect around each segment
    const wireGeo = new THREE.EdgesGeometry(geometry);
    const wireMat = new THREE.LineBasicMaterial({ color: 0x000000, linewidth: 2 });
    const wireMesh = new THREE.LineSegments(wireGeo, wireMat);
    mesh.add(wireMesh);

    return mesh;
}

async function poll3DStatus() {
    if (!controls) return;
    try {
        const res = await fetch('/api/3d_status', {signal: AbortSignal.timeout(1500)});
        if (!res.ok) throw Error('Stream request failed');
        const data = await res.json();

        if (data.segments && data.segments.length > 0) {
            setStreamStatus('Live 3D stream (PyBullet)', true);
            requestRender();

            while (segments.length < data.segments.length) {
                const isHead = segments.length === 0;
                const mesh = createSegmentMesh(isHead);
                scene.add(mesh);
                segments.push(mesh);
            }

            for (let i = 0; i < data.segments.length; i++) {
                const sData = data.segments[i];
                segments[i].visible = true;
                segments[i].position.set(sData.pos[0], sData.pos[2], -sData.pos[1]);
                segments[i].quaternion.set(sData.quat[0], sData.quat[2], -sData.quat[1], sData.quat[3]);
            }

            if (segments.length > 0 && following && !drawing) {
                const headPos = segments[0].position;

                if (!firstFrame) {
                    const delta = new THREE.Vector3().subVectors(headPos, previousHeadPos);
                    camera.position.add(delta);
                } else {
                    firstFrame = false;
                }

                controls.target.copy(headPos);
                previousHeadPos.copy(headPos);

            }

        } else {
            setStreamStatus('Connect the engine in Gen 2.1 to see live motion.');
            if (segments.some(mesh => mesh.visible)) {
                segments.forEach(mesh => { mesh.visible = false; });
                requestRender();
            }
        }
        updatePath(targetLine, data.target_path);
        updatePath(actualLine, data.actual_path);
        return Boolean(data.segments?.length);
    } catch (_) {
        setStreamStatus('3D stream disconnected. Retrying…');
        return false;
    }
}

function setStreamStatus(message, live = false) {
    if (statusText.textContent !== message) statusText.textContent = message;
    statusDot.classList.toggle('active', live);
}

// Poll active streams at their original cadence and idle viewers only when visible.
let pollTimer = 0, polling = false;
async function refreshPoll() {
    clearTimeout(pollTimer);
    if (polling || document.hidden || !controls) return;
    polling = true;
    const live = await poll3DStatus();
    polling = false;
    if (!document.hidden) pollTimer = setTimeout(refreshPoll, live ? 50 : 750);
}
document.addEventListener('visibilitychange', () => {
    refreshPoll();
    if (!document.hidden) requestRender();
});
refreshPoll();

// OrbitControls keeps requesting frames while damping changes the camera.
let renderFrame = 0;
function requestRender() {
    if (renderFrame || !renderer || document.hidden) return;
    renderFrame = requestAnimationFrame(() => {
        renderFrame = 0;
        controls.update();
        renderer.render(scene, camera);
    });
}
controls?.addEventListener('change', requestRender);
requestRender();

new ResizeObserver(() => {
    if (!renderer || !container.clientWidth || !container.clientHeight) return;
    camera.aspect = container.clientWidth / container.clientHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(container.clientWidth, container.clientHeight);
    requestRender();
}).observe(container);
