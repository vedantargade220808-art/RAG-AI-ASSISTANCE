"""Vedantix AI website and same-origin chat API."""

import ipaddress
import json
import os
import sys
from collections import OrderedDict
from contextlib import closing
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import perf_counter
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, SubElement, tostring

import httpx
from flask import Flask, Response, jsonify, render_template_string, request
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

public = Path(__file__).resolve().parents[1] / "docs"
sys.path.insert(0, str(public.parent / "library"))

from rag_common import retrieval_question
from vedantix_config import (
    CHAT_MODEL, EMBED_MODEL, MODE, MAX_CONCURRENT, OLLAMA_HOST, RATE_LIMIT,
    RATE_WINDOW, REQUEST_TIMEOUT, TRUST_PROXY,
)

if MODE == 'cloud':
    import cloudflare_ai
    import cloud_quota
    import cloud_retrieval
    from cloudflare_ai import CloudUnavailable, CloudQuotaExceeded
    EMBED_MODEL, CHAT_MODEL = cloudflare_ai.EMBED_MODEL, cloudflare_ai.MODEL
    index_status = cloud_retrieval.index_status
    stream_generate = cloudflare_ai.stream_generate
    AI_ERRORS = (ConnectionError, httpx.RequestError)
    from verify_cloud_embeddings import verified_marker
    EMBEDDINGS_VERIFIED = verified_marker() or os.environ.get('VEDANTIX_CLOUD_EMBEDDINGS_VERIFIED') == '1'
    def retrieve(question, subject=None, course=None, with_videos=False, *, deadline=None):
        vector = cloudflare_ai.embed(question, deadline=deadline)
        return cloud_retrieval.retrieve(question, vector, subject, course, with_videos)
else:
    import ollama
    from qa import index_status, retrieve, stream_generate
    from store import LocalIndexUnavailable
    class CloudQuotaExceeded(ConnectionError):
        pass
    AI_ERRORS = (ConnectionError, ollama.ResponseError, httpx.RequestError, LocalIndexUnavailable)

app = Flask(__name__, static_folder=str(public), static_url_path="")
app.config["MAX_CONTENT_LENGTH"] = 65536

# Enable this only when a trusted reverse proxy is the sole network entry point.
if TRUST_PROXY:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

capacity = BoundedSemaphore(MAX_CONCURRENT)
health_client = ollama.Client(host=OLLAMA_HOST, timeout=httpx.Timeout(3, connect=1)) if MODE == "local" else None
health_lock = Lock()
health_cache = (0, None)


class RateLimiter:
    """A bounded, per-client fixed window for a single WSGI worker."""

    def __init__(self, limit=RATE_LIMIT, window=RATE_WINDOW):
        self.windows = OrderedDict()
        self.lock = Lock()
        self.limit = limit
        self.window = window

    def retry_after(self, address):
        now = perf_counter()
        with self.lock:
            while self.windows and next(iter(self.windows.values()))[0] <= now:
                self.windows.popitem(last=False)
            end, count = self.windows.get(address, (now + self.window, 0))
            if count >= self.limit:
                return max(1, int(end - now + 1))
            if address not in self.windows and len(self.windows) >= 4096:
                # Keep active limits intact even if clients cycle through many IPs.
                return self.window
            self.windows[address] = (end, count + 1)
            return 0


limiter = RateLimiter()


def client_address():
    address = request.remote_addr or 'unknown'
    if TRUST_PROXY and os.environ.get('RENDER') == 'true':
        # Render's trusted ingress supplies the original visitor address in this header.
        reported = request.headers.get('True-Client-Ip') or request.headers.get('CF-Connecting-IP')
        if reported:
            try:
                return str(ipaddress.ip_address(reported))
            except ValueError:
                pass
    return address


def canonical_tag(name):
    if not name:
        return ""
    return name if ":" in name.rsplit("/", 1)[-1] else name + ":latest"


def model_tags(records):
    return {canonical_tag(record.model or record.name) for record in records.models}


