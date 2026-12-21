import assert from "node:assert/strict";

import {
    NullEngine,
    Scene,
    MeshBuilder,
    Vector3,
    FreeCamera,
    HemisphericLight,
    StandardMaterial,
    Color3
} from "@babylonjs/core";

import { Document } from "@gltf-transform/core";
import { MeshoptEncoder } from "meshoptimizer";

const results = [];

function passed(name, details) {
    results.push({ name, status: "passed", details });
    console.log("PASS:", name, details);
}

const engine = new NullEngine({
    renderWidth: 1280,
    renderHeight: 720
});

const scene = new Scene(engine);

const camera = new FreeCamera(
    "camera",
    new Vector3(0, 5, -10),
    scene
);

camera.setTarget(Vector3.Zero());

new HemisphericLight(
    "sun",
    new Vector3(0, 1, 0),
    scene
);

const ground = MeshBuilder.CreateGround(
    "ground",
    { width: 100, height: 100 },
    scene
);

const box = MeshBuilder.CreateBox(
    "building",
    { size: 2 },
    scene
);

box.position.y = 1;

const material = new StandardMaterial("material", scene);

material.diffuseColor = new Color3(0.2, 0.5, 0.8);

box.material = material;

scene.render();

assert.equal(scene.meshes.length, 2);
assert.equal(scene.cameras.length, 1);
assert.equal(scene.lights.length, 1);
assert.ok(box.getTotalVertices() > 0);

passed("Babylon.js", {
    meshes: scene.meshes.length,
    cameras: scene.cameras.length,
    lights: scene.lights.length,
    vertices: box.getTotalVertices()
});

const document = new Document();

const buffer = document.createBuffer();

const positions = document.createAccessor()
    .setType("VEC3")
    .setArray(new Float32Array([
        0, 0, 0,
        1, 0, 0,
        0, 1, 0
    ]))
    .setBuffer(buffer);

const primitive = document.createPrimitive()
    .setAttribute("POSITION", positions);

const mesh = document.createMesh("triangle")
    .addPrimitive(primitive);

const node = document.createNode("triangle-node")
    .setMesh(mesh);

document.createScene("test-scene").addChild(node);

assert.equal(positions.getCount(), 3);

passed("glTF Transform", {
    vertices: positions.getCount(),
    meshes: document.getRoot().listMeshes().length
});

await MeshoptEncoder.ready;

const vertices = new Float32Array([
    0, 0, 0,
    1, 0, 0,
    0, 1, 0
]);

const bytes = new Uint8Array(vertices.buffer);

const compressed = MeshoptEncoder.encodeVertexBuffer(
    bytes, 3, 12
);

assert.ok(compressed.length > 0);

passed("Meshoptimizer", {
    input_bytes: bytes.length,
    encoded_bytes: compressed.length
});

scene.dispose();
engine.dispose();

console.log(JSON.stringify({
    total: results.length,
    passed: results.length,
    results
}, null, 2));

console.log("ALL ENGINE TESTS PASSED");
