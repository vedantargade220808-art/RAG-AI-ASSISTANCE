import { catalog, filtered, watchlist } from "./library.js";
import { ask } from "./local-ai.js";
import { assistantStatus } from "./device.js";

const form = document.querySelector("#composer");
const input = document.querySelector("#question");
const send = document.querySelector("#send");
const newChat = document.querySelector("#new-chat");
const stopGeneration = document.querySelector("#stop-generation");
const messages = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const conversation = document.querySelector("#conversation");
const chatSearch = document.querySelector("#chat-search");
const chatList = document.querySelector("#chat-list");
const chatEmpty = document.querySelector("#chat-empty");
const historyToggle = document.querySelector("#history-toggle");
const storageStatus = document.querySelector("#storage-status");
const requestStatus = document.querySelector("#request-status");
const chatHistory = [];
let activeRequest = null;
let savedChats = loadSavedChats();
let activeChatId = null;
let ready = false;

function element(tag, className, content = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = content;
  return node;
}

function externalLink(url, label, className = "") {
  try {
    const target = new URL(url);
    if (target.protocol === "https:" || target.protocol === "http:") {
      const anchor = element("a", className, label);
      anchor.href = target.href;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
      return anchor;
    }
  } catch {
    // Older chats can contain incomplete source metadata.
  }
  return element("span", "", label);
}

function appendQuestion(question) {
  welcome.hidden = true;
  const row = element("div", "user-row");
  row.append(element("div", "user-message", question));
  messages.append(row);
}

function appendAssistant() {
  const row = element("article", "assistant-row");
  const avatar = element("div", "assistant-avatar chat-mark");
  avatar.append(element("span", "mark-tail"), element("span", "mark-spark"));
  avatar.setAttribute("aria-hidden", "true");
  const content = element("div", "assistant-content");
  content.append(element("p", "assistant-name", "Vedantix AI"));
  row.append(avatar, content);
  messages.append(row);
  return content;
}

function renderSource(source) {
  const card = element("article", "source");
  const top = element("div", "source-top");
  const heading = element("div", "source-meta");
  heading.append(
    element("div", "source-lecture", [source.professor, source.lecture != null ? "Lecture " + source.lecture : source.course_name].filter(Boolean).join(" · ")),
    element("h3", "source-title", source.title)
  );

  const watch = externalLink(source.url, "Watch " + source.time, "watch");
  top.append(heading, watch);

  const details = document.createElement("details");
  details.append(
    element("summary", "", "Read passage"),
    element("p", "", source.text)
  );
  card.append(top, details);
  if (source.source_url && source.source_license) {
    const credit = element("div", "source-credit");
    const original = externalLink(source.source_url, "Original source");
    const license = externalLink(source.license_url || source.source_license, "License");
    credit.append(original, document.createTextNode(" · "), license);
    card.append(credit);
  }
  return card;
}

