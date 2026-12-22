"use strict";

const $ = id => document.getElementById(id);

const B = BABYLON;
const canvas = $("canvas");

const engine = new B.Engine(canvas, true);
let scene;
let camera;
let gizmos;
let selected = null;
let activeProject = null;
let dirty = false;

function status(text){
    $("status").textContent = text;
}

function csrfToken(){ const m=document.cookie.match(/(?:^|; )proforge_csrf=([^;]+)/); return m?decodeURIComponent(m[1]):""; }
function authHeaders(extra = {}){
    const h={...extra}; const c=csrfToken(); if(c) h["X-CSRF-Token"]=c; return h;
}

async function api(path, data){
    const response = await fetch("/api" + path,
        data === undefined ? {credentials:"same-origin", headers:authHeaders()} : {
            method:"POST",
            credentials:"same-origin",
            headers:authHeaders({"Content-Type":"application/json"}),
            body:JSON.stringify(data)
        }
    );

    if(!response.ok){
        throw new Error(await response.text());
    }

    return response.json();
}

function objects(){
    return scene.meshes.filter(
        mesh => mesh.metadata?.editable === true
    );
}

function setupScene(){
    if(scene) scene.dispose();

    scene = new B.Scene(engine);

    scene.clearColor = new B.Color4(
        0.045, 0.065, 0.10, 1
    );

    camera = new B.ArcRotateCamera(
        "EditorCamera",
        -Math.PI/2,
        Math.PI/3,
        22,
        B.Vector3.Zero(),
        scene
    );

    camera.attachControl(canvas, true);
    camera.lowerRadiusLimit = 2;
    camera.upperRadiusLimit = 250;
    camera.wheelPrecision = 25;

    new B.HemisphericLight(
        "AmbientLight",
        new B.Vector3(0,1,0),
        scene
    ).intensity = 0.8;

    new B.DirectionalLight(
        "Sun",
        new B.Vector3(-1,-2,1),
        scene
    ).intensity = 1.2;

    const lines = [];

    for(let i=-20;i<=20;i++){
        lines.push([
            new B.Vector3(i,0,-20),
            new B.Vector3(i,0,20)
        ]);

        lines.push([
            new B.Vector3(-20,0,i),
            new B.Vector3(20,0,i)
        ]);
    }

    const grid = B.MeshBuilder.CreateLineSystem(
        "EditorGrid",{lines},scene
    );

    grid.color = new B.Color3(.18,.23,.32);
    grid.isPickable = false;

    bindScene();
    select(null);
}

function bindScene(){
    gizmos = new B.GizmoManager(scene);
    gizmos.usePointerToAttachGizmos = false;
    gizmos.positionGizmoEnabled = true;

    scene.onPointerObservable.add(info => {
        if(info.type !== B.PointerEventTypes.POINTERPICK){
            return;
        }

        const mesh = info.pickInfo?.pickedMesh;

        let target = mesh;

        while(target && !target.metadata?.editable){
            target = target.parent;
        }

        if(target){
            select(target);
        }
    });
}

function createObject(kind){
    let mesh;

    const name = kind + "_" + Date.now();

    if(kind === "box"){
        mesh = B.MeshBuilder.CreateBox(
            name,{size:2},scene
        );
    }else if(kind === "sphere"){
        mesh = B.MeshBuilder.CreateSphere(
            name,{diameter:2,segments:32},scene
        );
    }else if(kind === "cylinder"){
        mesh = B.MeshBuilder.CreateCylinder(
            name,{height:2,diameter:2},scene
        );
    }else if(kind === "ground"){
        mesh = B.MeshBuilder.CreateGround(
            name,{width:20,height:20},scene
        );
    }else{
        return;
    }

    mesh.metadata = {editable:true,kind};
    mesh.position.x = kind === "ground"
        ? 0 : objects().filter(m=>m.metadata.kind!=="ground").length*2.5-2.5;

    mesh.position.y = kind === "ground" ? 0 : 1;

    const material = new B.StandardMaterial(
        name+"_material",scene
    );

    material.diffuseColor = kind === "ground"
        ? new B.Color3(.16,.19,.23)
        : new B.Color3(.3,.5,.8);
    mesh.material = material;

    dirty = true;
    select(mesh);
    status("Nesne oluşturuldu: "+name);
}

