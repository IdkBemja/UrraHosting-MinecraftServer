const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

function authHeaders(extra) {
  return Object.assign({ "X-CSRFToken": csrfToken }, extra || {});
}

async function apiFetch(path, options) {
  const opts = options || {};
  opts.headers = authHeaders(opts.headers);
  const response = await fetch(path, opts);
  let data = null;
  try {
    data = await response.json();
  } catch (err) {
    data = null;
  }
  return { ok: response.ok, status: response.status, data };
}

/* ---------------------------------------------------------------------- */
/* Tabs                                                                    */
/* ---------------------------------------------------------------------- */

const tabButtons = Array.from(document.querySelectorAll(".tab-btn"));
const tabPanels = new Map(
  Array.from(document.querySelectorAll(".tab-panel")).map((panel) => [panel.id, panel])
);
const tabLoaders = {};
const loadedTabs = new Set();

function activateTab(name, { focus = false } = {}) {
  for (const btn of tabButtons) {
    const isActive = btn.dataset.tab === name;
    btn.setAttribute("aria-selected", String(isActive));
    btn.tabIndex = isActive ? 0 : -1;
    if (isActive && focus) btn.focus();
  }
  for (const [id, panel] of tabPanels) {
    const isActive = id === `tab-${name}`;
    panel.hidden = !isActive;
    panel.classList.toggle("is-hidden", !isActive);
  }
  if (!loadedTabs.has(name) && tabLoaders[name]) {
    loadedTabs.add(name);
    tabLoaders[name]();
  } else if (tabLoaders[name] && (name === "activity" || name === "software")) {
    tabLoaders[name]();
  }
}

for (const btn of tabButtons) {
  btn.addEventListener("click", () => activateTab(btn.dataset.tab));
}

document.querySelector(".tab-bar")?.addEventListener("keydown", (event) => {
  if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  const currentIndex = tabButtons.findIndex((b) => b.getAttribute("aria-selected") === "true");
  let nextIndex = currentIndex;
  if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + tabButtons.length) % tabButtons.length;
  if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % tabButtons.length;
  if (event.key === "Home") nextIndex = 0;
  if (event.key === "End") nextIndex = tabButtons.length - 1;
  event.preventDefault();
  activateTab(tabButtons[nextIndex].dataset.tab, { focus: true });
});

/* ---------------------------------------------------------------------- */
/* Confirm dialog                                                          */
/* ---------------------------------------------------------------------- */

const confirmDialog = document.getElementById("confirmDialog");
const confirmDialogTitle = document.getElementById("confirmDialogTitle");
const confirmDialogBody = document.getElementById("confirmDialogBody");
const confirmDialogAccept = document.getElementById("confirmDialogAccept");
const confirmDialogCancel = document.getElementById("confirmDialogCancel");
let confirmResolver = null;
let confirmTrigger = null;

function askConfirm(title, message) {
  confirmDialogTitle.textContent = title;
  confirmDialogBody.textContent = message;
  confirmDialog.classList.remove("is-hidden");
  confirmTrigger = document.activeElement;
  confirmDialogAccept.focus();
  return new Promise((resolve) => {
    confirmResolver = resolve;
  });
}

function closeConfirm(result) {
  confirmDialog.classList.add("is-hidden");
  if (confirmResolver) confirmResolver(result);
  confirmResolver = null;
  if (confirmTrigger && typeof confirmTrigger.focus === "function") confirmTrigger.focus();
}

confirmDialogAccept.addEventListener("click", () => closeConfirm(true));
confirmDialogCancel.addEventListener("click", () => closeConfirm(false));
confirmDialog.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeConfirm(false);
});

/* ---------------------------------------------------------------------- */
/* Overview / status                                                       */
/* ---------------------------------------------------------------------- */

const statusBadge = document.getElementById("statusBadge");
const containerStatus = document.getElementById("containerStatus");
const playersOnline = document.getElementById("playersOnline");
const uptimeValue = document.getElementById("uptimeValue");
const actionFeedback = document.getElementById("actionFeedback");
const commandForm = document.getElementById("commandForm");
const commandInput = document.getElementById("commandInput");
const logsBox = document.getElementById("logsBox");
const clearLogs = document.getElementById("clearLogs");
const copyLogsBtn = document.getElementById("copyLogs");
const logsSearch = document.getElementById("logsSearch");
const autoscrollToggle = document.getElementById("autoscrollToggle");

