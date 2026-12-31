/* Perixis — Mouse Macro Studio Module (with Live Key Recording) */
const MACRO_TRIGGER_LABELS = {
  mouse_x1: "Mouse 4 (Geri / Back)",
  mouse_x2: "Mouse 5 (İleri / Forward)",
  mouse_middle: "Orta Tuş / Middle",
};

const MACRO_TEMPLATES = {
  double_click: {
    name: "Hızlı Çift Tık",
    steps: [
      { type: "click", value: "left" },
      { type: "delay", value: 40 },
      { type: "click", value: "left" },
    ],
  },
  copy_paste: {
    name: "Kopyala (Ctrl+C)",
    steps: [{ type: "key", value: "CTRL+C" }],
  },
  paste: {
    name: "Yapıştır (Ctrl+V)",
    steps: [{ type: "key", value: "CTRL+V" }],
  },
  discord_mute: {
    name: "Discord Mute",
    steps: [{ type: "key", value: "CTRL+SHIFT+M" }],
  },
};

function formatMacroSteps(steps) {
  return (steps || [])
    .map((s) => {
      if (s.type === "delay") return `${s.value}ms`;
      if (s.type === "click") return s.value === "right" ? "Right Click" : s.value === "middle" ? "Middle Click" : "Left Click";
      return String(s.value || "").toUpperCase();
    })
    .join(" → ");
}

function _eventToKeyCombo(ev) {
  if (["Control", "Alt", "Shift", "Meta"].includes(ev.key)) return null;
  const parts = [];
  if (ev.ctrlKey) parts.push("CTRL");
  if (ev.altKey) parts.push("ALT");
  if (ev.shiftKey) parts.push("SHIFT");

  let keyName = ev.key.toUpperCase();
  if (ev.code && ev.code.startsWith("Digit")) keyName = ev.code.replace("Digit", "");
  else if (ev.code && ev.code.startsWith("Key")) keyName = ev.code.replace("Key", "");
  else if (ev.key === " ") keyName = "SPACE";
  else if (ev.key === "Enter") keyName = "ENTER";
  else if (ev.key === "Tab") keyName = "TAB";
  else if (ev.key === "Backspace") keyName = "BACKSPACE";
  else if (ev.key === "Delete") keyName = "DELETE";
  else if (ev.key.startsWith("Arrow")) keyName = ev.key.replace("Arrow", "").toUpperCase();

  parts.push(keyName);
  return parts.join("+");
}

let _activeMacroRecorderCleanup = null;

function stopMacroRecording() {
  _activeMacroRecorderCleanup?.();
  _activeMacroRecorderCleanup = null;
}

window.addEventListener("pagehide", stopMacroRecording);
window.addEventListener("blur", stopMacroRecording);
window.addEventListener("close", stopMacroRecording, true);

