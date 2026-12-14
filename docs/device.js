import { serviceHealth, serviceUsage, modelList, modelStatus } from "./local-ai.js";

export function assistantStatus(onReady) {
  const panel = document.querySelector("#setup");
  const summary = document.querySelector("#setup-status");
  const refresh = document.querySelector("#refresh");
  const notice = document.querySelector("#local-chat-notice");
  const details = document.querySelector("#service-details");
  const usage = document.querySelector("#usage-status");
  const engine = document.querySelector("#engine-name");
  let checking = false;
  let health = null;
  let checked = false;
  let retryCount = 0;
  let retryTimer;

  function render() {
    const ready = health?.ready === true;
    summary.textContent = checking ? "Checking availability…" : ready ? "Ready" : "Temporarily unavailable";
    summary.classList.toggle("ready", ready);
    notice.hidden = !checked || ready;
    details.textContent = checked && !ready ? health?.error || "The service may be waking up. Please wait or check again." : "";
    if (health?.mode === "local") {
      const instruction = ready ? "Both Ollama models are available on this computer. Local questions have no daily or per-minute limit." : "Install and start Ollama, then run: ollama pull bge-m3:latest and ollama pull qwen3.5:4b-q4_K_M. See the project README for setup.";
      details.textContent = [details.textContent, instruction].filter(Boolean).join(" ");
    }
    refresh.disabled = checking;
    const models = modelList(health);
    engine.textContent = models[1]?.name || "Model status unavailable";
    document.querySelector("#model-list").replaceChildren(...models.map(model => {
      const row = document.createElement("div"); row.className = "model-row";
      const label = document.createElement("div");
      const name = document.createElement("strong"); name.textContent = model.name;
      const caption = document.createElement("small"); caption.textContent = model.purpose;
      label.append(name, caption);
      const state = document.createElement("span"); state.className = "model-status"; state.textContent = modelStatus(health, model.tag);
      row.append(label, state); return row;
    }));
    if (!ready) usage.textContent = checking ? "Checking service…" : "Assistant temporarily unavailable";
    onReady(ready);
  }

  async function check() {
    if (checking) return;
    clearTimeout(retryTimer);
    checking = true; render();
    try { health = await serviceHealth(); }
    catch { health = null; }
    finally { checking = false; checked = true; render(); }
    if (health?.ready) {
      retryCount = 0;
      if (health.mode === "cloud") {
        try {
          const value = await serviceUsage();
          if (Number.isInteger(value.remainingGlobal) && Number.isInteger(value.remainingUser)) {
            usage.textContent = `Today: ${value.remainingUser}/${value.dailyUserLimit} for your network · ${value.remainingGlobal}/${value.dailyGlobalLimit} shared`;
            if (!value.remainingUser || !value.remainingGlobal) usage.textContent += " · resets 00:00 UTC";
          } else usage.textContent = "Daily usage temporarily unavailable";
        } catch { usage.textContent = "Daily usage temporarily unavailable"; }
      } else usage.textContent = "Local AI · unlimited daily questions";
    } else if (retryCount++ < 5) retryTimer = setTimeout(check, 12000);
  }
  refresh.addEventListener("click", () => { retryCount = 0; check(); });
  window.addEventListener("focus", check);
  check();
  return { check, open() { panel.open = true; } };
}
