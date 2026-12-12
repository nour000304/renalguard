"""A small BM25-style retriever over the curated guideline corpus.

Kept dependency-free so evidence retrieval works fully offline. This mirrors the
role that a pgvector/embeddings store would play in a production deployment.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache

from .corpus import all_documents

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is",
    "are", "be", "as", "at", "by", "it", "this", "that", "from", "may", "can",
    "should", "not", "no", "than", "more", "less", "or", "its", "their",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOP and len(t) > 1]


class BM25Retriever:
    def __init__(self, documents: list[dict], k1: float = 1.5, b: float = 0.75) -> None:
        self.docs = documents
        self.k1 = k1
        self.b = b
        self.doc_tokens = [_tokenize(d["title"] + " " + " ".join(d.get("tags", [])) + " " + d["text"]) for d in documents]
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_len) / len(self.doc_len)) if self.doc_len else 0.0
        self.tf = [Counter(tokens) for tokens in self.doc_tokens]
        df: Counter[str] = Counter()
        for tokens in self.doc_tokens:
            for term in set(tokens):
                df[term] += 1
        n = len(documents)
        self.idf = {
            term: math.log((n - freq + 0.5) / (freq + 0.5) + 1.0)
            for term, freq in df.items()
        }

    def search(self, query: str, top_k: int = 4, tags: list[str] | None = None) -> list[dict]:
        q_terms = _tokenize(query)
        if tags:
            q_terms += [t.lower() for t in tags]
        if not q_terms:
            return []
        scored: list[tuple[float, int]] = []
        for idx, tf in enumerate(self.tf):
            dl = self.doc_len[idx] or 1
            score = 0.0
            for term in q_terms:
                if term not in tf:
                    continue
                idf = self.idf.get(term, 0.0)
                freq = tf[term]
                denom = freq + self.k1 * (1 - self.b + self.b * dl / self.avgdl)
                score += idf * (freq * (self.k1 + 1)) / denom
            if score > 0:
                scored.append((score, idx))
        scored.sort(reverse=True)
        results = []
        for score, idx in scored[:top_k]:
            doc = dict(self.docs[idx])
            doc["score"] = round(score, 3)
            results.append(doc)
        return results


@lru_cache
def get_retriever() -> BM25Retriever:
    return BM25Retriever(all_documents())
