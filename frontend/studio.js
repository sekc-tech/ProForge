"use strict";

const $ = id => document.getElementById(id);

let registry = [];
let refreshing = false;

function getCsrf() {
    const m = document.cookie.match(/(?:^|; )proforge_csrf=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
}

async function api(path, data, method) {
    const headers = {};
    if (data !== undefined) {
        headers["Content-Type"] = "application/json";
        const csrf = getCsrf();
        if (csrf) headers["X-CSRF-Token"] = csrf;
    }
    const options = {credentials: "same-origin", headers};
    if (data !== undefined) {
        options.method = method || "POST";
        options.body = JSON.stringify(data);
    }
    const response = await fetch("/api" + path, options);
    if (!response.ok) {
        let msg = await response.text();
        try { const j = JSON.parse(msg); msg = j.detail || msg; } catch {}
        throw new Error(msg);
    }
    const ct = response.headers.get("content-type") || "";
    return ct.includes("application/json") ? response.json() : response.text();
}

function notice(message) {
    $("notice").textContent = message;
}

function renderAuth(auth) {
    const panel = $("auth-panel");
    const form = $("auth-login-form");
    const status = $("auth-status");
    const logoutBtn = $("auth-logout-btn");
    const loginBtn = $("auth-login-btn");
    const bootBtn = $("auth-bootstrap-btn");
    const hint = $("auth-hint");
    if (!panel) return;
    panel.style.display = "block";
    form.style.display = "block";
    if (auth && auth.authenticated) {
        status.textContent = `Giriş: ${auth.user.username} (${auth.user.role})`;
        logoutBtn.style.display = "inline-block";
        loginBtn.style.display = "none";
        bootBtn.style.display = "none";
        $("auth-username").style.display = "none";
        $("auth-password").style.display = "none";
        hint.textContent = auth.auth_enabled ? "Oturum aktif." : "Auth devre dışı (yerel mod).";
    } else {
        status.textContent = auth && auth.auth_enabled ? "Giriş gerekli." : "Yerel mod (auth kapalı).";
        logoutBtn.style.display = "none";
        loginBtn.style.display = "inline-block";
        bootBtn.style.display = (auth && auth.bootstrap_required) ? "inline-block" : "none";
        $("auth-username").style.display = "block";
        $("auth-password").style.display = "block";
        hint.textContent = (auth && auth.bootstrap_required) ? "İlk yönetici hesabını oluşturun." : "";
    }
}

async function doLogin() {
    const username = $("auth-username").value.trim();
    const password = $("auth-password").value;
    if (!username || !password) { notice("Kullanıcı adı ve parola gerekli."); return; }
    await api("/auth/login", {username, password});
    $("auth-password").value = "";
    notice("Giriş başarılı.");
    await refresh();
}

async function doBootstrap() {
    const username = $("auth-username").value.trim();
    const password = $("auth-password").value;
    if (!username || !password) { notice("Kullanıcı adı ve parola gerekli."); return; }
    await api("/auth/bootstrap", {username, password});
    $("auth-password").value = "";
    notice("Yönetici oluşturuldu.");
    await refresh();
}

async function doLogout() {
    await api("/auth/logout", {});
    notice("Çıkış yapıldı.");
    await refresh();
}

document.addEventListener("DOMContentLoaded", () => {
    const lf = $("auth-login-form");
    if (lf) lf.onsubmit = async (e) => { e.preventDefault(); try { await doLogin(); } catch(err){ notice(err.message); } };
    const bb = $("auth-bootstrap-btn");
    if (bb) bb.onclick = async () => { try { await doBootstrap(); } catch(err){ notice(err.message); } };
    const lo = $("auth-logout-btn");
    if (lo) lo.onclick = async () => { try { await doLogout(); } catch(err){ notice(err.message); } };
});

function openPage(name) {
    document.querySelectorAll(".page").forEach(el =>
        el.classList.toggle("active-page", el.id === name)
    );

    document.querySelectorAll(".nav").forEach(el =>
        el.classList.toggle("active", el.dataset.page === name)
    );

    const titles = {
        dashboard: "Kontrol Merkezi",
        projects: "Oyun Projeleri",
        plugins: "Eklenti Merkezi",
        jobs: "Görev Merkezi",
        system: "Sistem Performansı"
    };

    $("page-title").textContent = titles[name];
}

document.querySelectorAll("[data-page]").forEach(el =>
    el.onclick = () => openPage(el.dataset.page)
);

document.querySelectorAll("[data-open]").forEach(el =>
    el.onclick = () => openPage(el.dataset.open)
);

function row(name, description, status, style) {
    const el = document.createElement("div");
    el.className = "row";

    const left = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = name;

    const detail = document.createElement("small");
    detail.textContent = description;

    left.append(title, detail);

    const tag = document.createElement("span");
    tag.className = "tag " + (style || "");
    tag.textContent = status;

    el.append(left, tag);

    return el;
}

function renderPlugins() {
    const query = $("plugin-search").value.toLowerCase();
    $("plugin-list").replaceChildren();

    registry.filter(p =>
        p.name.toLowerCase().includes(query)
    ).forEach(p => {
        $("plugin-list").append(
            row(
                p.name,
                p.version || "Kaynak deposu",
                p.status,
                p.verified ? "good" : "warn"
            )
        );
    });
}

function renderJobs(target, jobs, controls = false) {
    target.replaceChildren();

    if (!jobs.length) {
        target.textContent = "Henüz görev bulunmuyor.";
        return;
    }

    jobs.forEach(job => {
        const el = row(
            job.kind,
            job.created_at + " • " + job.id,
            job.status,
            job.status === "completed" ? "good" :
            job.status === "failed" ? "bad" : "warn"
        );

        if (controls) {
            const action =
                job.status === "queued" ? "cancel" :
                ["failed", "cancelled"].includes(job.status)
                    ? "retry" : null;

            if (action) {
                const button = document.createElement("button");
                button.className = "secondary";
                button.textContent =
                    action === "cancel" ? "İptal Et" : "Yeniden Dene";

                button.onclick = async () => {
                    button.disabled = true;

                    try {
                        await api("/jobs/" + job.id + "/" + action, {});
                        notice("Görev güncellendi.");
                        await refresh();
                    } catch (error) {
                        notice(error.message);
                    } finally {
                        button.disabled = false;
                    }
                };

                el.append(button);
            }

            if (job.result) {
                const detail = document.createElement("details");
                const summary = document.createElement("summary");
                summary.textContent = "Sonuç";
                const pre = document.createElement("pre");

                try {
                    pre.textContent = JSON.stringify(
                        JSON.parse(job.result), null, 2
                    );
                } catch {
                    pre.textContent = job.result;
                }

                detail.append(summary, pre);
                el.append(detail);
            }
        }

        target.append(el);
    });
}

async function refresh() {
    if (refreshing) return;
    refreshing = true;

    try {
        const [dashboard, engine, projects, jobs, auth] =
            await Promise.all([
                api("/dashboard"),
                api("/engine/status"),
                api("/projects"),
                api("/jobs"),
                api("/auth/status")
            ]);
        renderAuth(auth);

        $("connection").textContent = "Sunucu çevrimiçi";
        $("project-count").textContent = dashboard.projects;
        $("plugin-count").textContent = engine.downloaded;
        $("verified-count").textContent = engine.verified;
        $("completed-count").textContent =
            dashboard.jobs.completed || 0;

        registry = engine.plugins;
        renderPlugins();

        $("engine-list").replaceChildren();

        registry.filter(p => p.verified).forEach(p =>
            $("engine-list").append(
                row(p.name, p.version || "", "Doğrulandı", "good")
            )
        );

        $("project-list").replaceChildren();

        const selected = $("job-project").value;
        $("job-project").replaceChildren();

        projects.forEach(p => {
            $("project-list").append(
                row(p.name, p.description, p.engine, "good")
            );

            const option = document.createElement("option");
            option.value = p.id;
            option.textContent = p.name;
            $("job-project").append(option);
        });

        if (projects.some(p => p.id === selected)) {
            $("job-project").value = selected;
        }

        renderJobs($("recent-jobs"), jobs.slice(0, 5));
        renderJobs($("job-list"), jobs, true);

        const s = dashboard.system;

        $("cpu-value").textContent = s.cpu_percent + "%";
        $("ram-value").textContent = s.ram_percent + "%";
        $("disk-value").textContent = s.disk_free_gb + " GB";
        $("cores-value").textContent = s.cpu_cores;

        $("cpu-bar").value = s.cpu_percent;
        $("ram-bar").value = s.ram_percent;

        $("system-json").textContent =
            JSON.stringify(s, null, 2);

    } catch (error) {
        $("connection").textContent = "Bağlantı hatası";
        notice(error.message);
    } finally {
        refreshing = false;
    }
}

$("project-form").onsubmit = async event => {
    event.preventDefault();

    const form = event.currentTarget;
    const button = form.querySelector("button");

    button.disabled = true;

    try {
        await api("/projects",
            Object.fromEntries(new FormData(form))
        );

        form.reset();
        notice("Proje başarıyla oluşturuldu.");
        await refresh();
    } catch (error) {
        notice(error.message);
    } finally {
        button.disabled = false;
    }
};

$("job-form").onsubmit = async event => {
    event.preventDefault();

    const button = event.currentTarget.querySelector("button");
    button.disabled = true;

    try {
        await api("/jobs", {
            project_id: $("job-project").value,
            kind: $("job-kind").value
        });

        notice("Görev kuyruğa eklendi.");
        await refresh();
    } catch (error) {
        notice(error.message);
    } finally {
        button.disabled = false;
    }
};

$("plugin-search").oninput = renderPlugins;
$("refresh").onclick = refresh;

refresh();
setInterval(refresh, 5000);
