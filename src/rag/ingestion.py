"""Normalize source records and incrementally upsert them into Qdrant."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any
from uuid import UUID, uuid5

import pandas as pd
from langchain_core.documents import Document
from qdrant_client import QdrantClient, models

from src.rag.config import settings
from src.rag.enrichment import MetadataProvider
from src.rag.qdrant_compat import build_qdrant_client
from src.rag.schemas import StartupRecord


POINT_NAMESPACE = UUID("f2a67e86-388d-4d0f-a60b-7832808fd5fa")
STANDARD_COLUMNS = {
    "name",
    "sector",
    "years of operation",
    "what they did",
    "how much they raised",
    "cash burned",
    "why they failed",
    "takeaway",
    "learnings",
}
PAYLOAD_INDEXES = {
    "sector": models.PayloadSchemaType.KEYWORD,
    "failure_reasons": models.PayloadSchemaType.KEYWORD,
    "funding_usd": models.PayloadSchemaType.FLOAT,
    "end_year": models.PayloadSchemaType.INTEGER,
    "is_thin_record": models.PayloadSchemaType.BOOL,
    "content_hash": models.PayloadSchemaType.KEYWORD,
}


def _clean(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    cleaned = str(value).strip()
    return "" if cleaned.lower() in {"", "nan", "none", "null", "n/a", "na"} else cleaned


def _normalized_columns(row: pd.Series) -> dict[str, Any]:
    return {
        str(column).replace("\ufeff", "").strip().lower(): value
        for column, value in row.items()
    }


def _value(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = _clean(row.get(key.lower()))
        if value:
            return value
    return ""


def parse_funding_usd(value: str) -> float | None:
    """Convert common raised amounts (for example, $655M) to a USD number."""
    text = _clean(value).replace(",", "")
    if not text:
        return None
    match = re.search(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*([KMB])?", text, re.IGNORECASE)
    if not match:
        return None
    amount = float(match.group(1))
    suffix = (match.group(2) or "").upper()
    multiplier = {"": 1.0, "K": 1_000.0, "M": 1_000_000.0, "B": 1_000_000_000.0}[suffix]
    result = amount * multiplier
    return result if math.isfinite(result) else None


def parse_years_of_operation(value: str) -> tuple[int | None, int | None, float | None]:
    """Extract start, end, and lifespan from ranges or duration-plus-range text."""
    text = _clean(value)
    if not text:
        return None, None, None

    years = [int(year) for year in re.findall(r"\b(?:19|20)\d{2}\b", text)]
    start_year = years[0] if years else None
    end_year = years[1] if len(years) > 1 else None

    duration_match = re.match(r"\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)?\s*(?:\(|$)", text, re.IGNORECASE)
    if duration_match and ("(" in text or "year" in text.lower() or "yr" in text.lower()):
        lifespan = float(duration_match.group(1))
    elif start_year is not None and end_year is not None:
        lifespan = float(max(0, end_year - start_year))
    else:
        lifespan = None

    return start_year, end_year, lifespan


def _failure_reasons(row: dict[str, Any]) -> list[str]:
    reasons = []
    for column, value in row.items():
        if column in STANDARD_COLUMNS:
            continue
        normalized = _clean(value).lower()
        if normalized in {"1", "1.0", "true", "yes", "y"}:
            reasons.append(column.strip().replace("_", " ").title())
    return sorted(set(reasons))


def _serialize_record(record: StartupRecord) -> str:
    pieces = [f"{record.name} was a startup in the {record.sector} sector." if record.sector else f"{record.name} was a startup company."]
    if record.years_of_operation:
        pieces.append(f"Years of operation: {record.years_of_operation}.")
    if record.what_they_did:
        pieces.append(f"What they did: {record.what_they_did}.")
    if record.how_much_raised_raw:
        pieces.append(f"Funding raised: {record.how_much_raised_raw}.")
    if record.why_they_failed:
        pieces.append(f"Why they failed: {record.why_they_failed}.")
    if record.takeaway:
        pieces.append(f"Takeaway: {record.takeaway}.")
    if record.failure_reasons:
        pieces.append(f"Failure categories: {', '.join(record.failure_reasons)}.")
    return " ".join(pieces)


def _record_from_row(
    raw_row: dict[str, Any],
    source_file: str,
    metadata_provider: MetadataProvider,
) -> StartupRecord | None:
    name = _value(raw_row, "name")
    if not name:
        return None

    metadata = {
        "name": name,
        "sector": _value(raw_row, "sector"),
        "years_of_operation": _value(raw_row, "years of operation"),
        "what_they_did": _value(raw_row, "what they did"),
        "cash_burned": _value(raw_row, "how much they raised", "cash burned"),
        "failure_analysis": _value(raw_row, "why they failed"),
        "learnings": _value(raw_row, "takeaway", "learnings"),
        "source": source_file,
    }
    metadata = metadata_provider.enrich_record(name, metadata)

    years_text = _clean(metadata.get("years_of_operation"))
    start_year, end_year, lifespan_years = parse_years_of_operation(years_text)
    raised_raw = _clean(metadata.get("cash_burned"))
    what_they_did = _clean(metadata.get("what_they_did"))
    why_they_failed = _clean(metadata.get("failure_analysis"))
    takeaway = _clean(metadata.get("learnings"))

    record_data = {
        "name": _clean(metadata.get("name")) or name,
        "sector": _clean(metadata.get("sector")),
        "years_of_operation": years_text,
        "start_year": start_year,
        "end_year": end_year,
        "lifespan_years": lifespan_years,
        "what_they_did": what_they_did,
        "how_much_raised_raw": raised_raw,
        "funding_usd": parse_funding_usd(raised_raw),
        "why_they_failed": why_they_failed,
        "takeaway": takeaway,
        "failure_reasons": _failure_reasons(raw_row),
        "source_file": source_file,
        "is_thin_record": not what_they_did or not why_they_failed,
    }
    record_data["serialized_text"] = _serialize_record(StartupRecord(**record_data))
    canonical = json.dumps(record_data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    record_data["content_hash"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    record_data["point_id"] = str(uuid5(POINT_NAMESPACE, record_data["name"].strip().casefold()))
    return StartupRecord(**record_data)


def _load_startup_records_uncached() -> list[StartupRecord]:
    """Load sector CSVs first, then fill gaps from the generic CSV and JSON KB."""
    csv_dir = Path(settings.CSV_DIR)
    if not csv_dir.is_dir():
        raise FileNotFoundError(f"CSV directory not found: {csv_dir}")

    general_name = "Startup Failures.csv"
    sector_files = sorted(
        path for path in csv_dir.glob("*.csv") if path.name.casefold() != general_name.casefold()
    )
    if len(sector_files) != 6:
        print(f"Warning: expected 6 sector CSVs, found {len(sector_files)} in {csv_dir}")

    provider = MetadataProvider()
    by_name: dict[str, StartupRecord] = {}

    def add_file(path: Path, only_missing: bool = False) -> None:
        frame = pd.read_csv(path, dtype=object, keep_default_na=False)
        for _, row in frame.iterrows():
            raw = _normalized_columns(row)
            name = _value(raw, "name")
            if not name:
                continue
            key = name.casefold()
            if only_missing and key in by_name:
                continue
            record = _record_from_row(raw, path.name, provider)
            if record is not None:
                by_name.setdefault(key, record)

    for path in sector_files:
        add_file(path)

    general_path = csv_dir / general_name
    if general_path.is_file():
        add_file(general_path, only_missing=True)

    # Retain prior behavior: knowledge-base entries with no CSV record also
    # become searchable records; CSV rows retain precedence when names overlap.
    for kb_record in provider.get_all_kb_startups():
        name = _clean(kb_record.get("name"))
        if not name or name.casefold() in by_name:
            continue
        raw = {
            "name": name,
            "sector": kb_record.get("sector", ""),
            "years of operation": kb_record.get("years_of_operation", ""),
            "what they did": kb_record.get("what_they_did", ""),
            "cash burned": kb_record.get("cash_burned", ""),
            "why they failed": kb_record.get("failure_analysis", ""),
            "takeaway": kb_record.get("learnings", ""),
        }
        record = _record_from_row(raw, "startup_knowledge_base.json", provider)
        if record is not None:
            by_name[name.casefold()] = record

    return list(by_name.values())


@lru_cache(maxsize=1)
def load_and_normalize_records() -> tuple[StartupRecord, ...]:
    """Return the normalized source records, cached for this process lifetime."""
    return tuple(_load_startup_records_uncached())


def load_startup_records() -> list[StartupRecord]:
    """Backward-compatible list wrapper around the cached normalized records."""
    return list(load_and_normalize_records())


def load_documents_from_csvs() -> list[Document]:
    """Compatibility adapter for the existing in-memory BM25 retriever."""
    documents = []
    for record in load_startup_records():
        payload = _record_payload(record)
        documents.append(Document(page_content=record.serialized_text, metadata=payload))
    return documents


def _record_payload(record: StartupRecord) -> dict[str, Any]:
    payload = record.model_dump(exclude={"point_id", "serialized_text"})
    # Keep the metadata keys read by the current retriever and dashboard API.
    payload.update(
        {
            "source": record.source_file,
            "what_they_did": record.what_they_did,
            "cash_burned": record.how_much_raised_raw,
            "failure_analysis": record.why_they_failed,
            "learnings": record.takeaway,
        }
    )
    # Keep QdrantVectorStore's content/metadata payload conventions alongside
    # root-level fields used by Qdrant payload indexes and filters.
    payload["metadata"] = payload.copy()
    payload["page_content"] = record.serialized_text
    return payload


def _build_qdrant_client() -> QdrantClient:
    return build_qdrant_client(settings.QDRANT_PATH, settings.QDRANT_URL)


def _ensure_collection(client: QdrantClient) -> None:
    existing = {collection.name for collection in client.get_collections().collections}
    if settings.COLLECTION_NAME not in existing:
        client.create_collection(
            collection_name=settings.COLLECTION_NAME,
            vectors_config={
                "dense": models.VectorParams(size=768, distance=models.Distance.COSINE),
            },
            sparse_vectors_config={
                "sparse": models.SparseVectorParams(modifier=models.Modifier.IDF),
            },
        )

    for field_name, schema in PAYLOAD_INDEXES.items():
        client.create_payload_index(
            collection_name=settings.COLLECTION_NAME,
            field_name=field_name,
            field_schema=schema,
        )


def _existing_content_hashes(client: QdrantClient) -> dict[str, str]:
    existing: dict[str, str] = {}
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=settings.COLLECTION_NAME,
            offset=offset,
            limit=1000,
            with_payload=["content_hash"],
            with_vectors=False,
        )
        for point in points:
            existing[str(point.id)] = str((point.payload or {}).get("content_hash", ""))
        if offset is None:
            break
    return existing


def ingest_data() -> dict[str, int]:
    records = load_startup_records()
    client = _build_qdrant_client()
    try:
        _ensure_collection(client)
        existing_hashes = _existing_content_hashes(client)
        changed = [
            record
            for record in records
            if existing_hashes.get(record.point_id) != record.content_hash
        ]
        skipped = len(records) - len(changed)

        if changed:
            # Load ONNX/FastEmbed only when points actually need indexing.
            # A no-op incremental run must not depend on the embedding runtime.
            from src.rag.embeddings import get_embeddings

            embedder = get_embeddings()
            texts = [record.serialized_text for record in changed]
            dense_vectors = embedder.embed_documents(texts)
            sparse_vectors = embedder.embed_sparse_documents(texts)
            points = [
                models.PointStruct(
                    id=record.point_id,
                    vector={"dense": dense, "sparse": sparse},
                    payload=_record_payload(record),
                )
                for record, dense, sparse in zip(changed, dense_vectors, sparse_vectors)
            ]
            client.upsert(collection_name=settings.COLLECTION_NAME, points=points, wait=True)

        stats = {
            "total_records": len(records),
            "skipped_unchanged": skipped,
            "upserted": len(changed),
            "thin_records": sum(record.is_thin_record for record in records),
        }
        print(
            "Ingestion complete: "
            f"total records={stats['total_records']}, "
            f"skipped unchanged={stats['skipped_unchanged']}, "
            f"upserted={stats['upserted']}, "
            f"thin records={stats['thin_records']}"
        )
        return stats
    finally:
        client.close()


if __name__ == "__main__":
    ingest_data()
