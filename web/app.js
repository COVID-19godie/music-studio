(() => {
  const sessionSelect = document.getElementById("sessionSelect");
  const refreshBtn = document.getElementById("refreshBtn");
  const renderBtn = document.getElementById("renderBtn");
  const projectMeta = document.getElementById("projectMeta");
  const trackList = document.getElementById("trackList");
  const masterAudio = document.getElementById("masterAudio");
  const downloadLinks = document.getElementById("downloadLinks");
  const pianorollImg = document.getElementById("pianorollImg");
  const spectrumImg = document.getElementById("spectrumImg");
  const statusMsg = document.getElementById("statusMsg");

  let currentSession = null;

  async function api(method, url, body) {
    const res = await fetch(url, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!res.ok) throw new Error(await res.text());
    return res.json();
  }

  function setStatus(msg) {
    statusMsg.textContent = msg;
  }

  async function loadSessions(preferId) {
    const data = await api("GET", "/sessions");
    const list = data.sessions || [];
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
    currentSession = sid;
    const data = await api("GET", `/sessions/${encodeURIComponent(sid)}`);
    const p = data.project;
    const diag = data.diagnostics;
    const files = data.files || {};

    projectMeta.innerHTML = [
      `<span><b>${p.title}</b></span>`,
      `<span>Style: <b>${p.style}</b></span>`,
      `<span>Key: <b>${p.key} ${p.scale}</b></span>`,
      `<span>BPM: <b>${Math.round(p.bpm)}</b></span>`,
      `<span>Time: <b>${p.time_sig_num}/${p.time_sig_den}</b></span>`,
      `<span>Notes: <b>${diag.total_notes}</b></span>`,
      `<span>Duration: <b>${diag.duration_sec}s</b></span>`,
    ].join("");

    // Audio player & downloads
    const bust = `?t=${Date.now()}`;
    const audioUrl = files.master_mp3 || files.master_wav;
    if (audioUrl) {
      masterAudio.src = audioUrl + bust;
      masterAudio.style.display = "block";
    } else {
      masterAudio.removeAttribute("src");
      masterAudio.style.display = "none";
    }

    const links = [];
    if (files.project_mid) links.push(`<a href="${files.project_mid}" download>Download .mid</a>`);
    if (files.master_wav) links.push(`<a href="${files.master_wav}" download>WAV</a>`);
    if (files.master_mp3) links.push(`<a href="${files.master_mp3}" download>MP3</a>`);
    downloadLinks.innerHTML = links.join("");

    if (files.pianoroll_png) {
      pianorollImg.src = files.pianoroll_png + bust;
      pianorollImg.style.display = "block";
    } else {
      pianorollImg.style.display = "none";
    }
    if (files.spectrum_png) {
      spectrumImg.src = files.spectrum_png + bust;
      spectrumImg.style.display = "block";
    } else {
      spectrumImg.style.display = "none";
    }

    renderTracks(p.tracks || []);
  }

  function renderTracks(tracks) {
    trackList.innerHTML = "";
    if (!tracks.length) {
      trackList.innerHTML = '<div class="empty">No tracks yet.</div>';
      return;
    }
    for (const t of tracks) {
      const row = document.createElement("div");
      row.className = "track-row";

      const info = document.createElement("div");
      info.innerHTML = `<div class="trk-name">${t.name}</div><div class="trk-sub">${t.type} · ch ${t.channel} · prog ${t.program} · ${t.notes.length} notes</div>`;

      const ms = document.createElement("div");
      ms.className = "ms-btns";
      const mBtn = document.createElement("button");
      mBtn.className = "ms-btn" + (t.mixer.mute ? " mute-on" : "");
      mBtn.textContent = "M";
      mBtn.title = "Mute";
      mBtn.onclick = async () => {
        await api("POST", `/sessions/${encodeURIComponent(currentSession)}/mixer`, {
          track: t.id,
          mute: !t.mixer.mute,
          actor: "web",
        });
        setStatus(`Updated mute for ${t.name} — click Render & Export to update mix.`);
        await loadSession(currentSession);
      };
      const sBtn = document.createElement("button");
      sBtn.className = "ms-btn" + (t.mixer.solo ? " solo-on" : "");
      sBtn.textContent = "S";
      sBtn.title = "Solo";
      sBtn.onclick = async () => {
        await api("POST", `/sessions/${encodeURIComponent(currentSession)}/mixer`, {
          track: t.id,
          solo: !t.mixer.solo,
          actor: "web",
        });
        setStatus(`Updated solo for ${t.name} — click Render & Export to update mix.`);
        await loadSession(currentSession);
      };
      ms.append(mBtn, sBtn);

      const volWrap = document.createElement("div");
      volWrap.className = "slider-grp";
      volWrap.innerHTML = `<span>Vol</span>`;
      const volSlider = document.createElement("input");
      volSlider.type = "range";
      volSlider.min = "0";
      volSlider.max = "1.5";
      volSlider.step = "0.02";
      volSlider.value = String(t.mixer.volume);
      const volVal = document.createElement("span");
      volVal.textContent = Math.round(t.mixer.volume * 100) + "%";
      volSlider.oninput = () => (volVal.textContent = Math.round(parseFloat(volSlider.value) * 100) + "%");
      volSlider.onchange = async () => {
        await api("POST", `/sessions/${encodeURIComponent(currentSession)}/mixer`, {
          track: t.id,
          volume: parseFloat(volSlider.value),
          actor: "web",
        });
        setStatus(`Saved volume for ${t.name}.`);
      };
      volWrap.append(volSlider, volVal);

      const panWrap = document.createElement("div");
      panWrap.className = "slider-grp";
      panWrap.innerHTML = `<span>Pan</span>`;
      const panSlider = document.createElement("input");
      panSlider.type = "range";
      panSlider.min = "-1";
      panSlider.max = "1";
      panSlider.step = "0.05";
      panSlider.value = String(t.mixer.pan);
      panSlider.onchange = async () => {
        await api("POST", `/sessions/${encodeURIComponent(currentSession)}/mixer`, {
          track: t.id,
          pan: parseFloat(panSlider.value),
          actor: "web",
        });
        setStatus(`Saved pan for ${t.name}.`);
      };
      panWrap.append(panSlider);

      const rev = document.createElement("div");
      rev.style.fontSize = "12px";
      rev.style.color = "#8f9db5";
      rev.style.textAlign = "right";
      rev.textContent = `Rev ${Math.round(t.mixer.reverb * 100)}%`;

      row.append(info, ms, volWrap, panWrap, rev);
      trackList.appendChild(row);
    }
  }

  sessionSelect.onchange = () => loadSession(sessionSelect.value);
  refreshBtn.onclick = () => loadSessions(currentSession);
  renderBtn.onclick = async () => {
    if (!currentSession) return;
    renderBtn.disabled = true;
    setStatus("Rendering stems, master mix, MIDI & previews...");
    try {
      const res = await api("POST", `/sessions/${encodeURIComponent(currentSession)}/render`, {
        export_mp3: true,
        export_midi_file: true,
        export_visuals: true,
        actor: "web",
      });
      setStatus(`Rendered ${res.duration_sec}s (${Object.keys(res.stems || {}).length} stems).`);
      await loadSession(currentSession);
    } catch (err) {
      setStatus(`Render failed: ${err.message}`);
    } finally {
      renderBtn.disabled = false;
    }
  };

  loadSessions();
})();