def health_details():
    global health_cache
    with health_lock:
        now = perf_counter()
        expires, cached = health_cache
        if cached is not None and expires > now:
            return cached

        status = {
            "ready": False,
            "mode": MODE,
            "index": {"ready": False},
            "models": [
                {"tag": tag, "installed": None, "active": None}
                for tag in (EMBED_MODEL, CHAT_MODEL)
            ],
            "error": None,
        }
        try:
            status["index"] = index_status()
        except Exception as exc:
            app.logger.warning("Index readiness check failed (%s)", type(exc).__name__)
            status["error"] = "The lecture library is temporarily unavailable."

        if MODE == 'cloud':
            configured = cloudflare_ai.ready() and cloud_quota.configured()
            available = set()
            if configured and EMBEDDINGS_VERIFIED and status['index']['ready']:
                try:
                    available = cloudflare_ai.available_models()
                    cloud_quota.quota.initialize()
                    cloud_quota.quota.query('SELECT total FROM vedantix_daily LIMIT 1')
                    status['ready'] = all(tag in available for tag in (EMBED_MODEL, CHAT_MODEL))
                    if not status['ready']:
                        status['error'] = 'The selected cloud models are temporarily unavailable.'
                except (ConnectionError, httpx.RequestError):
                    status['error'] = 'The cloud AI or daily usage service is temporarily unavailable.'
            else:
                status['error'] = 'The cloud assistant is awaiting service configuration or embedding verification.'
            for model in status['models']:
                model['installed'] = model['tag'] in available if configured and EMBEDDINGS_VERIFIED else None
                model['active'] = None
                model['provider'] = 'Cloudflare Workers AI'
            health_cache = (perf_counter() + 60, status)
            return status

        try:
            installed = model_tags(health_client.list())
        except Exception as exc:
            app.logger.warning("Ollama readiness check failed (%s)", type(exc).__name__)
            status["error"] = "The AI service is temporarily unavailable."
        else:
            for model in status["models"]:
                model["installed"] = canonical_tag(model["tag"]) in installed
            try:
                active = model_tags(health_client.ps())
            except Exception:
                active = None
            if active is not None:
                for model in status["models"]:
                    model["active"] = canonical_tag(model["tag"]) in active
            if not all(model["installed"] for model in status["models"]):
                status["error"] = "The AI service is not ready."
            status["ready"] = status["index"]["ready"] and all(model["installed"] for model in status["models"])

        health_cache = (perf_counter() + 3, status)
        return status


def validate_payload(data):
    if not hasattr(data, "get"):
        raise ValueError("Send a JSON object containing a question.")
    question = data.get("q", "")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 1000:
        raise ValueError("Enter a question between 1 and 1000 characters.")
    if MODE == 'cloud' and len(question.strip().encode('utf-8')) > 1200:
        raise ValueError('Please shorten your question so the free AI can process it.')
    filters = {}
    for name in ("subject", "course"):
        value = data.get(name, "")
        if not isinstance(value, str) or len(value) > 256:
            raise ValueError("Invalid lecture filters.")
        filters[name] = value or None

    history = data.get("history", [])
    if not isinstance(history, list):
        raise ValueError("Invalid conversation history.")
    messages = []
    remaining = 6000
    for turn in reversed(history[-6:]):
        if not isinstance(turn, dict) or turn.get("role") not in ("user", "assistant") or not isinstance(turn.get("content"), str):
            raise ValueError("Invalid conversation history.")
        content = turn["content"][:min(1200, remaining)]
        if content:
            messages.append({"role": turn["role"], "content": content})
            remaining -= len(content)
    return question.strip(), filters, list(reversed(messages))


def error_response(message, status, retry_after=None):
    response = jsonify(error=message)
    if retry_after:
        response.headers["Retry-After"] = str(retry_after)
    return response, status


def answer_events(question, filters, history, release):
    started = perf_counter()
    deadline = started + REQUEST_TIMEOUT
    result = {
        "question": question,
        "answer": None,
        "sources": [],
        "citations": [],
        "recommendations": [],
        "error": None,
    }
    status = 503
    try:
        yield {"type": "status", "message": "Searching the lecture library…"}
        passages, retrieval_ms, videos = retrieve(
            retrieval_question(question, history), **filters, with_videos=True, deadline=deadline,
        )
        result.update(sources=passages, citations=passages, recommendations=videos,
                      retrievalMs=retrieval_ms, retrieved_count=len(passages))
        yield {
            "type": "status",
            "message": "Writing an answer with lecture sources…" if passages else "Writing an answer…",
        }
        answer = []
        with closing(stream_generate(question, passages, videos, history=history, deadline=deadline)) as stream:
            for delta in stream:
                answer.append(delta)
                yield {"type": "delta", "text": delta}
        result["answer"] = "".join(answer).strip()
        result["totalMs"] = (perf_counter() - started) * 1000
        if not result["answer"]:
            raise ConnectionError("The answer was empty.")
        yield {"type": "result", **result}
        return
    except CloudQuotaExceeded:
        result['error'] = 'The free AI allocation is currently exhausted. Please try again after the daily reset.'
        status = 429
    except (TimeoutError, httpx.TimeoutException):
        app.logger.warning("Chat request exceeded its time limit")
        result["error"] = "The AI service took too long to answer. Please try again."
        status = 504
    except AI_ERRORS as exc:
        app.logger.warning("AI service request failed (%s)", type(exc).__name__)
        result["error"] = "The AI service is temporarily unavailable. Please try again."
    except Exception as exc:
        app.logger.warning("Chat request failed (%s)", type(exc).__name__)
        result["error"] = "Could not answer the question. Please try again."
        status = 500
    finally:
        release()

    result["answer"] = None
    yield {"type": "error", "status": status, **result}


def stream_response(events, release):
    def ndjson():
        with closing(events):
            for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"

    response = Response(ndjson(), content_type="application/x-ndjson; charset=utf-8")
    response.headers["X-Accel-Buffering"] = "no"
    # Covers a response closed before WSGI advances the generator.
    response.call_on_close(release)
    return response


