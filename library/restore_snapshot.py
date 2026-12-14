"""Prepare Chroma for a fresh checkout using the bundled lecture snapshot."""

import hashlib
import json
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import chromadb
import numpy as np

from store import DATA, LEDGER_FILE, PUBLIC, VECTOR_DB, ledger


def load_vectors(path, count, dimensions):
    packed = np.fromfile(path, dtype=np.int8)
    if packed.size != count * dimensions:
        raise ValueError(f"Unexpected vector count in {path.name}")
    vectors = packed.reshape(count, dimensions).astype(np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if np.any(norms == 0):
        raise ValueError(f"Zero vector in {path.name}")
    return vectors / norms


def restore_lectures(collection, db, catalog):
    dimensions = catalog["dimensions"]
    batch_ids, batch_docs, batch_meta, batch_vectors = [], [], [], []
    count = 0
    for number, lecture in enumerate(catalog["lectures"], 1):
        ident = lecture["lecture_id"]
        shard = PUBLIC / "lectures" / ident
        chunks = json.loads(shard.with_suffix(".json").read_text(encoding="utf-8"))
        if len(chunks) != lecture["chunks"]:
            raise ValueError(f"Unexpected passage count for {ident}")
        vectors = load_vectors(shard.with_suffix(".i8"), len(chunks), dimensions)
        meta = {key: value for key, value in lecture.items() if key not in ("chunks", "centers")}
        details = dict(meta, lecture_number=meta["lecture_no"], lecturer=meta["professor"],
                       title=meta["lecture_title"], license=meta["source_license"])
        details = {key: value for key, value in details.items() if value is not None}
        for chunk in chunks:
            batch_ids.append(chunk["chunk_id"])
            batch_docs.append(chunk["text"])
            batch_meta.append(dict(details, start=chunk["start"], end=chunk["end"]))
        batch_vectors.append(vectors)
        count += len(chunks)
        # The snapshot contains passages, not the original full transcript archive.
        fingerprint = hashlib.sha256(json.dumps(chunks, ensure_ascii=False).encode()).hexdigest()
        db.execute("INSERT INTO lectures(id,url,fingerprint,file,meta,chunks,ready) VALUES(?,?,?,?,?,?,1)",
                   (ident, meta["source_url"], fingerprint, f"snapshot/{ident}.json",
                    json.dumps(meta, ensure_ascii=False), len(chunks)))
        if len(batch_ids) >= 500 or number == len(catalog["lectures"]):
            collection.add(ids=batch_ids, documents=batch_docs, metadatas=batch_meta,
                           embeddings=np.concatenate(batch_vectors))
            batch_ids, batch_docs, batch_meta, batch_vectors = [], [], [], []
        if number % 250 == 0:
            print(f"Restored {number}/{len(catalog['lectures'])} lectures", flush=True)
    if collection.count() != count:
        raise ValueError("Incomplete lecture collection")
    return count


def restore_references(collection, dimensions):
    index = json.loads((PUBLIC / "reference-index.json").read_text(encoding="utf-8"))
    rows = index["rows"]
    vectors = load_vectors(PUBLIC / index["vectors"], len(rows), dimensions)
    collection.add(ids=[f"{row['video_id']}:{row['start']}" for row in rows],
                   metadatas=rows, documents=[row["title"] for row in rows], embeddings=vectors)
    if collection.count() != len(rows):
        raise ValueError("Incomplete recommendation collection")
    return len(rows)


def restore():
    DATA.mkdir(parents=True, exist_ok=True)
    lock = DATA / ".snapshot-restore.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise SystemExit(f"Another restore may be running. Check {lock} before retrying.") from None
    os.close(descriptor)
    try:
        if VECTOR_DB.exists() or LEDGER_FILE.exists():
            raise SystemExit("An existing index or ledger was found. Restore only into an empty data directory.")
        catalog = json.loads((PUBLIC / "catalog.json").read_text(encoding="utf-8"))
        with TemporaryDirectory(prefix=".snapshot-", dir=DATA) as temp:
            staged = Path(temp)
            vector_path = staged / "vector_db"
            ledger_path = staged / "library.sqlite3"
            client = chromadb.PersistentClient(path=str(vector_path))
            try:
                lectures = client.create_collection("lecture_chunks", embedding_function=None,
                                                    configuration={"hnsw": {"space": "cosine"}})
                references = client.create_collection("video_references", embedding_function=None,
                                                      configuration={"hnsw": {"space": "cosine"}})
                with closing(ledger(path=ledger_path)) as db, db:
                    total = restore_lectures(lectures, db, catalog)
                    reference_count = restore_references(references, catalog["dimensions"])
            finally:
                client.close()
            # Roll the vector directory back if publishing the ledger fails.
            os.rename(vector_path, VECTOR_DB)
            try:
                os.rename(ledger_path, LEDGER_FILE)
            except BaseException:
                os.rename(VECTOR_DB, vector_path)
                raise
        print(f"Restored {total:,} passages and {reference_count:,} course/chapter references.")
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    restore()
