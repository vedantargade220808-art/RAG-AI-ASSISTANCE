"""Compare Workers AI BGE-M3 against matching texts and the versioned local snapshot."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from cloud_retrieval import snapshot, PUBLIC, DIMENSIONS, normalize, retrieve


MARKER = Path(__file__).resolve().with_name('.cloud-embedding-verified')


def snapshot_digest():
    return hashlib.sha256((PUBLIC / 'catalog.json').read_bytes()).hexdigest()


def verified_marker():
    try:
        return MARKER.read_text().strip() == snapshot_digest()
    except OSError:
        return False


def verify(embed):
    lectures, _, _ = snapshot()
    # Spread across the existing corpus. Exact passage text was used to generate the original index.
    similarities = []
    for position in np.linspace(0, len(lectures) - 1, 10, dtype=int):
        lecture = lectures[position]
        base = PUBLIC / 'lectures' / lecture['lecture_id']
        chunks = json.loads(base.with_suffix('.json').read_text())
        rows = [i for i, chunk in enumerate(chunks) if len(chunk["text"].encode()) <= 1800]
        if not rows:
            raise ValueError("No passage fits the verification input budget")
        row = rows[len(rows) // 2]
        stored = np.fromfile(base.with_suffix('.i8'), dtype=np.int8).reshape(-1, DIMENSIONS)[row]
        local = normalize(stored)
        remote = normalize(embed(chunks[row]['text']))
        similarity = float(local @ remote)
        similarities.append(similarity)
        print(f'{lecture["lecture_id"]}: cosine {similarity:.4f}', flush=True)
    print(f'Mean cosine {np.mean(similarities):.4f}; minimum {min(similarities):.4f}', flush=True)
    return min(similarities) >= .92 and np.mean(similarities) >= .95


if __name__ == '__main__':
    if '--local' in sys.argv:
        import ollama
        from vedantix_config import OLLAMA_HOST, EMBED_MODEL
        client = ollama.Client(host=OLLAMA_HOST, timeout=60)
        provider = lambda text: client.embed(model=EMBED_MODEL, input=text, keep_alive=0).embeddings[0]
    else:
        from cloudflare_ai import embed as provider
    if not verify(provider):
        sys.exit('Embedding validation failed. Review provider compatibility before allowing public chat.')
    if '--mark' in sys.argv:
        if '--local' in sys.argv:
            sys.exit('A cloud marker requires the real Cloudflare provider.')
        MARKER.write_text(snapshot_digest() + '\n')
    print('Embedding validation passed.')
