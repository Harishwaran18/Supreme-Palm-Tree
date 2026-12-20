// PalmLink web client. No build step: plain ES modules, no dependencies.
const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

const state = {
  token: null,
  ws: null,
  wsReady: false,
  reconnectDelay: 1000,
  devices: [],
  active: null,
  info: null,
  caps: null,
  call: { state: "idle", number: null },
  notifications: [],
  threads: [],
  selectedThread: null,
  filesPath: null,
  apps: [],
  mirror: { mode: "web", running: false, frames: 0, lastFrame: 0, url: null },
  muted: false,
  speaker: false,
};

// ---------- helpers ----------

const esc = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function fmtBytes(bytes) {
  if (!bytes) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

function fmtWhen(value) {
  if (!value) return "";
  const date = new Date(value);
  const now = new Date();
  const sameDay = date.toDateString() === now.toDateString();
  return sameDay
    ? date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : date.toLocaleDateString([], { month: "short", day: "numeric" });
}

function toast(message, kind = "") {
  const node = document.createElement("div");
  node.className = `toast ${kind}`;
  node.textContent = message;
  $("#toasts").appendChild(node);
  setTimeout(() => node.remove(), 5200);
}

async function api(path, options = {}) {
  const { method = "GET", body, form } = options;
  const headers = { Authorization: `Bearer ${state.token}` };
  let payload;
  if (form) {
    payload = form;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const response = await fetch(`/api/v1${path}`, { method, headers, body: payload });
  if (response.status === 401) {
    lock();
    throw new Error("Session expired. Unlock again.");
  }
  const type = response.headers.get("content-type") || "";
  const data = type.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const message = (data && (data.message || data.detail)) || `Request failed (${response.status})`;
    throw new Error(typeof message === "string" ? message : JSON.stringify(message));
  }
  return data;
}

function requireDevice() {
  if (!state.active) {
    toast("Select a device first.", "error");
    return false;
  }
  return true;
}

// ---------- auth ----------

function lock() {
  localStorage.removeItem("palmlink.token");
  state.token = null;
  if (state.ws) state.ws.close();
  $("#app").classList.add("hidden");
  $("#login").classList.remove("hidden");
}

function readToken() {
  const params = new URLSearchParams(location.search);
  const fromUrl = params.get("token");
  if (fromUrl) {
    localStorage.setItem("palmlink.token", fromUrl);
    params.delete("token");
    const query = params.toString();
    history.replaceState(null, "", `${location.pathname}${query ? `?${query}` : ""}`);
    return fromUrl;
  }
  return localStorage.getItem("palmlink.token");
}

async function boot() {
  state.token = readToken();
  if (!state.token) {
    $("#login").classList.remove("hidden");
    return;
  }
  try {
    await api("/session");
  } catch (error) {
    if (String(error.message).includes("Unlock")) return;
    toast(error.message, "error");
    lock();
    return;
  }
  $("#login").classList.add("hidden");
  $("#app").classList.remove("hidden");
  connectSocket();
  await refreshDevices();
  setInterval(() => {
    if (!state.wsReady) refreshDevices().catch(() => {});
  }, 8000);
}

// ---------- websocket ----------

function connectSocket() {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(
    `${scheme}://${location.host}/api/v1/ws?token=${encodeURIComponent(state.token)}`
  );
  socket.binaryType = "blob";
  state.ws = socket;

  socket.addEventListener("open", () => {
    state.wsReady = true;
    state.reconnectDelay = 1000;
  });
  socket.addEventListener("close", () => {
    state.wsReady = false;
    state.mirror.running = false;
    updateMirrorUi();
    if (state.token) {
      setTimeout(connectSocket, state.reconnectDelay);
      state.reconnectDelay = Math.min(15000, state.reconnectDelay * 1.6);
    }
  });
  socket.addEventListener("message", (event) => {
    if (typeof event.data !== "string") {
      renderFrame(event.data);
      return;
    }
    let payload;
    try {
      payload = JSON.parse(event.data);
    } catch {
      return;
    }
    handleEvent(payload);
  });
}

function handleEvent({ type, data }) {
  if (type === "devices") {
    state.devices = data.devices || [];
    if (data.active) state.active = data.active;
    renderDevices();
    renderConnection();
  } else if (type === "active") {
    state.active = data.serial;
    renderDevices();
    loadDeviceDetails();
  } else if (type === "call") {
    applyCall(data);
  } else if (type === "notifications") {
    if (data.serial && state.active && data.serial !== state.active) return;
    state.notifications = data.items || [];
    renderNotifications();
  } else if (type === "status") {
    if (data.serial && state.active && data.serial !== state.active) return;
    renderInfo(data);
  } else if (type === "mirror.state") {
    state.mirror.running = Boolean(data.running);
    updateMirrorUi();
  } else if (type === "mirror.error") {
    state.mirror.running = false;
    updateMirrorUi();
    toast(data.message || "Mirror stopped.", "error");
  }
}

// ---------- devices ----------

async function refreshDevices() {
  const data = await api("/devices");
  state.devices = data.devices || [];
  if (data.active) state.active = data.active;
  if (!state.active) {
    const ready = state.devices.find((device) => device.ready);
    if (ready) state.active = ready.serial;
  }
  renderDevices();
  renderConnection();
  if (state.active) await loadDeviceDetails();
}

function renderConnection() {
  const device = state.devices.find((item) => item.serial === state.active);
  const dot = $("#conn-dot");
  const label = $("#conn-label");
  if (device && device.ready) {
    dot.className = "dot online";
    label.textContent = `${device.label} · ${device.serial}`;
  } else if (device) {
    dot.className = "dot offline";
    label.textContent = `${device.serial} · ${device.state}`;
  } else {
    dot.className = "dot offline";
    label.textContent = "No device";
  }
}

function renderDevices() {
  const list = $("#device-list");
  $("#device-count").textContent = String(state.devices.length);
  if (!state.devices.length) {
    list.innerHTML = '<li class="empty">No devices. Plug in a phone or connect over Wi-Fi.</li>';
    return;
  }
  list.innerHTML = state.devices
    .map(
      (device) => `
      <li class="device-item ${device.serial === state.active ? "active" : ""}" data-serial="${esc(
        device.serial
      )}">
        <div class="grow">
          <div class="name">${esc(device.label)}</div>
          <div class="serial">${esc(device.serial)} · ${esc(device.kind)}</div>
        </div>
        <span class="state ${device.ready ? "ready" : ""}">${esc(device.state)}</span>
      </li>`
    )
    .join("");
}

async function loadDeviceDetails() {
  if (!state.active) return;
  try {
    const [info, caps] = await Promise.all([
      api(`/devices/${encodeURIComponent(state.active)}/info`),
      api(`/devices/${encodeURIComponent(state.active)}/capabilities`),
    ]);
    state.info = info;
    state.caps = caps;
    renderInfo(info);
    renderCaps(caps);
  } catch (error) {
    toast(error.message, "error");
  }
}

function renderInfo(info) {
  if (!info) return;
  const battery = info.battery || {};
  const storage = info.storage || {};
  const usedPct = storage.total_bytes
    ? Math.round((storage.used_bytes / storage.total_bytes) * 100)
    : 0;
  const cells = [
    ["Model", info.model || "—"],
    ["Android", `${info.android_version || "?"} (SDK ${info.sdk || "?"})`],
    ["Screen", `${info.screen_width}×${info.screen_height}`],
    ["IP address", info.ip_address || "—"],
    [
      "Battery",
      `${battery.level ?? 0}%`,
      `${battery.status || "unknown"}${
        battery.temperature_c ? ` · ${battery.temperature_c}°C` : ""
      }`,
    ],
    ["Storage", `${fmtBytes(storage.used_bytes)} / ${fmtBytes(storage.total_bytes)}`],
  ];
  $("#info-body").innerHTML =
    cells
      .map(
        ([label, value, sub]) => `
      <div class="info-cell">
        <div class="label">${esc(label)}</div>
        <div class="value">${esc(value)}</div>
        ${sub ? `<div class="sub">${esc(sub)}</div>` : ""}
      </div>`
      )
      .join("") +
    `<div class="info-cell" style="grid-column: 1 / -1">
       <div class="label">Storage used</div>
       <div class="battery-bar"><span style="width:${usedPct}%"></span></div>
     </div>`;
}

function renderCaps(caps) {
  if (!caps) return;
  const entries = [
    ["notifications", "Notifications"],
    ["sms_read", "SMS history"],
    ["call_control", "Call control"],
    ["clipboard_read", "Clipboard read"],
    ["clipboard_write", "Clipboard write"],
    ["files", "File transfer"],
    ["apps", "App control"],
    ["scrcpy", "Native mirror (scrcpy)"],
  ];
  const rows = entries
    .map(
      ([key, label]) => `
      <div class="cap ${caps[key] ? "on" : ""}">
        <span class="flag"></span>${esc(label)}
      </div>`
    )
    .join("");
  const notes = (caps.notes || [])
    .map((note) => `<div class="cap-note">${esc(note)}</div>`)
    .join("");
  $("#caps-body").innerHTML = rows + notes;
}

// ---------- mirror ----------

function renderFrame(blob) {
  const image = $("#screen");
  const url = URL.createObjectURL(blob);
  const previous = state.mirror.url;
  image.onload = () => {
    if (previous) URL.revokeObjectURL(previous);
  };
  state.mirror.url = url;
  image.src = url;
  $("#screen-placeholder").classList.add("hidden");

  const now = performance.now();
  if (state.mirror.lastFrame && now - state.mirror.lastFrame < 2000) {
    state.mirror.frames += 1;
    const fps = (state.mirror.frames * 1000) / (now - state.mirror.lastFrame);
    $("#screen-badge").textContent = `${image.naturalWidth}×${image.naturalHeight} · ${fps.toFixed(
      1
    )} fps`;
  } else {
    state.mirror.lastFrame = now;
    state.mirror.frames = 0;
  }
  $("#screen-badge").classList.remove("hidden");
}

function updateMirrorUi() {
  $("#btn-screen-toggle").textContent = state.mirror.running ? "Stop mirror" : "Start mirror";
  if (!state.mirror.running) {
    $("#screen-badge").classList.add("hidden");
  }
}

function startMirror() {
  if (!requireDevice()) return;
  if (!state.wsReady) {
    toast("Event stream is not connected yet.", "error");
    return;
  }
  if (state.mirror.mode === "native") {
    api(`/devices/${encodeURIComponent(state.active)}/mirror/start`, {
      method: "POST",
      body: { mode: "scrcpy" },
    })
      .then(() => toast("Native mirror window opened on this computer.", "ok"))
      .catch((error) => toast(error.message, "error"));
    return;
  }
  state.ws.send(JSON.stringify({ type: "mirror.start", serial: state.active }));
  state.mirror.running = true;
  updateMirrorUi();
}

function stopMirror() {
  if (state.wsReady) state.ws.send(JSON.stringify({ type: "mirror.stop" }));
  state.mirror.running = false;
  updateMirrorUi();
  api(`/devices/${encodeURIComponent(state.active)}/mirror/stop`, { method: "POST" }).catch(() => {});
}

function mapPoint(event) {
  const image = $("#screen");
  const rect = image.getBoundingClientRect();
  const naturalWidth = image.naturalWidth || 1;
  const naturalHeight = image.naturalHeight || 1;
  const scale = Math.min(rect.width / naturalWidth, rect.height / naturalHeight);
  const left = rect.left + (rect.width - naturalWidth * scale) / 2;
  const top = rect.top + (rect.height - naturalHeight * scale) / 2;
  return {
    x: Math.round(clamp((event.clientX - left) / scale, 0, naturalWidth)),
    y: Math.round(clamp((event.clientY - top) / scale, 0, naturalHeight)),
  };
}

function wireMirrorInput() {
  const image = $("#screen");
  let start = null;
  let moved = false;

  image.addEventListener("pointerdown", (event) => {
    if (!state.mirror.running) return;
    image.setPointerCapture(event.pointerId);
    start = mapPoint(event);
    moved = false;
  });

  image.addEventListener("pointermove", (event) => {
    if (!start) return;
    const point = mapPoint(event);
    if (Math.hypot(point.x - start.x, point.y - start.y) > 24) moved = true;
  });

  image.addEventListener("pointerup", async (event) => {
    if (!start) return;
    const end = mapPoint(event);
    const origin = start;
    start = null;
    if (!requireDevice()) return;
    const base = `/devices/${encodeURIComponent(state.active)}/input`;
    try {
      if (moved) {
        await api(`${base}/swipe`, {
          method: "POST",
          body: { x1: origin.x, y1: origin.y, x2: end.x, y2: end.y, duration_ms: 260 },
        });
      } else {
        await api(`${base}/tap`, { method: "POST", body: { x: end.x, y: end.y } });
      }
    } catch (error) {
      toast(error.message, "error");
    }
  });

  image.addEventListener(
    "wheel",
    async (event) => {
      if (!state.mirror.running || !state.active) return;
      event.preventDefault();
      const point = mapPoint(event);
      const distance = event.deltaY > 0 ? -420 : 420;
      api(`/devices/${encodeURIComponent(state.active)}/input/swipe`, {
        method: "POST",
        body: {
          x1: point.x,
          y1: point.y,
          x2: point.x,
          y2: clamp(point.y + distance, 0, image.naturalHeight || 2400),
          duration_ms: 180,
        },
      }).catch(() => {});
    },
    { passive: false }
  );
}

async function screenshot() {
  if (!requireDevice()) return;
  try {
    const response = await fetch(
      `/api/v1/devices/${encodeURIComponent(state.active)}/screenshot?token=${encodeURIComponent(
        state.token
      )}`
    );
    if (!response.ok) throw new Error("Screenshot failed");
    const blob = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `palmlink-${Date.now()}.png`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 4000);
  } catch (error) {
    toast(error.message, "error");
  }
}

