import { models, serviceHealth, modelStatus } from "./local-ai.js";

export function assistantStatus(onReady) {
  const panel = document.querySelector("#setup");
  const summary = document.querySelector("#setup-status");
  const refresh = document.querySelector("#refresh");
  const notice = document.querySelector("#local-chat-notice");
  const details = document.querySelector("#service-details");
  const rows = new Map();
  let health = null;
  let checking = false;
  let checked = false;

  for (const model of models) {
    const row = document.createElement("div");
    row.className = "model-row";
    const label = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = model.name;
    const caption = document.createElement("small");
    caption.textContent = model.purpose;
    label.append(name, caption);
    const status = document.createElement("span");
    status.className = "model-status";
    row.append(label, status);
    rows.set(model.tag, status);
    document.querySelector("#model-list").append(row);
  }

  function render() {
    const ready = health?.ready === true;
    summary.textContent = checking ? "Checking availability…" : ready ? "Ready" : "Temporarily unavailable";
    summary.classList.toggle("ready", ready);
    notice.hidden = !checked || ready;
    details.textContent = checked && !ready ? health?.error || "Could not reach the assistant. Please try again." : "";
    refresh.disabled = checking;
    for (const [tag, row] of rows) row.textContent = modelStatus(health, tag);
    onReady(ready);
  }

  async function check() {
    if (checking) return;
    checking = true;
    render();
    try {
      health = await serviceHealth();
    } catch {
      health = null;
    } finally {
      checking = false;
      checked = true;
      render();
    }
  }

  refresh.addEventListener("click", check);
  window.addEventListener("focus", check);
  check();
  return { check, open() { panel.open = true; } };
}
