import { catalog } from "./library.js";
import { activeModels, installedModels, models } from "./local-ai.js";

const numbers = new Intl.NumberFormat("en-US");
const text = value => String(value ?? "").trim();
const uniqueCount = (rows, key) => new Set(rows.map(row => text(row[key])).filter(Boolean)).size;

function element(tag, value = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

function metric(label, value, note) {
  const item = element("div", "", "data-item");
  item.append(element("span", label), element("strong", value));
  if (note) item.append(element("small", note));
  return item;
}

function homeMetrics(target, lectures, chunkTotal) {
  const values = [
    ["Lectures", lectures.length],
    ["Courses", uniqueCount(lectures, "course_name")],
    ["Universities", uniqueCount(lectures, "university")],
    ["Passages", chunkTotal],
  ];
  target.replaceChildren(...values.map(([label, value]) => {
    const item = element("div", "", "stat-cell");
    item.append(element("strong", numbers.format(value)), element("span", label));
    return item;
  }));
}

function knowledgeMetrics(target, { lectures, dimensions }, chunkTotal) {
  const transcripts = lectures.filter(row => row.chunks > 0).length;
  const durations = lectures.map(row => Number(row.duration_seconds)).filter(seconds => Number.isFinite(seconds) && seconds > 0);
  const hours = durations.reduce((total, seconds) => total + seconds, 0) / 3600;
  const runtimeLabel = durations.length === lectures.length && lectures.length ? "Total video hours" : "Video hours from available metadata";
  const runtimeNote = durations.length
    ? `Summed ${numbers.format(durations.length)} of ${numbers.format(lectures.length)} catalogue duration records.`
    : "No usable duration values in the public catalogue.";
  const metrics = [
    ["Indexed lectures", numbers.format(lectures.length)],
    ["Courses", numbers.format(uniqueCount(lectures, "course_name"))],
    ["Universities", numbers.format(uniqueCount(lectures, "university"))],
    ["Subjects", numbers.format(uniqueCount(lectures, "subject"))],
    ["Transcripts", numbers.format(transcripts)],
    ["Transcript chunks", numbers.format(chunkTotal)],
    ["Embeddings represented in index", numbers.format(chunkTotal), "One indexed vector per transcript chunk."],
    ["Embedding dimensions", dimensions > 0 ? numbers.format(dimensions) : "Not available"],
    [runtimeLabel, durations.length ? hours.toFixed(1) : "Not available", runtimeNote],
    ["Local vector database size", "Not available", "Stored on the project computer."],
  ];
  target.replaceChildren(...metrics.map(row => metric(...row)));
}

function lectureRow(lecture) {
  const item = element("li", "", "lecture-row");
  const copy = element("div");
  const source = text(lecture.lecture_link);
  const hasSource = /^https?:\/\//i.test(source);
  const title = element(hasSource ? "a" : "span", lecture.title, "lecture-title");
  const meta = [lecture.professor, lecture.course_name, lecture.university, lecture.chunks > 0
    ? `${numbers.format(lecture.chunks)} passages`
    : "Transcript unavailable"].map(text).filter(Boolean).join(" · ");
  if (hasSource) {
    title.href = source;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
  }
  copy.append(title, element("div", meta, "lecture-meta"));
  const license = [lecture.license_url, lecture.source_license].find(value => /^https?:\/\//i.test(value));
  if (license) {
    const licenseLink = element("a", "Source license", "lecture-meta");
    licenseLink.href = license;
    licenseLink.target = "_blank";
    licenseLink.rel = "noopener noreferrer";
    copy.append(licenseLink);
  }
  item.append(copy, element("span", lecture.subject || "Subject not available", "lecture-subject"));
  return item;
}

function mountLibrary(target, lectures) {
  const search = document.querySelector("#library-search");
  const subject = document.querySelector("#library-subject");
  const sort = document.querySelector("#library-sort");
  const matches = document.querySelector("#library-matches");
  const more = document.querySelector("#library-more");
  const batchSize = 40;
  const rows = lectures.map(lecture => ({
    ...lecture,
    title: text(lecture.lecture_title) || "Untitled lecture",
    subject: text(lecture.subject),
    searchText: [lecture.lecture_title, lecture.professor, lecture.course_name, lecture.university, lecture.subject]
      .map(text).filter(Boolean).join(" ").toLocaleLowerCase(),
  }));
  const collator = new Intl.Collator("en-US", { numeric: true, sensitivity: "base" });
  rows.sort((a, b) => collator.compare(a.title, b.title));
  const subjects = [...new Set(rows.map(row => row.subject).filter(Boolean))].sort(collator.compare);
  for (const area of subjects) subject.add(new Option(area, area));

  let filtered = [];
  let visible = 0;
  function appendRows() {
    const next = filtered.slice(visible, visible + batchSize).map(lectureRow);
    visible += next.length;
    target.append(...next);
    more.hidden = visible >= filtered.length;
    const resultWord = filtered.length === 1 ? "lecture" : "lectures";
    matches.textContent = `${numbers.format(filtered.length)} matching ${resultWord} · Showing ${numbers.format(visible)}`;
    return next[0];
  }

  function filterRows() {
    const query = search.value.trim().toLocaleLowerCase();
    filtered = rows.filter(row => (!subject.value || row.subject === subject.value) && row.searchText.includes(query));
    if (sort.value === "reverse") filtered.reverse();
    visible = 0;
    target.replaceChildren();
    appendRows();
    if (!visible) target.append(element("li", "No lectures match these filters. Try a different keyword or subject.", "note"));
  }

  search.addEventListener("input", filterRows);
  subject.addEventListener("change", filterRows);
  sort.addEventListener("change", filterRows);
  more.addEventListener("click", () => {
    const firstNew = appendRows();
    const link = firstNew?.querySelector("a");
    if (link) link.focus();
    else if (firstNew) {
      firstNew.tabIndex = -1;
      firstNew.focus();
    }
  });
  filterRows();
}

async function renderCatalogue() {
  const homeTarget = document.querySelector("#home-stats");
  const knowledgeTarget = document.querySelector("[data-catalog-stats]");
  const libraryTarget = document.querySelector("#full-lecture-list");
  if (!homeTarget && !knowledgeTarget && !libraryTarget) return;
  const search = document.querySelector("#library-search");
  const initialQuery = new URLSearchParams(location.search).get("search");
  if (search && initialQuery !== null) search.value = initialQuery;

  try {
    const index = await catalog();
    const chunkTotal = index.lectures.reduce((total, lecture) => total + (Number(lecture.chunks) || 0), 0);
    if (homeTarget) homeMetrics(homeTarget, index.lectures, chunkTotal);
    if (knowledgeTarget) knowledgeMetrics(knowledgeTarget, index, chunkTotal);
    if (libraryTarget) mountLibrary(libraryTarget, index.lectures);
  } catch (error) {
    const message = "The public catalogue could not be loaded. Reload to try again.";
    if (homeTarget) homeTarget.replaceChildren(element("p", message, "stats-message"));
    if (knowledgeTarget) knowledgeTarget.replaceChildren(element("p", message, "note"));
    const libraryStatus = document.querySelector("#library-matches");
    if (libraryStatus) {
      libraryStatus.textContent = message;
      document.querySelectorAll(".library-controls input, .library-controls select").forEach(control => {
        control.disabled = true;
      });
    }
    console.error("Vedantix catalogue unavailable", error);
  }
}

async function renderModels() {
  const target = document.querySelector("#model-status-list");
  if (!target) return;

  const [installed, active] = await Promise.allSettled([installedModels(), activeModels()]);
  target.replaceChildren(...models.map(model => {
    const running = active.status === "fulfilled" && active.value.has(model.tag);
    const available = installed.status === "fulfilled" && installed.value.has(model.tag);
    let status = "Status unavailable";
    if (running) status = "Active in memory";
    else if (installed.status === "fulfilled") status = available ? "Installed" : "Not installed";

    let note = model.tag;
    if (status === "Status unavailable") note += " · Open AI Assistant → Device setup to check Ollama.";
    else if (active.status === "rejected" && available) note += " · Active status unavailable.";
    else if (available && !running) note += " · Not currently loaded.";
    return metric(model.name, status, note);
  }));
}

await Promise.all([renderCatalogue(), renderModels()]);
