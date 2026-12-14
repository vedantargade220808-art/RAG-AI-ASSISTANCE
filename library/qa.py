"""Retrieve and rerank lecture passages, then ground local Qwen answers in up to five sources."""
from contextlib import closing
from datetime import timedelta
from functools import lru_cache
from time import perf_counter

import json
import math
import re
import chromadb
import httpx
import ollama
from rag_common import SYSTEM_PROMPT, prompt, retrieval_question, timestamp
from store import MISSING_INDEX, PUBLIC, VECTOR_DB, LocalIndexUnavailable, database, read_ledger
from vedantix_config import CHAT_MODEL, EMBED_MODEL, KEEP_ALIVE, NUM_CTX, NUM_PREDICT, OLLAMA_HOST, OLLAMA_TIMEOUT

client = ollama.Client(host=OLLAMA_HOST, timeout=httpx.Timeout(OLLAMA_TIMEOUT, connect=5, pool=5))
collection = lru_cache(maxsize=1)(database)

def query_topics(question):
    aliases=json.loads((PUBLIC/'topic-aliases.json').read_text())
    return [t for t,names in aliases.items() if any(re.search(r'(?<!\w)'+re.escape(n)+r'(?!\w)',question,re.I) for n in names)]

@lru_cache(maxsize=1)
def reference_collection():
    return chromadb.PersistentClient(path=str(VECTOR_DB)).get_collection("video_references", embedding_function=None)


def index_status():
    """Check that persisted lecture metadata and vectors exist and agree."""
    with closing(read_ledger()) as db:
        lectures, expected = db.execute("SELECT count(*), coalesce(sum(chunks),0) FROM lectures WHERE ready=1").fetchone()
    if not expected:
        raise LocalIndexUnavailable(MISSING_INDEX)
    passages = collection().count()
    if passages < expected:
        raise LocalIndexUnavailable(MISSING_INDEX)
    try:
        recommended = bool(reference_collection().count())
    except chromadb.errors.NotFoundError:
        recommended = False
    return {"ready": True, "lectureCount": lectures, "passageCount": expected, "recommendationsReady": recommended}


def check_deadline(deadline):
    if deadline is not None and perf_counter() >= deadline:
        raise TimeoutError("The request exceeded its time limit.")


def recommend(vector, topics, subject, course):
    videos={v['id']:v for v in json.loads((PUBLIC/'recommendations.json').read_text())}
    try:
        refs = reference_collection()
    except chromadb.errors.NotFoundError:
        return []
    count = refs.count()
    if not count:
        return []
    rows=refs.query(query_embeddings=vector,n_results=count,include=['distances','metadatas'])
    best={}
    for row,dist in zip(rows['metadatas'][0],rows['distances'][0]):
        video=videos.get(row['video_id'])
        if not video or (course and video['course']!=course): continue
        if subject and video['subject']!=subject and subject not in video.get('topics',[]): continue
        matches=[t for t in topics if re.search(r'(?<!\w)'+re.escape(t)+r'(?!\w)',row['title'],re.I) or
                 (row['start']<0 and (t==video['subject'] or t in video.get('topics',[])))]
        score=1-dist
        if score<0.58 and not matches: continue
        score+=0.23 if matches else 0
        if row['video_id'] in best and best[row['video_id']]['score']>=score: continue
        url=timestamp(video['video'], row['start']) if row['start']>=0 else video['video']
        best[row['video_id']]={**video,'score':score,'label':row['title'],'start':row['start'],'url':url,'matchedTopics':matches}
    ranked=sorted(best.values(),key=lambda v:-v['score'])
    return [v for v in ranked if v['score']>=ranked[0]['score']-.065][:2]

