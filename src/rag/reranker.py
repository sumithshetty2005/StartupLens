"""Cross-encoder reranking and context ordering helpers."""

from __future__ import annotations

import math
import os
from collections.abc import Sequence

from sentence_transformers import CrossEncoder

from src.rag.config import FINAL_TOP_K, RERANKER_MODEL_NAME


def lost_in_the_middle_reorder(docs: list) -> list:
    """Reorder context as [d1, d3, d5, d4, d2] to favor the edges."""
    # Alternating from the beginning and end yields the requested order for five
    # documents and preserves the same edge-first pattern for other lengths.
    indexes = list(range(0, len(docs), 2)) + list(range(1, len(docs), 2))[::-1]
    return [docs[index] for index in indexes]


class CrossEncoderReranker:
    def __init__(self, model: CrossEncoder | None = None):
        self.model = model or self._load_model()
        self.last_top3_confidence = 0.0

    @staticmethod
    def _load_model() -> CrossEncoder:
        # Reuse a valid local snapshot when available, otherwise let the library
        # resolve the configured model identifier.
        cache_root = os.path.expanduser(
            "~/.cache/huggingface/hub/models--cross-encoder--ms-marco-MiniLM-L-6-v2/snapshots/*"
        )
        import glob

        snapshots = [
            path
            for path in glob.glob(cache_root)
            if os.path.exists(os.path.join(path, "model.safetensors"))
            or os.path.exists(os.path.join(path, "pytorch_model.bin"))
        ]
        if snapshots:
            try:
                return CrossEncoder(snapshots[0])
            except Exception:
                pass
        return CrossEncoder(RERANKER_MODEL_NAME)

    @staticmethod
    def _sigmoid(value: float) -> float:
        # Numerically stable sigmoid for very large positive/negative logits.
        if value >= 0:
            return 1.0 / (1.0 + math.exp(-value))
        exp_value = math.exp(value)
        return exp_value / (1.0 + exp_value)

    @staticmethod
    def _top3_confidence(ranked_docs: Sequence[tuple[float, object]]) -> float:
        scores = [score for score, _ in ranked_docs[:3]]
        weights = (0.5, 0.3, 0.2)
        return sum(weight * score for weight, score in zip(weights, scores))

    def rerank(self, query: str, documents: list, top_k: int | None = None) -> list:
        """Score every candidate, sort by sigmoid score, and return up to five."""
        if not documents:
            self.last_top3_confidence = 0.0
            return []

        pairs = [[query, doc.page_content] for doc in documents]
        scores = self.model.predict(pairs)
        ranked_docs = [
            (self._sigmoid(float(score)), doc)
            for doc, score in zip(documents, scores)
        ]
        ranked_docs.sort(key=lambda item: item[0], reverse=True)

        self.last_top3_confidence = self._top3_confidence(ranked_docs)
        limit = FINAL_TOP_K if top_k is None else min(max(top_k, 0), FINAL_TOP_K)
        return ranked_docs[:limit]

    @property
    def confidence_score(self) -> float:
        """Weighted confidence for the best three candidates from last rerank."""
        return self.last_top3_confidence

    @staticmethod
    def lost_in_the_middle_reorder(docs: list) -> list:
        return lost_in_the_middle_reorder(docs)
