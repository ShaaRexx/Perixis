let toastTimer = null;

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(msg) {
  const el = document.getElementById("status-toast");
  el.textContent = (window.currentLang === "en" && window.translateTextToEn)
    ? window.translateTextToEn(String(msg ?? ""))
    : msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 2200);
}

function renderToggle(id, checked) {
  return `
    <label class="toggle">
      <input id="${escapeHtml(id)}" type="checkbox" ${checked ? "checked" : ""} />
      <span class="toggle-track"></span>
    </label>
  `;
}

function setText(el, value) {
  if (el && el.textContent !== value) el.textContent = value;
}

function safeRgb(value, fallback) {
  return typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value) ? value : fallback;
}
