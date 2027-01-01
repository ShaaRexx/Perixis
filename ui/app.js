// Entry point. Dependencies are loaded in order by index.html.
// Topbar quick theme toggle
document.getElementById("btn-quick-theme").onclick = async () => {
  const nextTheme = currentTheme === "dark" ? "light" : "dark";
  applyThemeToDom(nextTheme, currentAccent);
  await window.pywebview.api.set_app_setting("theme", nextTheme);
  if (activeView === "__settings__") {
    await openSettingsView();
  }
  showToast(nextTheme === "dark" ? "Koyu tema" : "Açık tema");
};

document.getElementById("btn-overview").onclick = openOverviewView;
document.getElementById("btn-mixer").onclick = () => openMixerView(false);
document.getElementById("btn-profiles").onclick = openProfilesView;
document.getElementById("btn-discovery").onclick = openDiscoveryView;
document.getElementById("btn-settings").onclick = openSettingsView;
const _btnRescanEl = document.getElementById("btn-rescan");
if (_btnRescanEl) _btnRescanEl.onclick = () => loadDevices(true);
const _btnSpatialEl = document.getElementById("btn-spatial");
if (_btnSpatialEl) _btnSpatialEl.onclick = () => window.pywebview.api.open_url("ms-settings:sound");

window.addEventListener("pywebviewready", async () => {
  await initThemeFromConfig();
  await loadDevices();
  try {
    const justUpd = await window.pywebview.api.consume_just_updated();
    if (justUpd && justUpd.to) {
      refreshVisibleProductImages();
      showToast(`Perixis v${justUpd.to} ${t("updated_toast")}`);
    }
  } catch (_) {}
  scheduleReleaseCheck(5000);
});

window.addEventListener("focus", () => {
  if (nextReleaseCheck) checkRelease();
});
