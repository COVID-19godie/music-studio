import { createStore } from "/static/store.js";

const store = createStore({
  sessions: [],
  sessionId: null,
  activeTab: "mixer",
  voicebank: "dongfangzhizi_era_diffsinger_ce_26.10.13",
  fxPreset: "studio_raw",
  highlightTrack: null,
  aiEvents: [],
});

const el = (id) => document.getElementById(id);
const sessionSelect = el("sessionSelect");
const refreshBtn = el("refreshBtn");
const renderBtn = el("renderBtn");
const projectMeta = el("projectMeta");
const trackList = el("trackList");
const masterAudio = el("masterAudio");
const downloadLinks = el("downloadLinks");
const pianorollImg = el("pianorollImg");
const spectrumImg = el("spectrumImg");
const statusMsg = el("statusMsg");
const irWarnings = el("irWarnings");
const irBars = el("irBars");
const vbGrid = el("vbGrid");
const fxChips = el("fxChips");
const aiLogs = el("aiLogs");
const aiPill = el("aiPill");
const aiPillText = el("aiPillText");
const toastEl = el("toast");

let ws = null;
let toastTimer = null;

function showToast(msg) {
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toastEl.classList.remove("show"), 3200);
}

async function api(method, url, body) {
  const res = await fetch(url, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function pushUiState() {
  const s = store.get();
  const statePayload = {
    session_id: s.sessionId,
    active_tab: s.activeTab,
    playing: !masterAudio.paused,
    current_time: Number((masterAudio.currentTime || 0).toFixed(2)),
    voicebank: s.voicebank,
    fx_preset: s.fxPreset,
  };
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ type: "state_update", state: statePayload }));
  }
}

