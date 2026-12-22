"use strict";

const $ = id => document.getElementById(id);
const B = BABYLON;

const engine = new B.Engine($("preview"), true);

let scene;
let camera;
let selected = null;
let assets = [];
let generation = 0;

function status(message){
    $("status").textContent = message;
}

function baseScene(){
    if(scene) scene.dispose();

    scene = new B.Scene(engine);
    scene.clearColor = new B.Color4(.055,.075,.11,1);

    camera = new B.ArcRotateCamera(
        "camera", -Math.PI/2, Math.PI/3,
        8, B.Vector3.Zero(), scene
    );

    camera.attachControl($("preview"), true);
    camera.wheelPrecision = 25;

    new B.HemisphericLight(
        "ambient", new B.Vector3(0,1,0), scene
    ).intensity = .8;

    new B.DirectionalLight(
        "sun", new B.Vector3(-1,-2,1), scene
    ).intensity = 1.5;
}

function project(){
    return $("project").value;
}

function endpoint(){
    return "/api/projects/"+project()+"/assets";
}

function csrfToken(){ const m=document.cookie.match(/(?:^|; )proforge_csrf=([^;]+)/); return m?decodeURIComponent(m[1]):""; }
function authHeaders(extra = {}){
    const h={...extra}; const c=csrfToken(); if(c) h["X-CSRF-Token"]=c; return h;
}

async function request(url, options){
    const opts = options ? {...options, headers: authHeaders(options.headers || {}), credentials:"same-origin"} : {headers: authHeaders(), credentials:"same-origin"};
    const response = await fetch(url, opts);

    if(!response.ok){
        throw new Error(await response.text());
    }

    return response.json();
}

function renderLibrary(){
    $("library").replaceChildren();

    const query = $("search").value.toLowerCase();

    for(const asset of assets){
        if(!asset.name.toLowerCase().includes(query)) continue;

        const button = document.createElement("button");
        button.className = "asset";

        if(selected?.id === asset.id){
            button.classList.add("selected");
        }

        const title = document.createElement("strong");
        title.textContent = asset.name;

        const detail = document.createElement("small");

        detail.textContent =
            formatBytes(asset.size_bytes);

        button.append(title,detail);
        button.onclick = ()=>preview(asset);

        $("library").append(button);
    }
}

function renderDetails(asset){
    $("details").replaceChildren();

    const values = {
        "Model":asset.name,
        "Dosya boyutu":formatBytes(asset.size_bytes),
        "Mesh":asset.meshes,
        "Vertex":asset.vertices,
        "Üçgen":asset.triangles,
        "Materyal":asset.materials,
        "Doku":asset.textures,
        "Animasyon":asset.animations
    };

    for(const [label,value] of Object.entries(values)){
        const item = document.createElement("div");
        item.className = "stat";

        const text = document.createElement("span");
        text.textContent = label;

        const strong = document.createElement("strong");
        strong.textContent = value;

        item.append(text,strong);
        $("details").append(item);
    }
}

function focus(){
    const meshes = scene.meshes.filter(
        mesh => mesh.getTotalVertices()>0
    );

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
    camera.radius = Math.max(1,max.subtract(min).length()*1.6);
}

async function fetchAssetBlobUrl(url){
    const response = await fetch(url, {headers: authHeaders(), credentials:"same-origin"});
    if(!response.ok){
        throw new Error(await response.text());
    }
    const blob = await response.blob();
    return URL.createObjectURL(blob);
}