function hierarchy(){
    $("hierarchy").replaceChildren();

    objects().forEach(mesh => {
        const button = document.createElement("button");

        button.className =
            "object" + (mesh === selected ? " selected" : "");

        button.textContent = mesh.name;
        button.onclick = () => select(mesh);

        $("hierarchy").append(button);
    });
}

function select(mesh){
    selected = mesh;

    gizmos.attachToMesh(mesh);

    $("inspector").hidden = !mesh;
    $("empty").hidden = !!mesh;

    hierarchy();
    updateInspector();
}

function updateInspector(){
    if(!selected) return;

    const m = selected;

    const rotation = m.rotationQuaternion
        ? m.rotationQuaternion.toEulerAngles()
        : m.rotation;

    $("name").value = m.name;

    for(const axis of ["x","y","z"]){
        $("p"+axis).value =
            m.position[axis].toFixed(3);

        $("r"+axis).value =
            (rotation[axis]*180/Math.PI).toFixed(2);

        $("s"+axis).value =
            m.scaling[axis].toFixed(3);
    }

    $("color").value =
        (m.material?.albedoColor || m.material?.diffuseColor)?.toHexString() || "#ffffff";
}

$("apply").onclick = () => {
    if(!selected) return;

    const m = selected;

    const values = {};

    for(const prefix of ["p","r","s"]){
        for(const axis of ["x","y","z"]){
            const key = prefix+axis;
            const value = $(key).valueAsNumber;

            if(!Number.isFinite(value) ||
                (prefix==="s" && value<=0)){
                status("Geçersiz dönüşüm değeri.");
                return;
            }

            values[key] = value;
        }
    }

    m.name = $("name").value.trim().slice(0,100) || m.name;
    m.rotationQuaternion = null;

    for(const axis of ["x","y","z"]){
        m.position[axis] = values["p"+axis];
        m.rotation[axis] = values["r"+axis]*Math.PI/180;
        m.scaling[axis] = values["s"+axis];
    }

    if(m.material?.albedoColor){
        m.material.albedoColor =
            B.Color3.FromHexString($("color").value);
    }else if(m.material?.diffuseColor){
        m.material.diffuseColor =
            B.Color3.FromHexString($("color").value);
    }

    dirty = true;
    hierarchy();
    status("Nesne güncellendi.");
};

document.querySelectorAll("[data-add]").forEach(button => {
    button.onclick = () => createObject(button.dataset.add);
});

document.querySelectorAll("[data-tool]").forEach(button => {
    button.onclick = () => {
        const tool = button.dataset.tool;

        gizmos.positionGizmoEnabled = tool==="position";
        gizmos.rotationGizmoEnabled = tool==="rotation";
        gizmos.scaleGizmoEnabled = tool==="scale";

        status("Aktif araç: "+tool);
    };
});

$("delete").onclick = () => {
    if(!selected) return;

    const mesh = selected;

    select(null);
    mesh.dispose(false,true);

    dirty = true;
    hierarchy();

    status("Nesne silindi.");
};

scene = null;
setupScene();

canvas.addEventListener("pointerup",()=>{
    if(selected){
        dirty = true;
        updateInspector();
    }
});


async function fetchAssetBlobUrl(projectId, assetId){
    const url = "/api/projects/"+projectId+"/assets/"+assetId+"/file";
    const response = await fetch(url, {headers: authHeaders()});
    if(!response.ok){
        throw new Error(await response.text());
    }
    const blob = await response.blob();
    return URL.createObjectURL(blob);
}

async function importAsset(assetId, projectId){
    const blobUrl = await fetchAssetBlobUrl(projectId, assetId);
    let result;
    try{
        result = await B.SceneLoader.ImportMeshAsync(
            "", "", blobUrl, scene, undefined, ".glb"
        );
    }finally{
        URL.revokeObjectURL(blobUrl);
    }

    const root = new B.Mesh("ImportedModel",scene);

    for(const mesh of result.meshes){
        if(!mesh.parent){
            mesh.parent = root;
        }
    }

    root.metadata = {
        editable:true,
        kind:"asset",
        assetId:assetId
    };

    dirty = true;
    select(root);

    return root;
}