async function mountMouseMacroStudio(containerId) {
  const root = document.getElementById(containerId);
  if (!root) return;

  stopMacroRecording();

  let macros = [];
  try {
    macros = await window.pywebview.api.get_macros();
  } catch (_) {}

  if (root.isConnected === false) return;
  let draftSteps = [
    { type: "click", value: "left" },
    { type: "delay", value: 45 },
    { type: "click", value: "left" },
  ];
  let isRecording = false;
  let lastRecordTs = 0;

  const stopRecording = stopMacroRecording;

  function render() {
    const isEn = window.currentLang === "en";
    const fields = ["name", "trigger", "repeat", "key-inp", "block"];
    const draft = fields.map(key => root.querySelector(`#${containerId}-${key}`));
    root.innerHTML = `
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">${t("macro_title")}</div>
            <div class="muted">${t("macro_sub")}</div>
          </div>
          <span class="badge accent">${macros.filter((m) => m.enabled).length} ${isEn ? "Active" : "Aktif"}</span>
        </div>

        ${macros.length === 0 ? `<div class="muted">${t("macro_empty")}</div>` : `
          <div style="display: flex; flex-direction: column; gap: 8px;">
            ${macros.map((m) => `
              <div class="sub-box" style="flex-direction: row; align-items: center; justify-content: space-between; gap: 10px; border-color: ${m.enabled ? "var(--accent-border)" : "var(--border)"};">
                <div style="min-width: 0; flex: 1;">
                  <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
                    <strong style="font-size: 13px;">${escapeHtml(m.name)}</strong>
                    <span class="badge">${escapeHtml(MACRO_TRIGGER_LABELS[m.trigger] || m.trigger)}</span>
                    ${m.repeat > 1 ? `<span class="badge">${escapeHtml(m.repeat)}x</span>` : ""}
                  </div>
                  <div class="muted" style="font-size: 11.5px; margin-top: 3px; font-family: var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">
                    ${escapeHtml(formatMacroSteps(m.steps))}
                  </div>
                </div>
                <div style="display: flex; align-items: center; gap: 8px; flex-shrink: 0;">
                  <button class="btn-ghost mc-test-btn" data-id="${escapeHtml(m.id)}" style="padding: 4px 9px;">Test</button>
                  <button class="btn-ghost mc-del-btn" data-id="${escapeHtml(m.id)}" style="padding: 4px 9px;">${isEn ? "Delete" : "Sil"}</button>
                  ${renderToggle(`mc-tog-${m.id}`, Boolean(m.enabled))}
                </div>
              </div>
            `).join("")}
          </div>
        `}

        <hr class="divider" />

        <div style="display: flex; flex-direction: column; gap: 10px;">
          <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;">
            <strong style="font-size: 12.5px;">${t("macro_new")}</strong>
            <div class="pill-group">
              <button class="pill mc-tpl-btn" data-tpl="double_click">${isEn ? "Double Click" : "Çift Tık"}</button>
              <button class="pill mc-tpl-btn" data-tpl="copy_paste">Ctrl+C</button>
              <button class="pill mc-tpl-btn" data-tpl="paste">Ctrl+V</button>
              <button class="pill mc-tpl-btn" data-tpl="discord_mute">Discord Mute</button>
            </div>
          </div>

          <div class="grid-2" style="gap: 8px;">
            <input id="${containerId}-name" class="field-input" type="text" placeholder="${isEn ? "Macro name" : "Makro adı (Örn: Hızlı Silah Değiştir)"}" />
            <div style="display: flex; gap: 8px;">
              <select id="${containerId}-trigger" class="field-input" style="flex: 1;">
                <option value="mouse_x2">Mouse 5 (İleri / Forward)</option>
                <option value="mouse_x1">Mouse 4 (Geri / Back)</option>
                <option value="mouse_middle">Orta Tuş / Middle</option>
              </select>
              <select id="${containerId}-repeat" class="field-input" style="width: 78px;">
                <option value="1">1x</option>
                <option value="2">2x</option>
                <option value="3">3x</option>
                <option value="5">5x</option>
              </select>
            </div>
          </div>

          <label class="control-label">
            <span>${t("macro_block_original")}</span>
            <input type="checkbox" id="${containerId}-block" checked />
          </label>
          <div class="sub-box" style="gap: 8px; border-color: ${isRecording ? "var(--danger)" : "var(--border)"};">
            <div class="control-label">
              <span>${isEn ? "Steps" : "Adımlar"} ${isRecording ? `<strong style="color: var(--danger);">● ${isEn ? "Recording... (ESC to stop)" : "Kaydediliyor... (Durdurmak için ESC)"}</strong>` : ""}</span>
              <div style="display: flex; gap: 6px;">
                <button id="${containerId}-record" class="${isRecording ? "btn-primary" : "btn-secondary"}" style="padding: 3px 10px; font-size: 11px;">
                  ${isRecording ? (isEn ? "⏹ Stop Recording" : "⏹ Kaydı Durdur") : (isEn ? "● Record Keys" : "● Canlı Kayıt")}
                </button>
                <button id="${containerId}-clear-steps" class="btn-ghost" style="padding: 3px 8px; font-size: 11px;">${isEn ? "Clear" : "Temizle"}</button>
              </div>
            </div>
            <div id="${containerId}-steps-view" style="font-family: var(--font-mono); font-size: 11.5px; color: var(--text-secondary);">
              ${draftSteps.length ? escapeHtml(formatMacroSteps(draftSteps)) : (isEn ? "No steps added yet" : "Henüz adım eklenmedi")}
            </div>
            <div style="display: flex; gap: 6px; flex-wrap: wrap;">
              <input id="${containerId}-key-inp" class="field-input" style="width: 150px;" type="text" placeholder="CTRL+C, R, F5..." />
              <button id="${containerId}-add-key" class="btn-secondary">+ ${isEn ? "Key" : "Tuş"}</button>
              <button id="${containerId}-add-lclick" class="btn-secondary">+ ${isEn ? "Left Click" : "Sol Tık"}</button>
              <button id="${containerId}-add-rclick" class="btn-secondary">+ ${isEn ? "Right Click" : "Sağ Tık"}</button>
              <button id="${containerId}-add-delay" class="btn-secondary">+ 50ms</button>
            </div>
          </div>

          <button id="${containerId}-save" class="btn-primary">${t("macro_save")}</button>
        </div>
      </div>
    `;

    fields.forEach((key, i) => {
      if (!draft[i]) return;
      const input = document.getElementById(`${containerId}-${key}`);
      if (key === "block") input.checked = draft[i].checked;
      else input.value = draft[i].value;
    });

    const updateStepsLabel = () => {
      const el = document.getElementById(`${containerId}-steps-view`);
      if (el) {
        el.textContent = draftSteps.length
          ? formatMacroSteps(draftSteps)
          : (isEn ? "No steps added yet" : "Henüz adım eklenmedi");
      }
    };

    macros.forEach((m) => {
      const tog = document.getElementById(`mc-tog-${m.id}`);
      if (tog) {
        tog.onchange = async (e) => {
          const res = await window.pywebview.api.toggle_macro(m.id, e.target.checked);
          if (res.ok) {
            macros = res.macros;
            render();
            showToast(e.target.checked ? `${m.name}: ON` : `${m.name}: OFF`);
          }
        };
      }
    });

    root.querySelectorAll(".mc-test-btn").forEach((btn) => {
      btn.onclick = async () => {
        const res = await window.pywebview.api.test_macro(btn.dataset.id);
        showToast(res.ok ? "OK!" : (res.error || "Error"));
      };
    });

    root.querySelectorAll(".mc-del-btn").forEach((btn) => {
      btn.onclick = async () => {
        const res = await window.pywebview.api.delete_macro(btn.dataset.id);
        if (res.ok) {
          macros = res.macros;
          render();
          showToast(isEn ? "Macro deleted" : "Makro silindi");
        }
      };
    });

    root.querySelectorAll(".mc-tpl-btn").forEach((btn) => {
      btn.onclick = () => {
        stopRecording();
        const tpl = MACRO_TEMPLATES[btn.dataset.tpl];
        if (!tpl) return;
        document.getElementById(`${containerId}-name`).value = tpl.name;
        draftSteps = tpl.steps.map((s) => ({ ...s }));
        updateStepsLabel();
      };
    });

    document.getElementById(`${containerId}-record`).onclick = () => {
      if (isRecording) {
        stopRecording();
        showToast(isEn ? "Recording stopped" : "Kayıt durduruldu");
        return;
      }
      draftSteps = [];
      isRecording = true;
      lastRecordTs = 0;

      const onKeyDown = (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        if (ev.key === "Escape") {
          stopRecording();
          showToast(isEn ? "Recording stopped" : "Kayıt durduruldu");
          return;
        }
        const combo = _eventToKeyCombo(ev);
        if (!combo) return;
        const now = performance.now();
        if (lastRecordTs > 0) {
          const dt = Math.max(20, Math.min(2000, Math.round(now - lastRecordTs)));
          draftSteps.push({ type: "delay", value: dt });
        }
        lastRecordTs = now;
        draftSteps.push({ type: "key", value: combo });
        updateStepsLabel();
      };

      window.addEventListener("keydown", onKeyDown, true);
      const observer = typeof MutationObserver === "function" ? new MutationObserver(() => {
        if (!root.isConnected || !document.getElementById(`${containerId}-record`)) stopRecording();
      }) : null;
      observer?.observe(document.body, { childList: true, subtree: true });
      _activeMacroRecorderCleanup = () => {
        window.removeEventListener("keydown", onKeyDown, true);
        observer?.disconnect();
        isRecording = false;
        if (root.isConnected) render();
      };
      render();
      showToast(isEn ? "Press keys to record (ESC to stop)" : "Tuşlara bas — durdurmak için ESC");
    };

    document.getElementById(`${containerId}-clear-steps`).onclick = () => {
      draftSteps = [];
      updateStepsLabel();
    };
    document.getElementById(`${containerId}-add-key`).onclick = () => {
      const inp = document.getElementById(`${containerId}-key-inp`);
      const val = inp.value.trim().toUpperCase();
      if (!val) return;
      draftSteps.push({ type: "key", value: val });
      inp.value = "";
      updateStepsLabel();
    };
    document.getElementById(`${containerId}-add-lclick`).onclick = () => {
      draftSteps.push({ type: "click", value: "left" });
      updateStepsLabel();
    };
    document.getElementById(`${containerId}-add-rclick`).onclick = () => {
      draftSteps.push({ type: "click", value: "right" });
      updateStepsLabel();
    };
    document.getElementById(`${containerId}-add-delay`).onclick = () => {
      draftSteps.push({ type: "delay", value: 50 });
      updateStepsLabel();
    };

    document.getElementById(`${containerId}-save`).onclick = async () => {
      const name = document.getElementById(`${containerId}-name`).value.trim();
      const trigger = document.getElementById(`${containerId}-trigger`).value;
      const repeat = Number(document.getElementById(`${containerId}-repeat`).value);
      stopRecording();
      const res = await window.pywebview.api.save_macro({
        name,
        trigger,
        repeat,
        enabled: true,
        block_original: document.getElementById(`${containerId}-block`).checked,
        steps: draftSteps,
      });
      if (res.ok) {
        macros = res.macros;
        render();
        showToast(`${res.macro.name} ✓`);
      } else {
        showToast(res.error || "Error");
      }
    };
  }

  render();
}