def retrieve(question, subject=None, course=None, with_videos=False, *, deadline=None):
    start=perf_counter()
    check_deadline(deadline)
    with closing(read_ledger()) as db:
        ready_total = db.execute("SELECT coalesce(sum(chunks),0) FROM lectures WHERE ready=1").fetchone()[0]
        if not ready_total:
            raise LocalIndexUnavailable(MISSING_INDEX)
        clauses=["ready=1"]
        values=[]
        for field,value in (("subject",subject),("course_name",course)):
            if value:
                clauses.append(f"json_extract(meta,'$.{field}')=?")
                values.append(value)
        rows=list(db.execute("SELECT id, chunks, meta FROM lectures WHERE "+" AND ".join(clauses),values))
    lecture_index = collection()
    total = lecture_index.count()
    if total < ready_total:
        raise LocalIndexUnavailable(MISSING_INDEX)
    if not rows: return ([],0,[]) if with_videos else ([],0)
    vector=client.embed(model=EMBED_MODEL,input=question,keep_alive=KEEP_ALIVE).embeddings
    if len(vector) != 1 or len(vector[0]) != 1024 or not all(math.isfinite(v) for v in vector[0]) or not any(vector[0]):
        raise ValueError("Invalid question embedding.")
    check_deadline(deadline)
    topics=query_topics(question)
    query = {"query_embeddings": vector, "n_results": min(20, sum(row["chunks"] for row in rows))}
    if subject or course or total != ready_total:
        query["where"] = {"lecture_id": {"$in": [row["id"] for row in rows]}}
    hits=lecture_index.query(**query)
    query_words=set(re.findall(r"[\w]+",question.lower()))
    query_words-={"the","a","an","is","are","was","were","what","how","why","when","where","who","with","for","and","or","to","of","in","on","explain","tell","me"}
    scored=[]
    for distance,metadata,text,chunk_id in zip(hits["distances"][0],hits["metadatas"][0],hits["documents"][0],hits["ids"][0]):
        semantic=max(0.0,1-float(distance))
        passage_words=set(re.findall(r"[\w]+",text.lower()))
        lexical=len(query_words & passage_words)/max(1,len(query_words))
        topic_boost=.12 if metadata.get("subject") in topics else 0
        scored.append((semantic+.12*lexical+topic_boost,semantic,lexical,metadata,text,chunk_id))
    scored.sort(key=lambda item:item[0],reverse=True)
    sources=[]
    seen=set()
    ready_metadata={row["id"]: row["meta"] for row in rows}
    for _,semantic,lexical,m,text,chunk_id in scored:
        if semantic<.25 and lexical<.15:
            continue
        fingerprint=" ".join(text.lower().split())
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        sec=int(m["start"])
        if m["lecture_id"] not in ready_metadata:
            continue
        details={**json.loads(ready_metadata[m["lecture_id"]]), **m}
        sources.append({**details, "chunk_id": chunk_id, "lecture": details.get("lecture_no",details.get("lecture_number")),
                        "title":details.get("lecture_title",details.get("title")),"time":str(timedelta(seconds=sec)),
                        "url":timestamp(details["lecture_link"],sec),"text":text})
        if len(sources)==5:
            break
    videos=recommend(vector,topics,subject,course) if with_videos else []
    check_deadline(deadline)
    ms=(perf_counter()-start)*1000
    return (sources,ms,videos) if with_videos else (sources,ms)

def stream_generate(question,sources,videos=(), *, history=(), deadline=None):
    check_deadline(deadline)
    user_prompt=prompt(question,sources,videos).split("\n\nReference material:\n",1)[-1]
    messages=[{"role":"system","content":SYSTEM_PROMPT},*history,{"role":"user","content":"Reference material:\n"+user_prompt}]
    result=client.chat(model=CHAT_MODEL,messages=messages,stream=True,think=False,keep_alive=KEEP_ALIVE,
                       options={"num_ctx":NUM_CTX,"num_predict":NUM_PREDICT,"temperature":0.15})
    completed=False
    with closing(result):
        for frame in result:
            check_deadline(deadline)
            if frame.message.content:
                yield frame.message.content
            if frame.done:
                completed=True
                break
    if not completed:
        raise ConnectionError("The answer stream was interrupted.")


def generate(question,sources,videos=()):
    return "".join(stream_generate(question,sources,videos)).strip()
