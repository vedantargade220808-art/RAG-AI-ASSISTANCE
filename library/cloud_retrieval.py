"""Search the versioned compact BGE-M3 snapshot without loading Chroma or model weights."""
import json
import re
from datetime import timedelta
from functools import lru_cache
from time import perf_counter

import numpy as np
from rag_common import timestamp
from vedantix_config import ROOT

PUBLIC = ROOT / 'docs' / 'data'
DIMENSIONS = 1024
STOP_WORDS = set('the a an is are was were what how why when where who with for and or to of in on explain tell me'.split())


@lru_cache(maxsize=1)
def snapshot():
    catalog = json.loads((PUBLIC / 'catalog.json').read_text(encoding='utf-8'))
    if catalog['dimensions'] != DIMENSIONS:
        raise ValueError('Unexpected index dimensions')
    lectures = catalog['lectures']
    centers = np.fromfile(PUBLIC / catalog['centers'], dtype=np.int8).reshape(-1, DIMENSIONS)
    offsets = np.cumsum([0, *[m['centers'] for m in lectures]])
    if len(centers) != offsets[-1] or not lectures:
        raise ValueError('Incomplete lecture index')
    for lecture in lectures:
        path = PUBLIC / 'lectures' / lecture['lecture_id']
        if path.with_suffix('.i8').stat().st_size != lecture['chunks'] * DIMENSIONS or not path.with_suffix('.json').is_file():
            raise ValueError('Incomplete lecture shard')
    return lectures, centers, offsets


def similarities(packed, query):
    # Bounded float32 blocks; never expand the complete 62,541 x 1024 matrix.
    scores = np.empty(len(packed), dtype=np.float32)
    for start in range(0, len(packed), 512):
        block = packed[start:start + 512].astype(np.float32)
        norm = np.sqrt(np.einsum('ij,ij->i', block, block))
        scores[start:start + len(block)] = (block @ query) / np.maximum(norm, 1e-9)
    return scores


def normalize(vector):
    query = np.asarray(vector, dtype=np.float32)
    if query.shape != (DIMENSIONS,) or not np.isfinite(query).all():
        raise ValueError('The embedding dimensions do not match the lecture library')
    norm = np.linalg.norm(query)
    if not norm:
        raise ValueError('Empty question embedding')
    return query / norm


@lru_cache(maxsize=1)
def aliases():
    return json.loads((PUBLIC / 'topic-aliases.json').read_text(encoding='utf-8'))


def topics_for(question):
    return [topic for topic, names in aliases().items() if any(re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', question, re.I) for name in names)]


@lru_cache(maxsize=1)
def references():
    index = json.loads((PUBLIC / 'reference-index.json').read_text(encoding='utf-8'))
    packed = np.fromfile(PUBLIC / index['vectors'], dtype=np.int8).reshape(-1, DIMENSIONS)
    if len(packed) != len(index['rows']):
        raise ValueError('Incomplete recommendation index')
    videos = {item['id']: item for item in json.loads((PUBLIC / 'recommendations.json').read_text(encoding='utf-8'))}
    return index['rows'], packed, videos


def recommend(query, topics, subject, course):
    rows, packed, videos = references()
    best = {}
    for row, score in zip(rows, similarities(packed, query)):
        video = videos.get(row['video_id'])
        if not video or (course and video['course'] != course) or (subject and subject != video['subject'] and subject not in video.get('topics', [])):
            continue
        matches = [topic for topic in topics if re.search(r'(?<!\w)' + re.escape(topic) + r'(?!\w)', row['title'], re.I) or (row['start'] < 0 and topic in [video['subject'], *video.get('topics', [])])]
        if score < .58 and not matches:
            continue
        score = float(score) + (.23 if matches else 0)
        if best.get(row['video_id'], {}).get('score', -1) >= score:
            continue
        best[row['video_id']] = dict(video, score=score, label=row['title'], start=row['start'], matchedTopics=matches, url=timestamp(video['video'], row['start']) if row['start'] >= 0 else video['video'])
    ranked = sorted(best.values(), key=lambda v: -v['score'])
    return [v for v in ranked if v['score'] >= ranked[0]['score'] - .065][:2]


def index_status():
    lectures, _, _ = snapshot()
    references()
    return {'ready': True, 'lectureCount': len(lectures), 'passageCount': sum(m['chunks'] for m in lectures), 'recommendationsReady': True}


def retrieve(question, embedding, subject=None, course=None, with_videos=False):
    started = perf_counter()
    query = normalize(embedding)
    lectures, centers, offsets = snapshot()
    scores = similarities(centers, query)
    topics = topics_for(question)
    candidates = []
    for i, lecture in enumerate(lectures):
        if subject and lecture['subject'] != subject or course and lecture['course_name'] != course:
            continue
        boost = .12 if lecture['subject'] in topics else 0
        candidates.append((float(scores[offsets[i]:offsets[i+1]].max()) + boost, i, boost))
    winners = []
    for _, i, boost in sorted(candidates, reverse=True)[:24]:
        lecture = lectures[i]
        path = PUBLIC / 'lectures' / lecture['lecture_id']
        packed = np.fromfile(path.with_suffix('.i8'), dtype=np.int8).reshape(-1, DIMENSIONS)
        for j, score in enumerate(similarities(packed, query)):
            winners.append((float(score) + boost, i, j, float(score)))
    words = set(re.findall(r'\w+', question.lower())) - STOP_WORDS
    documents = {}
    ranked = []
    for score, i, j, semantic in sorted(winners, reverse=True)[:30]:
        lecture = lectures[i]
        if i not in documents:
            documents[i] = json.loads((PUBLIC / 'lectures' / (lecture['lecture_id'] + '.json')).read_text(encoding='utf-8'))
        chunk = documents[i][j]
        lexical = len(words & set(re.findall(r'\w+', chunk['text'].lower()))) / max(1, len(words))
        if semantic >= .25 or lexical >= .15:
            ranked.append((score + .12 * lexical, lecture, chunk))
    sources, seen = [], set()
    for _, lecture, chunk in sorted(ranked, key=lambda row: -row[0]):
        fingerprint = ' '.join(chunk['text'].lower().split())
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        sec = int(chunk['start'])
        sources.append({**lecture, **chunk, 'lecture': lecture['lecture_no'], 'title': lecture['lecture_title'], 'time': str(timedelta(seconds=sec)), 'url': timestamp(lecture['lecture_link'], sec)})
        if len(sources) == 5:
            break
    elapsed = (perf_counter() - started) * 1000
    return (sources, elapsed, recommend(query, topics, subject, course)) if with_videos else (sources, elapsed)