async function loadProjectInternal(){
    const projectId = $("project").value;

    if(!projectId){
        throw new Error("Önce bir proje seç.");
    }

    if(dirty && !confirm("Kaydedilmemiş değişiklikler silinsin mi?")){
        return;
    }

    const result = await api(
        "/projects/"+projectId+"/scene"
    );

    setupScene();

    if(result.exists){
        const data = result.scene;

        if(!Array.isArray(data.objects)){
            throw new Error("Desteklenmeyen sahne biçimi.");
        }

        for(const item of data.objects){
            if(item.kind === "asset"){
                await importAsset(item.assetId, projectId);
            }else{
                createObject(item.kind);
            }

            if(!selected) continue;

            selected.name = item.name;

            selected.position = B.Vector3.FromArray(item.position);
            selected.rotation = B.Vector3.FromArray(item.rotation);
            selected.scaling = B.Vector3.FromArray(item.scaling);
            selected.setEnabled(item.enabled !== false);

            if(selected.material?.diffuseColor && item.color){
                selected.material.diffuseColor =
                    B.Color3.FromHexString(item.color);
            }
        }
    }

    activeProject = projectId;
    dirty = false;

    select(null);

    status(result.exists
        ? "Kayıtlı sahne açıldı."
        : "Yeni boş sahne hazır."
    );
}

$("load").onclick = async()=>{
    try{
        await loadProject();
    }catch(error){
        status(error.message);
    }
};

$("save").onclick = async()=>{
    try{
        if(!activeProject ||
            activeProject !== $("project").value){
            throw new Error("Önce Sahneyi Aç butonuna bas.");
        }

        const data = {
            format:1,
            objects:objects().map(m=>({
                kind:m.metadata.kind,
                assetId:m.metadata.assetId,
                name:m.name,
                position:m.position.asArray(),
                rotation:(
                    m.rotationQuaternion
                    ? m.rotationQuaternion.toEulerAngles()
                    : m.rotation
                ).asArray(),
                scaling:m.scaling.asArray(),
                color:(m.material?.albedoColor || m.material?.diffuseColor)?.toHexString() || "#ffffff"
            }))
        };

        const result = await api(
            "/projects/"+activeProject+"/scene",
            {scene:data}
        );

        dirty = false;

        status("Sahne kaydedildi: "+result.size_bytes+" bayt");

    }catch(error){
        status(error.message);
    }
};

$("export").onclick = async()=>{
    const button = $("export");
    button.disabled = true;

    try{
        if(!objects().length){
            throw new Error("Dışa aktarılacak nesne yok.");
        }

        const glb = await B.GLTF2Export.GLBAsync(
            scene,
            "proforge-scene",
            {
                shouldExportNode:node =>
                    node.metadata?.editable === true ||
                    !!node.getAncestors?.().some(
                        parent => parent.metadata?.editable === true
                    )
            }
        );

        glb.downloadFiles();

        status("GLB dışa aktarma tamamlandı.");

    }catch(error){
        status(error.message);
    }finally{
        button.disabled = false;
    }
};

async function initialize(){
    try{
        const projects = await api("/projects");

        projects.forEach(project=>{
            const option = document.createElement("option");
            option.value = project.id;
            option.textContent = project.name;
            $("project").append(option);
        });

        if(projects.length){
            const params = new URLSearchParams(location.search);
            const requestedProject = params.get("project");

            if(projects.some(p=>p.id===requestedProject)){
                $("project").value = requestedProject;
            }

            await loadProject();

            const assetId = params.get("asset");

            if(assetId && activeProject){
                await importAsset(assetId,activeProject);
                history.replaceState(null,"","/editor");
                status("Model sahneye eklendi. Kaydetmeyi unutma.");
            }

        }else{
            status("Kontrol merkezinden bir proje oluştur.");
        }

    }catch(error){
        status(error.message);
    }
}

engine.runRenderLoop(()=>{
    if(scene) scene.render();
});
window.__proforge = { get scene(){ return scene; }, get engine(){ return engine; } };

window.addEventListener("resize",()=>engine.resize());

window.addEventListener("beforeunload",event=>{
    if(dirty){
        event.preventDefault();
        event.returnValue = "";
    }
});

setInterval(()=>{
    $("stats").textContent =
        Math.round(engine.getFps())+" FPS | "+
        objects().length+" Nesne | Babylon.js "+B.Engine.Version;
},1000);

initialize();


async function loadProject(){
    if(typeof restoring === "undefined"){
        return loadProjectInternal();
    }

    if(restoring || saving) return;

    restoring = true;

    try{
        await loadProjectInternal();
        historyProject = activeProject;
        undoStack = [];
        redoStack = [];
        lastSnapshot = snapshot();
    }finally{
        restoring = false;
        updateHistoryButtons();
    }
}
