const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
}[char]));
const bytes = (value) => value < 1024 ? `${value} B` : value < 1048576
  ? `${(value / 1024).toFixed(1)} KB` : `${(value / 1048576).toFixed(1)} MB`;
let activeView = "dashboard";
let currentProjectId = null;
let sourcesCache = [];
let projectsCache = [];
let pollTimer = null;

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : detail?.message || `Falha na solicitação (${response.status}).`);
  }
  return data;
}

function notify(message, error = false) {
  const box = $("#notice");
  box.textContent = message;
  box.className = `notice${error ? " error" : ""}`;
  box.hidden = false;
  window.clearTimeout(notify.timeout);
  notify.timeout = window.setTimeout(() => { box.hidden = true; }, 7000);
}

function setView(view) {
  activeView = view;
  $$(".view").forEach((item) => item.classList.toggle("active", item.id === `view-${view}`));
  $$(".nav-item").forEach((item) => item.classList.toggle("active", item.dataset.view === view));
  const titles = { dashboard: "Visão geral", library: "Biblioteca", editorial: "Estúdio editorial", queue: "Fila de produção", catalog: "Catálogo" };
  $("#page-title").textContent = titles[view] || "EBOOK FACTORY";
  if (view === "library") loadSources();
  if (view === "editorial") { loadSources(); loadProjects(); renderSourceOptions(); }
  if (view === "queue") loadJobs();
  if (view === "catalog") loadProducts();
}

async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    $("#stat-sources").textContent = data.sources;
    $("#stat-topics").textContent = data.topics;
    $("#stat-projects").textContent = data.projects;
    $("#stat-products").textContent = data.products;
    const jobs = await api("/api/jobs");
    $("#dashboard-jobs").innerHTML = jobs.length ? jobs.slice(0, 3).map((job) =>
      `<div class="opportunity-row"><strong>${escapeHtml(job.kind)} · ${escapeHtml(job.status)}</strong>${escapeHtml(job.message || "Aguardando…")}</div>`
    ).join("") : "Nenhuma tarefa por enquanto.";
    if (jobs.some((job) => ["pending", "processing"].includes(job.status))) startPolling();
  } catch (error) { notify(error.message, true); }
}

async function loadSources() {
  try {
    sourcesCache = await api(`/api/sources?search=${encodeURIComponent($("#source-search")?.value || "")}`);
    const tbody = $("#sources-table");
    tbody.innerHTML = sourcesCache.length ? sourcesCache.map((source) => {
      const state = source.process_status;
      const label = { completed: "Extraído", ocr_required: "OCR necessário", empty: "Vazio", failed: "Falha", too_large: "Muito grande", no_text: "Sem texto", pending: "Pendente" }[state] || state;
      const statusClass = state === "completed" ? "ok" : ["failed", "empty", "ocr_required", "too_large"].includes(state) ? "error" : "";
      return `<tr><td>${escapeHtml(source.name)}${source.error_message ? `<small class="muted"><br>${escapeHtml(source.error_message)}</small>` : ""}</td><td>${escapeHtml(source.extension)}</td><td>${bytes(source.size_bytes)}</td><td><span class="status-label ${statusClass}">${escapeHtml(label)}</span></td><td class="hash">${escapeHtml(source.sha256.slice(0, 12))}${source.sha256 ? "…" : "—"}</td><td>${source.duplicate_of_id ? `Cópia da fonte #${source.duplicate_of_id}` : "—"}</td></tr>`;
    }).join("") : `<tr><td colspan="6" class="empty-state">Nenhum documento encontrado. Escolha uma pasta para começar.</td></tr>`;
    renderSourceOptions();
    loadTopics();
  } catch (error) { notify(error.message, true); }
}

async function loadTopics() {
  try {
    const topics = await api("/api/topics");
    $("#topics-list").innerHTML = topics.length ? topics.map((topic) =>
      `<div class="topic-card"><strong>${escapeHtml(topic.name)}</strong><small>${topic.source_count} documento(s) · ${escapeHtml(topic.difficulty)}</small></div>`
    ).join("") : `<span class="muted">Execute uma análise para organizar os temas.</span>`;
  } catch (error) { notify(error.message, true); }
}

function renderSourceOptions() {
  const target = $("#project-source-options");
  if (!target) return;
  const selected = new Set($$(".project-source:checked", target).map((input) => input.value));
  if (!sourcesCache.length) { target.textContent = "Importe documentos para selecioná-los aqui."; return; }
  target.innerHTML = sourcesCache.map((source) =>
    `<label class="source-option"><input class="project-source" type="checkbox" value="${source.id}" ${selected.has(String(source.id)) ? "checked" : ""}>${escapeHtml(source.name)}</label>`
  ).join("");
}