// ---------- calls ----------

function applyCall(call) {
  state.call = { state: call.state || "idle", number: call.number || null };
  renderCall();
}

function renderCall() {
  const card = $("#call-card");
  const { state: callState, number } = state.call;
  card.className = `call-card ${callState}`;
  $("#call-state-label").textContent =
    callState === "ringing" ? "Incoming call" : callState === "offhook" ? "On call" : "Idle";
  $("#call-number").textContent =
    callState === "idle" ? "No active call" : number || "Unknown number";
  const active = callState !== "idle";
  $("#btn-answer").disabled = callState !== "ringing";
  $("#btn-end").disabled = !active;
  $("#btn-mute").disabled = !active;
  $("#btn-speaker").disabled = !active;
  $("#btn-mute").classList.toggle("primary", state.muted);
  $("#btn-speaker").classList.toggle("primary", state.speaker);
}

async function callAction(action, query = "") {
  if (!requireDevice()) return;
  try {
    const result = await api(`/devices/${encodeURIComponent(state.active)}/call/${action}${query}`, {
      method: "POST",
    });
    if (result && result.ok === false) {
      toast("The phone rejected that command. Try again on the device.", "error");
    }
    setTimeout(() => refreshCall(), 900);
  } catch (error) {
    toast(error.message, "error");
  }
}

