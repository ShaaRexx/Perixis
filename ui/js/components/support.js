// Catalog lookup is opt-in. The connected list reuses the last device snapshot.
function supportPanel() {
  return `<section class="card" id="support-panel">
    <div class="card-header">
      <div class="card-title">${t("support_title")}</div>
      <button class="btn-secondary" aria-expanded="false" aria-controls="support-search">${t("support_search")}</button>
    </div>
    <div id="support-connected"></div>
    <div id="support-search" hidden>
      <p class="muted">${t("support_hint")}</p>
      <div class="support-filters">
        <input class="input" type="search" maxlength="96" aria-label="${t("support_query")}" placeholder="${t("support_query")}">
        <select aria-label="${t("support_category")}">
          <option value="">${t("support_category")}</option>
          ${["headset","mouse","keyboard","gamepad"].map(k => `<option value="${k}">${categoryLabel(k)}</option>`).join("")}
        </select>
        <select aria-label="${t("support_feature")}"></select>
      </div>
      <div class="muted" role="status"></div>
      <div id="support-results"></div>
      <button class="btn-secondary" hidden>${t("support_more")}</button>
    </div>
  </section>`;
}

function groupSupportModels(rows) {
  const models = new Map();
  for (const r of rows) {
    const key = JSON.stringify([r.brand,r.name,r.category,r.driver,r.condition,r.support]);
    if (!models.has(key)) models.set(key, {...r, ids:[]});
    models.get(key).ids.push(r.usb);
  }
  return [...models.values()];
}

function supportRow(d) {
  const s = d.support;
  const groups = ["hardware","readings","windows"].filter(k => s[k].length);
  const details = groups.map(k => `<div class="muted"><strong>${t("support_"+k)}</strong> · ${s[k].map(c => t("cap_"+c)).join(", ")}</div>`);
  const usb = d.usb || [d.vendor_id,d.product_id].map(v => String(v || "").replace(/^0x/i,"")).join(":");
  const multiple = d.ids?.length > 1;
  if (multiple) details.unshift(`<div class="muted">${t("support_ids")} · ${escapeHtml(d.ids.join(" · "))}</div>`);
  return `<details class="support-row">
    <summary><span>${escapeHtml(d.name)} <small class="muted">${multiple ? d.ids.length + " " + t("support_ids") : escapeHtml(usb)}</small></span>
      <span class="badge support-${s.level}">${t("support_"+s.level)}</span></summary>
    ${details.join("") || `<div class="muted">${t("support_none")}</div>`}
    ${d.condition ? `<div class="muted">${t("support_"+d.condition)}</div>` : ""}
  </details>`;
}

function refreshConnectedSupport() {
  const list = document.getElementById("support-connected");
  if (!list) return;
  const current = devices.filter(d => d.support);
  list.innerHTML = current.length ? current.map(supportRow).join("") : `<div class="muted">${t("support_empty")}</div>`;
}

function bindSupportPanel(panel) {
  const root = panel.querySelector("#support-panel");
  if (!root) return;
  refreshConnectedSupport();
  const toggle = root.querySelector("button");
  const box = root.querySelector("#support-search");
  const input = box.querySelector("input");
  const [category, feature] = box.querySelectorAll("select");
  const status = box.querySelector("[role=status]");
  const results = box.querySelector("#support-results");
  const more = box.querySelector("button");
  let rows, matches, shown;

  function appendPage() {
    const page = matches.slice(shown, shown + 12);
    results.insertAdjacentHTML("beforeend", page.map(supportRow).join(""));
    shown += page.length;
    more.hidden = shown >= matches.length;
  }
  function filter() {
    if (!rows) return;
    const query = input.value.trim().toLowerCase().replace(/0x(?=[a-f0-9]{4})/g,"");
    const filtered = rows.filter(r => (!category.value || r.category === category.value) &&
      (!feature.value || r.features.includes(feature.value)) && r.search.includes(query));
    matches = groupSupportModels(filtered);
    status.textContent = matches.length + " " + t("support_models") + " · " +
      filtered.length + " / " + rows.length + " " + t("support_ids");
    results.replaceChildren();
    shown = 0;
    appendPage();
  }
  more.onclick = appendPage;
  input.oninput = category.onchange = feature.onchange = filter;
  toggle.onclick = async () => {
    box.hidden = !box.hidden;
    toggle.setAttribute("aria-expanded", String(!box.hidden));
    toggle.textContent = t(box.hidden ? "support_search" : "support_close");
    if (box.hidden) return;
    if (!rows) {
      status.textContent = t("scanning");
      toggle.disabled = true;
      try {
        const catalog = await window.pywebview.api.get_support_catalog();
        if (!root.isConnected) return;
        rows = catalog.map(r => ({...r,
          features: [...r.support.hardware, ...r.support.readings, ...r.support.windows],
          search: [r.name,r.brand,r.id,r.usb,r.driver].join(" ").toLowerCase()
        }));
        feature.replaceChildren(new Option(t("support_feature"), ""));
        const keys = [...new Set(rows.flatMap(r => r.features))];
        keys.sort((a,b) => t("cap_"+a).localeCompare(t("cap_"+b),window.currentLang));
        for (const key of keys) feature.add(new Option(t("cap_"+key), key));
        filter();
      } catch {
        rows = null;
        status.textContent = t("device_failed");
      } finally { toggle.disabled = false; }
    }
    input.focus();
  };
}