function appendInline(parent, text, citations) {
  const parts = text.split(/(\*\*[^*\n]+\*\*|__[^_\n]+__|~~[^~\n]+~~|\*[^*\n]+\*|_[^_\n]+_|`[^`\n]+`|!\[[^\]]+\]\([^)]+\)|\[[^\]]+\]\([^)]+\)|\[\d{1,3}(?:\s*,\s*\d{1,3})*\])/g);
  for (const part of parts) {
    const match = part.match(/^\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]$/);
    if (match) {
      for (const number of match[1].split(/\s*,\s*/)) {
        const source = citations[Number(number) - 1];
        if (!source) {
          continue;
        }
        const link = externalLink(source.url, number, "citation");
        link.title = [source.professor, source.title, source.time].filter(Boolean).join(" · ");
        link.setAttribute("aria-label", `Source ${number}. ${link.title}`);
        parent.append(link);
      }
    } else if (part.startsWith("![")) {
      const image = part.match(/^!\[([^\]]+)\]\([^)]+\)$/);
      parent.append(document.createTextNode(image ? image[1] : part));
    } else if (part.startsWith("[") && part.includes("](")) {
      const linked = part.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
      if (!linked) { parent.append(document.createTextNode(part)); continue; }
      try {
        const url = new URL(linked[2], document.baseURI);
        if (url.protocol !== "https:" && url.protocol !== "http:") throw new Error("Unsupported link");
        const anchor = element("a", "", "");
        anchor.href = url.href; anchor.target = "_blank"; anchor.rel = "noopener noreferrer";
        appendInline(anchor, linked[1], citations); parent.append(anchor);
      } catch { parent.append(document.createTextNode(part)); }
    } else if ((part.startsWith("**") && part.endsWith("**")) || (part.startsWith("__") && part.endsWith("__"))) {
      const strong = element("strong", "");
      appendInline(strong, part.slice(2, -2), citations);
      parent.append(strong);
    } else if (part.startsWith("~~") && part.endsWith("~~")) {
      const deleted = document.createElement("del"); appendInline(deleted, part.slice(2, -2), citations); parent.append(deleted);
    } else if ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_"))) {
      const italic = document.createElement("em"); appendInline(italic, part.slice(1, -1), citations); parent.append(italic);
    } else if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      parent.append(element("code", "", part.slice(1, -1)));
    } else {
      parent.append(document.createTextNode(part));
    }
  }
}

function appendCode(parent, source, language) {
  const pre = document.createElement("pre");
  const code = element("code", "code-block");
  if (!language.includes("python")) {
    code.textContent = source;
  } else {
    const pattern = /(#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:def|class|return|if|elif|else|for|while|in|range|import|from|as|print|True|False|None|and|or|not|with)\b|\b\d+(?:\.\d+)?\b)/g;
    let cursor = 0;
    for (const match of source.matchAll(pattern)) {
      if (match.index > cursor) code.append(document.createTextNode(source.slice(cursor, match.index)));
      const kind = match[0].startsWith("#") ? "comment" : /^(?:['\"])/.test(match[0]) ? "string" : /^\d/.test(match[0]) ? "number" : "keyword";
      code.append(element("span", "syntax-" + kind, match[0]));
      cursor = match.index + match[0].length;
    }
    code.append(document.createTextNode(source.slice(cursor)));
  }
  pre.append(code);
  parent.append(pre);
}

function renderAnswer(answer, citations) {
  const wrapper = element("div", "answer");
  let currentList = null;
  let codeLines = null;
  let codeLanguage = "";
  const lines = answer.split("\n");
  for (let index = 0; index < lines.length; index++) {
    const line = lines[index];
    const trimmed = line.trim();
    if (trimmed.startsWith("```")) {
      currentList = null;
      if (codeLines === null) { codeLines = []; codeLanguage = trimmed.slice(3).trim().toLowerCase(); }
      else { appendCode(wrapper, codeLines.join("\n"), codeLanguage); codeLines = null; }
      continue;
    }
    if (codeLines !== null) { codeLines.push(line); continue; }
    if (!trimmed) {
      currentList = null;
      continue;
    }
    if (/^(?:-{3,}|_{3,}|\*{3,})$/.test(trimmed)) {
      currentList = null;
      wrapper.append(document.createElement("hr"));
      continue;
    }
    if (trimmed.startsWith("|") && index + 1 < lines.length && /^\s*\|?[\s:|-]+\|\s*$/.test(lines[index + 1])) {
      currentList = null;
      const cells = value => value.trim().replace(/^\||\|$/g, "").split("|").map(cell => cell.trim());
      const table = document.createElement("table");
      const head = document.createElement("thead");
      const headerRow = document.createElement("tr");
      for (const value of cells(line)) { const cell=document.createElement("th"); appendInline(cell,value,citations); headerRow.append(cell); }
      head.append(headerRow); table.append(head);
      const body = document.createElement("tbody");
      index += 1;
      while (index + 1 < lines.length && lines[index + 1].trim().startsWith("|")) {
        index += 1;
        const row=document.createElement("tr");
        for (const value of cells(lines[index])) { const cell=document.createElement("td"); appendInline(cell,value,citations); row.append(cell); }
        body.append(row);
      }
      table.append(body); wrapper.append(table);
      continue;
    }
    const heading = trimmed.match(/^#{1,6}\s+(.+)$/);
    const quote = trimmed.match(/^>\s?(.*)$/);
    const bullet = trimmed.match(/^[-*]\s+(.+)$/);
    const numbered = trimmed.match(/^\d+\.\s+(.+)$/);
    if (quote) {
      currentList = null;
      const blockquote = document.createElement("blockquote");
      appendInline(blockquote, quote[1], citations);
      wrapper.append(blockquote);
      continue;
    }
    if (bullet || numbered) {
      const listType = bullet ? "UL" : "OL";
      if (!currentList || currentList.tagName !== listType) {
        currentList = document.createElement(listType.toLowerCase());
        wrapper.append(currentList);
      }
      const item = document.createElement("li");
      appendInline(item, (bullet || numbered)[1], citations);
      currentList.append(item);
    } else {
      currentList = null;
      const paragraph = element(heading ? "h3" : "p", "");
      appendInline(paragraph, heading ? heading[1] : line, citations);
      wrapper.append(paragraph);
    }
  }
  if (codeLines !== null) appendCode(wrapper, codeLines.join("\n"), codeLanguage);
  return wrapper;
}

