"""Import public catalog facts and publisher chapter markers for submitted videos.

These entries are course recommendations, separate from licensed transcript evidence.
"""
import fcntl
import hashlib
import json
import re
from collections import deque
from urllib.parse import parse_qs, urlsplit

import chromadb
import numpy as np
import requests

from store import DATA, PUBLIC, atomic, encode
from store import ledger
from submitted import sync_files, title_filename

PLAYLIST="PL_pbwdIyffslgxMVyXhnHiSn_EWTvx1G-"
SUBMITTED={"OHBVr8BtYOs":"Generative AI","1hnIPYZ8FGs":"Agentic AI","NePwq7_lshI":"AI/ML Engineering"}
def visit(node,key):
    if isinstance(node,dict):
        if key in node: yield node[key]
        for value in node.values():yield from visit(value,key)
    elif isinstance(node,list):
        for item in node:yield from visit(item,key)

def data(page,name):
    match=re.search(r'\b'+name+r'\s*=\s*',page)
    return json.JSONDecoder().raw_decode(page[match.end():])[0] if match else {}

def official(url):
    response=requests.get(url,timeout=(10,30))
    response.raise_for_status()
    return response.content.decode()

def chapters(page):
    out={}
    for ch in visit(data(page,"ytInitialData"),"chapterRenderer"):
        t=ch.get("title",{})
        label=t.get("simpleText") or "".join(x["text"] for x in t.get("runs",[]))
        if label and "timeRangeStartMillis" in ch:
            out[int(ch["timeRangeStartMillis"])/1000]=label.strip()
    return [dict(start=start,title=label) for start,label in sorted(out.items())]

def publisher_topics(page):
    """Index topic names mentioned in the publisher's course overview."""
    details=data(page,"ytInitialPlayerResponse").get("videoDetails",{})
    descriptions=[details.get("shortDescription","")]
    descriptions.extend(d.get("content","") for d in visit(data(page,"ytInitialData"),"attributedDescriptionBodyText") if isinstance(d,dict))
    overview=max(descriptions,key=len)
    # Skip promotional links, hashtags, and channel recommendations.
    lines=[line for line in overview.splitlines() if "http" not in line and not line.lstrip().startswith(("#","🔥","✅","👉"))]
    overview=" ".join(lines)[:2200].casefold()
    aliases=json.loads((PUBLIC/"topic-aliases.json").read_text())
    return [topic for topic, names in aliases.items() if any(re.search(r"(?<!\w)"+re.escape(n)+r"(?!\w)",overview) for n in names)]

def collect():
    playlist="https://www.youtube.com/playlist?list="+PLAYLIST
    page=data(official(playlist+"&hl=en"),"ytInitialData")
    items={}
    for item in visit(page,"lockupViewModel"):
        if item.get("contentType")=="LOCKUP_CONTENT_TYPE_VIDEO":
            key=item.get("contentId")
            if key and re.fullmatch(r"[\w-]{11}",key):items[key]=True
    for item in visit(page,"playlistVideoRenderer"):
        items[item["videoId"]]=True
    if not items: raise ValueError("The public playlist could not be enumerated")
    output=[]
    directory=DATA/"json"/"references"
    directory.mkdir(exist_ok=True)
    for key in dict.fromkeys([*SUBMITTED,*items]):
        url="https://www.youtube.com/watch?v="+key
        r=requests.get("https://www.youtube.com/oembed",params={"url":url,"format":"json"},timeout=20)
        r.raise_for_status(); embed=r.json()
        page=official(url+"&hl=en")
        info=data(page,"ytInitialPlayerResponse").get("videoDetails",{})
        current=chapters(page)
        number=re.search(r"Lecture\s*(\d+)",embed["title"],re.I) if key in items else None
        subject=SUBMITTED.get(key,"Software Development")
        m=dict(id=key,title=embed["title"],author=embed["author_name"],subject=subject,
            course="Software Engineering Full Course" if key in items else embed["title"],
            video=url+("&list="+PLAYLIST if key in items else ""),playlist=playlist if key in items else None,
            thumbnail=embed["thumbnail_url"],chapters=current,kind="metadata_only",
            topics=publisher_topics(page) if key in SUBMITTED else [])
        output.append(m)
        # Preserve the legacy JSON shape. Unknown or unavailable source facts remain empty.
        record=dict(lecture_number=int(number[1]) if number else None,source_filename=None,title=m["title"],
            lecturer="Furkan Gözükara" if key in items and number else None,course=m["course"],source_url=m["video"],
            license=None,duration_seconds=int(info["lengthSeconds"]) if info.get("lengthSeconds") else None,
            source_sha256=None,transcription=dict(model=None,device=None,fp16=None,language=None),
            chunks=[],segments=[],text="")
        atomic(directory/title_filename(m["title"],key),encode(record,pretty=True))
    atomic(PUBLIC/"recommendations.json",encode(output,pretty=True))
    print(len(items),"playlist videos;",len(output),"unique videos;",sum(len(m["chapters"]) for m in output),"published chapter markers",flush=True)
    return sync_files(ledger())

def index(records):
    db=chromadb.PersistentClient(path=str(DATA/"vector_db")).get_or_create_collection("video_references",embedding_function=None,
        configuration={"hnsw":{"space":"cosine"}})
    rows=[]
    for m in records:
        for item in [None,*m["chapters"]]:
            start=item["start"] if item else -1
            title=item["title"] if item else m["title"]
            label=title+" · "+m["subject"] if item else m["title"]+" · "+m["author"]
            if not item and m.get("topics"):
                label+=" · "+" · ".join(m["topics"])
            rows.append((m["id"]+":"+str(start),dict(video_id=m["id"],start=start,title=title,kind="chapter" if item else "course"),label))
    parts=[]
    for pos in range(0,len(rows),12):
        batch=rows[pos:pos+12]; ids=[r[0] for r in batch]
        old=db.get(ids=ids,include=["documents"])
        prior=dict(zip(old["ids"],old["documents"]))
        missing=[row for row in batch if prior.get(row[0])!=row[2]]
        if missing:
            texts=[row[2] for row in missing]
            r=requests.post("http://127.0.0.1:11434/api/embed",json={"model":"bge-m3","input":texts},timeout=240)
            r.raise_for_status();db.upsert(ids=[row[0] for row in missing],documents=texts,metadatas=[row[1] for row in missing],
                embeddings=r.json()["embeddings"])
        saved=db.get(ids=ids,include=["embeddings"]);back=dict(zip(saved["ids"],saved["embeddings"]))
        vec=np.asarray([back[k] for k in ids]);parts.append(np.rint(127*vec/np.max(np.abs(vec),axis=1)[:,None]).astype("i1").tobytes())
    matrix=b"".join(parts)
    name="reference-"+hashlib.sha256(matrix).hexdigest()[:12]+".i8"
    atomic(PUBLIC/name,matrix)
    atomic(PUBLIC/"reference-index.json",encode({"vectors":name,"rows":[r[1] for r in rows]}))
    stale=set(db.get(include=[])["ids"])-{r[0] for r in rows}
    if stale:db.delete(ids=list(stale))
    print(db.count(),"course and chapter metadata vectors",flush=True)

if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--metadata-only",action="store_true");p.add_argument("--from-cache",action="store_true");args=p.parse_args()
    records=json.loads((PUBLIC/"recommendations.json").read_text()) if args.from_cache else collect()
    if not args.metadata_only:
        with (DATA/".ingest.lock").open("a") as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            index(records)
