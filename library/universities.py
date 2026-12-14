"""Find captioned university lectures via MIT's official sitemaps and Harvard CS50."""
import json
import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin

from discover import EXCLUDE, enqueue, subject
from ocw import LICENSE, discover, get, plain, read_page, session
from store import DATA, ledger

TOPICAL=re.compile(r'linear-algebra|calculus|ordinary-differential-equations|differential-equations|probability|statistic|algorithms|deep-learning|machine-learning|natural-language-processing|computer-vision|computer-science|programming|computer-system|software|data-science|data-analysis|discrete-math|mathematics-for-computer|artificial-intelligence|computational-thinking|signal-processing|multivariable|numerical-methods|generative-ai|computer-architecture|distributed-systems|computation-structures|data-structures|database|optimization|fourier|machine-vision',re.I)
def crawl_course(sitemap):
    slug=sitemap.split("/")[-2]
    if not TOPICAL.search(slug) or EXCLUDE.search(slug) or re.search('biolog|aero|nuclear|military|medical|healthcare',slug): return
    try:
        anchors=[e.text for e in ET.fromstring(get(sitemap)).findall('.//{*}loc')]
        galleries=[u for u in anchors if "/video_galleries/" in u and re.search(r'lecture|video-lectures|/videos/',u) and not re.search('recitation|problem|solution|student',u)]
        if not galleries: return
        src={"subject":subject(slug.replace("-"," ")) or ("Mathematics" if slug.startswith(("18-","res-18")) else "Software Development")}
        db=ledger()
        for gallery in galleries:
            src["gallery"]=gallery
            for url in discover(src):
                if db.execute("select 1 from candidates where url=? union all select 1 from lectures where url=?",(url,url)).fetchone():continue
                try:
                    m,duration=read_page(url,src)
                    if EXCLUDE.search(m["lecture_title"]): continue
                    m["subject"]=subject(m["lecture_title"]) or src["subject"]
                    with db: enqueue(db,m,duration)
                except (ValueError,KeyError,TypeError,AttributeError): continue
        db.close()
    except Exception:
        logging.exception("Could not discover %s",sitemap)

def harvard(db):
    courses={"sql":("SQL","Carter Zenke"),"python":("Python","David J. Malan"),
          "ai":("AI Engineering","Brian Yu"),"web":("Software Development","Brian Yu"),
          "r":("Data Science","Carter Zenke"),"x":("Software Development","David J. Malan")}
    for key,(field,speaker) in courses.items():
        base=f"https://cs50.harvard.edu/{key}/"
        home=session.get(base,timeout=30);home.raise_for_status()
        license_page=session.get(urljoin(home.url,"license/"),timeout=30)
        if LICENSE.rstrip("/") not in license_page.text or "this course is licensed" not in plain(license_page.text).lower(): continue
        title=plain(re.search(r"<title>(.*?)</title>",home.text,re.S)[1])
        weeks=list(dict.fromkeys(re.findall(r'href="((?:weeks|lectures)/\d+/)"',home.text)))
        for week in weeks:
            url=urljoin(home.url,week)
            page=session.get(url,timeout=30);page.raise_for_status();t=page.content.decode()
            match=re.search(r'href="(https://cdn.cs50.net/[^"]+/lang/en/[^"]+\.srt)"[^>]*>Subtitles',t)
            heading=re.search(r'<h1 id="(?:week|lecture)[^"]*"[^>]*>(.+?)</h1>',t,re.S)
            if not heading or not match:continue
            yt=re.search(r'https://video.cs50.io/([\w-]{11})|https://www.youtube.com/watch\?v=([\w-]{11})',t[match.end():])
            if not yt:continue
            yt=next(g for g in yt.groups() if g)
            # Confirm the named presenter from the published caption labels.
            raw=session.get(match[1],timeout=30);raw.raise_for_status()
            if not re.search(re.escape(speaker).replace(r'\ ',r'\s+(?:J\.\s+)?')+r"\s*:",raw.content.decode("utf-8-sig"),re.I):continue
            label=plain(heading[1])
            with db:enqueue(db,dict(lecture_id=yt,lecture_no=int(week.split("/")[1]),lecture_title=label,
                subject=field,university="Harvard University",professor=speaker,course_name=title,
                lecture_link="https://www.youtube.com/watch?v="+yt,source_license=LICENSE,source_url=page.url,
                license_url=license_page.url,captions=match[1]))
if __name__=="__main__":
    logging.basicConfig(filename=DATA/"ingestion.log",level=logging.WARNING)
    try: harvard(ledger())
    except Exception:logging.exception("CS50 discovery")
    urls=[e.text for e in ET.fromstring(get("https://ocw.mit.edu/sitemap.xml")).findall(".//{*}loc") if "/courses/" in e.text and TOPICAL.search(e.text)]
    urls.sort(key=lambda u: ("linear-algebra" not in u and "programming" not in u and "machine-learning" not in u,u))
    with ThreadPoolExecutor(max_workers=3) as pool:
        for _ in pool.map(crawl_course,urls):pass
    print("Verified candidates:",ledger().execute("SELECT COUNT(*) FROM candidates").fetchone()[0])
