"""Environment configuration shared by retrieval and the web service."""

import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("VEDANTIX_DATA_DIR", str(ROOT / "RAG Application"))).expanduser().resolve()
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
EMBED_MODEL = os.environ.get("VEDANTIX_EMBED_MODEL", "bge-m3:latest")
CHAT_MODEL = os.environ.get("VEDANTIX_CHAT_MODEL", "qwen3.5:4b-q4_K_M")


def integer(name, default, minimum, maximum):
    value = int(os.environ.get(name, default))
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


OLLAMA_TIMEOUT = integer("VEDANTIX_OLLAMA_TIMEOUT", 120, 5, 600)
REQUEST_TIMEOUT = integer("VEDANTIX_REQUEST_TIMEOUT", 360, 10, 900)
MAX_CONCURRENT = integer("VEDANTIX_MAX_CONCURRENT", 1, 1, 8)
RATE_LIMIT = integer("VEDANTIX_RATE_LIMIT", 6, 1, 120)
RATE_WINDOW = integer("VEDANTIX_RATE_WINDOW", 60, 1, 3600)
TRUST_PROXY = integer("VEDANTIX_TRUST_PROXY", 0, 0, 1)
NUM_CTX = integer("VEDANTIX_NUM_CTX", 4096, 2048, 32768)
NUM_PREDICT = integer("VEDANTIX_NUM_PREDICT", 450, 1, 4096)
KEEP_ALIVE = integer("VEDANTIX_KEEP_ALIVE", 0, 0, 3600)

MODE = os.environ.get('VEDANTIX_MODE', 'local').strip().lower()
if MODE not in ('local', 'cloud'):
    raise ValueError('VEDANTIX_MODE must be local or cloud')