let uptimeSeconds = null;

function formatDuration(totalSeconds) {
  if (totalSeconds === null || Number.isNaN(totalSeconds)) return "--:--:--";
  const seconds = Math.max(0, Math.floor(totalSeconds));
  const hours = String(Math.floor(seconds / 3600)).padStart(2, "0");
  const minutes = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
  const secs = String(seconds % 60).padStart(2, "0");
  return `${hours}:${minutes}:${secs}`;
}

function formatBytes(bytes) {
  if (bytes === null || bytes === undefined) return "-";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }
  return `${value.toFixed(unitIndex === 0 ? 0 : 1)} ${units[unitIndex]}`;
}

function renderUptime() {
  if (uptimeValue) uptimeValue.textContent = formatDuration(uptimeSeconds);
}

setInterval(() => {
  if (uptimeSeconds !== null) {
    uptimeSeconds += 1;
    renderUptime();
  }
}, 1000);

async function fetchStatus() {
  const { ok, data } = await apiFetch("/api/status");
  if (!ok || !data) return;

  if (statusBadge) {
    statusBadge.textContent = data.running ? "En linea" : "Desconectado";
    statusBadge.classList.toggle("online", Boolean(data.running));
    statusBadge.classList.toggle("offline", !data.running);
  }
  if (containerStatus) containerStatus.textContent = data.container_status || "unknown";
  if (playersOnline) {
    playersOnline.textContent =
      data.players_online !== null && data.players_max !== null
        ? `${data.players_online} / ${data.players_max}`
        : "- / -";
  }
  uptimeSeconds = data.running ? data.uptime_seconds : null;
  renderUptime();
}

async function loadOverview() {
  const { ok, data } = await apiFetch("/api/overview");
  if (!ok || !data) return;

  setText("ovServerType", data.server_type);
  setText("ovMcVersion", data.minecraft_version);
  setText("ovJavaVersion", data.java_version);
  setText("ovServerJar", data.server_jar);
  if (data.connection) {
    const endpoint = data.connection.kind === "domain" ? data.connection.address : `${data.connection.address}:${data.connection.port}`;
    setText("ovConnectAddress", endpoint);
    setText("ovConnectHint", data.connection.kind === "domain" ? `Dominio de Minecraft (puerto ${data.connection.port})` : "Direccion IP y puerto de Minecraft");
  }
  setText("ovCpuLimit", data.resources ? `${data.resources.server_cpu_limit} vCPU` : "-");
  setText("ovMemLimit", data.resources ? data.resources.server_memory_limit : "-");
  if (data.storage) {
    const used = formatBytes(data.storage.usage_bytes);
    const quota = data.storage.quota_bytes ? formatBytes(data.storage.quota_bytes) : "sin limite";
    setText("ovStorage", `${used} / ${quota}`);
  }
}

function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value === null || value === undefined || value === "" ? "-" : String(value);
}

async function performAction(action) {
  if (actionFeedback) {
    actionFeedback.textContent = `Ejecutando accion: ${action}...`;
    actionFeedback.classList.remove("error", "ok");
  }

  if (action === "stop" || action === "restart") {
    const confirmed = await askConfirm(
      action === "stop" ? "Detener servidor" : "Reiniciar servidor",
      action === "stop"
        ? "El servidor guardara el mundo y se detendra. Los jugadores conectados seran desconectados."
        : "El servidor se detendra y volvera a iniciar. Los jugadores conectados seran desconectados brevemente."
    );
    if (!confirmed) {
      if (actionFeedback) actionFeedback.textContent = "";
      return;
    }
  }

  const { ok, data } = await apiFetch("/api/container", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action }),
  });

  if (actionFeedback) {
    actionFeedback.textContent = ok ? "Accion completada" : (data && data.error) || "Error al ejecutar la accion";
    actionFeedback.classList.toggle("ok", ok);
    actionFeedback.classList.toggle("error", !ok);
  }
  await fetchStatus();
  await loadOverview();
}

for (const button of document.querySelectorAll("[data-action]")) {
  button.addEventListener("click", () => performAction(button.dataset.action));
}

/* ---------------------------------------------------------------------- */
/* Console                                                                 */
/* ---------------------------------------------------------------------- */