async function preview(asset){
    const token = ++generation;
    const url = endpoint()+"/"+asset.id+"/file";

    selected = null;
    $("download").disabled = true;
    $("insert").disabled = true;

    baseScene();

    const targetScene = scene;

    status("Model yükleniyor...");

    try{
        const blobUrl = await fetchAssetBlobUrl(url);
        try{
            await B.SceneLoader.ImportMeshAsync(
                "", "", blobUrl, targetScene, undefined, ".glb"
            );
        }finally{
            URL.revokeObjectURL(blobUrl);
        }

        if(token !== generation) return;

        selected = asset;

        renderDetails(asset);
        renderLibrary();
        focus();

        $("download").disabled = false;
        $("insert").disabled = false;

        status("Model hazır: "+asset.name);

    }catch(error){
        if(token === generation){
            status("Model yükleme hatası: "+error.message);
        }
    }
}

async function refresh(){
    const current = project();

    if(!current) return;

    const result = await request(endpoint());

    if(current !== project()) return;

    assets = result;
    renderLibrary();
}

async function upload(file){
    if(!project()){
        status("Önce proje seç.");
        return;
    }

    if(!file || !file.name.toLowerCase().endsWith(".glb")){
        status("Yalnızca GLB dosyaları destekleniyor.");
        return;
    }

    if(file.size > 30*1024*1024){
        status("Dosya 30 MB sınırını aşıyor.");
        return;
    }

    const current = project();

    $("file").disabled = true;
    $("project").disabled = true;

    try{
        status("Model sunucuya yükleniyor...");

        const asset = await request(
            endpoint()+"?name="+encodeURIComponent(file.name),
            {
                method:"POST",
                headers:{"Content-Type":"application/octet-stream"},
                body:file
            }
        );

        if(current !== project()) return;

        await refresh();
        await preview(asset);

    }catch(error){
        status(error.message);
    }finally{
        $("file").disabled = false;
        $("project").disabled = false;
        $("file").value = "";
    }
}

$("file").onchange = event=>{
    upload(event.target.files[0]);
};

$("dropzone").ondragover = event=>{
    event.preventDefault();
    $("dropzone").classList.add("drag");
};

$("dropzone").ondragleave = ()=>{
    $("dropzone").classList.remove("drag");
};

$("dropzone").ondrop = event=>{
    event.preventDefault();
    $("dropzone").classList.remove("drag");

    if(!$("file").disabled){
        upload(event.dataTransfer.files[0]);
    }
};

$("search").oninput = renderLibrary;
$("focus").onclick = focus;

$("download").onclick = async ()=>{
    if(!selected) return;
    try{
        status("İndirme hazırlanıyor...");
        const response = await fetch(endpoint()+"/"+selected.id+"/file", {headers: authHeaders()});
        if(!response.ok) throw new Error(await response.text());
        const blob = await response.blob();
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = selected.name;
        link.click();
        URL.revokeObjectURL(url);
        status("Model indirildi: "+selected.name);
    }catch(error){
        status(error.message);
    }
};

$("insert").onclick = ()=>{
    if(!selected) return;

    location.href = "/editor?project="+
        encodeURIComponent(project())+
        "&asset="+encodeURIComponent(selected.id);
};

$("project").onchange = async()=>{
    generation++;
    selected = null;
    assets = [];

    $("download").disabled = true;
    $("insert").disabled = true;
    $("details").textContent = "Bir model seç.";

    baseScene();

    try{
        await refresh();
    }catch(error){
        status(error.message);
    }
};

async function initialize(){
    baseScene();

    try{
        const projects = await request("/api/projects");

        for(const item of projects){
            const option = document.createElement("option");

            option.value = item.id;
            option.textContent = item.name;

            $("project").append(option);
        }

        await refresh();

        status(projects.length
            ? "Asset Studio hazır."
            : "Önce bir oyun projesi oluştur."
        );

    }catch(error){
        status(error.message);
    }
}

engine.runRenderLoop(()=>{
    if(scene) scene.render();
});

window.addEventListener("resize",()=>engine.resize());

initialize();


function formatBytes(bytes){
    if(bytes < 1024) return bytes+" B";
    if(bytes < 1024*1024){
        return (bytes/1024).toFixed(2)+" KB";
    }
    return (bytes/1024/1024).toFixed(2)+" MB";
}
