"""Local Qdrant client construction with cross-version metadata repair."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from pydantic import ValidationError
from qdrant_client import QdrantClient

logger = logging.getLogger(__name__)


def _strip_null_collection_metadata(meta_path: Path) -> bool:
    """Remove legacy `metadata: null` collection fields without touching data."""
    if not meta_path.is_file():
        return False
    try:
        document = json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False

    changed = False
    collections = document.get("collections") if isinstance(document, dict) else None
    if isinstance(collections, dict):
        for config in collections.values():
            if isinstance(config, dict) and config.get("metadata", object()) is None:
                config.pop("metadata", None)
                changed = True
    if not changed:
        return False

    temp_path = meta_path.with_suffix(meta_path.suffix + ".tmp")
    try:
        temp_path.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(temp_path, meta_path)
    except OSError:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    logger.info("Removed incompatible null collection metadata from local Qdrant meta.json")
    return True


def build_qdrant_client(path: str, url: str | None = None) -> QdrantClient:
    """Create a remote or local client; repair only legacy null metadata on validation failure."""
    if url:
        return QdrantClient(url=url)

    local_path = Path(path)
    local_path.mkdir(parents=True, exist_ok=True)
    # Some client versions load local metadata lazily and never surface the
    # validation error until collection access; normalize the known legacy null
    # field before construction so both eager and lazy versions are covered.
    _strip_null_collection_metadata(local_path / "meta.json")
    try:
        return QdrantClient(path=str(local_path))
    except ValidationError:
        if not _strip_null_collection_metadata(local_path / "meta.json"):
            raise
        return QdrantClient(path=str(local_path))
