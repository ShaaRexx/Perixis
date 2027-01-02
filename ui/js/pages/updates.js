let latestUpdateInfo = null;
let _updatePollTimer = null;

function showSidebarUpdateButton(res) {
  latestUpdateInfo = res;
  const btn = document.getElementById("btn-sidebar-update");
  const lbl = document.getElementById("lbl-sidebar-update");
  if (btn && lbl) {
    lbl.textContent = `${t("sidebar_update_avail")} (v${res.latest_version})`;
    btn.classList.remove("hidden");
    btn.onclick = async () => {
      await openSettingsView();
      const card = document.getElementById("card-settings-update");
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.classList.add("card-highlight-pulse");
        setTimeout(() => card.classList.remove("card-highlight-pulse"), 1800);
      }
    };
  }
  // If user is already viewing Settings when background check discovers an update, reveal the green button live
  const btnInstall = document.getElementById("btn-install-upd");
  const lblInstall = document.getElementById("lbl-install-upd");
  const stEl = document.getElementById("lbl-manual-upd-status");
  if (btnInstall) {
    btnInstall.classList.remove("hidden");
    if (lblInstall) lblInstall.textContent = `${t("settings_install_btn")} (v${res.latest_version})`;
  }
  if (stEl && res.current_version && res.latest_version) {
    stEl.textContent = `v${res.current_version} → v${res.latest_version}`;
  }
}

function renderUpdateProgressState(prog) {
  const wrap = document.getElementById("upd-progress-wrap");
  const stageEl = document.getElementById("upd-progress-stage");
  const statsEl = document.getElementById("upd-progress-stats");
  const fillEl = document.getElementById("upd-progress-fill");
  const btnInstall = document.getElementById("btn-install-upd");
  const btnCheck = document.getElementById("btn-manual-check-upd");
  if (!wrap || !prog || prog.state === "idle") return;

  wrap.classList.remove("hidden");
  const msgRaw = prog.message || "Güncelleniyor...";
  if (stageEl) {
    stageEl.textContent = (window.currentLang === "en" && window.translateTextToEn)
      ? window.translateTextToEn(msgRaw)
      : msgRaw;
  }
  if (fillEl) {
    fillEl.style.width = `${Math.max(4, Math.min(100, prog.percent || 0))}%`;
    fillEl.classList.toggle("error", prog.state === "error");
  }
  if (statsEl) {
    if (prog.state === "error") {
      statsEl.textContent = window.currentLang === "en" ? "Error" : "Hata";
    } else if (prog.state === "downloading" && prog.total_mb > 0) {
      statsEl.textContent = window.currentLang === "en"
        ? `${prog.percent}% · ${prog.downloaded_mb} / ${prog.total_mb} MB (${prog.speed_mbps} MB/s)`
        : `%${prog.percent} · ${prog.downloaded_mb} / ${prog.total_mb} MB (${prog.speed_mbps} MB/s)`;
    } else {
      statsEl.textContent = window.currentLang === "en" ? `${prog.percent || 0}%` : `%${prog.percent || 0}`;
    }
  }

  const busy = ["downloading", "verifying", "extracting", "applying"].includes(prog.state);
  if (btnInstall) btnInstall.disabled = busy;
  if (btnCheck) btnCheck.disabled = busy;
}

async function syncUpdateProgressUi() {
  try {
    const prog = await window.pywebview.api.get_update_progress();
    if (prog && prog.state && prog.state !== "idle") {
      renderUpdateProgressState(prog);
      if (["downloading", "verifying", "extracting", "applying"].includes(prog.state) && !_updatePollTimer) {
        startUpdateProgressPolling();
      }
    }
  } catch (_) {}
}

function startUpdateProgressPolling() {
  if (_updatePollTimer) clearInterval(_updatePollTimer);
  _updatePollTimer = setInterval(async () => {
    try {
      const prog = await window.pywebview.api.get_update_progress();
      renderUpdateProgressState(prog);
      if (prog && prog.state === "error") {
        clearInterval(_updatePollTimer);
        _updatePollTimer = null;
        showToast(prog.error || "Güncelleme başarısız");
      }
    } catch (_) {}
  }, 150);
}

async function startHybridUpdateFlow() {
  if (!latestUpdateInfo || (!latestUpdateInfo.setup_url && !latestUpdateInfo.download_url)) {
    if (latestUpdateInfo && latestUpdateInfo.html_url) {
      window.pywebview.api.open_url(latestUpdateInfo.html_url);
    }
    return;
  }
  const btnInstall = document.getElementById("btn-install-upd");
  const btnCheck = document.getElementById("btn-manual-check-upd");
  if (btnInstall) btnInstall.disabled = true;
  if (btnCheck) btnCheck.disabled = true;

  const res = await window.pywebview.api.start_app_update(
    latestUpdateInfo.setup_url || null,
    latestUpdateInfo.download_url || null,
    latestUpdateInfo.latest_version || "",
    latestUpdateInfo.sha256_setup || null,
    latestUpdateInfo.sha256_zip || null
  );
  if (!res || !res.ok) {
    if (btnInstall) btnInstall.disabled = false;
    if (btnCheck) btnCheck.disabled = false;
    showToast(String(res?.error).startsWith("BACKUP_") ? backupErrorMessage(res.error) : res?.error === "GitHub / SHA-256" ? t("update_unverified") : (res?.error || "Güncelleme başlatılamadı"));
    return;
  }
  startUpdateProgressPolling();
}

// One request at a time, including manual checks. Retry earlier after outages.
let releaseRequest = null;
let nextReleaseCheck = 0;
let releaseTimer = null;
function scheduleReleaseCheck(delay) {
  clearTimeout(releaseTimer);
  nextReleaseCheck = Date.now() + delay;
  releaseTimer = setTimeout(() => checkRelease(), delay);
}

function checkRelease(manual = false) {
  if (releaseRequest) return releaseRequest;
  if (!manual && Date.now() < nextReleaseCheck) return;
  releaseRequest = Promise.resolve()
    .then(() => window.pywebview.api.check_app_update(null))
    .catch(() => ({ok: false}))
    .then(result => {
      scheduleReleaseCheck(result?.ok ? 6 * 3600000 : 15 * 60000);
      if (result?.ok && result.update_available) showSidebarUpdateButton(result);
      else {
        latestUpdateInfo = null;
        document.getElementById("btn-sidebar-update")?.classList.add("hidden");
        document.getElementById("btn-install-upd")?.classList.add("hidden");
      }
      return result;
    })
    .finally(() => { releaseRequest = null; });
  return releaseRequest;
}