async function sendCommand(event) {
  event.preventDefault();
  const command = commandInput.value.trim();
  if (!command) return;

  appendLogLine(`[cmd] ${command}`);
  const { ok, data } = await apiFetch("/api/command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ command }),
  });
  appendLogLine(`[rcon] ${(data && (data.output || data.error)) || "Sin salida"}`);
  if (!ok) appendLogLine("[rcon] la respuesta anterior indica un error");
  commandInput.value = "";
  commandInput.focus();
}

function appendLogLine(line) {
  const atBottom = logsBox.scrollHeight - logsBox.scrollTop - logsBox.clientHeight < 30;
  const lineEl = document.createElement("div");
  lineEl.textContent = line;
  lineEl.dataset.logLine = "1";
  logsBox.appendChild(lineEl);
  applySearchFilter();
  if (autoscrollToggle.checked && atBottom) {
    logsBox.scrollTop = logsBox.scrollHeight;
  }
}

function applySearchFilter() {
  const term = logsSearch.value.trim().toLowerCase();
  for (const lineEl of logsBox.querySelectorAll("[data-log-line]")) {
    const text = lineEl.textContent;
    const matches = !term || text.toLowerCase().includes(term);
    lineEl.style.display = matches ? "" : "none";
  }
}

logsSearch?.addEventListener("input", applySearchFilter);

copyLogsBtn?.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(logsBox.textContent);
    copyLogsBtn.textContent = "Copiado!";
    setTimeout(() => (copyLogsBtn.textContent = "Copiar"), 1500);
  } catch (err) {
    copyLogsBtn.textContent = "No se pudo copiar";
    setTimeout(() => (copyLogsBtn.textContent = "Copiar"), 1500);
  }
});

function initLogsStream() {
  const source = new EventSource("/api/logs/stream");
  source.onmessage = (event) => appendLogLine(event.data);
  source.onerror = () => {
    appendLogLine("[stream] reconectando logs...");
    source.close();
    setTimeout(initLogsStream, 2500);
  };
}

if (commandForm) commandForm.addEventListener("submit", sendCommand);
if (clearLogs && logsBox) {
  clearLogs.addEventListener("click", () => {
    logsBox.textContent = "";
  });
}

/* ---------------------------------------------------------------------- */
/* Files                                                                    */
/* ---------------------------------------------------------------------- */

const fileCategory = document.getElementById("fileCategory");
const filePathBreadcrumb = document.getElementById("filePathBreadcrumb");
const fileQuota = document.getElementById("fileQuota");
const fileTableBody = document.getElementById("fileTableBody");
const filesEmptyState = document.getElementById("filesEmptyState");
const dropZone = document.getElementById("dropZone");
const fileInput = document.getElementById("fileInput");
const uploadProgressWrap = document.getElementById("uploadProgressWrap");
const uploadProgress = document.getElementById("uploadProgress");
const uploadProgressLabel = document.getElementById("uploadProgressLabel");

let currentFilePath = "";