function videoCard(m) {
  const link = externalLink(m.url || m.video, "", "video-card");
  let thumbnail;
  if (m.thumbnail) {
    const img=document.createElement("img");
    img.alt=""; img.loading="lazy"; img.referrerPolicy="no-referrer"; img.src=m.thumbnail;
    img.addEventListener("error",()=>{img.replaceWith(element("span","thumbnail-placeholder","VA"));},{once:true});
    thumbnail=img;
  } else thumbnail=element("span","thumbnail-placeholder","VA");
  const copy=element("span","video-copy");
  copy.append(element("small","",m.author),element("strong","",m.label || m.title));
  if (!m.url) {
    const indexed=library.some(lecture=>lecture.lecture_id===m.id);
    copy.append(element("small","", indexed ? "Transcript indexed" : m.chapters?.length ? m.chapters.length+" public chapter links" : "Full course video"));
  }
  if (m.url && m.start<0) copy.append(element("small","",["Full course",...(m.matchedTopics || [])].join(" · ")));
  if (m.start>=0) {
    const start=Math.floor(m.start), hours=Math.floor(start/3600);
    const time=[hours,Math.floor(start/60)%60,start%60].map((v,i)=>i?String(v).padStart(2,"0"):v).join(":");
    copy.append(element("small","","Watch chapter · "+time));
  }
  link.append(thumbnail,copy);
  if (!m.download || m.url) return link;
  const card=element("div","downloadable-video");
  const download=element("a","transcript-download","Download timed transcript (JSON)");
  download.href=m.download; download.download=m.filename;
  card.append(link,download);
  return card;
}

