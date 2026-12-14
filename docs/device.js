import { models, installedModels, downloadModel } from "./local-ai.js";

export function deviceSetup(onReady) {
  const panel = document.querySelector("#setup");
  const summary = document.querySelector("#setup-status");
  const refresh = document.querySelector("#refresh");
  const help = document.querySelector("#connection-help");
  const notice = document.querySelector("#local-chat-notice");
  const note = document.querySelector("#download-note");
  const rows = new Map();
  let installed = null;
  let downloading = null;
  let checking = false;
  let initial = true;

  const originHelp = document.querySelector("#origin-help");
  originHelp.hidden = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  document.querySelector("#origin-command").textContent =
    "launchctl setenv OLLAMA_ORIGINS '" + location.origin + "'\nopen -a Ollama";

  for (const model of models) {
    const row = document.createElement("div");
    row.className = "model-row";
    const label = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = model.name;
    const caption = document.createElement("small");
    caption.textContent = model.purpose + " · " + model.size;
    label.append(name, caption);
    const action = document.createElement("button");
    action.type = "button";
    action.setAttribute("aria-label", "Download " + model.name);
    action.addEventListener("click", () => pull(model));
    const status = document.createElement("span");
    status.className = "model-status";
    const meter = document.createElement("progress");
    meter.setAttribute("aria-label", model.name + " download progress");
    meter.max = 100;
    meter.hidden = true;
    row.append(label, status, action, meter);
    rows.set(model.tag, { action, status, meter });
    document.querySelector("#model-list").append(row);
  }

  function render() {
    const count = models.filter(m => installed?.has(m.tag)).length;
    const ready = count === models.length;
    summary.textContent = checking ? "Checking Ollama…" : downloading ? "Download in progress" :
      ready ? "Requirements already satisfied · 2/2" : installed ? count + "/2 installed" : "Connect Ollama";
    summary.classList.toggle("ready", ready);
    help.hidden = installed !== null || checking;
    notice.hidden = help.hidden;
    refresh.disabled = checking || Boolean(downloading);
    for (const model of models) {
      const row = rows.get(model.tag);
      const present = installed?.has(model.tag);
      const active = downloading === model.tag;
      row.action.hidden = !installed || present || active;
      row.action.disabled = checking || Boolean(downloading);
      row.action.textContent = "Download";
      if (!active) {
        row.status.textContent = present ? "✓ Already installed" : installed ? "" : "Awaiting connection";
        row.meter.hidden = true;
      }
    }
    onReady(ready);
  }

  async function check() {
    if (checking || downloading) return;
    checking = true;
    render();
    try {
      installed = await installedModels();
    } catch {
      installed = null;
    } finally {
      checking = false;
      const compactScreen = matchMedia("(max-width: 760px), (max-height: 520px)").matches;
      if (initial && !compactScreen && models.some(m => !installed?.has(m.tag))) panel.open = true;
      initial = false;
      render();
    }
  }

  async function pull(model) {
    if (downloading || checking || !installed || installed.has(model.tag)) return;
    downloading = model.tag;
    const row = rows.get(model.tag);
    note.textContent = "";
    row.status.textContent = "Starting download…";
    row.meter.hidden = false;
    row.meter.removeAttribute("value");
    render();
    try {
      await downloadModel(model.tag, (status, percent) => {
        row.status.textContent = percent === null ? status : status + " · " + percent + "%";
        if (percent === null) row.meter.removeAttribute("value");
        else row.meter.value = percent;
      });
      installed = await installedModels();
      if (!installed.has(model.tag)) throw new Error("Ollama has not confirmed the installation yet. Select Check again.");
      note.textContent = model.name + " is ready.";
    } catch (error) {
      note.textContent = model.name + ": " + error.message + " Check your connection and retry.";
      try { installed = await installedModels(); } catch { installed = null; }
    } finally {
      downloading = null;
      render();
    }
  }

  refresh.addEventListener("click", () => { note.textContent = ""; check(); });
  window.addEventListener("focus", check);
  check();
  return { check, open() { panel.open = true; } };
}