async function loadFiles() {
  const category = fileCategory.value;
  const params = new URLSearchParams({ path: currentFilePath });
  const { ok, data } = await apiFetch(`/api/files/${category}?${params.toString()}`);
  if (!ok || !data) return;

  filePathBreadcrumb.textContent = `/${category}/${currentFilePath}`;
  fileQuota.textContent =
    data.quota_bytes != null ? `${formatBytes(data.usage_bytes)} / ${formatBytes(data.quota_bytes)}` : "";

  fileTableBody.innerHTML = "";
  filesEmptyState.classList.toggle("is-hidden", data.entries.length > 0);

  if (currentFilePath) {
    const upRow = document.createElement("tr");
    const upCell = document.createElement("td");
    upCell.colSpan = 4;
    const upLink = document.createElement("button");
    upLink.className = "link-like";
    upLink.type = "button";
    upLink.textContent = ".. (subir un nivel)";
    upLink.addEventListener("click", () => {
      const parts = currentFilePath.split("/").filter(Boolean);
      parts.pop();
      currentFilePath = parts.join("/");
      loadFiles();
    });
    upCell.appendChild(upLink);
    upRow.appendChild(upCell);
    fileTableBody.appendChild(upRow);
  }

  for (const entry of data.entries) {
    const row = document.createElement("tr");

    const nameCell = document.createElement("td");
    if (entry.is_dir) {
      const link = document.createElement("button");
      link.className = "link-like";
      link.type = "button";
      link.textContent = `${entry.name}/`;
      link.addEventListener("click", () => {
        currentFilePath = entry.path;
        loadFiles();
      });
      nameCell.appendChild(link);
    } else {
      nameCell.textContent = entry.name;
    }
    row.appendChild(nameCell);

    const sizeCell = document.createElement("td");
    sizeCell.textContent = entry.is_dir ? "-" : formatBytes(entry.size);
    row.appendChild(sizeCell);

    const modifiedCell = document.createElement("td");
    modifiedCell.textContent = new Date(entry.modified_at * 1000).toLocaleString();
    row.appendChild(modifiedCell);

    const actionsCell = document.createElement("td");
    actionsCell.className = "row-actions";
    if (!entry.is_dir) {
      const downloadLink = document.createElement("a");
      downloadLink.className = "btn ghost";
      downloadLink.href = `/api/files/${category}/download?${new URLSearchParams({ path: entry.path })}`;
      downloadLink.textContent = "Descargar";
      actionsCell.appendChild(downloadLink);
    }
    const deleteBtn = document.createElement("button");
    deleteBtn.className = "btn ghost";
    deleteBtn.type = "button";
    deleteBtn.textContent = "Eliminar";
    deleteBtn.addEventListener("click", () => deleteFile(category, entry.path, entry.name));
    actionsCell.appendChild(deleteBtn);
    row.appendChild(actionsCell);

    fileTableBody.appendChild(row);
  }
}

async function deleteFile(category, path, name) {
  const confirmed = await askConfirm("Eliminar archivo", `Se eliminara "${name}" de forma permanente. ¿Continuar?`);
  if (!confirmed) return;
  const { ok, data } = await apiFetch(`/api/files/${category}/delete`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path }),
  });
  if (!ok) {
    window.alert((data && data.error) || "No se pudo eliminar el archivo");
  }
  loadFiles();
}