async function beginFolderPicker() {
  try {
    const { picker_id } = await api("/api/picker", { method: "POST" });
    $("#folder-path").placeholder = "Aguardando o seletor de pastas do Windows…";
    for (let tries = 0; tries < 120; tries += 1) {
      await new Promise((resolve) => setTimeout(resolve, 500));
      const result = await api(`/api/picker/${picker_id}`);
      if (result.status === "selected") {
        $("#folder-path").value = result.directory;
        $("#folder-path").placeholder = "Ou cole aqui o caminho local da pasta";
        return;
      }
      if (result.status === "cancelled") {
        $("#folder-path").placeholder = "Ou cole aqui o caminho local da pasta";
        return;
      }
      if (result.status === "failed") throw new Error(result.error);
    }
    throw new Error("O seletor de pastas excedeu o tempo limite.");
  } catch (error) { notify(error.message, true); }
}

async function startImport() {
  const directory = $("#folder-path").value.trim();
  if (!directory) { notify("Escolha uma pasta ou informe seu caminho local.", true); return; }
  try {
    const job = await api("/api/import", {
      method: "POST",
      body: JSON.stringify({ directory, reprocess: $("#reprocess").checked }),
    });
    $("#import-progress").hidden = false;
    $("#progress-message").textContent = "Importação enfileirada…";
    $("#progress-percent").textContent = "0%";
    $("#progress-bar").style.width = "0%";
    notify(`Importação iniciada · tarefa ${job.id}.`);
    startPolling();
  } catch (error) { notify(error.message, true); }
}

async function loadJobs() {
  try {
    const jobs = await api("/api/jobs");
    $("#jobs-list").innerHTML = jobs.length ? jobs.map((job) =>
      `<article class="job-card"><div class="job-head"><strong>${escapeHtml(job.kind)} · #${job.id}</strong><span class="status-label ${job.status === "completed" ? "ok" : job.status === "failed" ? "error" : ""}">${escapeHtml(job.status)}</span></div><p>${escapeHtml(job.message || "Na fila")} ${job.duration_seconds ? `· ${job.duration_seconds}s` : ""}</p><div class="progress-track"><div style="width:${Math.min(100, job.progress)}%"></div></div>${["pending", "processing"].includes(job.status) ? `<button class="button button-secondary cancel-job" data-id="${job.id}">Cancelar</button>` : ""}${job.error_message ? `<p class="error-text">${escapeHtml(job.error_message)}</p>` : ""}</article>`
    ).join("") : "Nenhuma tarefa por enquanto.";
    if (jobs.some((job) => ["pending", "processing"].includes(job.status))) startPolling();
  } catch (error) { notify(error.message, true); }
}

function startPolling() {
  if (pollTimer) return;
  pollTimer = window.setInterval(async () => {
    try {
      const jobs = await api("/api/jobs");
      const active = jobs.filter((job) => ["pending", "processing"].includes(job.status));
      const latestImport = jobs.find((job) => job.kind === "import");
      if (latestImport && !$("#import-progress").hidden) {
        $("#progress-bar").style.width = `${latestImport.progress}%`;
        $("#progress-percent").textContent = `${latestImport.progress}%`;
        $("#progress-message").textContent = latestImport.message || latestImport.status;
      }
      if (activeView === "queue") renderJobRows(jobs);
      if (!active.length) {
        window.clearInterval(pollTimer);
        pollTimer = null;
        if (latestImport?.status === "completed") {
          notify("Importação concluída. A biblioteca foi atualizada.");
          loadSources(); loadDashboard();
        }
        if (activeView === "queue") loadJobs();
      }
    } catch (error) { window.clearInterval(pollTimer); pollTimer = null; notify(error.message, true); }
  }, 1400);
}

function renderJobRows(jobs) {
  $("#jobs-list").innerHTML = jobs.length ? jobs.map((job) =>
    `<article class="job-card"><div class="job-head"><strong>${escapeHtml(job.kind)} · #${job.id}</strong><span class="status-label ${job.status === "completed" ? "ok" : job.status === "failed" ? "error" : ""}">${escapeHtml(job.status)}</span></div><p>${escapeHtml(job.message || "Na fila")}</p><div class="progress-track"><div style="width:${Math.min(100, job.progress)}%"></div></div>${["pending", "processing"].includes(job.status) ? `<button class="button button-secondary cancel-job" data-id="${job.id}">Cancelar</button>` : ""}${job.error_message ? `<p>${escapeHtml(job.error_message)}</p>` : ""}</article>`
  ).join("") : "Nenhuma tarefa por enquanto.";
}

