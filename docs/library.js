let catalogPromise;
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
let recommended;
export function watchlist() {
  return recommended ??= dataFile("recommendations.json","json").catch(e=>{recommended=null;throw e;});
}
