// Match Windows playback and recording endpoints independently. An absent
// channel has no slider or event handler, even during the first paint.
function renderAudioChannels(state, prefix) {
  if (!supports(state, "audio")) return "";
  const audio = state.audio || {};
  const rows = [];
  function channel(key, label, level, muted) {
    const id = prefix + "-" + key + "-vol";
    rows.push(`
      <div class="control-row" data-channel="${key}">
        <div class="control-label">
          <label for="${id}">${t(label)} · <strong class="tabular">${escapeHtml(level)}%</strong></label>
          <button class="mute-btn ${muted ? "muted" : ""}" aria-pressed="${Boolean(muted)}"
            aria-label="${t(label)} · ${t("mixer_muted")}">${t(muted ? "mixer_muted" : "mixer_open")}</button>
        </div>
        <input id="${id}" type="range" min="0" max="100" value="${escapeHtml(level)}" />
      </div>`);
  }
  if (audio.matched_endpoint) channel("out", "channel_speaker", audio.output_volume ?? 50, audio.output_muted);
  if (audio.mic_matched_endpoint) channel("mic", "mixer_mic", audio.mic_volume ?? 80, audio.mic_muted);
  return rows.join("") || `<div class="muted">${t("endpoint_missing")}</div>`;
}

function wireAudioChannels(panel, commit) {
  for (const row of panel.querySelectorAll("[data-channel]")) {
    const key = row.dataset.channel;
    const slider = row.querySelector("input");
    const mute = row.querySelector("button");
    const label = row.querySelector("strong");
    const summary = panel.querySelector(`[data-channel-status="${key}"]`);
    let muted = mute.getAttribute("aria-pressed") === "true";
    function refresh() {
      setText(label, slider.value + "%");
      setText(summary, muted ? t("mixer_muted") : slider.value + "%");
    }
    slider.oninput = refresh;
    slider.onchange = () => commit(key + "_vol", Number(slider.value));
    mute.onclick = async () => {
      const next = !muted;
      if (!await commit(key + "_mute", next)) return;
      muted = next;
      mute.classList.toggle("muted", muted);
      mute.setAttribute("aria-pressed", String(muted));
      setText(mute, t(muted ? "mixer_muted" : "mixer_open"));
      refresh();
    };
  }
}