function uploadFile(file) {
  const category = fileCategory.value;
  const formData = new FormData();
  formData.append("file", file);
  formData.append("path", currentFilePath);

  const doUpload = (overwrite) => {
    if (overwrite) formData.set("overwrite", "true");
    uploadProgressWrap.classList.remove("is-hidden");
    uploadProgress.value = 0;
    uploadProgressLabel.textContent = `Subiendo ${file.name}...`;

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/files/${category}/upload`);
    xhr.setRequestHeader("X-CSRFToken", csrfToken);
    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        uploadProgress.value = Math.round((event.loaded / event.total) * 100);
      }
    });
    xhr.onload = async () => {
      uploadProgressWrap.classList.add("is-hidden");
      let payload = {};
      try {
        payload = JSON.parse(xhr.responseText);
      } catch (err) {
        payload = {};
      }
      if (xhr.status === 400 && /ya existe/i.test(payload.error || "")) {
        const confirmed = await askConfirm("Sobrescribir archivo", `"${file.name}" ya existe. ¿Sobrescribir?`);
        if (confirmed) doUpload(true);
        return;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        loadFiles();
      } else {
        window.alert(payload.error || "No se pudo subir el archivo");
      }
    };
    xhr.onerror = () => {
      uploadProgressWrap.classList.add("is-hidden");
      window.alert("Error de red durante la subida");
    };
    xhr.send(formData);
  };

  doUpload(false);
}

fileCategory?.addEventListener("change", () => {
  currentFilePath = "";
  loadFiles();
});

fileInput?.addEventListener("change", () => {
  if (fileInput.files.length > 0) uploadFile(fileInput.files[0]);
  fileInput.value = "";
});

dropZone?.addEventListener("click", () => fileInput.click());
dropZone?.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
dropZone?.addEventListener("dragover", (event) => {
  event.preventDefault();
  dropZone.classList.add("is-dragover");
});
dropZone?.addEventListener("dragleave", () => dropZone.classList.remove("is-dragover"));
dropZone?.addEventListener("drop", (event) => {
  event.preventDefault();
  dropZone.classList.remove("is-dragover");
  const file = event.dataTransfer.files[0];
  if (file) uploadFile(file);
});

/* ---------------------------------------------------------------------- */
/* Software / catalog                                                      */
/* ---------------------------------------------------------------------- */

let selectedCatalogType = "paper";
const softwareCards = Array.from(document.querySelectorAll(".software-card"));
const catalogSearch = document.getElementById("catalogSearch");
const installForm = document.getElementById("installForm");
const catalogVersion = document.getElementById("catalogVersion");
const catalogRestart = document.getElementById("catalogRestart");
const installButton = document.getElementById("installButton");
const installFeedback = document.getElementById("installFeedback");

async function loadCatalogVersions() {
  if (!catalogVersion) return;
  catalogVersion.innerHTML = "";
  installFeedback.textContent = "Buscando versiones disponibles...";
  installFeedback.classList.remove("error", "ok");
  catalogSearch.disabled = true;
  const { ok, data } = await apiFetch(`/api/catalog/${selectedCatalogType}/versions`);
  catalogSearch.disabled = false;
  if (!ok || !data) {
    installFeedback.textContent = (data && data.error) || "No se pudieron cargar las versiones.";
    installFeedback.classList.add("error");
    return;
  }
  for (const version of data.versions) {
    const option = document.createElement("option");
    option.value = version;
    option.textContent = version;
    catalogVersion.appendChild(option);
  }
  installForm.classList.remove("is-hidden");
  installFeedback.textContent = `${data.versions.length} versiones disponibles para ${selectedCatalogType}.`;
  installFeedback.classList.add("ok");
}

async function loadInstallationDetails() {
  const { ok, data } = await apiFetch("/api/catalog/installation");
  if (!ok || !data) return;
  const installation = data.installation;
  setText("instServerType", installation ? installation.server_type : "sin instalar aun");
  setText("instVersion", installation ? installation.version : "-");
  setText("instJava", installation ? installation.java_version : "-");
  setText("instChecksum", installation && installation.checksum ? installation.checksum.slice(0, 16) + "..." : "-");
  setText("instDate", installation ? installation.installed_at : "-");
}

for (const card of softwareCards) {
  card.addEventListener("click", () => {
    selectedCatalogType = card.dataset.software;
    for (const item of softwareCards) {
      const selected = item === card;
      item.classList.toggle("is-selected", selected);
      item.setAttribute("aria-selected", String(selected));
    }
    installForm.classList.add("is-hidden");
    installFeedback.textContent = "Pulsa Buscar versiones para consultar el catalogo.";
    installFeedback.classList.remove("error", "ok");
  });
}
catalogSearch?.addEventListener("click", loadCatalogVersions);

installButton?.addEventListener("click", async () => {
  const type = selectedCatalogType;
  const version = catalogVersion.value;
  if (!version) return;

  const confirmed = await askConfirm(
    "Instalar servidor",
    `Se descargara ${type} ${version} y reemplazara el jar activo. Esta accion no se puede deshacer.` +
      (catalogRestart.checked ? " El servidor se reiniciara automaticamente al terminar." : "")
  );
  if (!confirmed) return;

  installFeedback.textContent = "Instalando, esto puede tardar unos segundos...";
  installFeedback.classList.remove("error", "ok");
  installButton.disabled = true;

  const { ok, data } = await apiFetch("/api/catalog/install", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ server_type: type, version, restart: catalogRestart.checked }),
  });

  installButton.disabled = false;
  if (ok) {
    installFeedback.textContent = data.java_warning ? `Instalado. ${data.java_warning}` : "Instalado correctamente.";
    installFeedback.classList.add("ok");
  } else {
    installFeedback.textContent = (data && data.error) || "No se pudo instalar";
    installFeedback.classList.add("error");
  }
  loadInstallationDetails();
  loadOverview();
});

/* ---------------------------------------------------------------------- */
/* Settings                                                                 */
/* ---------------------------------------------------------------------- */

const SETTINGS_LABELS = {
  instance_id: "ID de instancia",
  server_port: "Puerto del servidor",
  dashboard_port: "Puerto del panel",
  server_type: "Distribucion",
  minecraft_version: "Version Minecraft",
  java_version: "Java",
  max_players: "Jugadores maximos",
  motd: "MOTD",
  online_mode: "Modo online",
  difficulty: "Dificultad",
  gamemode: "Modo de juego",
  level_name: "Nombre del mundo",
  app_user: "Usuario del panel",
  max_upload_mb: "Subida maxima (MB)",
  session_cookie_secure: "Cookie de sesion segura",
  debug: "Modo debug",
};

async function loadSettings() {
  const { ok, data } = await apiFetch("/api/config");
  if (!ok || !data) return;
  const container = document.getElementById("settingsDetails");
  container.innerHTML = "";
  for (const [key, label] of Object.entries(SETTINGS_LABELS)) {
    const wrap = document.createElement("div");
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = String(data[key]);
    wrap.appendChild(dt);
    wrap.appendChild(dd);
    container.appendChild(wrap);
  }
}

/* ---------------------------------------------------------------------- */
/* Activity                                                                 */
/* ---------------------------------------------------------------------- */

async function loadActivity() {
  const { ok, data } = await apiFetch("/api/activity");
  if (!ok || !data) return;
  const list = document.getElementById("activityList");
  const emptyState = document.getElementById("activityEmptyState");
  list.innerHTML = "";
  emptyState.classList.toggle("is-hidden", data.entries.length > 0);

  for (const entry of data.entries) {
    const item = document.createElement("li");
    const time = document.createElement("time");
    time.textContent = entry.timestamp;
    const text = document.createElement("span");
    const detailText = entry.detail && Object.keys(entry.detail).length ? ` - ${JSON.stringify(entry.detail)}` : "";
    text.textContent = `${entry.action}${detailText}`;
    item.appendChild(time);
    item.appendChild(text);
    list.appendChild(item);
  }
}

/* ---------------------------------------------------------------------- */
/* Users                                                                    */
/* ---------------------------------------------------------------------- */

const userForm = document.getElementById("userForm");
const usersList = document.getElementById("usersList");
const userFeedback = document.getElementById("userFeedback");

async function loadUsers() {
  if (!usersList) return;
  const { ok, data } = await apiFetch("/api/users");
  if (!ok || !data) return;
  usersList.innerHTML = "";
  for (const user of data.users) {
    const row = document.createElement("div");
    row.className = "user-row";
    const avatar = document.createElement("span");
    avatar.className = "user-avatar";
    avatar.textContent = user.username.slice(0, 1).toUpperCase();
    const info = document.createElement("div");
    info.className = "user-row-info";
    const name = document.createElement("strong");
    name.textContent = user.username;
    const meta = document.createElement("small");
    meta.textContent = user.active ? "Acceso activo" : "Acceso desactivado";
    info.append(name, meta);
    const role = document.createElement("span");
    role.className = "role-pill";
    role.textContent = user.role === "admin" ? "Administrador" : "Operador";
    const active = document.createElement("button");
    active.className = "btn ghost";
    active.type = "button";
    active.textContent = user.active ? "Desactivar" : "Activar";
    active.addEventListener("click", async () => {
      const confirmed = await askConfirm(user.active ? "Desactivar usuario" : "Activar usuario", `${user.active ? "Desactivaras" : "Activaras"} el acceso de ${user.username}.`);
      if (!confirmed) return;
      const response = await apiFetch(`/api/users/${encodeURIComponent(user.username)}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ active: !user.active }) });
      if (!response.ok) window.alert(response.data?.error || "No se pudo actualizar el usuario");
      loadUsers();
    });
    row.append(avatar, info, role, active);
    usersList.appendChild(row);
  }
}

userForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const username = document.getElementById("newUsername").value.trim();
  const password = document.getElementById("newPassword").value;
  const role = document.getElementById("newUserRole").value;
  const { ok, data } = await apiFetch("/api/users", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username, password, role }) });
  userFeedback.textContent = ok ? "Usuario creado correctamente." : (data?.error || "No se pudo crear el usuario.");
  userFeedback.className = `feedback ${ok ? "ok" : "error"}`;
  if (ok) { userForm.reset(); loadUsers(); }
});

/* ---------------------------------------------------------------------- */
/* Wiring                                                                   */
/* ---------------------------------------------------------------------- */

tabLoaders.overview = loadOverview;
tabLoaders.files = loadFiles;
tabLoaders.software = () => {
  loadInstallationDetails();
};
tabLoaders.settings = loadSettings;
tabLoaders.activity = loadActivity;
tabLoaders.users = loadUsers;

fetchStatus();
loadOverview();
setInterval(fetchStatus, 10000);
setInterval(() => {
  if (document.getElementById("tab-overview") && !document.getElementById("tab-overview").hidden) {
    loadOverview();
  }
}, 30000);
initLogsStream();