async function loadProjects() {
  try {
    projectsCache = await api("/api/projects");
    $("#projects-list").innerHTML = projectsCache.length ? projectsCache.map((project) =>
      `<button class="project-card" data-project-id="${project.id}"><strong>${escapeHtml(project.title)}</strong><small>${escapeHtml(project.main_topic)} · ${escapeHtml(project.status)} · ${project.chapters.length} capítulos</small></button>`
    ).join("") : "Nenhum projeto criado.";
    renderSourceOptions();
    if (currentProjectId && projectsCache.some((item) => item.id === currentProjectId)) await loadProjectDetail(currentProjectId);
  } catch (error) { notify(error.message, true); }
}

async function loadProjectDetail(id) {
  try {
    const project = await api(`/api/projects/${id}`);
    const provider = await api("/api/providers/status");
    currentProjectId = id;
    const detail = $("#project-detail");
    detail.hidden = false;
    const providerNotice = provider.configured
      ? `Provedor de IA: ${provider.name}.`
      : "Nenhum provedor de IA configurado. Você pode escrever e salvar os capítulos manualmente.";
    detail.innerHTML = `<div class="panel-heading"><div><span class="eyebrow">PROJETO #${project.id} · ${escapeHtml(project.status)}</span><h3>${escapeHtml(project.title)}</h3><p>${escapeHtml(project.main_topic)} · ${escapeHtml(project.audience)} · ${escapeHtml(project.difficulty)}</p></div><button class="text-button" id="close-project">Fechar ×</button></div><p class="muted">Objetivo: ${escapeHtml(project.learning_objective)}</p><p class="muted">${escapeHtml(providerNotice)}</p><div class="project-actions"><button class="button button-primary" id="generate-draft">Gerar capítulos com IA</button><button class="button button-secondary" id="run-quality">Controle de qualidade</button><button class="button button-secondary" id="approve-project">Aprovar para uso comercial</button><select id="pdf-template" class="search-input"><option value="midnight">Midnight</option><option value="sage">Sage</option></select><button class="button button-secondary" id="export-draft">Exportar PDF de revisão</button><button class="button button-primary" id="export-commercial">Exportar PDF comercial</button></div><div id="quality-summary">${project.quality ? renderQuality(project.quality) : ""}</div><h4>Capítulos e revisão</h4><div>${project.chapters.map((chapter) => `<article class="chapter-card" data-chapter="${chapter.id}"><h4>${chapter.position}. ${escapeHtml(chapter.title)}</h4><div class="chapter-editor"><label>Título</label><input class="chapter-title" value="${escapeHtml(chapter.title)}"><label>Conteúdo didático</label><textarea class="chapter-content" rows="9">${escapeHtml(chapter.content)}</textarea><label>Procedência e autoria deste conteúdo</label><textarea class="chapter-provenance" rows="2">${escapeHtml(chapter.provenance || "")}</textarea><label>Exemplos (um por linha)</label><textarea class="chapter-examples" rows="3">${escapeHtml((chapter.examples || []).join("\n"))}</textarea><label>Exemplos de código (separe blocos com uma linha contendo ---)</label><textarea class="chapter-code" rows="4">${escapeHtml((chapter.code_examples || []).join("\n---\n"))}</textarea><label>Tabelas (JSON: título e matriz de linhas)</label><textarea class="chapter-tables" rows="4">${escapeHtml(JSON.stringify(chapter.tables || [], null, 2))}</textarea><label>Exercícios (um por linha)</label><textarea class="chapter-exercises" rows="3">${escapeHtml((chapter.exercises || []).join("\n"))}</textarea><label>Referências (uma por linha)</label><textarea class="chapter-references" rows="2">${escapeHtml((chapter.references || []).join("\n"))}</textarea><button class="button button-secondary save-chapter" data-id="${chapter.id}">Salvar revisão</button></div></article>`).join("")}</div><h4>Revisão de direitos das fontes</h4><div>${project.rights.map((right) => { const source = sourcesCache.find((item) => item.id === right.source_id); return `<div class="rights-box"><div><strong>${escapeHtml(source?.name || `Fonte ${right.source_id}`)}</strong><small>Estado: ${escapeHtml(right.rights_status)} · Comercial: ${right.commercial_allowed ? "permitido" : "bloqueado"}</small></div><div class="rights-form"><select class="rights-status" data-source="${right.source_id}"><option value="unknown">Desconhecido</option><option value="own">Autoria própria</option><option value="authorized">Autorizado</option><option value="general_knowledge">Conhecimento geral</option><option value="protected">Protegido</option></select><input class="reviewer" data-source="${right.source_id}" placeholder="Revisor humano"><label class="check-line"><input class="rights-commercial" data-source="${right.source_id}" type="checkbox"> Uso comercial</label><button class="button button-secondary save-rights" data-source="${right.source_id}">Registrar revisão</button></div></div>`; }).join("") || `<span class="muted">Projeto sem fontes importadas.</span>`}</div>`;
    project.rights.forEach((right) => {
      const status = $(`.rights-status[data-source="${right.source_id}"]`, detail);
      if (status) status.value = right.rights_status;
      const reviewer = $(`.reviewer[data-source="${right.source_id}"]`, detail);
      if (reviewer) reviewer.value = right.reviewed_by || "";
      const commercial = $(`.rights-commercial[data-source="${right.source_id}"]`, detail);
      if (commercial) commercial.checked = right.commercial_allowed;
    });
  } catch (error) { notify(error.message, true); }
}