function setActiveTab(tab) {
  const valid = ["mixer", "ir", "vocals", "ai"];
  const target = valid.includes(tab) ? tab : "mixer";
  store.set({ activeTab: target });
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === target));
  document.querySelectorAll(".tab-pane").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${target}`));
  pushUiState();
}

function addAiLog(entry) {
  const list = [entry, ...store.get().aiEvents].slice(0, 40);
  store.set({ aiEvents: list });
  renderAiLogs();
}

function renderAiLogs() {
  const list = store.get().aiEvents;
  if (!list.length) {
    aiLogs.innerHTML = '<div class="empty">No AI commands yet.</div>';
    return;
  }
  aiLogs.innerHTML = list
    .map(
      (x) =>
        `<div class="log-item"><span><b>${x.action || "log"}</b> ${x.detail || ""}</span><span style="color:var(--muted)">${x.actor || "ai"} · ${x.ts || ""}</span></div>`
    )
    .join("");
}

async function loadVoicebanks() {
  const data = await api("GET", "/voicebanks");
  const curVb = store.get().voicebank;
  const curFx = store.get().fxPreset;

  vbGrid.innerHTML = (data.voicebanks || [])
    .map(
      (v) => `
      <div class="vb-card ${v.id === curVb ? "selected" : ""}" data-vb="${v.id}">
        <div style="font-weight:700;font-size:14px;">${v.id}</div>
        <div style="font-size:12px;color:var(--muted);margin-top:4px;">${v.sample_rate} Hz · hop ${v.hop_size}</div>
        <div style="font-size:11px;color:var(--green);margin-top:6px;">
          ${v.has_dur ? "dsdur " : ""}${v.has_pitch ? "dspitch " : ""}${v.has_variance ? "dsvariance" : ""}
        </div>
      </div>`
    )
    .join("");

  vbGrid.querySelectorAll(".vb-card").forEach((c) => {
    c.onclick = () => {
      store.set({ voicebank: c.dataset.vb });
      loadVoicebanks();
      showToast(`Voicebank: ${c.dataset.vb}`);
      pushUiState();
    };
  });

  fxChips.innerHTML = (data.fx_presets || [])
    .map((fx) => `<button class="fx-chip ${fx === curFx ? "selected" : ""}" data-fx="${fx}">${fx}</button>`)
    .join("");

  fxChips.querySelectorAll(".fx-chip").forEach((b) => {
    b.onclick = () => {
      store.set({ fxPreset: b.dataset.fx });
      loadVoicebanks();
      showToast(`FX Preset: ${b.dataset.fx}`);
      pushUiState();
    };
  });
}

async function loadSessions(preferId) {
  const data = await api("GET", "/sessions");
  const list = data.sessions || [];
  store.set({ sessions: list });
  sessionSelect.innerHTML = "";
  if (!list.length) {
    projectMeta.textContent = "No sessions yet. Create one via CLI or MCP.";
    trackList.innerHTML = '<div class="empty">No sessions found.</div>';
    return;
  }
  for (const s of list) {
    const opt = document.createElement("option");
    opt.value = s.id;
    opt.textContent = `${s.title} (${s.style || "custom"} · ${Math.round(s.bpm)} BPM)`;
    sessionSelect.appendChild(opt);
  }
  const target = preferId && list.some((x) => x.id === preferId) ? preferId : list[0].id;
  sessionSelect.value = target;
  await loadSession(target);
}

async function loadSession(sid) {
  store.set({ sessionId: sid });
  sessionSelect.value = sid;
  const [data, ir, logsData] = await Promise.all([
    api("GET", `/sessions/${encodeURIComponent(sid)}`),
    api("GET", `/sessions/${encodeURIComponent(sid)}/ir`),
    api("GET", `/sessions/${encodeURIComponent(sid)}/logs`),
  ]);

  const p = data.project;
  const diag = data.diagnostics;
  const files = data.files || {};

  projectMeta.innerHTML = [
    `<span><b>${p.title}</b></span>`,
    `<span>Key: <b>${p.key} ${p.scale}</b></span>`,
    `<span>BPM: <b>${Math.round(p.bpm)}</b></span>`,
    `<span>Time: <b>${p.time_sig_num}/${p.time_sig_den}</b></span>`,
    `<span>Notes: <b>${diag.total_notes}</b></span>`,
    `<span>Duration: <b>${diag.duration_sec}s</b></span>`,
  ].join("");

  const bust = `?t=${Date.now()}`;
  const audioUrl = files.master_mp3 || files.master_wav;
  if (audioUrl) {
    masterAudio.src = audioUrl + bust;
    masterAudio.classList.remove("hidden");
  } else {
    masterAudio.removeAttribute("src");
    masterAudio.classList.add("hidden");
  }

  const links = [];
  if (files.project_mid) links.push(`<a href="${files.project_mid}" download>.mid</a>`);
  if (files.master_wav) links.push(`<a href="${files.master_wav}" download>WAV</a>`);
  if (files.master_mp3) links.push(`<a href="${files.master_mp3}" download>MP3</a>`);
  downloadLinks.innerHTML = links.join("");

  pianorollImg.classList.toggle("hidden", !files.pianoroll_png);
  if (files.pianoroll_png) pianorollImg.src = files.pianoroll_png + bust;
  spectrumImg.classList.toggle("hidden", !files.spectrum_png);
  if (files.spectrum_png) spectrumImg.src = files.spectrum_png + bust;

  const roleMap = Object.fromEntries((ir.tracks || []).map((t) => [t.id, t.role]));
  renderTracks(p.tracks || [], roleMap);
  renderMusicIR(ir);

  // Merge agent_log entries into AI log list
  const histEntries = (logsData.logs || []).slice(0, 20).map((x) => ({
    action: x.action,
    actor: x.actor,
    detail: x.note || "",
    ts: (x.ts || "").slice(11, 19),
  }));
  store.set({ aiEvents: histEntries });
  renderAiLogs();
  pushUiState();
}

function renderMusicIR(ir) {
  const warns = ir.mix_warnings || [];
  irWarnings.innerHTML = warns.length
    ? warns.map((w) => `<div class="warn-box">⚠ ${w}</div>`).join("")
    : `<div style="font-size:12px;color:var(--green);margin:6px 0;">✓ No frequency clash detected across ${ir.total_bars || 0} bars.</div>`;

  const bars = ir.bars || [];
  const maxD = Math.max(1, ...bars.map((b) => b.note_density || 0));
  irBars.innerHTML = bars
    .map(
      (b) => `
      <div class="bar-card">
        <div class="bar-num">Bar ${b.bar} · beat ${b.start_beat}</div>
        <div class="bar-chord">${b.chord_guess}</div>
        <div class="bar-meter"><i style="width:${Math.round((b.note_density / maxD) * 100)}%"></i></div>
        <div class="bar-num" style="margin-top:4px;">${b.note_density} notes</div>
      </div>`
    )
    .join("");
}

function renderTracks(tracks, roleMap = {}) {
  trackList.innerHTML = "";
  const hl = store.get().highlightTrack;
  if (!tracks.length) {
    trackList.innerHTML = '<div class="empty">No tracks yet.</div>';
    return;
  }
  for (const t of tracks) {
    const row = document.createElement("div");
    const isHl = hl && (t.id === hl || t.name.toLowerCase() === String(hl).toLowerCase());
    row.className = "track-row" + (isHl ? " highlighted" : "");
    row.dataset.track = t.name;

    const info = document.createElement("div");
    const role = roleMap[t.id] || t.type;
    info.innerHTML = `<div class="trk-name">${t.name} <span class="role-tag">${role}</span></div><div class="trk-sub">${t.type} · ch ${t.channel} · prog ${t.program} · ${t.notes.length} notes</div>`;

    const ms = document.createElement("div");
    ms.className = "ms-btns";
    const mBtn = document.createElement("button");
    mBtn.className = "ms-btn" + (t.mixer.mute ? " mute-on" : "");
    mBtn.textContent = "M";
    mBtn.onclick = async () => {
      await api("POST", `/sessions/${encodeURIComponent(store.get().sessionId)}/mixer`, { track: t.id, mute: !t.mixer.mute, actor: "web" });
      await loadSession(store.get().sessionId);
    };
    const sBtn = document.createElement("button");
    sBtn.className = "ms-btn" + (t.mixer.solo ? " solo-on" : "");
    sBtn.textContent = "S";
    sBtn.onclick = async () => {
      await api("POST", `/sessions/${encodeURIComponent(store.get().sessionId)}/mixer`, { track: t.id, solo: !t.mixer.solo, actor: "web" });
      await loadSession(store.get().sessionId);
    };
    ms.append(mBtn, sBtn);

    const volWrap = document.createElement("div");
    volWrap.className = "slider-grp";
    volWrap.innerHTML = `<span>Vol</span>`;
    const volSlider = document.createElement("input");
    volSlider.type = "range"; volSlider.min = "0"; volSlider.max = "1.5"; volSlider.step = "0.02"; volSlider.value = String(t.mixer.volume);
    const volVal = document.createElement("span");
    volVal.textContent = Math.round(t.mixer.volume * 100) + "%";
    volSlider.oninput = () => (volVal.textContent = Math.round(parseFloat(volSlider.value) * 100) + "%");
    volSlider.onchange = () => api("POST", `/sessions/${encodeURIComponent(store.get().sessionId)}/mixer`, { track: t.id, volume: parseFloat(volSlider.value), actor: "web" });
    volWrap.append(volSlider, volVal);

    const panWrap = document.createElement("div");
    panWrap.className = "slider-grp";
    panWrap.innerHTML = `<span>Pan</span>`;
    const panSlider = document.createElement("input");
    panSlider.type = "range"; panSlider.min = "-1"; panSlider.max = "1"; panSlider.step = "0.05"; panSlider.value = String(t.mixer.pan);
    panSlider.onchange = () => api("POST", `/sessions/${encodeURIComponent(store.get().sessionId)}/mixer`, { track: t.id, pan: parseFloat(panSlider.value), actor: "web" });
    panWrap.append(panSlider);

    const rev = document.createElement("div");
    rev.style.cssText = "font-size:12px;color:var(--muted);text-align:right;";
    rev.textContent = `Rev ${Math.round(t.mixer.reverb * 100)}%`;

    row.append(info, ms, volWrap, panWrap, rev);
    trackList.appendChild(row);
  }
}

// Handle incoming real-time AI UI commands (via WebSocket or window.__MUSIC_STUDIO_AI__)
async function handleAiCommand(cmd) {
  const { action, payload = {}, actor = "ai" } = cmd || {};
  addAiLog({ action, actor, detail: JSON.stringify(payload), ts: new Date().toTimeString().slice(0, 8) });

  if (action === "switch_session" && payload.session_id) {
    await loadSession(payload.session_id);
    showToast(`AI switched session → ${payload.session_id}`);
  } else if (action === "show_tab" && payload.tab) {
    setActiveTab(payload.tab);
    showToast(`AI opened tab → ${payload.tab}`);
  } else if (action === "play") {
    try { await masterAudio.play(); } catch (_) {}
    showToast("AI started playback");
  } else if (action === "pause") {
    masterAudio.pause();
    showToast("AI paused playback");
  } else if (action === "seek" && typeof payload.time === "number") {
    masterAudio.currentTime = Math.max(0, payload.time);
  } else if (action === "set_voicebank" && payload.voicebank) {
    store.set({ voicebank: payload.voicebank });
    await loadVoicebanks();
    showToast(`AI selected voicebank → ${payload.voicebank}`);
  } else if (action === "set_fx_preset" && payload.preset) {
    store.set({ fxPreset: payload.preset });
    await loadVoicebanks();
    showToast(`AI set FX preset → ${payload.preset}`);
  } else if (action === "highlight_track") {
    store.set({ highlightTrack: payload.track || null });
    if (store.get().sessionId) await loadSession(store.get().sessionId);
    showToast(payload.track ? `AI highlighted → ${payload.track}` : "Cleared track highlight");
  } else if (action === "toast" && payload.message) {
    showToast(payload.message);
  } else if (action === "refresh") {
    await loadSessions(store.get().sessionId);
  }
  pushUiState();
}

function connectWebSocket() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws/ui`);
  ws.onopen = () => {
    aiPill.classList.remove("offline");
    aiPillText.textContent = "AI Connected";
    pushUiState();
  };
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "ui_command") handleAiCommand(msg);
    } catch (_) {}
  };
  ws.onclose = () => {
    aiPill.classList.add("offline");
    aiPillText.textContent = "AI Reconnecting";
    setTimeout(connectWebSocket, 2000);
  };
}

