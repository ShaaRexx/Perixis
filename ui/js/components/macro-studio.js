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
  let editingId = null;
  let isRecording = false;
  let lastRecordTs = 0;

  const stopRecording = stopMacroRecording;

  function render(reset = false) {
    const editing = macros.find(m => m.id === editingId);
    const isEn = window.currentLang === "en";
    const fields = ["name", "trigger", "repeat", "key-inp", "block"];
    const draft = reset ? [] : fields.map(key => root.querySelector(`#${containerId}-${key}`));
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
                  <button class="btn-ghost mc-edit-btn" data-id="${escapeHtml(m.id)}" style="padding: 4px 9px;">${t("prof_edit")}</button>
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
            <strong style="font-size: 12.5px;">${editing ? escapeHtml(editing.name) : t("macro_new")}</strong>
            <div class="pill-group">
              <button class="pill mc-tpl-btn" data-tpl="double_click">${isEn ? "Double Click" : "Çift Tık"}</button>
              <button class="pill mc-tpl-btn" data-tpl="copy_paste">Ctrl+C</button>
              <button class="pill mc-tpl-btn" data-tpl="paste">Ctrl+V</button>
              <button class="pill mc-tpl-btn" data-tpl="discord_mute">Discord Mute</button>
            </div>
          </div>

          <div class="grid-2" style="gap: 8px;">
            <input maxlength="48" id="${containerId}-name" class="field-input" type="text" placeholder="${isEn ? "Macro name" : "Makro adı (Örn: Hızlı Silah Değiştir)"}" />
            <div style="display: flex; gap: 8px;">
              <select id="${containerId}-trigger" class="field-input" style="flex: 1;">
                <option value="mouse_x2">Mouse 5 (İleri / Forward)</option>
                <option value="mouse_x1">Mouse 4 (Geri / Back)</option>
                <option value="mouse_middle">Orta Tuş / Middle</option>
              </select>
              <select id="${containerId}-repeat" class="field-input" style="width: 78px;">
                ${Array.from({length:20}, (_,i) => `<option value="${i+1}">${i+1}x</option>`).join("")}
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
            ${isRecording ? "" : `<details class="mc-sequence">
              <summary>${t("macro_sequence")}</summary>
              <div class="mc-steps"></div>
            </details>`}
            <div style="display: flex; gap: 6px; flex-wrap: wrap;">
              <input id="${containerId}-key-inp" class="field-input" style="width: 150px;" type="text" placeholder="CTRL+C, R, F5..." />
              <button id="${containerId}-assign" class="btn-secondary">${t("macro_assign")}</button>
              <button id="${containerId}-add-key" class="btn-secondary">+ ${isEn ? "Key" : "Tuş"}</button>
              <button id="${containerId}-add-lclick" class="btn-secondary">+ ${isEn ? "Left Click" : "Sol Tık"}</button>
              <button id="${containerId}-add-rclick" class="btn-secondary">+ ${isEn ? "Right Click" : "Sağ Tık"}</button>
              <button id="${containerId}-add-delay" class="btn-secondary">+ 50ms</button>
            </div>
          </div>

          <div class="muted mc-binding" role="status"></div>
          <button id="${containerId}-save" class="btn-primary">${t(editing ? "prof_save_changes" : "macro_save")}</button>
          ${editing ? `<button class="btn-ghost mc-cancel">${t("modal_cancel")}</button>` : ""}
        </div>
      </div>
    `;

    fields.forEach((key, i) => {
      if (!draft[i]) return;
      const input = document.getElementById(`${containerId}-${key}`);
      if (key === "block") input.checked = draft[i].checked;
      else input.value = draft[i].value;
    });

    const trigger = document.getElementById(`${containerId}-trigger`);
    const updateBinding = () => {
      const owner = macros.find(m => m.enabled && m.trigger === trigger.value && m.id !== editingId);
      const conflict = owner && (!editing || editing.enabled);
      const note = root.querySelector(".mc-binding");
      if (note) note.textContent = t("macro_scope") + (conflict ? " · " + t("macro_replaces").replace("{name}", () => owner.name) : "");
    };
    trigger.onchange = updateBinding;
    updateBinding();

    const sequence = root.querySelector(".mc-sequence");
    function drawSequence() {
      if (!sequence?.open) return;
      const list = sequence.querySelector(".mc-steps");
      list.innerHTML = draftSteps.map((step, i) => `
        <div class="mc-step">
          <span>${i + 1}.</span>
          ${step.type === "delay"
            ? `<label><input class="field-input" type="number" min="0" max="5000" step="1"
                value="${Number(step.value)}" aria-label="${t("macro_wait")}"> ms</label>`
            : `<span>${escapeHtml(formatMacroSteps([step]))}</span>`}
          <button type="button" class="pill" aria-label="${t("macro_up")}" ${i ? "" : "disabled"}>↑</button>
          <button type="button" class="pill" aria-label="${t("macro_down")}" ${i + 1 < draftSteps.length ? "" : "disabled"}>↓</button>
          <button type="button" class="pill">${t("macro_remove")}</button>
        </div>`).join("");
      [...list.children].forEach((row, i) => {
        const input = row.querySelector("input");
        if (input) input.onchange = () => {
          const ms = input.valueAsNumber;
          if (!Number.isInteger(ms) || ms < 0 || ms > 5000) {
            input.value = draftSteps[i].value;
            return showToast(t("macro_wait"));
          }
          draftSteps[i].value = ms;
          updateStepsLabel(false);
        };
        const [up, down, remove] = row.querySelectorAll("button");
        function move(to) {
          if (to < 0 || to >= draftSteps.length) return;
          [draftSteps[i], draftSteps[to]] = [draftSteps[to], draftSteps[i]];
          updateStepsLabel();
          list.children[to].querySelector("button:not(:disabled)")?.focus();
        }
        up.onclick = () => move(i - 1);
        down.onclick = () => move(i + 1);
        remove.onclick = () => {
          draftSteps.splice(i, 1);
          updateStepsLabel();
        };
      });
    }
    if (sequence) sequence.ontoggle = drawSequence;
    const updateStepsLabel = (refresh = true) => {
      if (refresh) drawSequence();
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

    function clearEditor() {
      stopRecording();
      editingId = null;
      draftSteps = [];
      render(true);
    }
    const cancel = root.querySelector(".mc-cancel");
    if (cancel) cancel.onclick = clearEditor;
    root.querySelectorAll(".mc-edit-btn").forEach(btn => {
      btn.onclick = () => {
        stopRecording();
        const macro = macros.find(m => m.id === btn.dataset.id);
        if (!macro) return;
        editingId = macro.id;
        draftSteps = macro.steps.map(step => ({...step}));
        render(true);
        const field = key => document.getElementById(`${containerId}-${key}`);
        field("name").value = macro.name;
        field("trigger").value = macro.trigger;
        field("trigger").onchange();
        field("repeat").value = macro.repeat;
        field("block").checked = macro.block_original;
        field("name").focus();
      };
    });

    root.querySelectorAll(".mc-test-btn").forEach((btn) => {
      btn.onclick = async () => {
        const res = await window.pywebview.api.test_macro(btn.dataset.id);
        showToast(res.ok ? "OK!" : t(res.error === "MACRO_BUSY" ? "macro_busy" : "device_failed"));
      };
    });

    root.querySelectorAll(".mc-del-btn").forEach((btn) => {
      btn.onclick = async () => {
        const res = await window.pywebview.api.delete_macro(btn.dataset.id);
        if (res.ok) {
          macros = res.macros;
          if (btn.dataset.id === editingId) clearEditor();
          else render();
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
        if (draftSteps.length >= 49) {
          stopRecording();
          return showToast(t("macro_invalid"));
        }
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
    document.getElementById(`${containerId}-assign`).onclick = () => {
      if (isRecording) return;
      const input = document.getElementById(`${containerId}-key-inp`);
      const value = input.value.trim().toUpperCase();
      if (!value) return input.focus();
      draftSteps = [{type:"key", value}];
      document.getElementById(`${containerId}-repeat`).value = "1";
      document.getElementById(`${containerId}-block`).checked = true;
      const name = document.getElementById(`${containerId}-name`);
      if (!name.value.trim()) name.value = value.slice(0, 48);
      input.value = "";
      updateStepsLabel();
    };

    function appendStep(type, value) {
      if (draftSteps.length >= 50) {
        showToast(t("macro_invalid"));
        return false;
      }
      draftSteps.push({type, value});
      updateStepsLabel();
      return true;
    }
    document.getElementById(`${containerId}-add-key`).onclick = () => {
      const inp = document.getElementById(`${containerId}-key-inp`);
      const val = inp.value.trim().toUpperCase();
      if (val && appendStep("key", val)) inp.value = "";
    };
    document.getElementById(`${containerId}-add-lclick`).onclick = () => appendStep("click", "left");
    document.getElementById(`${containerId}-add-rclick`).onclick = () => appendStep("click", "right");
    document.getElementById(`${containerId}-add-delay`).onclick = () => appendStep("delay", 50);

    document.getElementById(`${containerId}-save`).onclick = async () => {
      const name = document.getElementById(`${containerId}-name`).value.trim();
      const trigger = document.getElementById(`${containerId}-trigger`).value;
      const repeat = Number(document.getElementById(`${containerId}-repeat`).value);
      stopRecording();
      const res = await window.pywebview.api.save_macro({
        name,
        trigger,
        repeat,
        id: editing?.id,
        enabled: editing ? editing.enabled : true,
        block_original: document.getElementById(`${containerId}-block`).checked,
        steps: draftSteps,
      });
      if (res.ok) {
        macros = res.macros;
        clearEditor();
        showToast(`${res.macro.name} ✓`);
      } else {
        showToast(t(res.error === "INVALID_SHORTCUT" ? "macro_bad_key" : "macro_invalid"));
      }
    };
  }

  render();
}
