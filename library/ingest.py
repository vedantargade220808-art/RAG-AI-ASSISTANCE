"""Run a restartable, single-writer ingestion job."""
import argparse
import fcntl
import json
import logging
from pathlib import Path

import ocw
from store import DATA, LEGACY, ROOT, LocalIndexUnavailable, atomic, database, encode, index_lecture, ledger, publish, take

def run(args):
    sources = json.loads(args.sources.read_text())
    transcripts = DATA / "json"
    transcripts.mkdir(exist_ok=True)
    db, coll = ledger(), database(create=True)
    added = 0
    def finish(row):
        nonlocal added
        if row and not row["ready"]:
            index_lecture(db,coll,row)
            added += 1
            print(f"Indexed {row['id']} ({row['chunks']} passages)",flush=True)
            if added % 20 == 0:
                publish(db)
    def total():
        return db.execute("SELECT COUNT(*) FROM lectures WHERE ready=1").fetchone()[0]
    for source in sources:
        try:
            urls = ocw.discover(source)
        except Exception:
            logging.exception("Gallery %s",source["gallery"]); continue
        if source == sources[0]:
            # Enrich the four original entries before adding any new recordings.
            urls.sort(key=lambda u: not any(f"/lecture-{n}-" in u for n in LEGACY.values()))
        for url in urls:
            if total() >= args.target: break
            try:
                existing = db.execute("SELECT * FROM lectures WHERE url=?", (url,)).fetchone()
                if existing and (transcripts / existing["file"]).is_file():
                    finish(existing)
                    continue
                meta, duration = ocw.read_page(url,source)
                key = meta["lecture_id"]
                original = key in LEGACY and (transcripts / f"lec{LEGACY[key]}.json").is_file()
                name = f"lec{LEGACY[key]}.json" if original else f"{key}.json"
                if original:
                    payload = json.loads((transcripts / name).read_text())
                    if payload["lecture_number"] != meta["lecture_no"]:
                        raise ValueError("Legacy source identity mismatch")
                else:
                    payload = ocw.transcript(meta,duration)
                row = take(db,meta,payload,name)
                if row is None: continue
                if not original:
                    atomic(transcripts / name, encode(payload, pretty=True))
                finish(row)
            except Exception:
                logging.exception("Lecture %s",url)
                print("Deferred",url,flush=True)
        if total()>=args.target: break
    for candidate in db.execute("""SELECT c.* FROM candidates c LEFT JOIN lectures l ON c.url=l.url
                WHERE l.ready IS NULL OR l.ready=0
                ORDER BY CASE WHEN json_extract(c.meta,'$.publisher')='SECourses' THEN -1 WHEN json_extract(c.meta,'$.subject')='Software Development' THEN 1 ELSE 0 END,c.rowid""").fetchall():
        if total()>=args.target: break
        meta=json.loads(candidate["meta"])
        try:
            name=meta["lecture_id"]+".json"
            row=db.execute("SELECT * FROM lectures WHERE url=?",(meta["source_url"],)).fetchone()
            if row is not None:
                name = row["file"]
            if row is None or not (transcripts / name).is_file():
                payload=ocw.transcript(meta,candidate["duration"])
                row=take(db,meta,payload,name)
                if row is None: continue
                atomic(transcripts / name, encode(payload, pretty=True))
            finish(row)
        except Exception:
            logging.exception("Lecture %s",meta["source_url"])
    publish(db)
    if (DATA/"vector_database.parquet").exists():
        from export_vectors import export
        export()
    print(f"Indexed total {total()} / target {args.target}",flush=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",type=int,default=2000)
    parser.add_argument("--sources",type=Path,default=ROOT/"library/sources.json")
    parser.add_argument("--wait",action="store_true",help="Wait for the current database writer")
    args=parser.parse_args()
    if args.target < 1:
        parser.error("--target must be at least 1")
    logging.basicConfig(filename=DATA/"ingestion.log",level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    with (DATA/".ingest.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX if args.wait else fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            run(args)
        except LocalIndexUnavailable as exc:
            parser.exit(1, f"{exc} Check RAG Application/ingestion.log for import errors.\n")
