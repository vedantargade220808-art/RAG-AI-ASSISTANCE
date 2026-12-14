"""Read the author's versioned, GPL-licensed tutorial transcripts for matching videos."""
import hashlib
import html
import json
import re

from submitted import sync_files, title_filename
from discover import enqueue
from ocw import session
from store import DATA, PUBLIC, atomic, encode, ledger, take

REVISION="25670ee7b4a6755da3082962ac9b86db2e2e51f6"
REPO="FurkanGozukara/Stable-Diffusion"
FILES={
    "eS1U8Qrgcg4":"Software-Engineering-Lecture-14-Security-Engineering-Management-Risk-Assessment-and-Design.md",
    "034zM9MQdkU":"Solid-Principles-Full-Tutorial-In-C-Interview-Answers-Design-Patterns-In-NET-Coding-Examples.md",
}

def download(path):
    u=f"https://raw.githubusercontent.com/{REPO}/{REVISION}/{path}"
    r=session.get(u,timeout=(10,45));r.raise_for_status();return r.content

def prepare():
    dest=PUBLIC/"sources"/"secourses";dest.mkdir(parents=True,exist_ok=True)
    license_text=download("LICENSE")
    if b"GNU GENERAL PUBLIC LICENSE" not in license_text or b"Version 3" not in license_text:
        raise ValueError("Review updated publisher license")
    atomic(dest/"LICENSE.txt",license_text)
    db=ledger()
    catalog={video["id"]:video for video in json.loads((PUBLIC/"recommendations.json").read_text())}
    for ident,file in FILES.items():
        name=title_filename(catalog[ident]["title"],ident)
        row=db.execute("SELECT file FROM lectures WHERE id=?", (ident,)).fetchone()
        path=DATA/"json"/row["file"] if row else DATA/"json"/"references"/name
        record=json.loads(path.read_text())
        raw=download("Tutorials/"+file)
        src=raw.decode()
        transcript=src.partition("### Video Transcription")[2]
        pattern=r"(?m)^- \[[\d:]+\]\(https://www.youtube.com/watch\?v="+re.escape(ident)+r"&t=(\d+)\) (.+)$"
        points=[(int(t)," ".join(html.unescape(text).split())) for t,text in re.findall(pattern,transcript)]
        if not points or not record["duration_seconds"]:raise ValueError("Missing publisher timing for "+ident)
        atomic(dest/file,raw)
        # Intervals are chapter-like transcript windows between publisher markers.
        # Merge multiple text lines anchored at the same second.
        texts={}
        for start,text in points: texts.setdefault(start,[]).append(text)
        starts=list(texts)
        ends=starts[1:]+[record["duration_seconds"]]
        if any(a>=b for a,b in zip(starts,ends)):raise ValueError("Invalid published time boundary")
        segments=[dict(start=a,end=b,text=" ".join(texts[a])) for a,b in zip(starts,ends)]
        chunks=[];pending=[]
        for segment in segments:
            pending.append(segment)
            if segment["end"]-pending[0]["start"]>=45 or segment is segments[-1]:
                chunks.append(dict(start=pending[0]["start"],end=segment["end"],text=" ".join(s["text"] for s in pending)));pending=[]
        source_url=f"https://github.com/{REPO}/blob/{REVISION}/Tutorials/{file}"
        meta=dict(lecture_id=ident,lecture_no=record["lecture_number"],lecture_title=record["title"],
             subject="Software Development",university="Toros University" if ident=="eS1U8Qrgcg4" else None,
             professor="Furkan Gözükara",course_name=record["course"],lecture_link=record["source_url"],
             source_license="GPL-3.0 (publisher transcript)",license_url=f"https://github.com/{REPO}/blob/{REVISION}/LICENSE",
             source_url=source_url,captions=source_url,publisher="SECourses",
             timing="Intervals between published transcript markers; final boundary from video duration.")
        record.update(lecturer=meta["professor"],source_filename=file,source_url=record["source_url"],license=meta["source_license"],
            source_sha256=hashlib.sha256(raw).hexdigest(),text=" ".join(s["text"] for s in segments),
            transcription=dict(model=None,device=None,language="en",fp16=None),chunks=chunks,segments=segments)
        atomic(DATA/"json"/name,encode(record,pretty=True))
        with db:enqueue(db,meta,record["duration_seconds"])
        take(db,meta,record,name)
        print(ident,len(chunks),"timestamped chunks",flush=True)
    sync_files(db)

if __name__=="__main__":prepare()
