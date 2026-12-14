"""Cloudflare Workers AI REST client. Credentials remain on the service."""
import json
import logging
import math
import os
from time import perf_counter

import httpx
from rag_common import SYSTEM_PROMPT
from vedantix_config import integer

logger = logging.getLogger(__name__)

ACCOUNT_ID = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '')
TOKEN = os.environ.get('CLOUDFLARE_API_TOKEN', '')
MODEL = os.environ.get('CLOUDFLARE_CHAT_MODEL', '@cf/google/gemma-4-26b-a4b-it')
EMBED_MODEL = '@cf/baai/bge-m3'
# Official neurons per million tokens, checked 2026-12-14. Restrict to verified free models.
MODEL_PRICES = {'@cf/google/gemma-4-26b-a4b-it': (9091, 27273), '@cf/qwen/qwen3.8-27b': (40909, 290909)}
MAX_INPUT_BYTES = integer('VEDANTIX_CLOUD_INPUT_BYTES', 6000, 3000, 8000)
MAX_OUTPUT_TOKENS = integer('VEDANTIX_CLOUD_OUTPUT_TOKENS', 512, 128, 768)
MAX_EMBED_BYTES = 1800
DAILY_NEURONS = integer('VEDANTIX_DAILY_NEURONS', 9000, 100, 9000)


class CloudUnavailable(ConnectionError):
    pass


class CloudQuotaExceeded(CloudUnavailable):
    pass


def ready():
    return bool(ACCOUNT_ID and TOKEN and MODEL in MODEL_PRICES)


def reservation_cost():
    if MODEL not in MODEL_PRICES:
        raise CloudUnavailable('Unsupported free model')
    input_rate, output_rate = MODEL_PRICES[MODEL]
    estimate = ((MAX_INPUT_BYTES + 512) * input_rate + MAX_OUTPUT_TOKENS * output_rate + MAX_EMBED_BYTES * 1075) / 1_000_000
    # Reserve a margin for token framing/rounding and keep 1,000 neurons unallocated account-wide.
    return math.ceil(estimate * 1.20 + 3)


def clip(value, limit):
    return value.encode('utf-8')[:max(0, limit)].decode('utf-8', errors='ignore')


def headers():
    if not ready():
        raise CloudUnavailable('Cloud inference is not configured')
    return {'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json'}


def check(response):
    if response.status_code in (402, 429):
        try:
            codes = {str(error.get('code')) for error in response.json().get('errors', [])}
        except (ValueError, TypeError, AttributeError):
            codes = set()
        if '3040' in codes:
            raise CloudUnavailable('The AI service is currently at capacity')
        raise CloudQuotaExceeded('Cloud free allocation or rate limit reached')
    if response.status_code == 408:
        raise TimeoutError('Cloud service timed out')
    if not response.is_success:
        raise CloudUnavailable('Cloud AI request failed')


def available_models():
    """Check authenticated, non-inference model metadata without spending neurons."""
    names = set()
    with httpx.Client(timeout=httpx.Timeout(5, connect=3)) as client:
        for model in (EMBED_MODEL, MODEL):
            response = client.get(f'https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/models/search', headers=headers(), params={'search': model.rsplit('/', 1)[-1]})
            check(response)
            try:
                payload = response.json()
                if not payload['success']:
                    raise ValueError('Model metadata failed')
                names.update(item['name'] for item in payload['result'])
            except (KeyError, TypeError, ValueError) as exc:
                raise CloudUnavailable('Could not verify cloud models') from exc
    return names


def deadline_check(deadline):
    if deadline is not None and perf_counter() >= deadline:
        raise TimeoutError('Cloud request timed out')


def endpoint(path):
    return f'https://api.cloudflare.com/client/v4/accounts/{ACCOUNT_ID}/ai/v1/{path}'


