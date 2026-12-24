"""Text -> 384-dim unit vectors.

"hash"      feature hashing over words and word pairs. No download, deterministic,
            lexical only (it does not understand synonyms). Good for CI.
"fastembed" bge-small-en-v1.5, a real semantic model. Downloads on first use.

Queries and documents must use the same embedder, so re-run the loader after switching.
"""
import hashlib
import math
import re
from functools import lru_cache

from .config import EMBEDDER

DIM = 384


def _hash_embed(text: str) -> list[float]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    vec = [0.0] * DIM
    for feature in words + [f"{a} {b}" for a, b in zip(words, words[1:])]:
        h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
        vec[h % DIM] += 1.0 if (h >> 32) & 1 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


@lru_cache(maxsize=1)
def _model():
    from fastembed import TextEmbedding

    return TextEmbedding("BAAI/bge-small-en-v1.5")


def embed(text: str) -> str:
    """Return a pgvector literal."""
    if EMBEDDER == "fastembed":
        vec = next(iter(_model().embed([text])))
    elif EMBEDDER == "hash":
        vec = _hash_embed(text)
    else:
        raise ValueError(f"Unknown EMBEDDER: {EMBEDDER}")
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"
