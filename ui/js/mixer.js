/* Perixis — Dedicated Vertical Studio Audio Mixer Module (with smart auto-refresh) */
let _mixerPollTimer = null;
let _mixerDragging = false;
let _lastMixerSig = "";

function stopMixerAutoRefresh() {
  if (_mixerPollTimer) {
    clearInterval(_mixerPollTimer);
    _mixerPollTimer = null;
  }
}

async function openMixerView(silent = false) {
  const isSilent = silent === true;
  if (!isSilent) {
    activeView = "__mixer__";
    renderSidebar();
    document.getElementById("active-device-name").textContent = t("mixer_title");
    document.getElementById("active-device-meta").textContent = t("mixer_sub");
  }

  const panel = document.getElementById("device-panel");
  if (!isSilent && !panel.querySelector(".mixer-console")) {
    panel.innerHTML = `<div class="empty-state">${t("scanning")}</div>`;
  }

  let master = { output_volume: 50, output_muted: false, mic_volume: 80, mic_muted: false };
  let sessions = [];
  try {
    [master, sessions] = await Promise.all([
      window.pywebview.api.get_master_audio(),
      window.pywebview.api.get_audio_mixer(),
    ]);
  } catch (_) {}
  if (activeView !== "__mixer__") {
    stopMixerAutoRefresh();
    return;
  }

  // On silent auto-refresh, skip full DOM re-render if user is dragging or nothing changed
  const sig = JSON.stringify({
    m: [master.output_volume, master.output_muted, master.mic_volume, master.mic_muted],
    s: sessions.map((x) => [x.process, x.volume, x.muted]),
    l: window.currentLang,
  });
  if (isSilent && (_mixerDragging || sig === _lastMixerSig)) {
    return;
  }
  _lastMixerSig = sig;

  const outVol = master.output_volume ?? 50;
  const outMuted = Boolean(master.output_muted);
  const micVol = master.mic_volume ?? 80;
  const micMuted = Boolean(master.mic_muted);

  panel.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("mixer_card_title")}</div>
          <div class="muted">${t("mixer_card_sub")}</div>
        </div>
        <button id="btn-mixer-refresh" class="btn-secondary">${t("mixer_refresh")}</button>
      </div>

      <div class="mixer-console">
        <div class="mixer-channel master-channel">
          <div class="mixer-ch-head">
            <div class="mixer-ch-name" title="${t("mixer_master")}">${t("mixer_master")}</div>
            <div class="mixer-ch-tag">${t("mixer_speaker")}</div>
          </div>
          <div id="mx-master-out-val" class="mixer-ch-val">${outVol}%</div>
          <div class="mixer-fader-wrap">
            <input id="mx-master-out" class="mixer-fader" type="range" min="0" max="100" value="${outVol}" />
          </div>
          <button id="mx-master-out-mute" class="mute-btn mixer-ch-mute ${outMuted ? "muted" : ""}">
            ${outMuted ? t("mixer_muted") : t("mixer_open")}
          </button>
        </div>

        <div class="mixer-channel master-channel">
          <div class="mixer-ch-head">
            <div class="mixer-ch-name" title="${t("mixer_mic")}">${t("mixer_mic")}</div>
            <div class="mixer-ch-tag">${t("mixer_input")}</div>
          </div>
          <div id="mx-master-mic-val" class="mixer-ch-val">${micVol}%</div>
          <div class="mixer-fader-wrap">
            <input id="mx-master-mic" class="mixer-fader" type="range" min="0" max="100" value="${micVol}" />
          </div>
          <button id="mx-master-mic-mute" class="mute-btn mixer-ch-mute ${micMuted ? "muted" : ""}">
            ${micMuted ? t("mixer_muted") : t("mixer_open")}
          </button>
        </div>

        ${sessions.map((s, idx) => `
          <div class="mixer-channel">
            <div class="mixer-ch-head">
              <div class="mixer-ch-name" title="${escapeHtml(s.name)}">${escapeHtml(s.name)}</div>
              <div class="mixer-ch-tag">${t("mixer_app")}</div>
            </div>
            <div id="mx-app-val-${idx}" class="mixer-ch-val">${s.volume}%</div>
            <div class="mixer-fader-wrap">
              <input class="mixer-fader mx-app-fader" data-proc="${escapeHtml(s.process)}" data-idx="${idx}" type="range" min="0" max="100" value="${s.volume}" />
            </div>
            <button class="mute-btn mixer-ch-mute mx-app-mute ${s.muted ? "muted" : ""}" data-proc="${escapeHtml(s.process)}" data-muted="${s.muted ? "1" : "0"}">
              ${s.muted ? t("mixer_muted") : t("mixer_open")}
            </button>
          </div>
        `).join("")}
      </div>

      ${sessions.length === 0 ? `<div class="muted" style="font-size: 12px;">${t("mixer_empty")}</div>` : ""}
    </div>
  `;

  // Pause auto-refresh while user is dragging any fader
  panel.querySelectorAll(".mixer-fader").forEach((el) => {
    el.addEventListener("pointerdown", () => { _mixerDragging = true; });
    el.addEventListener("pointerup", () => { _mixerDragging = false; });
    el.addEventListener("pointercancel", () => { _mixerDragging = false; });
  });

  document.getElementById("btn-mixer-refresh").onclick = () => {
    _lastMixerSig = "";
    openMixerView(false);
  };

  let mOutMuted = outMuted;
  let mMicMuted = micMuted;

  document.getElementById("mx-master-out").oninput = (e) => {
    document.getElementById("mx-master-out-val").textContent = `${e.target.value}%`;
  };
  document.getElementById("mx-master-out").onchange = (e) => {
    _mixerDragging = false;
    window.pywebview.api.set_master_volume(Number(e.target.value));
  };
  document.getElementById("mx-master-out-mute").onclick = async (e) => {
    mOutMuted = !mOutMuted;
    await window.pywebview.api.set_master_mute(mOutMuted);
    e.target.classList.toggle("muted", mOutMuted);
    e.target.textContent = mOutMuted ? t("mixer_muted") : t("mixer_open");
  };

  document.getElementById("mx-master-mic").oninput = (e) => {
    document.getElementById("mx-master-mic-val").textContent = `${e.target.value}%`;
  };
  document.getElementById("mx-master-mic").onchange = (e) => {
    _mixerDragging = false;
    window.pywebview.api.set_master_mic_volume(Number(e.target.value));
  };
  document.getElementById("mx-master-mic-mute").onclick = async (e) => {
    mMicMuted = !mMicMuted;
    await window.pywebview.api.set_master_mic_mute(mMicMuted);
    e.target.classList.toggle("muted", mMicMuted);
    e.target.textContent = mMicMuted ? t("mixer_muted") : t("mixer_open");
  };

  panel.querySelectorAll(".mx-app-fader").forEach((sl) => {
    sl.oninput = (e) => {
      document.getElementById(`mx-app-val-${e.target.dataset.idx}`).textContent = `${e.target.value}%`;
    };
    sl.onchange = (e) => {
      _mixerDragging = false;
      window.pywebview.api.set_app_volume(e.target.dataset.proc, Number(e.target.value));
    };
  });

  panel.querySelectorAll(".mx-app-mute").forEach((b) => {
    b.onclick = async () => {
      const next = b.dataset.muted !== "1";
      await window.pywebview.api.set_app_mute(b.dataset.proc, next);
      b.dataset.muted = next ? "1" : "0";
      b.classList.toggle("muted", next);
      b.textContent = next ? t("mixer_muted") : t("mixer_open");
    };
  });

  // Start lightweight 4-second auto-refresh while Audio Mixer tab stays open
  if (!_mixerPollTimer) {
    _mixerPollTimer = setInterval(() => {
      if (activeView !== "__mixer__") {
        stopMixerAutoRefresh();
        return;
      }
      if (!_mixerDragging) {
        openMixerView(true);
      }
    }, 4000);
  }
}
