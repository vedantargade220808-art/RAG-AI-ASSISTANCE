"""Export every row in the local Chroma database into a pandas-readable Parquet file."""
import argparse
import fcntl
import json
import os
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import chromadb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from store import DATA, LEDGER_FILE, PUBLIC, VECTOR_DB, LocalIndexUnavailable, ledger

FILE = DATA / "vector_database.parquet"
COLUMNS = {
    "collection":pa.string(), "chunk_id":pa.string(), "lecture_id":pa.string(), "kind":pa.string(),
    "index_status":pa.string(), "lecture_no":pa.string(),"lecture_title":pa.string(), "subject":pa.string(),
    "university":pa.string(), "professor":pa.string(),"publisher":pa.string(),"course_name":pa.string(),
    "lecture_link":pa.string(),"start":pa.float64(),"end":pa.float64(),"timestamp_link":pa.string(),
    "text":pa.string(),"source_license":pa.string(),"metadata_json":pa.string(),
    "embedding":pa.list_(pa.float32(),1024)
}
def export(path=FILE):
    if not (VECTOR_DB / "chroma.sqlite3").is_file():
        raise LocalIndexUnavailable("Create or restore the local Chroma database before exporting vectors.")
    client = chromadb.PersistentClient(path=str(VECTOR_DB))
    completed = set()
    if LEDGER_FILE.is_file():
        with closing(ledger()) as db:
            completed = {row[0] for row in db.execute("SELECT id FROM lectures WHERE ready=1")}
    refs={r["id"]:r for r in json.loads((PUBLIC/"recommendations.json").read_text())}
    groups=sorted(client.list_collections(),key=lambda c:c.name)
    expected={coll.name:coll.count() for coll in groups}
    if not any(expected.values()):
        raise LocalIndexUnavailable("Index at least one lecture or video reference before exporting vectors.")
    schema=pa.schema(COLUMNS).with_metadata({
        "exported_utc":datetime.now(timezone.utc).isoformat(), "model":"bge-m3",
        "dimensions":"1024","collections":json.dumps(expected),"indexed_lectures":str(len(completed))
    })
    with NamedTemporaryFile(dir=path.parent,suffix=".tmp",delete=False) as scratch:
        tmp=Path(scratch.name)
    try:
        with pq.ParquetWriter(tmp,schema,compression="zstd") as writer:
            for collection in groups:
                seen=set()
                for begin in range(0,expected[collection.name],256):
                    batch=collection.get(limit=256,offset=begin,include=["metadatas","documents","embeddings"])
                    ids=batch["ids"];vec=np.ascontiguousarray(batch["embeddings"],dtype=np.float32)
                    if not ids or vec.shape!=(len(ids),1024) or not np.isfinite(vec).all():
                        raise ValueError("Incomplete or invalid vector batch")
                    if len(set(ids))!=len(ids) or seen.intersection(ids):raise ValueError("Duplicate Chroma row")
                    seen.update(ids)
                    values={name:[] for name in COLUMNS if name!="embedding"}
                    for key,m,doc in zip(ids,batch["metadatas"],batch["documents"]):
                        ident=m.get("lecture_id",m.get("video_id"))
                        ref=refs.get(ident,{}) if collection.name=="video_references" else {}
                        url=m.get("lecture_link",ref.get("video"))
                        start=m.get("start");start=start if start is not None and start>=0 else None
                        link=url
                        if url and start is not None:
                            link=(url+("&" if "?" in url else "?")+"t="+str(int(start))+"s"
                                  if url.startswith("https://www.youtube.com/") else url+"#t="+str(int(start)))
                        number=m.get("lecture_number")
                        row=dict(collection=collection.name,chunk_id=key,lecture_id=ident,kind=m.get("kind","transcript"),
                            index_status="recommendation" if ref else ("indexed" if ident in completed else "in progress"),
                            lecture_no=None if number is None else str(number),lecture_title=m.get("lecture_title",ref.get("title")),
                            subject=m.get("subject",ref.get("subject")),university=m.get("university"),professor=m.get("professor"),
                            publisher=m.get("publisher",ref.get("author")),course_name=m.get("course_name",ref.get("course")),
                            lecture_link=url,start=start,end=m.get("end"),timestamp_link=link,text=doc,
                            source_license=m.get("source_license"),metadata_json=json.dumps(m,ensure_ascii=False,sort_keys=True))
                        for k,val in row.items():values[k].append(val)
                    values["embedding"]=pa.FixedSizeListArray.from_arrays(pa.array(vec.ravel()),1024)
                    writer.write_table(pa.Table.from_pydict(values,schema=schema))
                if len(seen)!=expected[collection.name]:raise ValueError("Export row count differs from Chroma")
        if pq.ParquetFile(tmp).metadata.num_rows!=sum(expected.values()):raise ValueError("Parquet verification failed")
        os.replace(tmp,path)
        print(path,expected,"indexed lectures",len(completed),flush=True)
    finally:tmp.unlink(missing_ok=True)

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=FILE)
    args=parser.parse_args()
    with (DATA/".ingest.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_SH)
        try:
            export(args.output)
        except LocalIndexUnavailable as exc:
            parser.exit(1, f"{exc}\n")
