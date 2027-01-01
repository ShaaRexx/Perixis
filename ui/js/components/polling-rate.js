function formatPollingRate(hz) {
  return hz >= 1000 ? `${hz / 1000}K Hz` : `${hz} Hz`;
}

function renderPollingRates(prefix, rates, current) {
  return rates.map(hz => `
    <button class="pill ${prefix}-poll-btn ${Number(current) === hz ? "active" : ""}" data-hz="${escapeHtml(hz)}">
      ${escapeHtml(formatPollingRate(hz))}
    </button>`).join("");
}

function wirePollingRates(panel, prefix, commit) {
  const buttons = panel.querySelectorAll("." + prefix + "-poll-btn");
  buttons.forEach(btn => {
    btn.onclick = async () => {
      const hz = Number(btn.dataset.hz);
      if (!await commit(hz)) return;
      buttons.forEach(other => other.classList.toggle("active", other === btn));
      setText(panel.querySelector("#" + prefix + "-poll-badge"), hz + " Hz");
      setText(panel.querySelector("[data-polling-rate]"), hz + " Hz");
      setText(panel.querySelector("[data-compact-rate]"), formatPollingRate(hz));
      showToast(`Polling Rate: ${hz} Hz`);
    };
  });
}
