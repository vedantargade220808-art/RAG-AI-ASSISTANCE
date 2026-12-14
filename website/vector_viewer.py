"""Browse a small page of the full Parquet DataFrame, including all vector values."""
import argparse
import json
import math
import webbrowser
from pathlib import Path

import pyarrow.parquet as pq
from flask import Flask, abort, render_template_string, request
from werkzeug.serving import make_server

root=Path(__file__).resolve().parents[1]
dataset=root/"RAG Application"/"vector_database.parquet"
app=Flask(__name__)
PAGE="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vector database · Vedantix AI</title><style>
*{box-sizing:border-box}body{margin:0;background:#f8f7f2;color:#20352d;font:15px/1.5 system-ui,sans-serif}
header{background:#163d33;color:#fffef5;padding:18px 4vw}main{padding:16px 4vw}h1{font:32px Georgia;margin:0}
nav,form{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:12px 0}button,input,select{font:inherit;padding:4px 8px}
a,summary{color:#205c47}summary{cursor:pointer}section{overflow:auto;background:#fffefa;border:1px solid #cfd6cb;border-radius:8px}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:9px 12px;border-bottom:1px solid #dce1d5;vertical-align:top}
th{white-space:nowrap}td p{width:min(52ch,65vw);margin:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;width:min(80ch,70vw)}
small{color:#56695f}li{display:inline-block;margin-right:1em}</style>
<header><h1>Vector database</h1>Vedantix AI · By Vedant Argade</header><main>
<p><b>{{ total_all }} vectors</b> · {{ lectures }} indexed lectures · BGE-M3 · 1,024 float32 values per row</p>
<small>Database snapshot · {{ stamp }}</small><form><label>Collection <select name="collection">
<option value="">All collections</option>{% for name,n in groups.items() %}<option value="{{name}}" {% if name==collection %}selected{% endif %}>{{name}} ({{n}})</option>{% endfor %}</select></label>
<label>Page <input name="page" type="number" min="1" value="{{page}}" style="width:6em"></label><button>View rows</button></form>
<nav>{% if page>1 %}<a href="?collection={{collection}}&page={{page-1}}">Previous</a>{% endif %}Page {{page}} of {{pages}} · {{total}} rows{% if page<pages %}<a href="?collection={{collection}}&page={{page+1}}">Next</a>{% endif %}</nav>
<section><table><thead><tr><th>Chunk ID</th><th>Lecture</th><th>Text</th><th>Embedding</th></tr></thead><tbody>
{% for r in rows %}<tr><td>{{r.chunk_id}}<br><small>{{r.collection}}</small></td>
<td><b>{{r.lecture_title}}</b><br>{{r.professor or r.publisher or ''}}<br>{% if r.timestamp_link %}<a href="{{r.timestamp_link}}" rel="noreferrer" target="_blank">Open video{% if r.start is not none %} · {{r.start}} s{% endif %}</a>{% endif %}</td>
<td><p>{{r.text}}</p><details><summary>Row metadata</summary><pre>{{r.metadata_json}}</pre></details></td>
<td><details><summary>{{r.preview}} … (1,024)</summary><pre>{{r.full}}</pre></details></td></tr>{% endfor %}
</tbody></table></section></main></html>"""

@app.get("/")
def table():
    if not dataset.exists():abort(503,"Run python3 library/export_vectors.py to create the data snapshot.")
    # Each request holds one file descriptor even when an updated export is published.
    with dataset.open("rb") as f:
        file=pq.ParquetFile(f)
        meta=file.schema_arrow.metadata
        groups=json.loads(meta[b"collections"])
        selected=request.args.get("collection","")
        if selected and selected not in groups:abort(400)
        count=groups[selected] if selected else sum(groups.values())
        size=20
        pages=max(1,math.ceil(count/size))
        page=max(1,min(pages,request.args.get("page",1,type=int) or 1))
        offset=0
        if selected:
            for name,rows in groups.items():
                if name==selected:break
                offset+=rows
        begin=offset+(page-1)*size;end=min(offset+count,begin+size)
        result=[];pos=0
        for idx in range(file.num_row_groups):
            n=file.metadata.row_group(idx).num_rows
            if begin<pos+n and end>pos:
                a=max(0,begin-pos);b=min(n,end-pos)
                result.extend(file.read_row_group(idx).slice(a,b-a).to_pylist())
            pos+=n
            if pos>=end:break
        for row in result:
            values=row.pop("embedding");row["preview"]=", ".join(format(v,".4f") for v in values[:3])
            row["full"]=json.dumps(values)
        return render_template_string(PAGE,total_all=sum(groups.values()),lectures=meta[b"indexed_lectures"].decode(),
            stamp=meta[b"exported_utc"].decode(),groups=groups,collection=selected,page=page,pages=pages,total=count,rows=result)

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--port",type=int,default=0);parser.add_argument("--no-browser",action="store_true");args=parser.parse_args()
    server=make_server("127.0.0.1",args.port,app)
    url=f"http://127.0.0.1:{server.server_port}/";print(url,flush=True)
    if not args.no_browser:webbrowser.open(url)
    server.serve_forever()