// Expose JS bridge for Playwright & browser automation
window.__MUSIC_STUDIO_AI__ = {
  getState: () => store.get(),
  sendCommand: (action, payload = {}) => handleAiCommand({ action, payload, actor: "js_bridge" }),
};

// Wire events
document.querySelectorAll(".tab-btn").forEach((b) => (b.onclick = () => setActiveTab(b.dataset.tab)));
sessionSelect.onchange = () => loadSession(sessionSelect.value);
refreshBtn.onclick = () => loadSessions(store.get().sessionId);
masterAudio.addEventListener("play", pushUiState);
masterAudio.addEventListener("pause", pushUiState);
renderBtn.onclick = async () => {
  const sid = store.get().sessionId;
  if (!sid) return;
  renderBtn.disabled = true;
  statusMsg.textContent = "Rendering...";
  try {
    const res = await api("POST", `/sessions/${encodeURIComponent(sid)}/render`, { export_mp3: true, export_midi_file: true, export_visuals: true, actor: "web" });
    statusMsg.textContent = `Rendered ${res.duration_sec}s`;
    await loadSession(sid);
  } catch (err) {
    statusMsg.textContent = `Failed: ${err.message}`;
  } finally {
    renderBtn.disabled = false;
  }
};

// Boot
Promise.all([loadVoicebanks(), loadSessions()]).then(() => connectWebSocket());