function renderQuality(quality) {
  const issues = quality.issues?.length ? `<div class="quality-issues">${quality.issues.map((issue) => `<div class="quality-issue ${issue.severity === "error" ? "error" : ""}">${escapeHtml(issue.message)}</div>`).join("")}</div>` : `<p class="muted">Nenhum problema estrutural encontrado.</p>`;
  return `<div class="status-label ${quality.passed ? "ok" : "error"}">Qualidade: ${quality.score}/100 · ${quality.passed ? "aprovado" : "revisar"}</div>${issues}`;
}

async function loadProducts() {
  try {
    const products = await api("/api/products");
    $("#products-list").innerHTML = products.length ? products.map((product) =>
      `<article class="product-card"><div class="product-cover">EBOOK</div><strong>${escapeHtml(product.title)}</strong><small>${escapeHtml(product.template)} · ${escapeHtml(product.status)}</small><small>${new Date(product.created_at).toLocaleString("pt-BR")}</small>${product.content_complete ? `<a href="${escapeHtml(product.download_url)}" target="_blank" rel="noopener">Abrir PDF ↗</a>` : `<small class="status-label error">Download bloqueado: capítulos incompletos</small>`}</article>`
    ).join("") : "Nenhum produto gerado.";
  } catch (error) { notify(error.message, true); }
}

async function analyzeKnowledge() {
  try {
    const result = await api("/api/knowledge/analyze", { method: "POST" });
    const opportunities = result.opportunities || [];
    $("#dashboard-opportunities").innerHTML = opportunities.map((item) =>
      `<div class="opportunity-row"><strong>${escapeHtml(item.topic)} · ${item.source_count} fonte(s)</strong>${escapeHtml(item.opportunity)}</div>`
    ).join("") + (result.repeated_concepts || []).map((item) =>
      `<div class="opportunity-row"><strong>Conceito recorrente: ${escapeHtml(item.concept)} · ${item.source_count} fontes</strong>${item.occurrences} ocorrência(s) no acervo.</div>`
    ).join("") || `<div class="opportunity-row">Importe documentos com texto para mapear oportunidades.</div>`;
    await loadTopics();
    notify(`Análise concluída: ${result.analyzed} documentos e ${result.assignments} relações temáticas.`);
  } catch (error) { notify(error.message, true); }
}

$$(".nav-item").forEach((button) => button.addEventListener("click", () => setView(button.dataset.view)));
$$("[data-go]").forEach((button) => button.addEventListener("click", () => setView(button.dataset.go)));
$("#refresh-button").addEventListener("click", () => { loadDashboard(); if (activeView === "library") loadSources(); });
$("#pick-folder").addEventListener("click", beginFolderPicker);
$("#import-folder").addEventListener("click", startImport);
$("#source-search").addEventListener("input", () => { window.clearTimeout(loadSources.timer); loadSources.timer = window.setTimeout(loadSources, 250); });
$("#analyze-button").addEventListener("click", analyzeKnowledge);
$("#jobs-refresh").addEventListener("click", loadJobs);
$("#project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const sourceIds = $$(".project-source:checked", $("#project-source-options")).map((input) => Number(input.value));
  const payload = Object.fromEntries(form.entries());
  payload.source_ids = [...new Set(sourceIds)];
  try {
    const project = await api("/api/projects", { method: "POST", body: JSON.stringify(payload) });
    currentProjectId = project.id;
    await loadProjects();
    await loadProjectDetail(project.id);
    notify("Plano editorial criado. Gere o rascunho e revise seus capítulos.");
  } catch (error) { notify(error.message, true); }
});

