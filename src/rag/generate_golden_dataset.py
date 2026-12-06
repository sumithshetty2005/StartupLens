"""Generate a deterministically labeled 180-query StartupLens golden dataset.

Pitch wording is generated with Groq when credentials are configured. Record
selection, SQL labels, analytical answers, and web-fallback labels are stable.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

from src.rag.config import settings
from src.rag.groq import ainvoke_groq_with_rotation
from src.rag.ingestion import load_and_normalize_records

OUTPUT_PATH = ROOT / "data" / "golden_eval_dataset.json"
PITCH_COUNT = 120
SQL_COUNT = 30
WEB_COUNT = 30
MAX_CONCURRENT_GROQ_CALLS = 3
MIN_GROQ_REQUEST_INTERVAL_SECONDS = float(os.getenv("GOLDEN_GROQ_MIN_INTERVAL", "4.5"))
logger = logging.getLogger(__name__)
_RATE_LOCK = asyncio.Lock()
_LAST_GROQ_REQUEST = 0.0


def _balanced_records(records: list[Any], limit: int) -> list[Any]:
    """Round-robin across sorted sectors so common sectors cannot dominate."""
    buckets: dict[str, deque] = defaultdict(deque)
    for record in sorted(records, key=lambda row: (row.sector.casefold(), row.name.casefold())):
        buckets[record.sector or "Uncategorized"].append(record)
    chosen = []
    sectors = sorted(buckets)
    while len(chosen) < min(limit, len(records)):
        progressed = False
        for sector in sectors:
            if buckets[sector] and len(chosen) < limit:
                chosen.append(buckets[sector].popleft())
                progressed = True
        if not progressed:
            break
    return chosen


def _safe_source_text(record: Any) -> str:
    text = re.sub(re.escape(record.name), "the company", record.what_they_did, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def _reveals_company_name(text: str, name: str) -> bool:
    # Match a name as a phrase/token sequence, avoiding false positives where
    # short names such as "Din" occur inside ordinary words like "building".
    return bool(name and re.search(rf"(?<!\w){re.escape(name.strip())}(?!\w)", text, flags=re.IGNORECASE))


def _fallback_pitch(record: Any, metaphorical: bool) -> str:
    product = _safe_source_text(record).rstrip(" .") or "a product serving customers in this market"
    if metaphorical:
        return f"I want to build an on-demand, marketplace-style version of {product} for the {record.sector} sector."
    return f"I want to build a new {record.sector} startup that offers {product}, with a scalable customer acquisition model."


async def _generate_pitch(
    record: Any,
    index: int,
    semaphore: asyncio.Semaphore,
    groq_keys: list[str],
    prior_groq_pitch: str | None = None,
) -> dict[str, Any]:
    metaphorical = index % 4 == 3  # Stable 30/120 metaphorical subset.
    source_text = _safe_source_text(record)
    prompt = f"""Write one realistic first-person founder startup pitch in 1-2 sentences.
Use the product description and sector below as the only factual inputs. Do not reveal,
repeat, hint at, or include the historical company's name. Do not mention a failure or
that this is based on a historical company. Make the pitch sound like a new startup idea.
{"Use a familiar marketplace/platform analogy without naming any existing company." if metaphorical else "Use direct, plain founder language."}
Return only the pitch text.