function renderResult(content, result, question = "") {
  content.querySelector(".loading")?.remove();
  if (result.answer) {
    content.append(renderAnswer(result.answer, result.citations || []));
    const copy = element("button", "copy-answer", "Copy answer");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(result.answer);
        copy.textContent = "Copied";
        setTimeout(() => { copy.textContent = "Copy answer"; }, 1600);
      } catch {
        copy.textContent = "Could not copy";
      }
    });
    content.append(copy);
    if (Number.isFinite(result.totalMs)) content.append(element("small","timings",
      "Retrieval "+(result.retrievalMs/1000).toFixed(2)+" s · Total "+(result.totalMs/1000).toFixed(2)+" s"));
  } else {
    content.append(element("p", "answer unavailable", result.error || "The assistant did not generate an answer. Please try again."));
    if (question) {
      const retry = element("button", "copy-answer", "Use question again");
      retry.type = "button";
      retry.addEventListener("click", () => {
        input.value = question;
        resizeInput();
        input.focus();
        if (!ready) service.open();
      });
      content.append(retry);
    }
  }

  if (result.recommendations?.length) {
    content.append(element("h2","source-heading","Related videos to watch"));
    const cards=element("div","video-grid");
    result.recommendations.forEach(m=>cards.append(videoCard(m)));
    content.append(cards);
  }
  if (result.sources?.length) {
    content.append(element("h2", "source-heading", "Top lecture sources"));
    const sources = element("div", "sources");
    for (const source of result.sources) sources.append(renderSource(source));
    content.append(sources);
  }

}

function loadSavedChats() {
  try {
    const chats=JSON.parse(localStorage.getItem("vedantix-chat-history")||"[]");
    return Array.isArray(chats)?chats.filter(chat=>chat&&typeof chat.id==="string"&&Array.isArray(chat.turns)).map(chat=>({
      id:chat.id,title:String(chat.title||"Untitled chat"),updated:Number(chat.updated)||0,
      turns:chat.turns.filter(turn=>turn&&typeof turn.question==="string"&&typeof turn.answer==="string").map(turn=>({
        question:turn.question,answer:turn.answer,
        sources:Array.isArray(turn.sources)?turn.sources.filter(Boolean):[],
        recommendations:Array.isArray(turn.recommendations)?turn.recommendations.filter(Boolean):[]
      }))
    })):[];
  } catch { return []; }
}

function saveChatHistory() {
  try {
    localStorage.setItem("vedantix-chat-history", JSON.stringify(savedChats));
    storageStatus.textContent = "";
  } catch {
    storageStatus.textContent = "Chat history could not be saved to this browser.";
  }
}

function renderChatHistory() {
  const term=chatSearch.value.trim().toLocaleLowerCase();
  const matches=[...savedChats].sort((a,b)=>b.updated-a.updated).filter(chat=>!term||chat.title.toLocaleLowerCase().includes(term)||
    chat.turns.some(turn=>(turn.question+" "+turn.answer).toLocaleLowerCase().includes(term)));
  chatList.replaceChildren();
  for (const chat of matches) {
    const item=element("li","history-item"+(chat.id===activeChatId?" active":""));
    const open=element("button","history-open",chat.title||"Untitled chat");
    open.type="button";
    if (chat.id === activeChatId) open.setAttribute("aria-current", "true");
    open.addEventListener("click",()=>openSavedChat(chat));
    const rename=element("button","history-action","Rename");rename.type="button";
    rename.addEventListener("click",()=>{
      const title=window.prompt("Rename chat",chat.title);
      if(title?.trim()){chat.title=title.trim();saveChatHistory();renderChatHistory();}
    });
    const remove=element("button","history-action","Delete");remove.type="button";
    remove.addEventListener("click",()=>{
      if(!window.confirm("Delete this saved chat from this browser?"))return;
      savedChats=savedChats.filter(saved=>saved.id!==chat.id);
      saveChatHistory();
      if (activeChatId === chat.id) resetChat();
      renderChatHistory();
    });
    for (const button of [open, rename, remove]) button.disabled = Boolean(activeRequest);
    item.append(open,rename,remove);chatList.append(item);
  }
  chatEmpty.hidden=matches.length>0;
  if(!matches.length)chatEmpty.textContent=term?"No saved chats match your search.":"Your saved chats will appear here.";
}