document.addEventListener("click", async (event) => {
  const projectButton = event.target.closest("[data-project-id]");
  if (projectButton) { loadProjectDetail(Number(projectButton.dataset.projectId)); return; }
  const cancel = event.target.closest(".cancel-job");
  if (cancel) {
    try { await api(`/api/jobs/${cancel.dataset.id}/cancel`, { method: "POST" }); notify("Cancelamento solicitado."); loadJobs(); }
    catch (error) { notify(error.message, true); }
    return;
  }
  const saveButton = event.target.closest(".save-chapter");
  if (saveButton) {
    const card = saveButton.closest(".chapter-card");
    const lines = (selector) => $(selector, card).value.split("\n").map((value) => value.trim()).filter(Boolean);
    try {
      await api(`/api/chapters/${saveButton.dataset.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: $(".chapter-title", card).value,
          content: $(".chapter-content", card).value,
          provenance: $(".chapter-provenance", card).value,
          examples: lines(".chapter-examples"), exercises: lines(".chapter-exercises"),
          code_examples: $(".chapter-code", card).value.split(/\n---\n/).map((value) => value.trim()).filter(Boolean),
          tables: JSON.parse($(".chapter-tables", card).value || "[]"),
          references: lines(".chapter-references"),
        }),
      });
      notify("Capítulo salvo. A aprovação comercial foi reiniciada; execute o controle de qualidade novamente.");
      await loadProjects();
    } catch (error) { notify(error.message, true); }
    return;
  }
  const rightsButton = event.target.closest(".save-rights");
  if (rightsButton) {
    const sourceId = rightsButton.dataset.source;
    const status = $(`.rights-status[data-source="${sourceId}"]`).value;
    const commercial = $(`.rights-commercial[data-source="${sourceId}"]`).checked;
    const reviewer = $(`.reviewer[data-source="${sourceId}"]`).value.trim();
    if (!reviewer) { notify("Informe quem realizou a revisão humana dos direitos.", true); return; }
    try {
      await api(`/api/projects/${currentProjectId}/rights/${sourceId}`, {
        method: "PUT",
        body: JSON.stringify({
          rights_status: status, commercial_allowed: commercial, human_approved: true,
          reviewed_by: reviewer, notes: "",
        }),
      });
      notify("Revisão de direitos registrada."); await loadProjectDetail(currentProjectId);
    } catch (error) { notify(error.message, true); }
    return;
  }
  if (event.target.id === "close-project") { $("#project-detail").hidden = true; currentProjectId = null; }
  if (event.target.id === "generate-draft") {
    try { await api(`/api/projects/${currentProjectId}/generate`, { method: "POST" }); await loadProjects(); notify("Capítulos gerados pelo provedor configurado. Revise antes de publicar."); }
    catch (error) { notify(error.message, true); }
  }
  if (event.target.id === "run-quality") {
    try {
      const result = await api(`/api/projects/${currentProjectId}/quality`, { method: "POST" });
      $("#quality-summary").innerHTML = renderQuality(result);
      notify(result.passed ? "Controle de qualidade aprovado; a publicação ainda exige aprovação humana." : "Controle de qualidade encontrou itens para revisão.", !result.passed);
      await loadProjects();
    } catch (error) { notify(error.message, true); }
  }
  if (event.target.id === "approve-project") {
    const approvedBy = window.prompt("Nome de quem está aprovando a publicação comercial:");
    if (!approvedBy) return;
    try { await api(`/api/projects/${currentProjectId}/approve`, { method: "POST", body: JSON.stringify({ approved_by: approvedBy }) }); notify("Aprovação humana comercial registrada."); await loadProjects(); }
    catch (error) { notify(error.message, true); }
  }
  if (event.target.id === "export-draft" || event.target.id === "export-commercial") {
    const commercial = event.target.id === "export-commercial";
    try {
      const product = await api(`/api/projects/${currentProjectId}/export`, {
        method: "POST",
        body: JSON.stringify({ template: $("#pdf-template").value, commercial }),
      });
      notify(`PDF validado e adicionado ao catálogo (${product.pages} páginas).`);
      await loadProducts(); await loadDashboard();
    } catch (error) { notify(error.message, true); }
  }
});

loadDashboard();
