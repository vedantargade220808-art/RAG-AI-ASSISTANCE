let catalogPromise;
let centersPromise;
export async function dataFile(name, type, signal) {
  const response = await fetch(new URL("data/" + name, document.baseURI), { signal });
  if (!response.ok) throw new Error("Could not load the lecture library. Refresh and try again.");
  return response[type]();
}
export function catalog() {
  return catalogPromise ??= dataFile("catalog.json","json").catch(e => { catalogPromise = null; throw e; });
}
export function filtered(lectures, filters) {
  return lectures.filter(m => (!filters.subject || m.subject === filters.subject) &&
    (!filters.course || m.course_name === filters.course));
}
function cosine(vectors, offset, query) {
  let sum = 0, norm = 0;
  for (let i=0; i<query.length; i++) {
    const n = vectors[offset+i];
    sum += n * query[i]; norm += n*n;
  }
  return norm ? sum / Math.sqrt(norm) : -Infinity;
}
export function timestamp(url, start) {
  const u = new URL(url);
  if (["youtube.com", "youtu.be"].includes(u.hostname) || u.hostname.endsWith(".youtube.com")) {
    u.searchParams.set("t", Math.floor(start) + "s");
  }
  else u.hash = "t=" + Math.floor(start);
  return u.href;
}
function clock(seconds) {
  return [Math.floor(seconds/3600),Math.floor(seconds/60)%60,Math.floor(seconds)%60]
    .map((n,i) => i ? String(n).padStart(2,"0") : n).join(":");
}
let aliasPromise;
function words(text) {
  return " "+String(text).normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu," ").trim()+" ";
}
export async function questionTopics(question) {
  if (!question) return [];
  aliasPromise ??= dataFile("topic-aliases.json","json").catch(e=>{aliasPromise=null;throw e;});
  const dictionary=await aliasPromise;
  const text=words(question);
  return Object.keys(dictionary).filter(topic=>dictionary[topic].some(alias=>text.includes(words(alias))));
}
export async function nearest(query, filters = {}, topics = [], queryText = "", signal) {
  const index = await catalog();
  signal?.throwIfAborted();
  if (query.length !== index.dimensions) throw new Error("The embedding dimensions do not match the library.");
  centersPromise ??= dataFile(index.centers,"arrayBuffer").then(b=>new Int8Array(b)).catch(e=>{centersPromise=null;throw e;});
  const centers = await centersPromise;
  signal?.throwIfAborted();
  const allowed = new Set(filtered(index.lectures, filters).map(m=>m.lecture_id));
  const queryNorm=Math.sqrt(query.reduce((sum,n)=>sum+n*n,0));
  if (!queryNorm) throw new Error("The question embedding is empty.");
  let offset = 0;
  const candidates = [];
  for (const lecture of index.lectures) {
    let best = -Infinity;
    for (let i=0;i<lecture.centers;i++,offset+=query.length) {
      if (allowed.has(lecture.lecture_id)) best = Math.max(best,cosine(centers,offset,query));
    }
    if (best > -Infinity) {
      const boost=topics.includes(lecture.subject) ? 0.12 : 0;
      candidates.push({lecture,best:best+boost,boost});
    }
  }
  if (offset!==centers.length) throw new Error("The library index is incomplete.");
  candidates.sort((a,b)=>b.best-a.best);
  let winners = [];
  const selected = await Promise.all(candidates.slice(0,10).map(async ({lecture,boost}) => {
    const prefix = "lectures/" + lecture.lecture_id;
    const packed = new Int8Array(await dataFile(prefix + ".i8", "arrayBuffer", signal));
    if (packed.length !== lecture.chunks*query.length) throw new Error("An indexed lecture is incomplete.");
    return {lecture,boost,packed};
  }));
  for (const {lecture,boost,packed} of selected) {
    for (let i=0;i<lecture.chunks;i++) {
      const score = cosine(packed,i*query.length,query)/queryNorm+boost;
      winners.push({lecture,i,score});
    }
  }
  winners.sort((a,b)=>b.score-a.score);
  winners=winners.slice(0,20);
  const queryWords=new Set(String(queryText).normalize("NFKC").toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) || []);
  for (const word of ["the","a","an","is","are","was","were","what","how","why","when","where","who","with","for","and","or","to","of","in","on","explain","tell","me"]) queryWords.delete(word);
  const lectureIds=[...new Set(winners.map(item=>item.lecture.lecture_id))];
  const loaded = new Map(await Promise.all(lectureIds.map(async id => [id, await dataFile(`lectures/${id}.json`, "json", signal)])));
  const candidatesWithText=[];
  for (const {lecture:m,i,score:semantic} of winners) {
    const c = loaded.get(m.lecture_id)[i];
    if (!c || typeof c.text !== "string") throw new Error("An indexed lecture is incomplete.");
    const textWords=new Set(String(c.text).normalize("NFKC").toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) || []);
    const lexical=queryWords.size?[...queryWords].filter(word=>textWords.has(word)).length/queryWords.size:0;
    candidatesWithText.push({passage:{...m, ...c,lecture:m.lecture_no,title:m.lecture_title,time:clock(c.start),
      url:timestamp(m.lecture_link,c.start)},semantic,lexical});
  }
  const seen=new Set();
  return candidatesWithText
    .filter(item=>item.semantic>=0.25 || item.lexical>=0.15)
    .sort((a,b)=>(b.semantic+0.12*b.lexical)-(a.semantic+0.12*a.lexical))
    .filter(item=>{const key=item.passage.text.trim().toLowerCase();if(seen.has(key))return false;seen.add(key);return true;})
    .slice(0,5).map(item=>item.passage);
}

let recommended, referenceIndex;
export function watchlist() {
  return recommended ??= dataFile("recommendations.json","json").catch(e=>{recommended=null;throw e;});
}
export async function relatedVideos(query,filters={},topics=[]) {
  referenceIndex ??= (async()=>{
    const idx=await dataFile("reference-index.json","json");
    return {rows:idx.rows,packed:new Int8Array(await dataFile(idx.vectors,"arrayBuffer"))};
  })().catch(e=>{referenceIndex=null;throw e;});
  const [{rows,packed},items]=await Promise.all([referenceIndex,watchlist()]);
  if (packed.length!==rows.length*query.length) throw new Error("Incomplete recommendation index.");
  const byId=new Map(items.map(m=>[m.id,m])), best=new Map();
  const norm=Math.sqrt(query.reduce((s,n)=>s+n*n,0));
  rows.forEach((row,i)=>{
    const m=byId.get(row.video_id);
    if (!m || (filters.subject && filters.subject!==m.subject && !m.topics?.includes(filters.subject)) ||
        (filters.course && filters.course!==m.course)) return;
    const title=words(row.title);
    const matches=topics.filter(t=>title.includes(words(t)) ||
      (row.start<0 && (t===m.subject || m.topics?.includes(t))));
    const similarity=cosine(packed,i*query.length,query)/norm;
    if (similarity<0.58 && !matches.length) return;
    const score=similarity+(matches.length?0.23:0);
    if ((best.get(m.id)?.score ?? -Infinity)>=score) return;
    best.set(m.id,{...m,score,label:row.title,start:row.start,matchedTopics:matches,
      url:row.start<0?m.video:timestamp(m.video,row.start)});
  });
  const ranked=[...best.values()].sort((a,b)=>b.score-a.score);
  return ranked.filter(m=>m.score>=ranked[0].score-0.065).slice(0,2);
}
