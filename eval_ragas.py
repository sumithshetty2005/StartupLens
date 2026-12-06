"""Twenty-case IR, routing, citation, and LLM-judge evaluation for StartupLens."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parent
BENCHMARK_PATH = ROOT / "data" / "eval_benchmark.json"
RESULTS_PATH = ROOT / "ragas_eval_results.json"
GOLDEN_PATH = ROOT / "data" / "golden_eval_dataset.json"
load_dotenv(ROOT / ".env")

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")


def load_benchmark() -> list[dict[str, Any]]:
    with BENCHMARK_PATH.open(encoding="utf-8") as benchmark_file:
        cases = json.load(benchmark_file)
    if len(cases) != 20:
        raise ValueError(f"Expected 20 benchmark cases in {BENCHMARK_PATH}, found {len(cases)}")
    return cases


BENCHMARK_CASES = load_benchmark()


def _json_from_text(text: str) -> dict:
    text = (text or "").strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        result = json.loads(text[start:end + 1])
        return result if isinstance(result, dict) else {}
    except json.JSONDecodeError:
        return {}


class EvaluationJudge:
    """Single-call LLM judge with Groq primary and Gemini fallback."""

    def __init__(self) -> None:
        from src.rag.config import settings

        self.groq_keys = list(settings.GROQ_API_KEYS_LIST)
        self.groq_key = settings.GROQ_API_KEY or (self.groq_keys[0] if self.groq_keys else "")
        google_keys = os.getenv("GOOGLE_API_KEYS", "")
        self.gemini_key = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "") or next(
            (key.strip() for key in google_keys.split(",") if key.strip()), ""
        )
        self.gemini_client = None
        self.provider_used = "deterministic_fallback"
        if self.gemini_key:
            try:
                from google import genai

                self.gemini_client = genai.Client(api_key=self.gemini_key)
            except Exception:
                self.gemini_client = None

    def score(self, query: str, answer: str, contexts: list[dict]) -> dict[str, float]:
        context_text = "\n\n".join(
            f"[{item.get('name', 'context')}] {item.get('sector', '')}. "
            f"{item.get('product_type', item.get('what_they_did', ''))}. "
            f"{item.get('failure_analysis', item.get('why_they_failed', ''))}. "
            f"{item.get('learnings', item.get('takeaway', ''))}"
            for item in contexts
        ) or "No retrieved startup context was available."
        prompt = f"""Evaluate this RAG response. Return exactly one JSON object with numeric scores
from 0.0 to 1.0 for faithfulness, context_relevance, and answer_relevance.
Faithfulness: factual claims in the answer supported by supplied context (for SQL aggregate answers,
the supplied answer itself may contain the computed aggregate and judge whether it is supported by its data).
Context relevance: how relevant the retrieved context is to the user query.
Answer relevance: how directly and completely the answer addresses the user query.
Do not explain the scores; return JSON only.