def submit(*, legacy=False):
    origin = request.headers.get("Origin")
    if (origin and origin != request.host_url.rstrip("/")) or request.headers.get("Sec-Fetch-Site") == "cross-site":
        return error_response("Use the Vedantix AI website to submit a question.", 403)
    if not request.is_json and not legacy:
        return error_response("Send the question as JSON.", 415)
    try:
        question, filters, history = validate_payload(
            request.get_json(silent=True) if request.is_json else request.form
        )
    except ValueError as exc:
        return error_response(str(exc), 400)

    if not capacity.acquire(blocking=False):
        return error_response("Vedantix AI is answering another question. Please retry shortly.", 503, 5)

    reserved = True

    def release():
        nonlocal reserved
        if reserved:
            reserved = False
            capacity.release()

    retry = limiter.retry_after(client_address()) if MODE == "cloud" else 0
    if retry:
        release()
        return error_response("Too many questions. Please try again shortly.", 429, retry)

    if MODE == 'cloud':
        if not health_details()['ready']:
            release()
            return error_response('The cloud assistant is still being configured. Please try again later.', 503)
        try:
            accepted, usage = cloud_quota.quota.reserve(client_address())
            clear_usage_cache()
        except (ConnectionError, httpx.RequestError):
            release()
            return error_response('Usage verification is temporarily unavailable. Please try again later.', 503)
        if not accepted:
            release()
            return error_response('The daily free question limit has been reached. Please return after 00:00 UTC.', 429)

    events = answer_events(question, filters, history, release)
    if request.is_json and request.accept_mimetypes["application/x-ndjson"] > request.accept_mimetypes["application/json"]:
        return stream_response(events, release)

    try:
        with closing(events):
            for event in events:
                if event["type"] in ("result", "error"):
                    result = event.copy()
                    status = result.pop("status", 200)
                    result.pop("type")
                    break
    finally:
        release()

    if request.is_json:
        return jsonify(result), status
    page = (public / "assistant.html").read_text(encoding="utf-8")
    page = page.replace('type="application/json">null</script>',
                        'type="application/json">{{ initial | tojson }}</script>')
    return render_template_string(page, initial=result), status


usage_cache = OrderedDict()
usage_lock = Lock()
usage_requests = RateLimiter(limit=60, window=60)


def clear_usage_cache():
    with usage_lock:
        usage_cache.clear()


@app.get('/api/usage')
def usage():
    if MODE == 'local':
        return jsonify(enabled=False)
    if not health_details()['ready']:
        return jsonify(enabled=True, unavailable=True), 503
    address = client_address()
    with usage_lock:
        key = cloud_quota.client_key(address, cloud_quota.utc_today())
        now = perf_counter()
        current = usage_cache.get(key)
        if current and current[0] > now:
            return jsonify(current[1])
        if usage_requests.retry_after('all'):
            return jsonify(enabled=True, unavailable=True), 429
        try:
            data = cloud_quota.quota.usage(address)
        except (ConnectionError, httpx.RequestError):
            return jsonify(enabled=True, unavailable=True), 503
        if len(usage_cache) >= 512:
            usage_cache.popitem(last=False)
        usage_cache[key] = (now + 15, data)
        return jsonify(data)


@app.get('/healthz')
def liveness():
    try:
        index_status()
    except Exception:
        return jsonify(ready=False), 503
    return jsonify(ready=True)


def public_origin():
    origin = os.environ.get('VEDANTIX_PUBLIC_URL') or os.environ.get('RENDER_EXTERNAL_URL', '')
    parsed = urlsplit(origin)
    if MODE != 'cloud' or parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ('', '/') or parsed.query or parsed.fragment:
        return None
    return f'{parsed.scheme}://{parsed.netloc}'


@app.get('/robots.txt')
def robots():
    origin = public_origin()
    if not origin:
        return Response('User-agent: *\nDisallow: /\n', mimetype='text/plain')
    content = f'User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /data/\nSitemap: {origin}/sitemap.xml\n'
    return Response(content, mimetype='text/plain')


@app.get('/sitemap.xml')
def sitemap():
    origin = public_origin()
    if not origin:
        return Response('Public website URL is not configured.', status=404, mimetype='text/plain')
    root = Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    for path in ('/', '/assistant.html', '/library.html', '/knowledge.html', '/how-it-works.html', '/about.html'):
        item = SubElement(root, 'url')
        SubElement(item, 'loc').text = origin + path
    return Response(tostring(root, encoding='utf-8', xml_declaration=True), mimetype='application/xml')


@app.get("/api/health")
def health():
    status = health_details()
    return jsonify(status), 200 if status["ready"] else 503


@app.post("/api/chat")
def chat():
    return submit()


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        return submit(legacy=True)
    return app.send_static_file("index.html")


@app.errorhandler(RequestEntityTooLarge)
def request_too_large(_error):
    return error_response("The question or conversation is too large.", 413)


@app.after_request
def headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    if request.path.startswith("/api/") or request.method == "POST":
        response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    import webbrowser
    from werkzeug.serving import make_server

    server = make_server("127.0.0.1", 0, app, threaded=True)
    url = f"http://127.0.0.1:{server.server_port}"
    print(url, flush=True)
    webbrowser.open(url)
    server.serve_forever()
