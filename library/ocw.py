"""Discover attributed MIT OCW lecture videos and read publisher-supplied WebVTT."""
import hashlib
import html
import json
import re
from functools import lru_cache
from pathlib import PurePosixPath
from urllib.parse import unquote, urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

LICENSE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
UNIVERSITY = "Massachusetts Institute of Technology"
session = requests.Session()
session.headers["User-Agent"] = "EducationalLectureIndex/1.0 (noncommercial transcript index)"
session.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
    status_forcelist=[429, 500, 502, 503, 504], allowed_methods=["GET"])))

def get(url):
    if urlsplit(url).scheme != "https" or urlsplit(url).hostname != "ocw.mit.edu":
        raise ValueError("Expected an HTTPS MIT OCW source")
    res = session.get(url, timeout=(10, 35))
    res.raise_for_status()
    if urlsplit(res.url).hostname != "ocw.mit.edu":
        raise ValueError("Source redirected off MIT OCW")
    return res.content

def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())

def discover(source):
    page = get(source["gallery"]).decode()
    # Only video resource links from a dedicated lecture gallery.
    urls = re.findall(r'href="([^"]+/resources/[^"/?#]+/)"', page)
    prefix = urlsplit(source["gallery"]).path.split("/", 3)[:3]
    return list(dict.fromkeys(urljoin(source["gallery"], u) for u in urls
                              if u.startswith("/".join(prefix) + "/") and urljoin(source["gallery"], u) != source["gallery"]))

def seconds(value):
    total = 0.0
    for field in value.split(":"):
        total = 60 * total + float(field)
    return round(total, 3)

@lru_cache(maxsize=2)
def media_lengths(item):
    r = session.get("https://archive.org/metadata/" + item, timeout=(8, 20))
    r.raise_for_status()
    return {f["name"]: f["length"] for f in r.json().get("files", []) if f.get("length")}

def read_page(url, source):
    page = get(url).decode()
    ld = json.loads(re.search(r'<script type="application/ld\+json">\s*(.*?)</script>', page, re.S)[1])
    if ld.get("license") != LICENSE or ld.get("publisher", {}).get("name") != "MIT OpenCourseWare":
        raise ValueError("Unverified resource license or publisher")
    region = page.partition('<div class="video-page">')[2].partition('<div class="video-player-wrapper">')[0]
    if re.search(r'all rights reserved|excluded from|not (?:covered|included)|used (?:with|by) permission|courtesy of|third.party', plain(region), re.I):
        raise ValueError("Resource-level rights exception needs review")
    speaker = re.search(r'<strong>\s*(?:Instructors?|Lecturers?|Speakers?)\s*:?\s*</strong>\s*:?\s*(.+?)</p>', region, re.S | re.I)
    if not speaker:
        speaker = re.search(r"video lectures of (?:Professor|Dr\.) ([A-Z][\w. -]+?) teaching",plain(region))
    if not speaker or not plain(speaker[1]):
        raise ValueError("Lecture-specific speaker not credited")
    yt = re.search(r'https://www\.youtube\.com/embed/([\w-]{11})\b', page)
    track = next((t for t in re.findall(r'<track\b[^>]+>', page)
                  if 'srclang="en"' in t and 'kind="captions"' in t), None)
    if not yt or not track:
        raise ValueError("No official English timed captions or video")
    caption_url = urljoin(url, re.search(r'src="([^"]+)"', track)[1])
    name = plain(ld["name"].split(" | ")[0])
    number = re.match(r'(?:Lecture|Session|Class|Lec\.?)\s*(\d+(?:\.\d+)?)\s*[:.\-–]?\s*(.*)', name, re.I)
    lecture_no = (int(number[1]) if number[1].isdigit() else number[1]) if number else None
    title = (number[2] or name) if number else name
    course = source.get("course") or ld["name"].split(" | ")[1].strip()
    subject = source.get("subjects", {}).get(str(lecture_no), source["subject"])
    meta = dict(lecture_id=yt[1], lecture_no=lecture_no, lecture_title=title, subject=subject,
                university=UNIVERSITY, professor=plain(speaker[1]), course_name=course,
                lecture_link="https://www.youtube.com/watch?v=" + yt[1], source_license=LICENSE,
                source_url=url, captions=caption_url)
    duration = None
    media = re.search(r'data-downloadlink\s*=\s*"https://archive.org/download/([^/"]+)/([^"]+)"',page)
    if media:
        try:
            length = media_lengths(media[1]).get(unquote(media[2]))
            duration = seconds(length) if length else None
        except (requests.RequestException, ValueError):
            pass
    return meta, duration

def transcript(meta, duration):
    host = urlsplit(meta["captions"]).hostname
    if host == "ocw.mit.edu":
        raw = get(meta["captions"])
    elif host in {"video.fosdem.org","cdn.cs50.net"}:
        response = session.get(meta["captions"], timeout=(10,45))
        response.raise_for_status()
        if urlsplit(response.url).hostname not in {"video.fosdem.org","cdn.cs50.net","cdn.cs50.net.s3.amazonaws.com"} and host != "video.fosdem.org":
            raise ValueError("Unexpected caption redirect")
        raw = response.content
    else:
        raise ValueError("Unrecognized caption source")
    return caption_record(raw, meta, duration, PurePosixPath(urlsplit(meta["captions"]).path).name, "en")

def caption_record(raw, meta, duration, filename, language):
    vtt = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if filename.lower().endswith(".srt"):
        vtt = "WEBVTT\n\n" + re.sub(r"(\d{2}:\d{2}:\d{2}),(\d{3})", r"\1.\2", vtt)
    if not vtt.lstrip().startswith("WEBVTT"):
        raise ValueError("Invalid caption file")
    segments = []
    for cue in re.split(r'\n\s*\n', vtt):
        if cue.startswith(("NOTE", "STYLE", "REGION")) or "-->" not in cue:
            continue
        match = re.search(r'(?m)^([\d:.]+)\s+-->\s+([\d:.]+)[^\n]*\n([\s\S]+)$', cue)
        if not match:
            # Empty timed cues mark silence in some publisher caption files.
            if re.search(r"(?m)^[\d:.]+\s+-->\s+[\d:.]+[^\n]*\s*\Z",cue):
                continue
            raise ValueError("Malformed timed cue")
        start, end, text = seconds(match[1]), seconds(match[2]), plain(match[3])
        if not text:
            continue
        if start < 0 or end <= start or (segments and start < segments[-1]["start"]):
            raise ValueError("Invalid caption time ordering")
        segments.append(dict(start=start, end=end, text=text))
    if not segments:
        raise ValueError("Empty transcript")
    chunks = group_cues(segments)
    return dict(lecture_number=meta["lecture_no"], source_filename=filename,
                title=meta["lecture_title"], lecturer=meta["professor"], course=meta["course_name"],
                source_url=meta["source_url"], license=meta["source_license"], duration_seconds=duration,
                source_sha256=hashlib.sha256(raw).hexdigest(),
                transcription=dict(model=None, device=None, fp16=None, language=language),
                chunks=chunks, segments=segments, text=" ".join(c["text"] for c in segments))


def group_cues(segments):
    chunks, group = [], []
    def flush():
        if group:
            chunks.append(dict(start=group[0]["start"], end=max(c["end"] for c in group),
                               text=" ".join(c["text"] for c in group)))
            group.clear()
    for cue in segments:
        if group and cue["start"] - group[-1]["end"] >= 5:
            flush()
        group.append(cue)
        if cue["end"] - group[0]["start"] >= 60 or sum(len(c["text"]) for c in group) >= 1100:
            flush()
    flush()
    return chunks
