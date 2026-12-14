// The same relative API serves the independent local installation and hosted website.
export const models = [
  { tag: "bge-m3:latest", name: "BGE-M3", purpose: "Finds lecture passages" },
  { tag: "qwen3.5:4b-q4_K_M", name: "Qwen 3.5 · 4B", purpose: "Writes your answer" }
];

export async function serviceHealth() {
  const response = await fetch("./api/health", { cache: "no-store", signal: AbortSignal.timeout(20000) });
  const data = await response.json();
  if (typeof data.ready !== "boolean") throw new Error("Could not check assistant availability.");
  return data;
}

export function modelList(health) {
  if (!health?.models?.length) return [];
  return health.models.map((record, index) => ({ tag: record.tag,
    name: record.tag === "@cf/google/gemma-4-26b-a4b-it" ? "Gemma 4 · 26B" : record.tag === "@cf/qwen/qwen3.8-27b" ? "Qwen 3.8 · 27B" : record.tag.includes("bge-m3") ? "BGE-M3" : record.tag.includes("qwen3.5") ? "Qwen 3.5 · 4B" : record.tag,
    purpose: index === 0 ? "Finds lecture passages" : "Writes your answer" }));
}

export async function serviceUsage() {
  const response = await fetch("./api/usage", { cache: "no-store", signal: AbortSignal.timeout(8000) });
  return response.json();
}

export function modelStatus(health, tag) {
  const model = health?.models?.find(item => item.tag === tag);
  if (health?.mode === "cloud" && model?.installed === true) return "Cloud service configured";
  if (model?.active === true) return "Active in memory";
  if (model?.installed === true) return "Installed";
  if (model?.installed === false) return "Unavailable";
  return "Status unavailable";
}

async function readFrames(response, onFrame, signal) {
  if (!response.body) throw new Error("The assistant returned an empty response stream.");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finished = false;
  function readLine(line) {
    if (line.trim()) onFrame(JSON.parse(line));
  }
  try {
    while (true) {
      signal?.throwIfAborted();
      const { value, done } = await reader.read();
      signal?.throwIfAborted();
      buffer += decoder.decode(value, { stream: !done });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      lines.forEach(readLine);
      if (done) {
        finished = true;
        break;
      }
    }
    readLine(buffer);
  } finally {
    if (!finished) await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export async function ask(question, update, filters = {}, onText = () => {}, history = [], signal = null) {
  update("Searching the lecture library…");
  const controller = new AbortController();
  const cancel = () => controller.abort(signal.reason);
  signal?.addEventListener("abort", cancel, { once: true });
  if (signal?.aborted) cancel();
  const timeout = setTimeout(() => controller.abort(new DOMException("The assistant took too long to answer.", "TimeoutError")), 600000);
  try {
    const response = await fetch("./api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json", "Accept": "application/x-ndjson" },
      body: JSON.stringify({
        q: question,
        subject: filters.subject || "",
        course: filters.course || "",
        history: history.slice(-6).map(({ role, content }) => ({ role, content: Array.from(content).slice(0, 1200).join("") }))
      }),
      cache: "no-store",
      signal: controller.signal
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      const retry = response.status === 429 ? "The assistant is busy. Please wait and try again." : "Could not contact the assistant. Please try again.";
      return { error: detail.error || retry };
    }
    let answer = "";
    let result;
    await readFrames(response, frame => {
      if (frame.type === "status") update(frame.message);
      else if (frame.type === "delta") {
        answer += frame.text;
        onText(answer);
      } else if (frame.type === "result") result = frame;
      else if (frame.type === "error") result = { ...frame, answer: null, error: frame.error || "Could not complete the answer." };
    }, controller.signal);
    if (!result || (!result.error && !result.answer?.trim())) throw new Error("The response was interrupted. Please retry.");
    return result;
  } catch (error) {
    signal?.throwIfAborted();
    if (controller.signal.reason?.name === "TimeoutError") return { error: "The assistant took too long to answer. Please try again." };
    return { error: "Could not complete the answer. Please try again." };
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener("abort", cancel);
  }
}
