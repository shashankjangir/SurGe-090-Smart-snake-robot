'use strict';

// Metal finish of the simulated snake, matching the snake in the owner's portfolio site.
// Polished metal shows only what it reflects, so the finish brings its own photo studio. The floor keeps its own light.
(() => {
  const LOOKS = {
    shell: {color: '#c4c9d0', metalness: 1, roughness: .22, bend: true},   // printed segments
    case: {color: '#25282d', metalness: .75, roughness: .42, bend: true},  // motor cases
    steel: {color: '#eceef1', metalness: 1, roughness: .16, bend: true},   // motor horns
    board: {color: '#1d3a30', metalness: .1, roughness: .6},               // servo driver
    pcb: {color: '#14171b', metalness: .15, roughness: .5}                 // camera and distance sensors
  };

  function lookOf(name) {
    if (/_horn_/.test(name)) return 'steel';
    if (/_case_/.test(name)) return 'case';
    if (/^controller_board/.test(name)) return 'board';
    if (/^(camera|distance)_/.test(name)) return 'pcb';
    return 'shell';
  }

  // Bright softboxes in a grey room. Positions are written with Y up, then turned to the scene's Z up.
  function studio(T, renderer) {
    const room = new T.Scene(), used = [];
    const add = (geometry, level, [x, y, z]) => {
      const material = new T.MeshBasicMaterial({color: new T.Color().setScalar(level), side: T.DoubleSide});
      const mesh = new T.Mesh(geometry, material);
      mesh.up.set(0, 0, 1);
      mesh.position.set(x, -z, y); mesh.lookAt(0, 0, 0);
      room.add(mesh); used.push(geometry, material);
    };
    add(new T.SphereGeometry(20, 32, 16), .32, [0, 0, 0]);
    add(new T.PlaneGeometry(14, 5), 7, [0, 9, 4]);
    add(new T.PlaneGeometry(12, 3), 5, [-10, 2, 3]);
    add(new T.PlaneGeometry(12, 1.4), 6, [10, 3, 2]);
    add(new T.PlaneGeometry(16, 2.5), .02, [0, 1, 11]);
    add(new T.PlaneGeometry(20, 8), .05, [0, -9, 0]);
    const generator = new T.PMREMGenerator(renderer);
    const target = generator.fromScene(room, .015);
    generator.dispose();
    used.forEach(item => item.dispose());
    return target;
  }

  // A perfectly flat face mirrors one spot of the room and would flip between light and dark, so bend it a little.
  function bendReflections(material) {
    material.onBeforeCompile = shader => {
      shader.fragmentShader = shader.fragmentShader.replace('#include <normal_fragment_maps>',
        '#include <normal_fragment_maps>\nnormal = normalize(normal + vec3(-vViewPosition.xy * 0.55, 0.0));');
    };
    material.customProgramCacheKey = () => 'snake-metal-bend';
  }

  function create(T, renderer) {
    const target = studio(T, renderer), made = new Map();
    return {
      materialFor(name) {
        const look = lookOf(name);
        if (!made.has(look)) {
          const {color, metalness, roughness, bend} = LOOKS[look];
          const material = new T.MeshStandardMaterial({color: new T.Color(color).convertSRGBToLinear(), metalness, roughness,
            envMap: target.texture, side: T.DoubleSide});
          if (bend) bendReflections(material);
          made.set(look, material);
        }
        return made.get(look);
      },
      dispose() { made.forEach(material => material.dispose()); target.dispose(); }
    };
  }

  window.SurgeSnakeMetal = {create, lookOf, LOOKS};
})();