USER QUERY: {query}
RETRIEVED CONTEXT: {context_text}
ANSWER: {answer}
"""

        if self.groq_keys:
            try:
                from langchain_groq import ChatGroq
                from src.rag.groq import invoke_groq_with_rotation

                response = invoke_groq_with_rotation(
                    lambda current_key: ChatGroq(
                        model="llama-3.3-70b-versatile",
                        temperature=0.0,
                        groq_api_key=current_key,
                        max_retries=0,
                    ),
                    prompt,
                    api_keys=self.groq_keys,
                )
                parsed = _json_from_text(str(response.content))
                if parsed:
                    self.provider_used = "groq"
                    return self._clamp_scores(parsed)
            except Exception:
                pass
        if self.gemini_client:
            try:
                response = self.gemini_client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                )
                parsed = _json_from_text(response.text or "")
                if parsed:
                    self.provider_used = "gemini"
                    return self._clamp_scores(parsed)
            except Exception:
                pass
        self.provider_used = "deterministic_fallback"
        return deterministic_judge_scores(query, answer, contexts)

    @staticmethod
    def _clamp_scores(scores: dict) -> dict[str, float]:
        output = {}
        for key in ("faithfulness", "context_relevance", "answer_relevance"):
            try:
                output[key] = round(max(0.0, min(1.0, float(scores[key]))), 3)
            except (KeyError, TypeError, ValueError):
                output[key] = 0.0
        return output


def _tokens(text: str) -> set[str]:
    return {token.casefold() for token in re.findall(r"[A-Za-z0-9]+", text) if len(token) > 2}


def deterministic_judge_scores(query: str, answer: str, contexts: list[dict]) -> dict[str, float]:
    answer_tokens = _tokens(answer)
    query_tokens = _tokens(query)
    context_text = " ".join(json.dumps(item, ensure_ascii=False, default=str) for item in contexts)
    context_tokens = _tokens(context_text)
    faithfulness = len(answer_tokens & context_tokens) / len(answer_tokens) if answer_tokens else 0.0
    context_relevance = len(query_tokens & context_tokens) / len(query_tokens) if query_tokens else 0.0
    answer_relevance = len(query_tokens & answer_tokens) / len(query_tokens) if query_tokens else 0.0
    return {
        "faithfulness": round(faithfulness, 3),
        "context_relevance": round(context_relevance, 3),
        "answer_relevance": round(answer_relevance, 3),
    }


def _normalize_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


def compute_recall_mrr(expected_names: list[str], retrieved_names: list[str]) -> tuple[float | None, float | None]:
    if not expected_names:
        return None, None
    expected = {_normalize_name(name) for name in expected_names}
    ranks = [
        index
        for index, name in enumerate(retrieved_names[:5], start=1)
        if _normalize_name(name) in expected
    ]
    recall = len({_normalize_name(retrieved_names[index - 1]) for index in ranks}) / len(expected)
    reciprocal_rank = 1.0 / min(ranks) if ranks else 0.0
    return round(recall, 3), round(reciprocal_rank, 3)


def compute_citation_coverage(answer: str, allowed_citations: list[str]) -> float | None:
    if not allowed_citations:
        return None
    found = set(re.findall(r"\[(DOC-\d+|WEB-\d+)(?::[^\]]*)?\]", answer or ""))
    allowed = set(allowed_citations)
    return round(len(found & allowed) / len(allowed), 3)


def _answer_text(response: dict) -> str:
    return "\n".join([
        str(response.get("summary", "")),
        json.dumps(response.get("synthesis", {}), ensure_ascii=False, default=str),
    ])


def _resolve_executed_route(result: dict, run_metadata: dict) -> str | None:
    """Read route from the response first, then the evaluator's run metadata."""
    response_eval_meta = result.get("_eval_meta")
    response_metadata = result.get("metadata")
    run_eval_meta = run_metadata.get("_eval_meta")
    response_eval_meta = response_eval_meta if isinstance(response_eval_meta, dict) else {}
    response_metadata = response_metadata if isinstance(response_metadata, dict) else {}
    run_eval_meta = run_eval_meta if isinstance(run_eval_meta, dict) else {}
    return (
        result.get("route")
        or response_eval_meta.get("route")
        or response_metadata.get("route")
        or run_metadata.get("route")
        or run_eval_meta.get("route")
    )


def compute_ndcg_at_5(expected_names: list[str], retrieved_names: list[str]) -> float | None:
    if not expected_names:
        return None
    relevant = {_normalize_name(name) for name in expected_names}
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, name in enumerate(retrieved_names[:5], start=1)
        if _normalize_name(name) in relevant
    )
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(5, len(relevant)) + 1))
    return round(dcg / ideal, 3) if ideal else 0.0


def compute_analytics_accuracy(expected: float | int | None, analytics_result: dict | None) -> float | None:
    """Compare a golden numeric label against numeric values returned by SQL."""
    if expected is None:
        return None
    numeric_values = []
    for row in (analytics_result or {}).get("rows", []):
        if not isinstance(row, dict):
            continue
        for value in row.values():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                numeric_values.append(float(value))
    if not numeric_values:
        return 0.0
    expected_float = float(expected)
    return float(any(math.isclose(value, expected_float, rel_tol=1e-4, abs_tol=0.01) for value in numeric_values))


