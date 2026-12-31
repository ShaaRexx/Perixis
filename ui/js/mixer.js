/* Perixis — Dedicated Vertical Studio Audio Mixer Module
 * Uses Windows CoreAudio IMMNotificationClient push events for instant
 * zero-polling output/input device switching, plus smart session refresh.
 */
let _mixerPollTimer = null;
let _mixerDragging = false;
let _mixerLoading = false;
let _lastMixerSig = "";

function stopMixerAutoRefresh() {
  if (_mixerPollTimer) {
    clearInterval(_mixerPollTimer);
    _mixerPollTimer = null;
  }
}

// Push callback invoked by Python AudioEndpointWatcher (IMMNotificationClient)
// whenever Windows default speaker/microphone changes or a device is plugged/unplugged
let _audioEventTimer = null;
window.onAudioDevicesChanged = function () {
  _lastMixerSig = "";
  if (_audioEventTimer) clearTimeout(_audioEventTimer);
  _audioEventTimer = setTimeout(() => {
    const active = document.activeElement;
    if (active && active.tagName === "SELECT") return;
    if (typeof activeView !== "undefined" && activeView === "__mixer__" && !_mixerDragging) {
      openMixerView(true);
    }
  }, 400);
};

function _shortAudioLabel(fullName, fallback) {
  const s = (fullName || "").trim();
  if (!s) return fallback;
  return s.length > 26 ? s.slice(0, 24) + "…" : s;
}

