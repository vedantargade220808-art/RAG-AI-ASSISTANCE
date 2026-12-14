import sys
from pathlib import Path
from time import perf_counter

import httpx
import ollama
from flask import Flask, jsonify, render_template_string, request

public = Path(__file__).resolve().parents[1] / "docs"
app = Flask(__name__, static_folder=str(public), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 16384

sys.path.insert(0,str(public.parent/"library"))
from qa import retrieve, generate
from store import LocalIndexUnavailable


@app.route("/", methods=["GET", "POST"])
def chat():
    if request.method == "GET":
        return app.send_static_file("index.html")

    data = request.get_json(silent=True) if request.is_json else request.form
    question = data.get("q", "") if hasattr(data, "get") else ""
    question = question.strip() if isinstance(question, str) else ""
    result = {"question": question, "sources": [], "citations": [], "answer": None, "error": None}

    if not 1 <= len(question) <= 1000:
        result["error"] = "Enter a question between 1 and 1000 characters."
    else:
        try:
            started = perf_counter()
            passages, result["retrievalMs"], result["recommendations"] = retrieve(question,with_videos=True)
            result["retrieved_count"] = len(passages)
            result["sources"] = passages[:5]
            result["citations"] = [
                {key: passage.get(key) for key in ("lecture", "title", "time", "url", "professor")}
                for passage in passages
            ]
        except LocalIndexUnavailable as exc:
            result["error"] = str(exc)
        except (ConnectionError, ollama.ResponseError, httpx.RequestError, TimeoutError):
            result["error"] = "Open Ollama and check that bge-m3 is installed. Then try again."
        else:
            try:
                result["answer"] = generate(question, passages,result["recommendations"])
                result["totalMs"] = (perf_counter()-started)*1000
                if not result["answer"]:
                    result["error"] = "The local model returned an empty answer. Please try again."
            except (ConnectionError, ollama.ResponseError, httpx.RequestError, TimeoutError):
                result["error"] = "Could not generate an answer. Check that Qwen 3.5 4B is installed in Ollama and try again."

    if request.is_json:
        return jsonify(result)
    page = (public / "assistant.html").read_text(encoding="utf-8")
    page = page.replace('type="application/json">null</script>', 'type="application/json">{{ initial | tojson }}</script>')
    return render_template_string(page, initial=result)


if __name__ == "__main__":
    import webbrowser
    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", 0, app)
    url = f"http://127.0.0.1:{server.server_port}"
    print(url, flush=True)
    webbrowser.open(url)
    server.serve_forever()
