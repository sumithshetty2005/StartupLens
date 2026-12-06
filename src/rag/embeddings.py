"""Thread-safe FastEmbed adapters for Qdrant dense and sparse vectors."""

from __future__ import annotations

from threading import RLock
from typing import Iterable

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import models

from src.rag.config import DENSE_MODEL_NAME, SPARSE_MODEL_NAME


_model_lock = RLock()
_dense_encode_lock = RLock()
_sparse_encode_lock = RLock()
_dense_model: TextEmbedding | None = None
_sparse_model: SparseTextEmbedding | None = None


def _get_dense_model() -> TextEmbedding:
    global _dense_model
    if _dense_model is None:
        with _model_lock:
            if _dense_model is None:
                _dense_model = TextEmbedding(model_name=DENSE_MODEL_NAME)
    return _dense_model


def _get_sparse_model() -> SparseTextEmbedding:
    global _sparse_model
    if _sparse_model is None:
        with _model_lock:
            if _sparse_model is None:
                _sparse_model = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)
    return _sparse_model


def get_dense_embedding(text: str) -> list[float]:
    """Encode one string as a Qdrant-ready dense vector."""
    with _dense_encode_lock:
        return [float(value) for value in next(_get_dense_model().embed([text]))]


def get_sparse_embedding(text: str) -> models.SparseVector:
    """Encode one string as a Qdrant-ready BM25 SparseVector."""
    with _sparse_encode_lock:
        embedding = next(_get_sparse_model().embed([text]))
    return models.SparseVector(
        indices=[int(index) for index in embedding.indices],
        values=[float(value) for value in embedding.values],
    )


class FastEmbedDenseAdapter:
    """LangChain-compatible dense embedding adapter retained for old call sites."""

    def embed_query(self, text: str) -> list[float]:
        return get_dense_embedding(text)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        with _dense_encode_lock:
            model = _get_dense_model()
            return [
                [float(value) for value in vector]
                for vector in model.embed(texts)
            ]

    def embed_sparse_query(self, text: str) -> models.SparseVector:
        return get_sparse_embedding(text)

    def embed_sparse_documents(self, texts: Iterable[str]) -> list[models.SparseVector]:
        with _sparse_encode_lock:
            model = _get_sparse_model()
            return [
                models.SparseVector(
                    indices=[int(index) for index in vector.indices],
                    values=[float(value) for value in vector.values],
                )
                for vector in model.embed(list(texts))
            ]


_embedding_adapter = FastEmbedDenseAdapter()


def get_embeddings() -> FastEmbedDenseAdapter:
    """Return the shared FastEmbed adapter expected by existing LangChain callers."""
    return _embedding_adapter