async function openMixerView(silent = false) {
  const isSilent = silent === true;
  if (_mixerLoading && isSilent) return;
  _mixerLoading = true;
  if (!isSilent) {
    activeView = "__mixer__";
    renderSidebar();
    document.getElementById("active-device-name").textContent = t("mixer_title");
    document.getElementById("active-device-meta").textContent = "";
  }

  const panel = document.getElementById("device-panel");
  if (!isSilent && !panel.querySelector(".mixer-console")) {
    panel.innerHTML = `<div class="empty-state">${t("scanning")}</div>`;
  }

  let master = { output_volume: 50, output_muted: false, mic_volume: 80, mic_muted: false };
  let sessions = [];
  let endpoints = {
    outputs: [],
    inputs: [],
    default_output_id: "",
    default_output_name: "",
    default_input_id: "",
    default_input_name: "",
  };
  try {
    const snap = await window.pywebview.api.get_mixer_snapshot();
    if (snap) {
      master = snap.master || master;
      sessions = snap.sessions || [];
      endpoints = snap.endpoints || endpoints;
    }
  } catch (_) {}
  _mixerLoading = false;
  if (activeView !== "__mixer__") {
    stopMixerAutoRefresh();
    return;
  }

  // On silent refresh, skip full DOM re-render if user is dragging or nothing changed
  const sig = JSON.stringify({
    m: [master.output_volume, master.output_muted, master.mic_volume, master.mic_muted],
    e: [endpoints.default_output_id, endpoints.default_input_id, (endpoints.outputs || []).length, (endpoints.inputs || []).length],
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
  const outputs = endpoints.outputs || [];
  const inputs = endpoints.inputs || [];

  panel.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">${t("mixer_card_title")}</div>
          <div class="muted">${t("mixer_card_sub")}</div>
        </div>
        <div class="upd-actions">
          <button id="btn-mixer-win-sound" class="btn-ghost" style="font-size: 12px; padding: 7px 11px;">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="vertical-align: -2px; margin-right: 4px;"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>
            ${t("mixer_win_sound")}
          </button>
          <button id="btn-mixer-refresh" class="btn-secondary">${t("mixer_refresh")}</button>
        </div>
      </div>

      <!-- Active Audio Output & Input Switcher (Event-Driven via Windows CoreAudio) -->
      <div class="grid-2" style="margin-bottom: 14px;">
        <div class="control-row" style="margin: 0;">
          <label class="muted" style="font-size: 11.5px; font-weight: 600;">${t("mixer_out_device")}</label>
          <select id="sel-audio-out" class="field-input">
            ${outputs.length
              ? outputs.map((d) => `<option value="${escapeHtml(d.id)}" ${d.is_default ? "selected" : ""}>${escapeHtml(d.name)}</option>`).join("")
              : `<option value="">${t("mixer_speaker")}</option>`}
          </select>
        </div>
        <div class="control-row" style="margin: 0;">
          <label class="muted" style="font-size: 11.5px; font-weight: 600;">${t("mixer_in_device")}</label>
          <select id="sel-audio-in" class="field-input">
            ${inputs.length
              ? inputs.map((d) => `<option value="${escapeHtml(d.id)}" ${d.is_default ? "selected" : ""}>${escapeHtml(d.name)}</option>`).join("")
              : `<option value="">${t("mixer_mic")}</option>`}
          </select>
        </div>
      </div>

      <div class="mixer-console">
        <div class="mixer-channel master-channel">
          <div class="mixer-ch-head">
            <div class="mixer-ch-name" title="${escapeHtml(endpoints.default_output_name || t("mixer_master"))}">${t("mixer_master")}</div>
            <div class="mixer-ch-tag" title="${escapeHtml(endpoints.default_output_name || "")}">${escapeHtml(_shortAudioLabel(endpoints.default_output_name, t("mixer_speaker")))}</div>
          </div>
          <div id="mx-master-out-val" class="mixer-ch-val">${escapeHtml(outVol)}%</div>
          <div class="mixer-fader-wrap">
            <input id="mx-master-out" class="mixer-fader" type="range" min="0" max="100" value="${escapeHtml(outVol)}" />
          </div>
          <button id="mx-master-out-mute" class="mute-btn mixer-ch-mute ${outMuted ? "muted" : ""}">
            ${outMuted ? t("mixer_muted") : t("mixer_open")}
          </button>
        </div>

        <div class="mixer-channel master-channel">
          <div class="mixer-ch-head">
            <div class="mixer-ch-name" title="${escapeHtml(endpoints.default_input_name || t("mixer_mic"))}">${t("mixer_mic")}</div>
            <div class="mixer-ch-tag" title="${escapeHtml(endpoints.default_input_name || "")}">${escapeHtml(_shortAudioLabel(endpoints.default_input_name, t("mixer_input")))}</div>
          </div>
          <div id="mx-master-mic-val" class="mixer-ch-val">${escapeHtml(micVol)}%</div>
          <div class="mixer-fader-wrap">
            <input id="mx-master-mic" class="mixer-fader" type="range" min="0" max="100" value="${escapeHtml(micVol)}" />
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
            <div id="mx-app-val-${idx}" class="mixer-ch-val">${escapeHtml(s.volume)}%</div>
            <div class="mixer-fader-wrap">
              <input class="mixer-fader mx-app-fader" data-proc="${escapeHtml(s.process)}" data-idx="${idx}" type="range" min="0" max="100" value="${escapeHtml(s.volume)}" />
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

  document.getElementById("btn-mixer-win-sound").onclick = () => {
    window.pywebview.api.open_url("ms-settings:sound");
  };

  document.getElementById("btn-mixer-refresh").onclick = () => {
    _lastMixerSig = "";
    openMixerView(false);
  };

  const selOut = document.getElementById("sel-audio-out");
  if (selOut) {
    selOut.onchange = async (e) => {
      if (!e.target.value) return;
      selOut.blur();
      selOut.disabled = true;
      const res = await window.pywebview.api.set_default_audio_device(e.target.value);
      selOut.disabled = false;
      if (res && res.ok) {
        showToast(t("mixer_dev_switched"));
        _lastMixerSig = "";
        setTimeout(() => openMixerView(true), 450);
      } else {
        showToast((res && res.error) || "Değiştirilemedi");
      }
    };
  }

  const selIn = document.getElementById("sel-audio-in");
  if (selIn) {
    selIn.onchange = async (e) => {
      if (!e.target.value) return;
      selIn.blur();
      selIn.disabled = true;
      const res = await window.pywebview.api.set_default_audio_device(e.target.value);
      selIn.disabled = false;
      if (res && res.ok) {
        showToast(t("mixer_dev_switched"));
        _lastMixerSig = "";
        setTimeout(() => openMixerView(true), 450);
      } else {
        showToast((res && res.error) || "Değiştirilemedi");
      }
    };
  }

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

  // Lightweight 4-second refresh only for newly opened app audio sessions while Mixer is open
  // (Device changes arrive instantly via IMMNotificationClient push events!)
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