function openSavedChat(chat) {
  activeChatId=chat.id;
  chatHistory.length=0;
  messages.replaceChildren();
  welcome.hidden=true;
  for(const turn of chat.turns){
    appendQuestion(turn.question);
    renderResult(appendAssistant(),{answer:turn.answer,sources:turn.sources,citations:turn.sources,recommendations:turn.recommendations});
    chatHistory.push({role:"user",content:turn.question},{role:"assistant",content:turn.answer});
  }
  conversation.scrollTop=conversation.scrollHeight;
  renderChatHistory();
  historyToggle.setAttribute("aria-expanded", "false");
  input.focus({preventScroll:true});
}

function saveCompletedTurn(question,result) {
  let chat=savedChats.find(item=>item.id===activeChatId);
  if(!chat){
    const id=globalThis.crypto?.randomUUID?globalThis.crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2);
    chat={id,title:question.trim().replace(/\s+/g," ").slice(0,60),turns:[],updated:Date.now()};
    savedChats.unshift(chat);
    activeChatId=chat.id;
  }
  chat.turns.push({question,answer:result.answer,sources:result.sources||[],recommendations:result.recommendations||[]});
  chat.updated=Date.now();
  chatHistory.push({role:"user",content:question},{role:"assistant",content:result.answer});
  if(chatHistory.length>12)chatHistory.splice(0,chatHistory.length-12);
  saveChatHistory();
  renderChatHistory();
}

chatSearch.addEventListener("input",renderChatHistory);
renderChatHistory();

historyToggle.addEventListener("click", () => {
  const expanded = historyToggle.getAttribute("aria-expanded") === "true";
  historyToggle.setAttribute("aria-expanded", String(!expanded));
  if (!expanded) chatSearch.focus();
});

document.querySelector(".sidebar").addEventListener("keydown", event => {
  if (event.key === "Escape" && historyToggle.getAttribute("aria-expanded") === "true") {
    historyToggle.setAttribute("aria-expanded", "false");
    historyToggle.focus();
  }
});

function resizeInput() {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 144) + "px";
}

const service = assistantStatus(value => {
  ready = value;
  send.disabled = Boolean(activeRequest) || !ready;
});

function renderBusyState() {
  const busy = Boolean(activeRequest);
  send.disabled = busy || !ready;
  newChat.disabled = busy;
  for (const button of chatList.querySelectorAll("button")) button.disabled = busy;
  stopGeneration.hidden = !busy;
  send.textContent = busy ? "Thinking…" : "Send";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question || send.disabled) return;
  appendQuestion(question);
  const assistant = appendAssistant();
  const loading = element("div", "loading", "Searching the lecture library…");
  loading.setAttribute("aria-hidden", "true");
  assistant.append(loading);
  input.value = "";
  resizeInput();
  activeRequest = new AbortController();
  const { signal } = activeRequest;
  renderBusyState();
  conversation.scrollTop = conversation.scrollHeight;
  try {
    const result = await ask(question, message => {
      loading.textContent = message;
      requestStatus.textContent = message;
    }, filters(), text => {
      const following = nearConversationEnd();
      loading.textContent = text;
      loading.classList.add("stream-text");
      if (following) conversation.scrollTop = conversation.scrollHeight;
    }, chatHistory, signal);
    const following = nearConversationEnd();
    renderResult(assistant, result, question);
    if (result.answer && !result.error) saveCompletedTurn(question, result);
    if (result.error && !signal.aborted) service.check();
    if (following) assistant.parentElement.scrollIntoView({ block: "start" });
  } catch (error) {
    renderResult(assistant, { error: signal.aborted ? "Generation stopped." : error.message }, question);
    if (!signal.aborted) service.check();
  } finally {
    const active = document.activeElement;
    activeRequest = null;
    requestStatus.textContent = "";
    renderBusyState();
    if (active === stopGeneration || active === document.body) input.focus({ preventScroll: true });
  }
});

function nearConversationEnd() {
  return conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight < 48;
}

stopGeneration.addEventListener("click", () => activeRequest?.abort());
input.addEventListener("input", resizeInput);
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

