"""Build the unified collection incrementally, retaining original Chroma IDs."""
import csv
import hashlib
import json
import os
import sqlite3
from contextlib import closing

import chromadb
import numpy as np
import requests

from vedantix_config import DATA, ROOT

PUBLIC = ROOT / "docs" / "data"
FIELDS = "chunk_id lecture_id lecture_no lecture_title subject university professor course_name lecture_link start end text source_license".split()
LEGACY = {"h0e2HAPTGF4":11,"esmzYhuFnds":12,"eg8DJYwdMyg":13,"K2SC-WPdT6k":14}
VECTOR_DB = DATA / "vector_db"
LEDGER_FILE = DATA / "library.sqlite3"
MISSING_INDEX = (
    "The lecture index is unavailable. Restore the Chroma database and ingestion ledger "
    "or prepare the index from the included lecture snapshot."
)


class LocalIndexUnavailable(RuntimeError):
    """The requested operation depends on a populated local lecture index."""

def atomic(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)

def encode(obj, pretty=False):
    return json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None, allow_nan=False).encode()

def database(*, create=False):
    if not create:
        sqlite_file = VECTOR_DB / "chroma.sqlite3"
        if not sqlite_file.is_file() or sqlite_file.stat().st_size == 0:
            raise LocalIndexUnavailable(MISSING_INDEX)
        # Confirm the named index exists before opening Chroma, which is a writable client.
        try:
            with closing(sqlite3.connect(sqlite_file.as_uri() + "?mode=ro", uri=True, timeout=5)) as check:
                if not check.execute("SELECT 1 FROM collections WHERE name=?", ("lecture_chunks",)).fetchone():
                    raise LocalIndexUnavailable(MISSING_INDEX)
        except sqlite3.Error as exc:
            raise LocalIndexUnavailable(MISSING_INDEX) from exc

    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    if create:
        return client.get_or_create_collection(
            "lecture_chunks",
            embedding_function=None,
            configuration={"hnsw": {"space": "cosine"}},
        )
    try:
        return client.get_collection("lecture_chunks", embedding_function=None)
    except chromadb.errors.NotFoundError as exc:
        raise LocalIndexUnavailable(MISSING_INDEX) from exc

