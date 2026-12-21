"use strict";

let undoStack = [];
let redoStack = [];
let clipboardObject = null;
let lastSnapshot = null;
let historyProject = null;
let restoring = false;
let saving = false;

const HISTORY_LIMIT = 40;

function serializeObject(mesh){
    return {
        kind:mesh.metadata.kind,
        assetId:mesh.metadata.assetId,
        name:mesh.name,
        position:mesh.position.asArray(),
        rotation:(
            mesh.rotationQuaternion
            ? mesh.rotationQuaternion.toEulerAngles()
            : mesh.rotation
        ).asArray(),
        scaling:mesh.scaling.asArray(),
        color:mesh.material?.diffuseColor?.toHexString() || "#ffffff",
        enabled:mesh.isEnabled()
    };
}

function snapshot(){
    return {
        format:1,
        objects:objects().map(serializeObject)
    };
}

function sameSnapshot(a,b){
    return JSON.stringify(a) === JSON.stringify(b);
}

function updateHistoryButtons(){
    $("undo").disabled = restoring || undoStack.length === 0;
    $("redo").disabled = restoring || redoStack.length === 0;
}

function recordHistory(){
    if(restoring || saving || !activeProject) return;

    const current = snapshot();

    if(historyProject !== activeProject){
        historyProject = activeProject;
        undoStack = [];
        redoStack = [];
        lastSnapshot = current;
        updateHistoryButtons();
        return;
    }

    if(lastSnapshot === null){
        lastSnapshot = current;
        return;
    }

    if(!sameSnapshot(current,lastSnapshot)){
        undoStack.push(lastSnapshot);

        if(undoStack.length > HISTORY_LIMIT){
            undoStack.shift();
        }

        redoStack = [];
        lastSnapshot = current;
        dirty = true;
    }

    updateHistoryButtons();
}

async function restoreObject(item){
    let mesh;

    if(item.kind === "asset"){
        mesh = await importAsset(item.assetId,activeProject);
    }else{
        createObject(item.kind);
        mesh = selected;
    }

    if(!mesh){
        throw new Error("Nesne oluşturulamadı.");
    }

    mesh.name = item.name;
    mesh.position = B.Vector3.FromArray(item.position);
    mesh.rotationQuaternion = null;
    mesh.rotation = B.Vector3.FromArray(item.rotation);
    mesh.scaling = B.Vector3.FromArray(item.scaling);

    if(mesh.material?.diffuseColor){
        mesh.material.diffuseColor =
            B.Color3.FromHexString(item.color);
    }

    mesh.setEnabled(item.enabled !== false);

    return mesh;
}

async function restoreSnapshot(data){
    setupScene();

    for(const item of data.objects){
        await restoreObject(item);
    }

    select(null);
    hierarchy();

    lastSnapshot = snapshot();
    dirty = true;
}

async function undo(){
    if(restoring || saving || !activeProject) return;

    recordHistory();

    if(!undoStack.length) return;

    const current = snapshot();
    const target = undoStack[undoStack.length-1];

    restoring = true;

    try{
        await restoreSnapshot(target);
        undoStack.pop();
        redoStack.push(current);
        status("Son işlem geri alındı.");
    }catch(error){
        try{
            await restoreSnapshot(current);
        }catch{
            status("Sahne geri yüklenemedi. Kayıtlı sahneyi aç.");
            return;
        }
        status(error.message);
    }finally{
        restoring = false;
        updateHistoryButtons();
    }
}

async function redo(){
    if(restoring || saving || !activeProject || !redoStack.length) return;

    const current = snapshot();
    const target = redoStack[redoStack.length-1];

    restoring = true;

    try{
        await restoreSnapshot(target);
        redoStack.pop();
        undoStack.push(current);
        status("İşlem yeniden uygulandı.");
    }catch(error){
        try{
            await restoreSnapshot(current);
        }catch{
            status("Sahne geri yüklenemedi. Kayıtlı sahneyi aç.");
            return;
        }
        status(error.message);
    }finally{
        restoring = false;
        updateHistoryButtons();
    }
}

function copyObject(){
    if(!selected || restoring || saving) return;

    clipboardObject = {
        project:activeProject,
        data:serializeObject(selected)
    };

    status("Nesne kopyalandı.");
}

async function pasteObject(){
    if(!clipboardObject || restoring || saving || !activeProject) return;

    if(clipboardObject.project !== activeProject){
        status("Bu nesne farklı bir projeye ait.");
        return;
    }

    recordHistory();

    const data = structuredClone(clipboardObject.data);

    data.name += "_Copy";
    data.position[0] += 2.5;

    restoring = true;

    try{
        const mesh = await restoreObject(data);

        select(mesh);
        hierarchy();

        status("Nesne çoğaltıldı.");
    }catch(error){
        status(error.message);
    }finally{
        restoring = false;
        recordHistory();
    }
}

async function duplicate(){
    if(!selected) return;
    copyObject();
    await pasteObject();
}

