import { Document, NodeIO } from "@gltf-transform/core";

const doc = new Document();
const buffer = doc.createBuffer();

const positions = doc.createAccessor()
    .setType("VEC3")
    .setArray(new Float32Array([
        -1,0,0,
         1,0,0,
         0,2,0
    ]))
    .setBuffer(buffer);

const material = doc.createMaterial("Blue")
    .setBaseColorFactor([0.2,0.4,0.8,1])
    .setDoubleSided(true);

const primitive = doc.createPrimitive()
    .setAttribute("POSITION",positions)
    .setMaterial(material);

const mesh = doc.createMesh("IntegrationTriangle")
    .addPrimitive(primitive);

const node = doc.createNode("Triangle")
    .setMesh(mesh);

doc.createScene("Test").addChild(node);

await new NodeIO().write(
    "/opt/proforge/storage/asset-test.glb",doc
);

console.log("REAL GLB CREATED");