async function refreshCall() {
  if (!state.active) return;
  try {
    applyCall(await api(`/devices/${encodeURIComponent(state.active)}/call`));
  } catch {
    /* transient */
  }
}

// ---------- notifications ----------

function renderNotifications() {
  const list = $("#notif-list");
  const badge = $("#notif-count");
  if (!state.notifications.length) {
    list.innerHTML = '<li class="empty">No notifications.</li>';
    badge.classList.add("hidden");
    return;
  }
  badge.textContent = String(state.notifications.length);
  badge.classList.remove("hidden");
  list.innerHTML = state.notifications
    .map(
      (item) => `
      <li class="list-item" data-package="${esc(item.package)}">
        <span class="avatar">${esc((item.title || item.package)[0] || "?")}</span>
        <div class="grow">
          <div class="title">${esc(item.title || item.package)}</div>
          <div class="body">${esc(item.text || "")}</div>
          <div class="serial small">${esc(item.package)}</div>
        </div>
        <span class="meta">${esc(fmtWhen(item.when))}</span>
      </li>`
    )
    .join("");
}

// ---------- messages ----------

async function loadThreads() {
  if (!requireDevice()) return;
  try {
    const data = await api(`/devices/${encodeURIComponent(state.active)}/messages?limit=120`);
    state.threads = data.threads || [];
    renderThreads();
  } catch (error) {
    $("#thread-list").innerHTML = `<li class="empty">${esc(error.message)}</li>`;
  }
}