def embed(question, *, deadline=None):
    deadline_check(deadline)
    with httpx.Client(timeout=httpx.Timeout(35, connect=5)) as client:
        response = client.post(endpoint('embeddings'), headers=headers(), json={'model': EMBED_MODEL, 'input': question.encode('utf-8')[-MAX_EMBED_BYTES:].decode('utf-8', errors='ignore')})
        check(response)
        try:
            vector = response.json()['data'][0]['embedding']
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise CloudUnavailable('Invalid cloud embedding response') from exc
    if len(vector) != 1024 or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in vector) or not any(vector):
        raise CloudUnavailable('Cloud embedding does not match BGE-M3 dimensions')
    deadline_check(deadline)
    return vector


def messages_for(question, sources, history):
    system = SYSTEM_PROMPT + '\nOnly cite numbered source passages actually supplied. Do not invent sources. State when evidence is insufficient. Keep the answer concise and complete within the response limit: about 150–200 words in English and 80–120 words in Hindi or Marathi. Use short paragraphs or bullets for comparisons unless a table is requested.'
    question = clip(question, 1200)
    budget = MAX_INPUT_BYTES - len(system.encode()) - len(question.encode()) - 240
    excerpts = []
    # Share the source budget across all retrieved citations, preserving their original numbering.
    per_source = max(0, (budget * 4 // 5) // max(1, len(sources)))
    for index, source in enumerate(sources, 1):
        label = f"[{index}] {source['title']} ({source['time']})\n"
        excerpt = clip(label + source['text'], per_source)
        excerpts.append(excerpt)
    context = '\n\n'.join(excerpts) or 'No relevant lecture excerpts found.'
    remaining = max(0, budget - len(context.encode()) - 20)
    recent = []
    for turn in reversed(history[-4:]):
        content = clip(turn['content'], min(500, remaining))
        if content:
            recent.append({'role': turn['role'], 'content': content})
            remaining -= len(content.encode())
    return [{'role': 'system', 'content': system}, *reversed(recent), {'role': 'user', 'content': f'Lecture evidence:\n{context}\n\nQuestion: {question}'}]


def stream_generate(question, sources, videos=(), *, history=(), deadline=None):
    deadline_check(deadline)
    body = {'model': MODEL, 'messages': messages_for(question, sources, history), 'max_completion_tokens': MAX_OUTPUT_TOKENS, 'stream': True, 'temperature': .2}
    if MODEL == '@cf/qwen/qwen3.8-27b':
        body['reasoning_effort'] = 'low'
    elif MODEL == '@cf/google/gemma-4-26b-a4b-it':
        body['chat_template_kwargs'] = {'enable_thinking': False}
    with httpx.Client(timeout=httpx.Timeout(60, connect=5)) as client, client.stream('POST', endpoint('chat/completions'), headers=headers(), json=body) as response:
        check(response)
        if 'text/event-stream' not in response.headers.get('content-type', ''):
            raise CloudUnavailable('Unexpected AI response format')
        done = False
        answer_chars = 0
        reasoning_chunks = 0
        finish_reason = None
        for line in response.iter_lines():
            deadline_check(deadline)
            if not line.startswith('data:'):
                continue
            payload = line[5:].strip()
            if payload == '[DONE]':
                done = True
                break
            try:
                event = json.loads(payload)
                if event.get('error'):
                    raise CloudUnavailable('AI generation failed')
                choices = event.get('choices', [])
                if not choices:
                    continue
                delta = choices[0].get('delta', {})
                content = delta.get('content')
                if delta.get('reasoning') or delta.get('reasoning_content'):
                    reasoning_chunks += 1
                if content:
                    answer_chars += len(content)
                    yield content
                if choices[0].get('finish_reason'):
                    finish_reason = choices[0]['finish_reason']
                    done = True
            except (ValueError, TypeError, KeyError) as exc:
                raise CloudUnavailable('Malformed AI stream') from exc
        if not done:
            raise CloudUnavailable('AI response interrupted')
        if not answer_chars:
            logger.warning('Cloud AI returned no answer text (finish=%s, reasoning chunks=%d)',
                           finish_reason, reasoning_chunks)
            raise CloudUnavailable('AI returned an empty answer')