function focusObject(){
    if(!selected) return;

    const meshes = [
        selected,
        ...selected.getChildMeshes()
    ].filter(mesh=>mesh.getTotalVertices()>0);

    if(!meshes.length) return;

    let min = new B.Vector3(Infinity,Infinity,Infinity);
    let max = new B.Vector3(-Infinity,-Infinity,-Infinity);

    for(const mesh of meshes){
        mesh.computeWorldMatrix(true);

        const box = mesh.getBoundingInfo().boundingBox;

        min = B.Vector3.Minimize(min,box.minimumWorld);
        max = B.Vector3.Maximize(max,box.maximumWorld);
    }

    camera.setTarget(min.add(max).scale(.5));

    camera.radius = Math.max(
        2,max.subtract(min).length()*1.5
    );

    status("Kamera nesneye odaklandı.");
}

function toggleVisibility(){
    if(!selected || restoring || saving) return;

    recordHistory();

    selected.setEnabled(!selected.isEnabled());

    dirty = true;
    recordHistory();

    status("Nesne görünürlüğü değiştirildi.");
}

function updateSnap(){
    const enabled = $("snap").checked;

    if(gizmos.gizmos.positionGizmo){
        gizmos.gizmos.positionGizmo.snapDistance =
            enabled ? .5 : 0;
    }

    if(gizmos.gizmos.rotationGizmo){
        gizmos.gizmos.rotationGizmo.snapDistance =
            enabled ? Math.PI/12 : 0;
    }

    if(gizmos.gizmos.scaleGizmo){
        gizmos.gizmos.scaleGizmo.snapDistance =
            enabled ? .1 : 0;
    }
}

async function saveProfessional(){
    if(saving || restoring || !activeProject) return;

    if(activeProject !== $("project").value){
        status("Önce seçili projeyi aç.");
        return;
    }

    recordHistory();

    saving = true;

    const projectId = activeProject;
    const data = snapshot();

    $("save-indicator").textContent = "Kaydediliyor...";

    try{
        await api(
            "/projects/"+projectId+"/scene",
            {scene:data}
        );

        if(activeProject === projectId &&
           sameSnapshot(snapshot(),data)){
            dirty = false;
        }

        $("save-indicator").textContent =
            "Son kayıt: "+new Date().toLocaleTimeString("tr-TR");

        status("Sahne başarıyla kaydedildi.");

    }catch(error){
        $("save-indicator").textContent = "Kayıt hatası";
        status(error.message);
    }finally{
        saving = false;
    }
}

$("undo").onclick = undo;
$("redo").onclick = redo;
$("duplicate").onclick = duplicate;
$("copy").onclick = copyObject;
$("paste").onclick = pasteObject;
$("focus-object").onclick = focusObject;
$("visibility").onclick = toggleVisibility;
$("snap").onchange = updateSnap;
$("save").onclick = saveProfessional;

$("fullscreen").onclick = async()=>{
    try{
        if(document.fullscreenElement){
            await document.exitFullscreen();
        }else{
            await document.querySelector(".viewport").requestFullscreen();
        }
        engine.resize();
    }catch(error){
        status(error.message);
    }
};

document.addEventListener("fullscreenchange",()=>{
    engine.resize();
});

document.querySelectorAll("[data-tool]").forEach(button=>{
    button.addEventListener("click",updateSnap);
});

document.addEventListener("keydown",event=>{
    if(event.target.closest("input,textarea,select,[contenteditable]")){
        return;
    }

    if(restoring || saving) return;

    const key = event.key.toLowerCase();

    if(event.ctrlKey || event.metaKey){
        const actions = {
            z:event.shiftKey ? redo : undo,
            y:redo,
            d:duplicate,
            c:copyObject,
            v:pasteObject,
            s:saveProfessional
        };

        if(actions[key]){
            event.preventDefault();
            actions[key]();
        }

        return;
    }

    if(key==="f") focusObject();
    if(key==="delete") $("delete").click();

    const tools = {
        w:"position",
        e:"rotation",
        r:"scale"
    };

    if(tools[key]){
        document.querySelector(
            '[data-tool="'+tools[key]+'"]'
        ).click();
    }
});

setInterval(()=>{
    if(!restoring && !saving){
        recordHistory();
    }
},750);

setInterval(()=>{
    if($("autosave").checked &&
       dirty &&
       !restoring &&
       !saving &&
       activeProject){
        saveProfessional();
    }
},30000);

updateHistoryButtons();

console.log("PROFORGE PROFESSIONAL EDITOR READY");

setInterval(()=>{
    if(!scene) return;

    const meshes = scene.meshes.filter(mesh=>
        mesh.getTotalVertices()>0 &&
        (
            mesh.metadata?.editable ||
            mesh.getAncestors().some(
                parent=>parent.metadata?.editable
            )
        )
    );

    let vertices = 0;
    let indices = 0;

    for(const mesh of meshes){
        vertices += mesh.getTotalVertices();
        indices += mesh.getTotalIndices();
    }

    $("stats").textContent =
        Math.round(engine.getFps())+" FPS | "+
        objects().length+" Nesne | "+
        meshes.length+" Mesh | "+
        vertices.toLocaleString("tr-TR")+" Vertex | "+
        indices.toLocaleString("tr-TR")+" İndeks";

},1100);