def ledger(*, path=LEDGER_FILE):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS lectures (
        id TEXT PRIMARY KEY, url TEXT UNIQUE, fingerprint TEXT UNIQUE, file TEXT NOT NULL,
        meta TEXT NOT NULL, chunks INTEGER NOT NULL, ready INTEGER DEFAULT 0)""")
    db.execute("CREATE INDEX IF NOT EXISTS ready_lectures ON lectures(ready,id)")
    db.execute("CREATE TABLE IF NOT EXISTS candidates(url TEXT PRIMARY KEY, meta TEXT NOT NULL, duration REAL)")
    return db

def read_ledger():
    """Open the existing catalog without creating or mutating tables on chat requests."""
    if not LEDGER_FILE.is_file():
        raise LocalIndexUnavailable(MISSING_INDEX)
    db = sqlite3.connect(LEDGER_FILE.as_uri() + "?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db

def take(db, meta, payload, file):
    digest = hashlib.sha256(" ".join(payload["text"].casefold().split()).encode()).hexdigest()
    with db:
        db.execute("INSERT OR IGNORE INTO lectures(id,url,fingerprint,file,meta,chunks) VALUES(?,?,?,?,?,?)",
                   (meta["lecture_id"],meta["source_url"],digest,file,json.dumps(meta),len(payload["chunks"])))
    row = db.execute("SELECT * FROM lectures WHERE id=?", (meta["lecture_id"],)).fetchone()
    if row and row["fingerprint"] != digest:
        raise ValueError("Existing lecture has different transcript; review its revision")
    return row

def index_lecture(db, coll, row):
    meta = json.loads(row["meta"])
    ident = row["id"]
    payload = json.loads((DATA / "json" / row["file"]).read_text())
    chunks = payload["chunks"]
    original_ids = {}
    if ident in LEGACY:
        # Match by timestamps AND document, independent of Chroma row ordering.
        old = coll.get(where={"lecture_number":LEGACY[ident]},include=["documents","metadatas"])
        original_ids = {
            (metadata["start"], metadata["end"], document): key
            for key, metadata, document in zip(old["ids"], old["metadatas"], old["documents"])
            if key.isdigit()
        }
    ids = [
        original_ids.get((chunk["start"], chunk["end"], chunk["text"]), f"{ident}:{number}")
        for number, chunk in enumerate(chunks)
    ]
    details = {**meta, "lecture_number":meta["lecture_no"],"lecturer":meta["professor"],"title":meta["lecture_title"],
               "license":meta["source_license"]}
    details = {k:v for k,v in details.items() if v is not None}
    for start in range(0,len(chunks),12):
        keys = ids[start:start+12]
        batch = chunks[start:start+12]
        metas = [dict(details,start=c["start"],end=c["end"]) for c in batch]
        legacy_rows = [(key, meta) for key, meta in zip(keys, metas) if key.isdigit()]
        if legacy_rows:
            legacy_keys, legacy_metadata = zip(*legacy_rows)
            coll.update(ids=list(legacy_keys), metadatas=list(legacy_metadata))
        have = set(coll.get(ids=keys,include=[])["ids"])
        missing = [i for i,key in enumerate(keys) if key not in have]
        if missing:
            texts = [batch[i]["text"] for i in missing]
            response = requests.post("http://127.0.0.1:11434/api/embed",json={"model":"bge-m3","input":texts,"truncate":False},timeout=(10,240))
            response.raise_for_status()
            vec = np.asarray(response.json()["embeddings"],dtype=np.float32)
            if vec.shape != (len(texts),1024) or not np.isfinite(vec).all() or np.any(np.linalg.norm(vec,axis=1)==0):
                raise ValueError("Invalid BGE-M3 response")
            coll.upsert(ids=[keys[i] for i in missing], documents=texts, metadatas=[metas[i] for i in missing], embeddings=vec)
    # Build static search shards a single lecture at a time, from the stored embeddings.
    saved = coll.get(ids=ids,include=["embeddings","documents"])
    if set(saved["ids"]) != set(ids):
        raise ValueError("Incomplete lecture index")
    order = {key:n for n,key in enumerate(saved["ids"])}
    if any(saved["documents"][order[k]] != c["text"] for k,c in zip(ids,chunks)):
        raise ValueError("Chroma documents differ from the transcript")
    vectors = np.asarray(saved["embeddings"])[[order[key] for key in ids]]
    vectors /= np.linalg.norm(vectors,axis=1,keepdims=True)
    shard = PUBLIC / "lectures"
    shard.mkdir(parents=True,exist_ok=True)
    scale = np.max(np.abs(vectors),axis=1)
    packed = np.rint(127 * vectors / scale[:,None]).astype("i1")
    atomic(shard / (ident + ".i8"),packed.tobytes())
    summaries = []
    for n in range(0,len(vectors),12):
        center = vectors[n:n+12].mean(axis=0)
        summaries.append(center / max(np.linalg.norm(center),1e-12))
    atomic(shard / (ident + ".centers"),np.asarray(summaries,dtype="<f4").tobytes())
    atomic(shard / (ident + ".json"),encode([dict(chunk_id=key,**c) for key,c in zip(ids,chunks)]))
    with db:
        db.execute("UPDATE lectures SET ready=1 WHERE id=?", (ident,))

def publish(db):
    """Only complete shard sets appear in the catalog. Stream CSV and centers to disk."""
    if not db.execute("SELECT 1 FROM lectures WHERE ready=1 LIMIT 1").fetchone():
        raise LocalIndexUnavailable("Index at least one lecture before publishing the browser snapshot.")

    PUBLIC.mkdir(exist_ok=True)
    csv_path = DATA / "all_lecture_chunks.csv"
    tmp = csv_path.with_suffix(".csv.tmp")
    centers_tmp = PUBLIC / "centers.tmp"
    catalog = []
    with tmp.open("w",encoding="utf-8",newline="") as handle, centers_tmp.open("wb") as out:
        writer = csv.DictWriter(handle,fieldnames=FIELDS,extrasaction="ignore")
        writer.writeheader()
        for row in db.execute("SELECT * FROM lectures WHERE ready=1 ORDER BY rowid"):
            m = json.loads(row["meta"])
            ident = row["id"]
            path = PUBLIC / "lectures"
            for c in json.loads((path/(ident+".json")).read_text()):
                writer.writerow({**m,**c})
            centers = np.fromfile(path/(ident+".centers"),dtype="<f4").reshape(-1,1024)
            # Normalizing the integer vectors during retrieval removes quantization scale.
            scale = np.maximum(np.max(np.abs(centers), axis=1), 1e-12)
            packed = np.rint(127 * centers / scale[:, None]).astype("i1")
            out.write(packed.tobytes())
            catalog.append(dict(**m,chunks=row["chunks"],centers=len(centers)))
    # Generation-specific key files keep an open browser consistent during publication.
    digest = hashlib.sha256()
    with centers_tmp.open("rb") as f:
        for block in iter(lambda:f.read(65536),b""): digest.update(block)
    filename = "centers-" + digest.hexdigest()[:16] + ".i8"
    os.replace(centers_tmp, PUBLIC / filename)
    os.replace(tmp,csv_path)
    atomic(PUBLIC/"catalog.json",encode(dict(dimensions=1024,centers=filename,lectures=catalog)))
    # Keep recent generations for live tabs while bounding disk use during long imports.
    history=sorted(PUBLIC.glob("centers-*.i8"), key=lambda p:p.stat().st_mtime, reverse=True)
    for old in history[3:]:
        if old.name!=filename: old.unlink(missing_ok=True)
    print(f"Published {len(catalog)} lectures, {sum(r['chunks'] for r in catalog)} passages",flush=True)
