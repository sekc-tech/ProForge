"use strict";

const $ = id => document.getElementById(id);

let registry = [];
let refreshing = false;

function authHeaders(extra = {}) {
    const token = localStorage.getItem("proforge_token") || "";
    return token ? {...extra, "Authorization": "Bearer " + token, "X-ProForge-Token": token} : {...extra};
}

async function api(path, data) {
    const options = data === undefined ? {headers: authHeaders()} : {
        method: "POST",
        headers: authHeaders({"Content-Type": "application/json"}),
        body: JSON.stringify(data)
    };

    const response = await fetch("/api" + path, options);

    if (!response.ok) {
        throw new Error(await response.text());
    }

    return response.json();
}

function notice(message) {
    $("notice").textContent = message;
}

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
        const [dashboard, engine, projects, jobs] =
            await Promise.all([
                api("/dashboard"),
                api("/engine/status"),
                api("/projects"),
                api("/jobs")
            ]);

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