for (const suggestion of document.querySelectorAll(".suggestion")) {
  suggestion.addEventListener("click", () => {
    input.value = suggestion.dataset.question;
    resizeInput();
    input.focus({ preventScroll: true });
    if (!ready) service.open();
  });
}

function resetChat() {
  messages.replaceChildren();
  activeChatId = null;
  chatHistory.length = 0;
  welcome.hidden = false;
  input.value = "";
  resizeInput();
  conversation.scrollTop = 0;
}

newChat.addEventListener("click", () => {
  resetChat();
  renderChatHistory();
  historyToggle.setAttribute("aria-expanded", "false");
  input.focus({ preventScroll: true });
});

const mic = document.querySelector("#mic");
const speechLanguage = document.querySelector("#speech-language");
const micStatus = document.querySelector("#mic-status");
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let recording = false;
let recognitionBase = "";
if (SpeechRecognition) {
  recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.onstart = () => {
    recording = true;
    mic.classList.add("recording");
    mic.setAttribute("aria-label", "Stop recording");
    micStatus.textContent = "Listening through your browser… Review the text before sending.";
  };
  recognition.onresult = event => {
    const transcript = Array.from(event.results).map(result => result[0].transcript).join("");
    input.value = [recognitionBase, transcript].filter(Boolean).join(" ").slice(0, input.maxLength);
    resizeInput();
  };
  recognition.onerror = event => {
    micStatus.textContent = event.error === "not-allowed" ? "Microphone access was denied. Allow it in your browser settings." :
      "Speech recognition could not start. Check microphone access and try again.";
  };
  recognition.onend = () => {
    recording = false;
    mic.classList.remove("recording");
    mic.setAttribute("aria-label", "Start speech-to-text");
    if (micStatus.textContent.startsWith("Listening")) micStatus.textContent = "Recording stopped. Review or edit the text before sending.";
  };
  mic.addEventListener("click", () => {
    if (recording) recognition.stop();
    else {
      recognitionBase=input.value.trim();
      recognition.lang = speechLanguage.value;
      micStatus.textContent = "";
      try { recognition.start(); } catch { micStatus.textContent = "Microphone is already starting. Please wait."; }
    }
  });
} else {
  mic.hidden = true;
  speechLanguage.hidden = true;
}

const initial = JSON.parse(document.querySelector("#initial-data").textContent);
if (initial && initial.question) {
  appendQuestion(initial.question);
  renderResult(appendAssistant(), initial);
}

const dialog = document.querySelector("#library-dialog");
const subject = document.querySelector("#filter-subject");
const course = document.querySelector("#filter-course");
const lectureSearch = document.querySelector("#lecture-search");
const lectureSort = document.querySelector("#lecture-sort");
const more = document.querySelector("#more-lectures");
const scope = document.querySelector("#composer-scope");
const scopeLabel = document.querySelector("#scope-label");
const clearScope = document.querySelector("#clear-scope");
const lectureList = document.querySelector("#lecture-list");
const matches = document.querySelector("#matches");
const pageSize = 30;
let library = [];
let limit = pageSize;

function filters() {
  return { subject: subject.value, course: course.value };
}

function options(select, values, all) {
  const previous = select.value;
  const sorted = [...new Set(values.filter(Boolean))].sort((a, b) => a.localeCompare(b));
  select.replaceChildren(new Option(all, ""), ...sorted.map(value => new Option(value, value)));
  if (sorted.includes(previous)) select.value = previous;
}