def _category_label(category: str) -> str:
    return {
        "sector_pitch": "Sector Pitches",
        "sector_specific": "Sector Pitches",
        "metaphorical_pitch": "Metaphorical Pitches",
        "sql_analytics": "SQL Analytics",
        "metadata_analytics": "SQL Analytics",
        "web_fallback": "Web Fallback",
        "recent_or_out_of_domain": "Web Fallback",
    }.get(category, category)


def _mean_metrics(results: list[dict]) -> dict[str, Any]:
    metric_names = (
        "recall_at_5", "mrr_at_5", "ndcg_at_5", "filter_accuracy", "analytics_accuracy", "route_accuracy",
        "citation_coverage", "faithfulness", "context_relevance", "answer_relevance",
    )
    output = {}
    for metric in metric_names:
        values = [row["metrics"].get(metric) for row in results if row["metrics"].get(metric) is not None]
        output[f"average_{metric}"] = round(statistics.mean(values), 3) if values else None
        output[f"evaluated_{metric}"] = len(values)
    return output


async def run_retrieval_only(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Run deterministic Qdrant + reranker retrieval without router/generator LLMs."""
    import asyncio
    from src.rag.retriever import hybrid_retrieve, rerank_and_grade
    from src.rag.schemas import QueryIntelligence

    results = []
    for index, case in enumerate(cases, start=1):
        query = case["query"]
        expected_sector = case.get("expected_sector")
        state = {
            "query": query,
            "query_intel": QueryIntelligence(
                cleaned_query=query,
                canonical_concept=query,
                industry=expected_sector or "",
                extracted_filters={"sector": expected_sector} if expected_sector else {},
                route="hybrid_rag",
            ),
            "analytics_result": None,
            "candidates": [],
            "reranked_docs": [],
            "confidence_score": 0.0,
            "confidence_tier": "LOW",
            "web_results": [],
            "final_response": {},
        }
        started = time.perf_counter()
        retrieval_update = await asyncio.to_thread(hybrid_retrieve, state)
        state.update(retrieval_update)
        rerank_update = await asyncio.to_thread(rerank_and_grade, state)
        state.update(rerank_update)

        # The node reorders documents for prompt position; restore score order
        # here so rank metrics describe relevance ranking, not context placement.
        ranked = sorted(state["reranked_docs"], key=lambda row: row.get("cross_encoder_score", 0.0), reverse=True)
        retrieved_names = [str(row.get("name", "")) for row in ranked if row.get("name")]
        expected = case.get("expected_names", [])
        recall, mrr = compute_recall_mrr(expected, retrieved_names)
        ndcg = compute_ndcg_at_5(expected, retrieved_names)
        candidates = state["candidates"]
        if expected_sector and candidates:
            matching = sum(
                str((row.get("metadata") or {}).get("sector", "")).casefold() == expected_sector.casefold()
                for row in candidates
            )
            filter_accuracy = round(matching / len(candidates), 3)
        else:
            filter_accuracy = 0.0 if expected_sector else None

        results.append({
            "id": case["id"],
            "category": _category_label(case["category"]),
            "query": query,
            "expected_names": expected,
            "expected_sector": expected_sector,
            "retrieved_names_at_5": retrieved_names[:5],
            "candidate_count": len(candidates),
            "latency_seconds": round(time.perf_counter() - started, 3),
            "metrics": {
                "recall_at_5": recall,
                "mrr_at_5": mrr,
                "ndcg_at_5": ndcg,
                "filter_accuracy": filter_accuracy,
            },
        })
        if index % 20 == 0 or index == len(cases):
            print(f"Retrieval-only: {index}/{len(cases)} pitches")
    return results


async def run_evaluation(
    mode: str = "smoke",
    retrieval_only: bool = False,
    max_samples: int | None = None,
    trace: bool = False,
    delay: float | None = None,
) -> dict:
    import asyncio

    # Avoid initializing Phoenix's exporter for offline evaluation unless the
    # caller explicitly opts into tracing with --trace.
    os.environ["ENABLE_PHOENIX_TRACING"] = "true" if trace else "false"
    os.environ.setdefault("ENABLE_PHOENIX_TRACING", "false")

    if mode == "smoke":
        cases = BENCHMARK_CASES
        benchmark_path = BENCHMARK_PATH
    else:
        if not GOLDEN_PATH.exists():
            raise FileNotFoundError(f"Golden dataset missing at {GOLDEN_PATH}; run python -m src.rag.generate_golden_dataset")
        cases = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
        benchmark_path = GOLDEN_PATH
        if len(cases) != 180:
            raise ValueError(f"Expected 180 golden examples in {GOLDEN_PATH}, found {len(cases)}")

    if retrieval_only:
        if mode != "full":
            raise ValueError("--retrieval-only is defined for --mode full (the 120 labeled startup pitches)")
        cases = [case for case in cases if case["category"] in {"sector_pitch", "metaphorical_pitch"}]
        if len(cases) != 120:
            raise ValueError(f"Retrieval-only evaluation expects 120 pitch cases; found {len(cases)}")
        results = await run_retrieval_only(cases)
        judge_provider = "not_run_retrieval_only"
        effective_delay = 0.0
    else:
        if max_samples is not None:
            cases = cases[:max(0, max_samples)]
        from src.rag.retriever import aget_failed_startups_info, get_last_rag_run_metadata

        judge = EvaluationJudge() if mode == "full" else None
        effective_delay = max(0.0, delay if delay is not None else (4.0 if mode == "smoke" else 5.0))
        try:
            # Load FastEmbed, the CrossEncoder, and the shared Qdrant client
            # outside the per-case timer so smoke timings measure warm requests.
            await aget_failed_startups_info(
                "fintech lending startup",
                include_eval_meta=True,
            )
        except Exception as error:
            print(f"Warm-up failed; proceeding with cold evaluation: {error}")
        results = []
        semaphore = asyncio.Semaphore(1)
        for index, case in enumerate(cases, start=1):
            if index > 1 and effective_delay:
                await asyncio.sleep(effective_delay)
            started = time.perf_counter()
            invocation_ok = True
            case_timed_out = False
            case_timeout = 15.0 if mode == "smoke" else 120.0
            response = {"summary": "Evaluation invocation did not complete", "startups": [], "synthesis": {}}
            metadata = {}
            async with semaphore:
                for attempt in range(3):
                    try:
                        response = await asyncio.wait_for(
                            aget_failed_startups_info(
                                case["query"],
                                groq_api_key=(judge.groq_key if judge else None),
                                include_eval_meta=True,
                            ),
                            timeout=case_timeout,
                        )
                        metadata = get_last_rag_run_metadata()
                        attempted_route = _resolve_executed_route(response, metadata)
                        retry_error = str(response.get("_groq_retryable_error", ""))
                        transient_429 = "429" in retry_error or "RATE LIMIT" in retry_error.upper() or "RESOURCE_EXHAUSTED" in retry_error.upper()
                        route_unknown = attempted_route in (None, "", "unknown")
                        if not route_unknown or not transient_429 or attempt == 2:
                            break
                        print(f"WARNING: {case['id']} returned route=unknown after Groq 429; retrying in 15s ({attempt + 1}/2)")
                        await asyncio.sleep(15.0)
                    except asyncio.TimeoutError:
                        invocation_ok = False
                        case_timed_out = True
                        print(f"WARNING: evaluation case {case['id']} timed out after {case_timeout:.1f}s")
                        response = {
                            "summary": f"Evaluation invocation timed out after {case_timeout:.1f}s",
                            "startups": [],
                            "synthesis": {},
                        }
                        break
                    except Exception as error:
                        invocation_ok = False
                        response = {"summary": f"Evaluation invocation failed: {error}", "startups": [], "synthesis": {}}
                        break
            elapsed = round(time.perf_counter() - started, 3)
            metadata = metadata if invocation_ok else {
                "route": None, "_eval_meta": {"route": None},
                "retrieved_names": [], "citation_ids": [], "analytics_result": None
            }
            result = response
            actual_route = _resolve_executed_route(result, metadata)
            retrieved = metadata.get("retrieved_names") or [
                str(startup.get("name", "")) for startup in response.get("startups", []) if startup.get("name")
            ]
            answer = _answer_text(response)
            contexts = response.get("local_references", []) or response.get("startups", [])
            expected = case.get("expected_names", [])
            recall, mrr = compute_recall_mrr(expected, retrieved)
            metrics = {
                "recall_at_5": recall,
                "mrr_at_5": mrr,
                "ndcg_at_5": compute_ndcg_at_5(expected, retrieved),
                "filter_accuracy": None,
                "analytics_accuracy": compute_analytics_accuracy(
                    case.get("expected_numeric_answer"), metadata.get("analytics_result")
                ),
                "route_accuracy": float(actual_route == case.get("expected_route")),
                "citation_coverage": compute_citation_coverage(answer, metadata.get("citation_ids", [])),
            }
            judged = judge.score(case["query"], answer, contexts) if judge else deterministic_judge_scores(case["query"], answer, contexts)
            metrics.update(judged)
            results.append({
                "id": case["id"],
                "category": _category_label(case["category"]),
                "query": case["query"],
                "expected_route": case.get("expected_route"),
                "actual_route": actual_route,
                "expected_names": expected,
                "retrieved_names_at_5": retrieved[:5],
                "latency_seconds": elapsed,
                "timed_out": case_timed_out,
                "metrics": metrics,
                "judge_provider": judge.provider_used if judge else "deterministic_smoke",
                "response": response,
            })
            print(f"[{index:03d}/{len(cases):03d}] {case['id']} route={actual_route or 'unknown'} latency={elapsed:.1f}s")
        judge_provider = judge.provider_used if judge else "deterministic_smoke"

    categories = sorted({row["category"] for row in results})
    category_metrics = {
        category: {"count": sum(row["category"] == category for row in results), **_mean_metrics([row for row in results if row["category"] == category])}
        for category in categories
    }
    aggregate = _mean_metrics(results)
    report = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "retrieval_only": retrieval_only,
        "benchmark_file": str(benchmark_path.relative_to(ROOT)),
        "total_evaluated": len(results),
        "inter_query_delay_seconds": effective_delay,
        "judge_provider": judge_provider,
        "smoke_case_timeout_seconds": 15.0 if mode == "smoke" else None,
        "overall_metrics": aggregate,
        "category_breakdown": category_metrics,
        "individual_results": results,
    }
    _print_summary_table(category_metrics, aggregate)
    RESULTS_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Detailed results saved to {RESULTS_PATH}")
    return report


def _print_summary_table(category_metrics: dict, aggregate: dict) -> None:
    columns = ("Category", "Count", "Recall@5", "MRR@5", "NDCG@5", "Filter Acc.", "SQL Acc.", "Route Acc.")
    widths = (24, 7, 9, 7, 8, 12, 9, 11)
    print("\n" + " | ".join(title.ljust(width) for title, width in zip(columns, widths)))
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))
    for category, values in category_metrics.items():
        metrics = values
        row = (category, values["count"], metrics["average_recall_at_5"], metrics["average_mrr_at_5"],
               metrics["average_ndcg_at_5"], metrics["average_filter_accuracy"], metrics["average_analytics_accuracy"], metrics["average_route_accuracy"])
        print(" | ".join(("N/A" if value is None else f"{value:.3f}" if isinstance(value, float) else str(value))[:width].ljust(width) for value, width in zip(row, widths)))
    print("-" * (sum(widths) + 3 * (len(widths) - 1)))
    print("Overall: " + ", ".join(
        f"{key.removeprefix('average_')}={value if value is not None else 'N/A'}"
        for key, value in aggregate.items() if key.startswith("average_")
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="StartupLens smoke and golden RAG evaluation")
    parser.add_argument("--mode", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--retrieval-only", action="store_true", help="Run the 120 golden pitches without query-router or generator LLM calls")
    parser.add_argument("--samples", type=int, default=None, help="Optional case limit (primarily for local full-mode debugging)")
    parser.add_argument("--trace", action="store_true", help="Enable Phoenix tracing during evaluation")
    parser.add_argument("--delay", type=float, default=None, help="Seconds between cases (defaults: 4s smoke, 5s full, 0s retrieval-only)")
    args = parser.parse_args()
    asyncio.run(run_evaluation(mode=args.mode, retrieval_only=args.retrieval_only, max_samples=args.samples, trace=args.trace, delay=args.delay))