Sector: {record.sector}
Product description: {source_text}
"""
    pitch = prior_groq_pitch or ""
    generated_by_groq = bool(prior_groq_pitch)
    if groq_keys:
        async with semaphore:
            if not prior_groq_pitch:
                try:
                    from langchain_groq import ChatGroq

                    model_name = os.getenv("GOLDEN_GROQ_MODEL", "openai/gpt-oss-120b")
                    response = await ainvoke_groq_with_rotation(
                        lambda current_key: ChatGroq(
                            model=model_name,
                            temperature=0.2,
                            groq_api_key=current_key,
                            timeout=30,
                            max_retries=0,
                        ),
                        prompt,
                        api_keys=groq_keys,
                        before_attempt=_wait_for_groq_slot,
                    )
                    pitch = str(response.content).strip().strip('"')
                    generated_by_groq = bool(pitch)
                except Exception as error:
                    logger.warning("Groq pitch generation failed for %s: %s", record.name, error)
    if not pitch or _reveals_company_name(pitch, record.name):
        pitch = _fallback_pitch(record, metaphorical)
        generated_by_groq = False
    return {
        "id": f"PITCH-{index + 1:03d}",
        "category": "metaphorical_pitch" if metaphorical else "sector_pitch",
        "query": pitch,
        "expected_route": "hybrid_rag",
        "expected_names": [record.name],
        "expected_sector": record.sector,
        "expected_failure_reasons": list(record.failure_reasons),
        "ground_truth_context": record.serialized_text,
        "generation_method": "groq" if generated_by_groq else "template_fallback",
        "deterministic_record_id": record.point_id or record.content_hash,
    }


def _analytical_queries(records: list[Any]) -> list[dict[str, Any]]:
    frame = pd.DataFrame([
        {
            "name": row.name,
            "sector": row.sector,
            "funding_usd": row.funding_usd,
            "failure_reasons": row.failure_reasons,
        }
        for row in records
    ])
    results = []
    sectors = sorted(sector for sector in frame["sector"].dropna().unique() if str(sector).strip())
    count_prompts = (
        "How many non-thin startup failure records are in the {sector} sector?",
        "How many normalized non-thin companies belong to {sector}?",
        "How many startup failures are recorded for industry sector {sector}?",
        "How many historical startup records in {sector} are included in this corpus?",
        "How many businesses classified under {sector} appear in the non-thin dataset?",
        "How many {sector} startup post-mortems exist in the normalized records?",
        "How many failed companies are categorized as {sector}?",
        "How many unique {sector} startups appear in the failure dataset?",
        "How many dataset records have sector value {sector}?",
        "How many non-thin records belong to industry {sector}?",
    )
    for index in range(10):
        sector = sectors[index % len(sectors)]
        count = int((frame["sector"] == sector).sum())
        results.append({
            "id": f"SQL-COUNT-SECTOR-{index + 1:02d}",
            "category": "sql_analytics",
            "query": count_prompts[index].format(sector=sector),
            "expected_route": "sql_analytics",
            "expected_names": [],
            "expected_numeric_answer": count,
            "answer_type": "count_by_sector",
            "answer_dimensions": {"sector": sector},
            "ground_truth_context": f"sector={sector}; count={count}",
        })

    reasons = sorted({reason for row in records for reason in row.failure_reasons})
    for index in range(10):
        reason = reasons[index % len(reasons)] if reasons else "Unspecified"
        count = sum(reason in row.failure_reasons for row in records)
        results.append({
            "id": f"SQL-COUNT-REASON-{index + 1:02d}",
            "category": "sql_analytics",
            "query": f"How many non-thin startup failures were tagged with {reason}?",
            "expected_route": "sql_analytics",
            "expected_names": [],
            "expected_numeric_answer": int(count),
            "answer_type": "count_by_failure_reason",
            "answer_dimensions": {"failure_reason": reason},
            "ground_truth_context": f"failure_reason={reason}; count={count}",
        })

    fundable = frame.dropna(subset=["funding_usd"])
    funded_sectors = sorted(sector for sector in fundable["sector"].dropna().unique() if str(sector).strip())
    average_prompts = (
        "What is the average reported funding for non-thin startups in the {sector} sector?",
        "What is the mean funding raised by startups in {sector}?",
        "Calculate the average funding amount for failed companies classified as {sector}.",
        "For {sector}, what is the average funding_usd across records with reported funding?",
        "What average startup funding is reported in the {sector} industry?",
        "Compute mean raised funding for non-thin {sector} startup records.",
        "What is the average funding among normalized {sector} failure records?",
        "Give the mean funding_usd value for funded startups in {sector}.",
        "How much funding did a typical failed startup in {sector} raise on average?",
        "Report the average reported capital raised by {sector} startups.",
    )
    for index in range(10):
        sector = funded_sectors[index % len(funded_sectors)] if funded_sectors else "Uncategorized"
        values = fundable.loc[fundable["sector"] == sector, "funding_usd"]
        average = round(float(values.mean()), 2) if not values.empty else 0.0
        results.append({
            "id": f"SQL-AVG-FUNDING-{index + 1:02d}",
            "category": "sql_analytics",
            "query": average_prompts[index].format(sector=sector),
            "expected_route": "sql_analytics",
            "expected_names": [],
            "expected_numeric_answer": average,
            "answer_type": "average_funding_by_sector",
            "answer_dimensions": {"sector": sector},
            "ground_truth_context": f"sector={sector}; average_funding_usd={average}",
        })
    return results


def _web_queries() -> list[dict[str, Any]]:
    topics = [
        "a 2025 startup building autonomous AI agents for clinical trial recruitment",
        "a newly launched 2026 company developing commercial fusion power for data centers",
        "a 2025 generative video startup that closed after failing to monetize creators",
        "a 2026 AI chip startup founded this year and its latest funding round",
        "a 2025 startup deploying humanoid robots in grocery warehouses",
        "a new 2026 company offering autonomous taxis in European cities",
        "2025 shutdowns of startups building quantum-safe cloud security",
        "the latest 2026 competitors in AI-generated drug discovery",
        "a 2025 climate startup producing sustainable aviation fuel from captured carbon",
        "a recently launched 2026 company making brain-computer interfaces for gaming",
        "2025 funding and closures among startups building space-based solar power",
        "a 2026 startup providing AI companions for elderly care",
        "the most recent 2025 commercial lunar logistics startup launches",
        "a brand-new 2026 company making fully autonomous construction equipment",
        "2025 failures of startups developing foundation models for robotics",
        "current 2026 startups building direct air capture plants with novel materials",
        "a 2025 startup launching a global network of drone delivery corridors",
        "latest 2026 funding rounds for AI-native cybersecurity companies",
        "new 2025 startups using synthetic biology to produce animal-free cocoa",
        "a 2026 startup offering personal AI tutors using real-time video avatars",
        "which 2025 companies launched commercial solid-state batteries",
        "new 2026 startups commercializing small modular nuclear reactors",
        "a 2025 company building an AI operating system for hospitals",
        "the latest 2026 startups using autonomous labs for materials science",
        "2025 startup shutdowns in the consumer spatial computing market",
        "a newly founded 2026 startup building general-purpose household robots",
        "brand-new 2025 companies building carbon-negative cement production",
        "latest 2026 startup launches for autonomous maritime shipping",
        "2025 companies developing AI-designed personalized cancer vaccines",
        "new 2026 competitors in commercial orbital debris removal",
    ]
    return [
        {
            "id": f"WEB-{index + 1:03d}",
            "category": "web_fallback",
            "query": f"Find recent information about {topic}.",
            "expected_route": "web_fallback",
            "expect_web_fallback": True,
            "expected_names": [],
            "ground_truth_context": "Out-of-domain or post-cutoff frontier startup query; current web sources are required.",
        }
        for index, topic in enumerate(topics)
    ]


def _groq_keys() -> list[str]:
    load_dotenv(ROOT / ".env")
    keys = list(settings.GROQ_API_KEYS_LIST)
    if not keys:
        logger.warning("No Groq credentials found; pitch generator will use deterministic templates")
    return keys


async def generate_dataset(limit: int | None = None) -> list[dict[str, Any]]:
    records = [row for row in load_and_normalize_records() if not row.is_thin_record and row.name and row.sector and row.what_they_did]
    if len(records) < PITCH_COUNT and (limit is None or limit > len(records)):
        raise ValueError(f"Need 120 non-thin records with sector and what_they_did; found {len(records)}")
    pitch_count = min(PITCH_COUNT, max(0, limit)) if limit is not None else PITCH_COUNT
    selected = _balanced_records(records, pitch_count)
    groq_keys = _groq_keys()
    prior_groq: dict[str, str] = {}
    if OUTPUT_PATH.exists():
        try:
            prior_rows = json.loads(OUTPUT_PATH.read_text(encoding="utf-8"))
            prior_groq = {
                row.get("deterministic_record_id", ""): row["query"]
                for row in prior_rows
                if row.get("generation_method") == "groq" and row.get("deterministic_record_id")
            }
        except (json.JSONDecodeError, OSError):
            logger.warning("Could not reuse previous golden dataset rows")
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_GROQ_CALLS)
    pitches = await asyncio.gather(*(
        _generate_pitch(record, index, semaphore, groq_keys, prior_groq.get(record.point_id or record.content_hash))
        for index, record in enumerate(selected)
    ))

    deterministic = _analytical_queries(records) + _web_queries()
    remaining = max(0, limit - len(pitches)) if limit is not None else SQL_COUNT + WEB_COUNT
    dataset = pitches + deterministic[:remaining]
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    return dataset


async def _wait_for_groq_slot() -> None:
    """Space starts to remain under typical free-tier token-per-minute limits."""
    global _LAST_GROQ_REQUEST
    async with _RATE_LOCK:
        now = asyncio.get_running_loop().time()
        wait = MIN_GROQ_REQUEST_INTERVAL_SECONDS - (now - _LAST_GROQ_REQUEST)
        if wait > 0:
            await asyncio.sleep(wait)
        _LAST_GROQ_REQUEST = asyncio.get_running_loop().time()


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the StartupLens golden RAG evaluation dataset")
    parser.add_argument("--limit", type=int, default=None, help="Maximum total examples to generate (default: 180)")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 0:
        parser.error("--limit must be non-negative")
    logging.basicConfig(level=logging.INFO)
    dataset = asyncio.run(generate_dataset(args.limit))
    counts = pd.Series([item["category"] for item in dataset]).value_counts().to_dict()
    print(f"Saved {len(dataset)} golden examples to {OUTPUT_PATH}")
    print(f"Category counts: {json.dumps(counts, sort_keys=True)}")


if __name__ == "__main__":
    main()
