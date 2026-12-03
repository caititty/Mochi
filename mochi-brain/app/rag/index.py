"""Small local fixture embedding, Chinese-aware FTS tokens and exact FAISS search."""

import hashlib
import json
import re

import faiss
import numpy as np

MODEL_ID = "local-hash-64-v1"


def query_terms(text: str) -> list[str]:
    cleaned = re.sub(r"为什么|什么是|如何|怎么|怎样|多少|请问|帮我|麻烦|一下", " ", text.casefold())
    stop = {
        "the",
        "a",
        "an",
        "is",
        "are",
        "does",
        "do",
        "how",
        "what",
        "where",
        "when",
        "of",
        "to",
        "and",
    }
    result = []
    for run in re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]+", cleaned):
        if run.isascii():
            if run not in stop:
                result.append(run)
        elif len(run) > 1:
            result.extend(run[index : index + 2] for index in range(len(run) - 1))
        elif run not in "的了吧吗呢及和与在有把":
            result.append(run)
    return list(dict.fromkeys(result))[:80]


def tokens(text: str) -> list[str]:
    terms = re.findall(r"[a-z0-9_]+|[\u3400-\u9fff]", text.casefold())
    result = terms.copy()
    result.extend(
        a + b
        for a, b in zip(terms, terms[1:], strict=False)
        if len(a) == len(b) == 1 and "\u3400" <= a <= "\u9fff" and "\u3400" <= b <= "\u9fff"
    )
    return result


def local_vector(text: str) -> list[float]:
    vector = np.zeros(64, dtype="float32")
    for term in tokens(text):
        digest = hashlib.blake2b(term.encode(), digest_size=4).digest()
        vector[int.from_bytes(digest[:2], "little") % 64] += 1 if digest[2] % 2 else -1
    norm = np.linalg.norm(vector)
    if norm:
        vector /= norm
    return vector.tolist()


def checked_matrix(vectors: list[list[float]]) -> np.ndarray:
    data = np.asarray(vectors, dtype="float32")
    if data.ndim != 2 or not 0 < data.shape[1] <= 8192 or not np.isfinite(data).all():
        raise ValueError("Invalid embedding dimensions or values")
    data = np.ascontiguousarray(data)
    if np.any(np.linalg.norm(data, axis=1) == 0):
        raise ValueError("Empty embedding")
    faiss.normalize_L2(data)
    return data


def vector_search(rows: list[dict], query: list[float], field="vector", limit=20):
    if not rows:
        return []
    vectors = checked_matrix([json.loads(row[field]) for row in rows])
    q = checked_matrix([query])
    if vectors.shape[1] != q.shape[1]:
        raise ValueError("Embedding model changed; reindex the document")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    scores, positions = index.search(q, min(limit, len(rows)))
    return [
        (rows[int(i)], float(score))
        for i, score in zip(positions[0], scores[0], strict=True)
        if i >= 0
    ]


def rrf(*rankings: list[str]) -> list[tuple[str, float]]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, key in enumerate(dict.fromkeys(ranking), 1):
            scores[key] = scores.get(key, 0) + 1 / (60 + position)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
