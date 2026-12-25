"""Offline MiniLM topic embeddings. No model download is performed here."""

from __future__ import annotations

import logging
import os
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from threading import RLock
from typing import Any

import numpy as np
from safetensors import SafetensorError

REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_DIR = (
    Path.home()
    / ".cache/huggingface/hub/models--sentence-transformers--all-MiniLM-L6-v2"
    / "snapshots"
    / REVISION
)
MAX_TOPICS = 512
BATCH_SIZE = 16
MIN_SIMILARITY = 0.78
TOP_K = 3
_LOG = logging.getLogger(__name__)


class Encoder:
    def __init__(self, path: Path):
        from safetensors.numpy import load_file
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(path / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=64)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        self.weights = load_file(str(path / "model.safetensors"))

    def encode(self, topics: list[str]) -> Any:
        from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

        w = self.weights

        def dense(x: Any, name: str) -> Any:
            return x @ w[name + ".weight"].T + w[name + ".bias"]

        def norm(x: Any, name: str) -> Any:
            centered = x - x.mean(axis=-1, keepdims=True)
            return (
                centered
                / np.sqrt((centered**2).mean(axis=-1, keepdims=True) + 1e-12)
                * w[name + ".weight"]
                + w[name + ".bias"]
            )

        result = []
        # Small matrices are faster and more predictable with bounded BLAS threads.
        with threadpool_limits(limits=1, user_api="blas"):
            for offset in range(0, len(topics), BATCH_SIZE):
                enc = self.tokenizer.encode_batch(topics[offset : offset + BATCH_SIZE])
                ids = np.array([e.ids for e in enc])
                mask = np.array([e.attention_mask for e in enc], dtype=np.float32)
                n, length = ids.shape
                x = (
                    w["embeddings.word_embeddings.weight"][ids]
                    + w["embeddings.position_embeddings.weight"][:length]
                    + w["embeddings.token_type_embeddings.weight"][0]
                )
                x = norm(x, "embeddings.LayerNorm")
                for layer in range(6):
                    p = f"encoder.layer.{layer}."
                    q, k, v = (
                        dense(x, p + "attention.self." + name)
                        .reshape(n, length, 12, 32)
                        .transpose(0, 2, 1, 3)
                        for name in ("query", "key", "value")
                    )
                    scores = (q @ k.transpose(0, 1, 3, 2)) / np.sqrt(np.float32(32))
                    scores += (1 - mask[:, None, None, :]) * -10000
                    scores -= scores.max(axis=-1, keepdims=True)
                    probs = np.exp(scores)
                    probs /= probs.sum(axis=-1, keepdims=True)
                    attn = (probs @ v).transpose(0, 2, 1, 3).reshape(n, length, 384)
                    x = norm(
                        x + dense(attn, p + "attention.output.dense"),
                        p + "attention.output.LayerNorm",
                    )
                    h = dense(x, p + "intermediate.dense")
                    h = 0.5 * h * (1 + np.tanh(np.sqrt(2 / np.pi) * (h + 0.044715 * h**3)))
                    x = norm(x + dense(h, p + "output.dense"), p + "output.LayerNorm")
                pooled = (x * mask[:, :, None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)
                pooled /= np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12)
                result.append(pooled)
        return np.concatenate(result, axis=0)


@lru_cache(maxsize=1)
def encoder() -> Encoder | None:
    if os.environ.get("CLAIMSCOPE_EMBEDDINGS", "auto").lower() == "off":
        return None
    if not all((MODEL_DIR / f).is_file() for f in ("tokenizer.json", "model.safetensors")):
        return None
    try:
        return Encoder(MODEL_DIR)
    except (OSError, ValueError, RuntimeError, ImportError, SafetensorError) as exc:
        _LOG.warning("Local embedding model unavailable: %s", exc)
        return None


_VECTORS: OrderedDict[str, Any] = OrderedDict()
_LOCK = RLock()


def neighbors(topics: list[str]) -> set[tuple[str, str]]:
    """Return reciprocal top-k topic neighbors above the cosine threshold."""
    with _LOCK:
        return _neighbors(topics)


def _neighbors(topics: list[str]) -> set[tuple[str, str]]:
    topics = sorted(set(topics))
    if len(topics) < 2 or len(topics) > MAX_TOPICS:
        return set()
    model = encoder()
    if model is None:
        return set()
    try:
        vectors = _vectors(topics, model)
        with __import__("threadpoolctl").threadpool_limits(limits=1, user_api="blas"):
            scores = vectors @ vectors.T
        np.fill_diagonal(scores, -1)
        nearest = np.argsort(-scores, axis=1, kind="stable")[:, :TOP_K]
        directed = {
            (i, int(j))
            for i in range(len(topics))
            for j in nearest[i]
            if scores[i, j] >= MIN_SIMILARITY
        }
        return {(topics[i], topics[j]) for i, j in directed if (j, i) in directed}
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        _LOG.warning("Local embedding inference unavailable: %s", exc)
        return set()


def _vectors(texts: list[str], model: Encoder) -> Any:
    missing = list(dict.fromkeys(text for text in texts if text not in _VECTORS))
    if missing:
        for text, vector in zip(missing, model.encode(missing), strict=True):
            _VECTORS[text] = vector.copy()
    vectors = np.stack([_VECTORS[text] for text in texts])
    while len(_VECTORS) > 2048:
        _VECTORS.popitem(last=False)
    return vectors


def context_scores(texts: list[str]) -> Any:
    """Return bounded cosine scores for topic and quotation contexts, if available."""
    if len(texts) < 2 or len(texts) > MAX_TOPICS:
        return None
    model = encoder()
    if model is None:
        return None
    with _LOCK:
        try:
            vectors = _vectors(texts, model)
            with __import__("threadpoolctl").threadpool_limits(limits=1, user_api="blas"):
                return vectors @ vectors.T
        except (ValueError, RuntimeError, OSError, KeyError) as exc:
            _LOG.warning("Local context inference unavailable: %s", exc)
            return None


def context_neighbors(claims: list[dict[str, Any]]) -> set[tuple[int, int]]:
    """Find reciprocal contextual neighbors within each other document."""
    if len(claims) < 2 or len(claims) > MAX_TOPICS:
        return set()
    texts = [c["topic"] + ". " + " ".join(c["quote"].split())[:320] for c in claims]
    scores = context_scores(texts)
    if scores is None:
        return set()
    docs: dict[str, list[int]] = {}
    for i, claim in enumerate(claims):
        docs.setdefault(claim["doc"], []).append(i)
    directed = set()
    for i, claim in enumerate(claims):
        for doc, indices in docs.items():
            if doc == claim["doc"]:
                continue
            ranked = sorted(indices, key=lambda j: (-float(scores[i, j]), j))[:TOP_K]
            if not ranked:
                continue
            best = float(scores[i, ranked[0]])
            for j in ranked:
                score = float(scores[i, j])
                if score >= 0.70 and best - score <= 0.035:
                    directed.add((i, j))
    return {(id(claims[i]), id(claims[j])) for i, j in directed if (j, i) in directed}
