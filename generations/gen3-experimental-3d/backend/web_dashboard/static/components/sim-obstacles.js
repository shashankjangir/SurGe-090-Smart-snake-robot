'use strict';

// Builds the obstacles of one environment for the Three.js viewport. Z is up, units are metres.
(() => {
  const COLORS = {mat: 0x7c8ea3, ramp: 0xb8a184, step: 0xb8a184, platform: 0xb8a184, wall: 0x94a3b8, peg: 0xfb4903,
    pipe: 0x38bdf8, pole: 0xfb4903, roof: 0x94a3b8, rubble: 0xa3907c, table: 0x9a6b3f, furniture: 0x9a6b3f, obstacle: 0xe0a458};
  const SEE_THROUGH = new Set(['pipe', 'roof', 'table']);

  function build(T, scene) {
    const group = new T.Group(), used = [], materials = new Map();
    const material = kind => {
      if (!materials.has(kind)) {
        const clear = SEE_THROUGH.has(kind);
        materials.set(kind, new T.MeshStandardMaterial({color: COLORS[kind] || COLORS.obstacle, roughness: .8,
          metalness: .05, transparent: clear, opacity: clear ? .35 : 1, depthWrite: !clear}));
      }
      return materials.get(kind);
    };
    const add = (geometry, item, kind = item.kind) => {
      const mesh = new T.Mesh(geometry, material(kind));
      mesh.position.set(...item.pos);
      if (item.quat) mesh.quaternion.set(item.quat[1], item.quat[2], item.quat[3], item.quat[0]);
      mesh.castShadow = mesh.receiveShadow = true;
      used.push(geometry); group.add(mesh);
      return mesh;
    };
    for (const box of scene.boxes) {
      const [x, y, z] = box.half.map(v => v * 2);
      const mesh = add(new T.BoxGeometry(x, y, z), box);
      // Mats show their grip: darker means more friction.
      if (box.kind === 'mat' && box.friction != null) {
        mesh.material = new T.MeshStandardMaterial({color: new T.Color().setHSL(.58, .18, .78 - .5 * Math.min(1, box.friction)), roughness: .9});
        used.push(mesh.material);
      }
    }
    for (const item of scene.cylinders) {
      const geometry = new T.CylinderGeometry(item.radius, item.radius, item.half * 2, 24);
      geometry.rotateX(Math.PI / 2);
      add(geometry, item);
    }
    if (scene.heights) {
      const {size, cells, values} = scene.heights;
      const geometry = new T.PlaneGeometry(size - size / cells, size - size / cells, cells - 1, cells - 1);
      const points = geometry.attributes.position;
      // PlaneGeometry runs top to bottom; the height grid runs from -Y to +Y.
      for (let row = 0; row < cells; row++) for (let column = 0; column < cells; column++) {
        points.setZ((cells - 1 - row) * cells + column, values[row * cells + column] + .001);
      }
      geometry.computeVertexNormals();
      // Flat shading makes low ridges readable from above.
      const ground = add(geometry, {pos: [0, 0, 0]}, 'rubble');
      ground.material = new T.MeshStandardMaterial({color: 0x6f5f4e, roughness: .95, flatShading: true});
      used.push(ground.material);
    }
    const goal = add(new T.RingGeometry(.11, .15, 40), {pos: [scene.goal[0], scene.goal[1], (scene.spawn_z || 0) + .075]}, 'goal');
    goal.material = new T.MeshBasicMaterial({color: 0xfacc15, side: T.DoubleSide, depthTest: false, transparent: true, opacity: .9});
    goal.castShadow = false;
    used.push(goal.material);
    return {group, dispose() { for (const item of [...used, ...materials.values()]) item.dispose(); }};
  }

  window.SurgeObstacles = {build};
})();