function renderThreads() {
  const list = $("#thread-list");
  if (!state.threads.length) {
    list.innerHTML = '<li class="empty">No messages.</li>';
    return;
  }
  list.innerHTML = state.threads
    .map(
      (thread) => `
      <li class="list-item ${thread.address === state.selectedThread ? "active" : ""}"
          data-address="${esc(thread.address)}">
        <div class="grow">
          <div class="title">${esc(thread.address)}</div>
          <div class="body">${esc(thread.latest.body || "")}</div>
        </div>
      </li>`
    )
    .join("");
}

function openThread(address) {
  state.selectedThread = address;
  const thread = state.threads.find((item) => item.address === address);
  renderThreads();
  if (!thread) return;
  $("#conversation-head").textContent = `${address} · ${thread.count} messages`;
  $("#conversation-body").innerHTML = thread.messages
    .slice()
    .reverse()
    .map(
      (message) => `
      <div class="bubble ${message.incoming ? "in" : "out"}">${esc(message.body)}<time>${esc(
        fmtWhen(message.date)
      )}</time></div>`
    )
    .join("");
  const body = $("#conversation-body");
  body.scrollTop = body.scrollHeight;
}

async function sendSms(event) {
  event.preventDefault();
  const input = $("#sms-text");
  const body = input.value.trim();
  if (!body || !state.selectedThread || !requireDevice()) return;
  input.value = "";
  try {
    const result = await api(`/devices/${encodeURIComponent(state.active)}/messages`, {
      method: "POST",
      body: { to: state.selectedThread, body },
    });
    toast(result.delivered ? "Message sent." : result.hint || "Composer opened on the phone.", "ok");
    setTimeout(loadThreads, 1200);
  } catch (error) {
    toast(error.message, "error");
  }
}