function showLectures(previousLimit = 0) {
  const term = lectureSearch.value.trim().toLocaleLowerCase();
  const scoped = filtered(library, filters());
  const matching = scoped.filter(lecture => {
    const searchable = [lecture.lecture_title, lecture.professor, lecture.course_name, lecture.university, lecture.subject];
    return searchable.filter(Boolean).join(" ").toLocaleLowerCase().includes(term);
  });
  const direction = lectureSort.value === "reverse" ? -1 : 1;
  matching.sort((a, b) => a.lecture_title.localeCompare(b.lecture_title) * direction);
  matches.textContent = matching.length
    ? `${Math.min(limit, matching.length)} of ${matching.length} matching lectures`
    : "No lectures match this search.";
  if (!previousLimit) lectureList.replaceChildren();
  const rows = matching.slice(previousLimit, limit).map(lecture => {
    const item = element("li", "");
    const link = externalLink(lecture.lecture_link, lecture.lecture_title);
    const credit = element("small", "", [lecture.professor, lecture.university, lecture.course_name].filter(Boolean).join(" · "));
    const original = externalLink(lecture.source_url, "Original");
    const license = externalLink(lecture.license_url || lecture.source_license, "License");
    item.append(link, credit, original, document.createTextNode(" · "), license);
    return item;
  });
  lectureList.append(...rows);
  more.hidden = matching.length <= limit;

  scope.hidden = !(subject.value || course.value);
  if (!scope.hidden) {
    const scopeName = course.value || subject.value;
    scopeLabel.textContent = `Chat scope · ${scopeName} (${scoped.length.toLocaleString()} lectures)`;
  }
}

function resetLecturePage() {
  limit = pageSize;
  showLectures();
}

function updateCourseOptions() {
  const lectures = filtered(library, { subject: subject.value });
  options(course, lectures.map(lecture => lecture.course_name), "All courses");
}

subject.addEventListener("change", () => {
  updateCourseOptions();
  resetLecturePage();
});
course.addEventListener("change", resetLecturePage);
lectureSearch.addEventListener("input", resetLecturePage);
lectureSort.addEventListener("change", resetLecturePage);
more.addEventListener("click", () => {
  const previousLimit = limit;
  limit += pageSize;
  showLectures(previousLimit);
  lectureList.children[previousLimit]?.querySelector("a")?.focus();
});
clearScope.addEventListener("click", () => {
  subject.value = "";
  course.value = "";
  updateCourseOptions();
  resetLecturePage();
  input.focus({ preventScroll: true });
});
for (const button of document.querySelectorAll(".browse")) {
  button.addEventListener("click", () => dialog.showModal());
}
document.querySelector("#close-library").addEventListener("click", () => dialog.close());

catalog().then(data => {
  library = data.lectures;
  const chunks = library.reduce((total, lecture) => total + Number(lecture.chunks || 0), 0);
  const counts = {
    Lectures: library.length,
    Courses: new Set(library.map(lecture => lecture.course_name).filter(Boolean)).size,
    Passages: chunks
  };
  for (const [label, count] of Object.entries(counts)) {
    const cell = element("div", "");
    cell.append(element("strong", "", count.toLocaleString()), element("span", "", label));
    document.querySelector("#stats").append(cell);
  }
  document.querySelector("#library-stats").textContent = "Subject and course filters apply to chat. Search only filters this list.";
  options(subject, library.map(lecture => lecture.subject), "All subjects");
  updateCourseOptions();
  showLectures();
}).catch(() => {
  document.querySelector("#library-stats").textContent = "Could not load the library. Reload the page to retry.";
});

Promise.all([watchlist(),catalog()]).then(([items])=>{
  const featured=document.querySelector("#featured-videos");
  for(const id of ["1hnIPYZ8FGs","OHBVr8BtYOs","NePwq7_lshI"]) {
    const item=items.find(m=>m.id===id);
    if(item) featured.append(videoCard(item));
  }
  const playlist=items.filter(m=>m.playlist);
  const box=document.querySelector("#playlist-videos");
  for(const item of playlist) box.append(videoCard(item));
  document.querySelector("#playlist-count").textContent="Software Engineering Full Course · "+playlist.length+" videos";
  document.querySelector("#watch-next").hidden=false;
}).catch(()=>{});
