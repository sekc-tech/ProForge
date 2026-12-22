"use strict";

(() => {

    const el = id => document.getElementById(id);

    let currentScene = null;
    let pipeline = null;
    let shadowGenerator = null;
    let sun = null;
    let shadowSignature = "";

    const profiles = {
        low:    {scale:1.5, shadows:512,  samples:1},
        medium: {scale:1,   shadows:1024, samples:1},
        high:   {scale:1,   shadows:2048, samples:2},
        ultra:  {scale:1,   shadows:2048, samples:4}
    };

    const materials = {
        plastic:{color:"#8295b8",metallic:0,roughness:.35},
        steel:  {color:"#aab5c5",metallic:1,roughness:.25},
        gold:   {color:"#d6a84e",metallic:1,roughness:.25},
        copper: {color:"#b87345",metallic:1,roughness:.3},
        stone:  {color:"#88847d",metallic:0,roughness:.95},
        rubber: {color:"#252525",metallic:0,roughness:.9}
    };

    function message(text){
        el("gfx-message").textContent = text;
    }

    function ensureScene(){

        if(!scene || scene.isDisposed) return false;

        if(currentScene === scene) return true;

        currentScene = scene;
        pipeline = null;
        shadowGenerator = null;
        shadowSignature = "";

        sun = scene.lights.find(
            light => light instanceof B.DirectionalLight
        );

        if(!sun){
            sun = new B.DirectionalLight(
                "ProForgeSun",
                new B.Vector3(-1,-2,-1),
                scene
            );
        }

        sun.position = new B.Vector3(15,25,15);

        return true;
    }

    function refreshCasters(){

        if(!shadowGenerator) return;

        const meshes = scene.meshes.filter(mesh => {
            if(mesh.getTotalVertices() <= 0) return false;
            if(mesh.metadata?.editable) return true;
            const ancestors = typeof mesh.getAncestors === 'function' ? mesh.getAncestors() : [];
            return ancestors.some(node => node && node.metadata?.editable);
        });

        const signature = meshes.map(
            mesh=>mesh.uniqueId
        ).join(",");

        if(signature === shadowSignature) return;

        shadowSignature = signature;

        const map = shadowGenerator.getShadowMap();

        if(!map) return;

        map.renderList = [];

        for(const mesh of meshes){

            mesh.receiveShadows = true;

            if(mesh.metadata?.kind !== "ground"){
                shadowGenerator.addShadowCaster(mesh,false);
            }
        }
    }

    function applyGraphics(){

        if(!ensureScene()) return;

        const profile = profiles[el("gfx-quality").value];

        engine.setHardwareScalingLevel(profile.scale);

        if(pipeline){
            pipeline.dispose();
        }

        pipeline = new B.DefaultRenderingPipeline(
            "ProForgeRenderPipeline",
            true,
            scene,
            [camera]
        );

        pipeline.samples = profile.samples;
        pipeline.fxaaEnabled = el("gfx-fxaa").checked;
        pipeline.bloomEnabled = el("gfx-bloom").checked;

        pipeline.bloomThreshold = .8;
        pipeline.bloomWeight = .25;
        pipeline.bloomKernel = 32;
        pipeline.bloomScale = .5;

        const image = scene.imageProcessingConfiguration;

        image.toneMappingEnabled = el("gfx-tone").checked;

        image.toneMappingType =
            B.ImageProcessingConfiguration.TONEMAPPING_ACES;

        image.exposure = Number(el("gfx-exposure").value);
        image.contrast = Number(el("gfx-contrast").value);

        sun.intensity = Number(el("gfx-sun").value);

        scene.fogMode = el("gfx-fog").checked
            ? B.Scene.FOGMODE_EXP2
            : B.Scene.FOGMODE_NONE;

        scene.fogDensity = Number(el("gfx-fog-density").value);

        scene.fogColor = new B.Color3(.12,.15,.2);

        if(shadowGenerator){
            shadowGenerator.dispose();
            shadowGenerator = null;
        }

        shadowSignature = "";

        if(el("gfx-shadows").checked){

            shadowGenerator = new B.ShadowGenerator(
                profile.shadows,
                sun
            );

            shadowGenerator.usePercentageCloserFiltering = true;
            shadowGenerator.bias = .0005;
            shadowGenerator.normalBias = .02;

            refreshCasters();
        }

        message("Grafik ayarları uygulandı.");
    }

    function applyMaterial(){

        if(!selected){
            message("Önce sahneden bir nesne seç.");
            return;
        }

        const targets = [
            selected,
            ...selected.getChildMeshes()
        ].filter(mesh=>mesh.getTotalVertices()>0);

        if(!targets.length){
            message("Düzenlenebilir geometri bulunamadı.");
            return;
        }

        for(const mesh of targets){

            const material = new B.PBRMaterial(
                "ProForgePBR_"+mesh.uniqueId,
                scene
            );

            material.albedoColor = B.Color3.FromHexString(
                el("gfx-color").value
            );

            material.metallic = Number(
                el("gfx-metallic").value
            );

            material.roughness = Number(
                el("gfx-roughness").value
            );

            material.backFaceCulling = false;
            material.twoSidedLighting = true;

            mesh.material = material;
        }

        message(
            targets.length+
            " mesh üzerinde PBR materyal önizlemesi uygulandı."
        );
    }

    el("graphics-open").onclick = ()=>{
        el("graphics-panel").showModal();
    };

    el("graphics-close").onclick = ()=>{
        el("graphics-panel").close();
    };

    el("gfx-material").onchange = ()=>{

        const preset = materials[el("gfx-material").value];

        el("gfx-color").value = preset.color;
        el("gfx-metallic").value = preset.metallic;
        el("gfx-roughness").value = preset.roughness;
    };

    el("gfx-apply-material").onclick = applyMaterial;

    for(const id of [
        "gfx-quality",
        "gfx-bloom",
        "gfx-fxaa",
        "gfx-shadows",
        "gfx-tone",
        "gfx-exposure",
        "gfx-contrast",
        "gfx-sun",
        "gfx-fog",
        "gfx-fog-density"
    ]){
        el(id).addEventListener("change",()=>{
            try{
                applyGraphics();
            }catch(error){
                message("Grafik hatası: "+error.message);
                console.error(error);
            }
        });
    }

    setInterval(()=>{

        try{
            if(currentScene !== scene){
                applyGraphics();
            }else{
                refreshCasters();
            }
        }catch(error){
            console.error("Graphics Studio:",error);
        }

    },1500);

    console.log("PROFORGE ADVANCED GRAPHICS READY");

})();