// ---------- files ----------

async function loadFiles(path) {
  if (!requireDevice()) return;
  try {
    const query = path ? `?path=${encodeURIComponent(path)}` : "";
    const data = await api(`/devices/${encodeURIComponent(state.active)}/files${query}`);
    state.filesPath = data.path;
    $("#file-breadcrumb").textContent = data.path;
    const list = $("#file-list");
    const parentRow = data.parent
      ? `<li class="list-item" data-dir="${esc(data.parent)}"><span class="avatar">↑</span>
           <div class="grow"><div class="title">..</div></div></li>`
      : "";
    const rows = (data.entries || [])
      .map(
        (entry) => `
        <li class="list-item" ${entry.is_dir ? `data-dir="${esc(entry.path)}"` : `data-file="${esc(
          entry.path
        )}"`}>
          <span class="avatar ${entry.is_dir ? "dir" : ""}">${entry.is_dir ? "▸" : "≡"}</span>
          <div class="grow">
            <div class="title">${esc(entry.name)}</div>
            <div class="body">${entry.is_dir ? "Folder" : fmtBytes(entry.size)} · ${esc(
              entry.modified
            )}</div>
          </div>
          <button class="btn ghost sm" data-delete="${esc(entry.path)}" title="Delete">✕</button>
        </li>`
      )
      .join("");
    list.innerHTML = parentRow + (rows || '<li class="empty">Empty folder.</li>');
  } catch (error) {
    toast(error.message, "error");
  }
}

function downloadFile(path) {
  const url = `/api/v1/devices/${encodeURIComponent(state.active)}/files/download?path=${encodeURIComponent(
    path
  )}&token=${encodeURIComponent(state.token)}`;
  const link = document.createElement("a");
  link.href = url;
  link.download = "";
  link.click();
}

async function uploadFile(file) {
  if (!state.filesPath) return;
  const form = new FormData();
  form.append("path", `${state.filesPath}/${file.name}`);
  form.append("file", file);
  try {
    await api(`/devices/${encodeURIComponent(state.active)}/files/upload`, {
      method: "POST",
      form,
    });
    toast(`Uploaded ${file.name}.`, "ok");
    loadFiles(state.filesPath);
  } catch (error) {
    toast(error.message, "error");
  }
}

// ---------- apps ----------

async function loadApps() {
  if (!requireDevice()) return;
  try {
    const data = await api(`/devices/${encodeURIComponent(state.active)}/apps`);
    state.apps = data.apps || [];
    renderApps();
  } catch (error) {
    $("#app-list").innerHTML = `<li class="empty">${esc(error.message)}</li>`;
  }
}

function renderApps() {
  const query = ($("#app-search").value || "").toLowerCase();
  const filtered = state.apps.filter((app) => app.package.toLowerCase().includes(query));
  $("#app-list").innerHTML = filtered.length
    ? filtered
        .map(
          (app) => `
      <li class="list-item" data-app="${esc(app.package)}">
        <span class="avatar">${esc(app.package.replace(/^.*\./, "").slice(0, 2))}</span>
        <div class="grow"><div class="title">${esc(app.package)}</div>
          <div class="body">${app.system ? "System app" : "Installed app"}</div></div>
        <button class="btn ghost sm" data-stop="${esc(app.package)}" title="Force stop">Stop</button>
      </li>`
        )
        .join("")
    : '<li class="empty">No matching apps.</li>';
}

// ---------- events ----------

function wireEvents() {
  $("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const token = $("#login-token").value.trim();
    if (!token) return;
    localStorage.setItem("palmlink.token", token);
    state.token = token;
    await boot();
  });

  $("#btn-lock").addEventListener("click", lock);
  $("#btn-refresh").addEventListener("click", () => refreshDevices().catch(() => {}));

  $("#device-list").addEventListener("click", async (event) => {
    const item = event.target.closest("[data-serial]");
    if (!item) return;
    const serial = item.dataset.serial;
    try {
      await api(`/devices/${encodeURIComponent(serial)}/select`, { method: "POST" });
      state.active = serial;
      renderDevices();
      renderConnection();
      await loadDeviceDetails();
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#connect-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const result = await api("/devices/connect", {
        method: "POST",
        body: { address: $("#connect-address").value.trim() },
      });
      toast(result.message || "Connect requested.", "ok");
      await refreshDevices();
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#pair-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const result = await api("/devices/pair", {
        method: "POST",
        body: {
          address: $("#pair-address").value.trim(),
          code: $("#pair-code").value.trim(),
        },
      });
      toast(result.message || "Paired.", "ok");
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#btn-screen-toggle").addEventListener("click", () =>
    state.mirror.running ? stopMirror() : startMirror()
  );
  $("#btn-screenshot").addEventListener("click", screenshot);

  $("#mode-web").addEventListener("click", () => {
    state.mirror.mode = "web";
    $("#mode-web").classList.add("active");
    $("#mode-native").classList.remove("active");
  });
  $("#mode-native").addEventListener("click", () => {
    state.mirror.mode = "native";
    $("#mode-native").classList.add("active");
    $("#mode-web").classList.remove("active");
  });

  $$(".key").forEach((button) =>
    button.addEventListener("click", async () => {
      if (!requireDevice()) return;
      try {
        await api(`/devices/${encodeURIComponent(state.active)}/input/key`, {
          method: "POST",
          body: { key: button.dataset.key },
        });
      } catch (error) {
        toast(error.message, "error");
      }
    })
  );

  $("#text-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = $("#text-input");
    const text = input.value;
    if (!text || !requireDevice()) return;
    input.value = "";
    try {
      await api(`/devices/${encodeURIComponent(state.active)}/input/text`, {
        method: "POST",
        body: { text },
      });
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $$(".tab").forEach((tab) =>
    tab.addEventListener("click", () => {
      $$(".tab").forEach((item) => item.classList.toggle("active", item === tab));
      $$(".tab-pane").forEach((pane) =>
        pane.classList.toggle("active", pane.id === `tab-${tab.dataset.tab}`)
      );
      if (tab.dataset.tab === "notifications") loadNotifications();
      if (tab.dataset.tab === "messages") loadThreads();
      if (tab.dataset.tab === "files") loadFiles(state.filesPath || null);
      if (tab.dataset.tab === "apps" && !state.apps.length) loadApps();
      if (tab.dataset.tab === "calls") refreshCall();
    })
  );

  $("#btn-answer").addEventListener("click", () => callAction("answer"));
  $("#btn-end").addEventListener("click", () => callAction("end"));
  $("#btn-mute").addEventListener("click", () => {
    state.muted = !state.muted;
    callAction("mute", `?muted=${state.muted}`);
    renderCall();
  });
  $("#btn-speaker").addEventListener("click", () => {
    state.speaker = !state.speaker;
    callAction("speaker", `?enabled=${state.speaker}`);
    renderCall();
  });

  $("#dial-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const number = $("#dial-number").value.trim();
    if (!number || !requireDevice()) return;
    try {
      await api(
        `/devices/${encodeURIComponent(state.active)}/call/dial?number=${encodeURIComponent(number)}`,
        { method: "POST" }
      );
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#notif-list").addEventListener("click", async (event) => {
    const item = event.target.closest("[data-package]");
    if (!item || !requireDevice()) return;
    try {
      await api(`/devices/${encodeURIComponent(state.active)}/notifications/open`, {
        method: "POST",
        body: { package: item.dataset.package },
      });
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#btn-shade").addEventListener("click", async () => {
    if (!requireDevice()) return;
    try {
      await api(`/devices/${encodeURIComponent(state.active)}/shade`, {
        method: "POST",
        body: { action: "expand" },
      });
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#thread-list").addEventListener("click", (event) => {
    const item = event.target.closest("[data-address]");
    if (item) openThread(item.dataset.address);
  });
  $("#sms-form").addEventListener("submit", sendSms);

  $("#file-list").addEventListener("click", async (event) => {
    const remove = event.target.closest("[data-delete]");
    if (remove) {
      event.stopPropagation();
      if (!confirm(`Delete ${remove.dataset.delete}?`)) return;
      try {
        await api(
          `/devices/${encodeURIComponent(state.active)}/files?path=${encodeURIComponent(
            remove.dataset.delete
          )}`,
          { method: "DELETE" }
        );
        loadFiles(state.filesPath);
      } catch (error) {
        toast(error.message, "error");
      }
      return;
    }
    const dir = event.target.closest("[data-dir]");
    if (dir) {
      loadFiles(dir.dataset.dir);
      return;
    }
    const file = event.target.closest("[data-file]");
    if (file) downloadFile(file.dataset.file);
  });

  $("#btn-upload").addEventListener("click", () => $("#file-input").click());
  $("#file-input").addEventListener("change", (event) => {
    const file = event.target.files[0];
    if (file) uploadFile(file);
    event.target.value = "";
  });
  $("#btn-mkdir").addEventListener("click", async () => {
    const name = prompt("New folder name");
    if (!name || !state.filesPath) return;
    try {
      await api(
        `/devices/${encodeURIComponent(state.active)}/files/mkdir?path=${encodeURIComponent(
          `${state.filesPath}/${name}`
        )}`,
        { method: "POST" }
      );
      loadFiles(state.filesPath);
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#app-search").addEventListener("input", renderApps);
  $("#app-list").addEventListener("click", async (event) => {
    const stop = event.target.closest("[data-stop]");
    const launch = event.target.closest("[data-app]");
    if (!requireDevice()) return;
    try {
      if (stop) {
        event.stopPropagation();
        await api(
          `/devices/${encodeURIComponent(state.active)}/apps/${encodeURIComponent(
            stop.dataset.stop
          )}/stop`,
          { method: "POST" }
        );
        toast(`Stopped ${stop.dataset.stop}.`, "ok");
      } else if (launch) {
        await api(
          `/devices/${encodeURIComponent(state.active)}/apps/${encodeURIComponent(
            launch.dataset.app
          )}/launch`,
          { method: "POST" }
        );
      }
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#btn-clip-read").addEventListener("click", async () => {
    if (!requireDevice()) return;
    try {
      const result = await api(`/devices/${encodeURIComponent(state.active)}/clipboard`);
      if (!result.ok) {
        toast(result.detail || "Clipboard is not readable on this ROM.", "error");
        return;
      }
      $("#clip-text").value = result.text || "";
    } catch (error) {
      toast(error.message, "error");
    }
  });

  $("#btn-clip-write").addEventListener("click", async () => {
    if (!requireDevice()) return;
    try {
      const result = await api(`/devices/${encodeURIComponent(state.active)}/clipboard`, {
        method: "POST",
        body: { text: $("#clip-text").value },
      });
      toast(result.ok ? "Copied to the phone." : result.detail || "Write blocked.", result.ok ? "ok" : "error");
    } catch (error) {
      toast(error.message, "error");
    }
  });
}

function loadNotifications() {
  if (!state.active) return;
  api(`/devices/${encodeURIComponent(state.active)}/notifications`)
    .then((data) => {
      state.notifications = data.items || [];
      renderNotifications();
    })
    .catch((error) => toast(error.message, "error"));
}

wireEvents();
wireMirrorInput();
renderCall();
boot();
