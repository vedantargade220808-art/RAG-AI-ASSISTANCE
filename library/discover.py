"""Discover publisher-hosted recordings, licensed captions and source metadata."""
import argparse
import json
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

from ocw import plain, session
from store import DATA, ledger

TOPICS = [
 ("MCP", r"\bMCP\b|model context protocol"), ("RAG",r"\bRAG\b|retrieval.augmented"),
 ("Agentic AI",r"agentic|multi.agent"),("AI Agents",r"(?:AI|LLM|coding) agents?|agents? (?:for|with) (?:AI|LLM)"),
 ("Fine-tuning",r"fine.tun|\bLoRA\b"),("Transformers",r"\btransformers?\b|attention mechanism"),
 ("LLMs",r"\bLLMs?\b|large language model|llama\.cpp"),("Generative AI",r"generative (?:AI|model)|stable diffusion"),
 ("MLOps",r"mlops|model serving|inference server|model deployment"),("NLP",r"natural language processing|\bNLP\b|speech recognition"),
 ("Computer Vision",r"computer vision|image recognition|object detection"),("Deep Learning",r"deep learning|neural net|pytorch"),
 ("AI/ML Engineering",r"machine learning (?:system|pipeline|engineering|framework)|neural network inference engine|\bML engineer"),("Machine Learning",r"machine learning|scikit.learn"),
 ("AI Engineering",r"artificial intelligence|\bAI\b"),("SQL",r"\bSQL\b|postgres|mysql|sqlite"),
 ("Python",r"\bpython\b|\bPyPI\b"),("Statistics",r"statistic|probability|bayesian"),
 ("Mathematics",r"mathematic|linear algebra|calculus"),("Data Science",r"data scien|data analy|big data"),
]
EXCLUDE = re.compile(r"\b(?:exploit\w*|weapon\w*|malware|ransomware|phishing|pentest\w*|offensive|intrusion|red.team|pathogen\w*|bioinformatics|drone\w*|ammunition|warfare|virus|viruses|fuzzing|vulnerabilit\w*|backdoor\w*|attacks?|explosive\w*)\b",re.I)
def subject(text):
    for name,pattern in TOPICS:
        if re.search(pattern,text,re.I): return name
    return None

def enqueue(db,meta,duration=None):
    db.execute("INSERT OR IGNORE INTO candidates(url,meta,duration) VALUES(?,?,?)",
        (meta["source_url"],json.dumps(meta),duration))

def conference(db,year):
    host=f"https://archive.fosdem.org/{year}/"
    policy=host+"manuals/program/speaker/"
    r=session.get(policy,timeout=(10,45));r.raise_for_status()
    if not re.search(r'publish your video under a CC BY-SA licen[cs]e',plain(r.text),re.I):
        raise ValueError("Recording permissions could not be confirmed")
    response=session.get(host+"schedule/xml",timeout=(10,90));response.raise_for_status()
    for e in ET.fromstring(response.content).findall(".//event"):
        title=e.findtext("title"); track=e.findtext("track"); desc=plain(e.findtext("abstract") or "")
        if not title or not track or e.findtext("language") != "en" or e.findtext("type") in {"junior","bof"}: continue
        if EXCLUDE.search(" ".join([title,track,desc])): continue
        if re.search(r'legal|community|policy|funding|security|forensics|welcome|closing|lightning talks session',track+" "+title,re.I): continue
        if re.search(r'rights reserved|not (?:covered|included) (?:by|in).*licen[cs]e',desc,re.I): continue
        links=[l.get("href","") for l in e.findall("links/link") if urlsplit(l.get("href","")).hostname=="video.fosdem.org"]
        media=next((u for u in links if u.endswith(".mp4")),None); captions=next((u for u in links if u.endswith(".vtt")),None)
        names=", ".join(p.text for p in e.findall("persons/person") if p.text)
        if not media or not captions or not names: continue
        slug=e.findtext("slug")
        if not slug or not e.get("guid"): continue
        topic=subject(title) or subject(track) or subject(desc) or "Software Development"
        enqueue(db,dict(lecture_id="fosdem-"+e.get("guid"),lecture_no=None,lecture_title=title,
            subject=topic,university=None,professor=names,course_name=f"FOSDEM {year} · {track}",
            lecture_link=media,source_license="CC BY-SA (FOSDEM recording policy)",license_url=policy,
            source_url=host+"schedule/event/"+slug+"/",captions=captions,publisher="FOSDEM",
            source_event_id=e.get("id")))
    db.commit()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--year",type=int,action="append");args=parser.parse_args()
    db=ledger()
    for year in args.year or [2026,2025]:
        conference(db,year)
        print(year,db.execute("SELECT COUNT(*) FROM candidates").fetchone()[0],"candidates across sources",flush=True)
