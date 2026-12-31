'use strict';

// Builds the Gen 3 robot from gen3-cad.json for Three.js: one group per link, placed at its centre of mass.
(() => {
  function build(T, model, renderer) {
    // Repeated parts are stored once in model.shapes; a copy carries a 3x4 [R|t] matrix.
    const geometries = model.shapes.map(shape => {
      const geometry = new T.BufferGeometry();
      geometry.setAttribute('position', new T.Float32BufferAttribute(shape.vertices, 3));
      geometry.setIndex(shape.faces); geometry.computeVertexNormals();
      return geometry;
    });
    const metal = window.SurgeSnakeMetal.create(T, renderer);
    const bodies = model.bodies.map((link, i) => {
      const body = new T.Group();
      for (const part of model.meshes) {
        if (part.body !== i) continue;
        const mesh = new T.Mesh(geometries[part.shape], metal.materialFor(part.name));
        if (part.matrix) mesh.applyMatrix4(new T.Matrix4().set(...part.matrix, 0, 0, 0, 1));
        mesh.castShadow = true; mesh.receiveShadow = true;
        body.add(mesh);
      }
      body.userData.neutralPosition = link.origin.map((v, axis) => v + link.center[axis] + (axis === 2 ? .06 : 0));
      return body;
    });
    return {bodies, geometries, metal};
  }

  window.SurgeRobotModel = {build};
})();
