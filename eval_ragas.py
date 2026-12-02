"""
========================================================================================
StartupLens — RAGAS Evaluation Framework (Retrieval-Augmented Generation Assessment)
========================================================================================

This script evaluates the StartupLens Corrective RAG (CRAG) pipeline using the industry-standard
RAGAS evaluation triad + quad:

1. Context Precision:
   Are the true, highly relevant startup failure cases ranked at the top of the retrieved list?
   
2. Context Recall:
   Did retrieval capture the key historical failure reasons and industry domains specified in ground truth?

3. Faithfulness (Groundedness):
   Is the synthesized market failure analysis strictly derived from the retrieved documents
   WITHOUT hallucination?

4. Answer Relevance:
   Does the generated response directly answer the founder's query and market concept?

Designed for high code readability, transparent metrics calculation, and zero external dependency conflicts.
Run via:
    python eval_ragas.py
    python eval_ragas.py --samples 2
    python eval_ragas.py --judge groq
========================================================================================
"""

import os
import sys
import json
import time
import argparse
from typing import Dict, List, Any
from dotenv import load_dotenv

# Ensure the root project directory is on sys.path
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

# Load environment variables (.env)
load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")

# Suppress harmless HF hub symlink warnings on Windows
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"


# ======================================================================================
# SECTION 1: BENCHMARK EVALUATION DATASET (GROUND TRUTH)
# ======================================================================================
# Each test case represents a real-world startup pitch, along with:
# - industry: The target sector
# - expected_failure_reasons: Core historical failure traps that a high-recall RAG MUST retrieve
# - relevant_keywords: Keywords that distinguish a relevant retrieved document from an irrelevant one
# ======================================================================================

BENCHMARK_TEST_CASES = [
    {
        "id": "TC-01",
        "query": "10-minute ultra-fast grocery and essentials delivery with micro-fulfillment dark stores in tier-1 metros",
        "industry": "Quick Commerce / Hyperlocal Delivery",
        "ground_truth_concepts": [
            "high cash burn",
            "micro-fulfillment inventory costs",
            "low average order value",
            "dark store lease overhead",
            "intense price wars"
        ],
        "relevant_keywords": ["grocery", "delivery", "dark store", "hyperlocal", "inventory", "food", "retail"]
    },
    {
        "id": "TC-02",
        "query": "Income Share Agreement (ISA) coding bootcamp with deferred tuition and 1-on-1 mentorship",
        "industry": "EdTech / Career Accelerators",
        "ground_truth_concepts": [
            "uncollectible debt from unplaced graduates",
            "regulatory compliance around ISA lending",
            "high mentor acquisition and retention costs",
            "tech hiring slowdown reducing placement rates"
        ],
        "relevant_keywords": ["education", "edtech", "bootcamp", "coding", "isa", "tuition", "students", "learning"]
    },
    {
        "id": "TC-03",
        "query": "Chef-curated organic meal kit subscription with farm-to-table perishable ingredients for suburban families",
        "industry": "FoodTech / D2C Subscription",
        "ground_truth_concepts": [
            "cold chain logistics and high shipping overhead",
            "customer churn after promotional discount period",
            "spoilage and perishable inventory losses",
            "CAC exceeding customer lifetime value (LTV)"
        ],
        "relevant_keywords": ["meal", "food", "kit", "subscription", "organic", "grocery", "d2c", "perishable"]
    },
    {
        "id": "TC-04",
        "query": "Peer-to-peer designer wardrobe and luxury apparel rental marketplace with insurance coverage",
        "industry": "FashionTech / Circular Economy",
        "ground_truth_concepts": [
            "dry cleaning, garment repair, and reverse logistics costs",
            "item depreciation, loss, and unrecoverable damage",
            "trust barrier and inventory supply constraints",
            "high dispute mediation overhead"
        ],
        "relevant_keywords": ["fashion", "clothing", "rental", "luxury", "apparel", "peer-to-peer", "wardrobe"]
    }
]


# ======================================================================================
# SECTION 2: EVALUATOR LLM JUDGE
# ======================================================================================
# A lightweight LLM judge used to compute Faithfulness and Answer Relevance.
# Supports ChatGroq (default) and Google Gemini with deterministic fallback heuristics.
# ======================================================================================

class EvaluationJudge:
    """
    LLM Judge responsible for scoring semantic alignment, sentence-level faithfulness,
    and query relevance according to official RAGAS methodologies.
    """
    def __init__(self, preferred_provider: str = "groq"):
        self.provider = preferred_provider
        self.groq_client = None
        self.gemini_client = None
        
        # 1. Initialize Groq Judge if requested and key is available
        if preferred_provider == "groq" and GROQ_API_KEY:
            try:
                from langchain_groq import ChatGroq
                self.groq_client = ChatGroq(
                    model_name="llama-3.3-70b-versatile",
                    temperature=0.0,
                    groq_api_key=GROQ_API_KEY
                )
            except Exception as e:
                print(f"[Judge Warning] Could not initialize Groq judge: {e}. Falling back to heuristics/gemini.")

        # 2. Initialize Gemini Judge as alternative
        if (not self.groq_client) and GEMINI_API_KEY:
            try:
                import google.generativeai as genai
                genai.configure(api_key=GEMINI_API_KEY)
                self.gemini_client = genai.GenerativeModel("gemini-2.5-flash")
            except Exception:
                pass

    def evaluate_prompt(self, prompt: str) -> str:
        """Sends an evaluation prompt to the judge and returns the raw response string."""
        if self.groq_client:
            try:
                res = self.groq_client.invoke(prompt)
                return res.content.strip()
            except Exception as e:
                # If Groq hits a rate-limit, fallback to Gemini or return empty
                if self.gemini_client:
                    try:
                        g_res = self.gemini_client.generate_content(prompt)
                        return g_res.text.strip()
                    except Exception:
                        pass
                return ""
                
        elif self.gemini_client:
            try:
                res = self.gemini_client.generate_content(prompt)
                return res.text.strip()
            except Exception:
                return ""
        return ""


# ======================================================================================
# SECTION 3: CORE RAGAS METRICS IMPLEMENTATION
# ======================================================================================

def compute_context_precision(retrieved_docs: List[Dict[str, Any]], relevant_keywords: List[str]) -> float:
    """
    ------------------------------------------------------------------------------------
    Metric 1: Context Precision (Range: 0.0 to 1.0)
    ------------------------------------------------------------------------------------
    What it evaluates:
        Are the truly relevant historical failure post-mortems ranked at the top (rank 1, 2)
        rather than buried lower down?

    Mathematical Formula:
        Context Precision@K = (1 / Total_Relevant) * Sum_{k=1..K} (Precision@k * v_k)
        where v_k = 1 if the document at rank k is relevant, else 0.
    ------------------------------------------------------------------------------------
    """
    if not retrieved_docs:
        return 0.0

    hits = 0
    running_precision_sum = 0.0
    k_eval = min(5, len(retrieved_docs))

    for rank, doc in enumerate(retrieved_docs[:k_eval], start=1):
        # Build text string representing the retrieved document
        doc_text = f"{doc.get('name', '')} {doc.get('sector', '')} {doc.get('what_they_did', '')} {doc.get('failure_analysis', '')}".lower()
        
        # A document is relevant if it matches any target domain keyword
        is_relevant = any(kw.lower() in doc_text for kw in relevant_keywords)
        
        if is_relevant:
            hits += 1
            precision_at_k = hits / rank
            running_precision_sum += precision_at_k

    if hits == 0:
        return 0.0

    return round(running_precision_sum / hits, 3)


def compute_context_recall(retrieved_docs: List[Dict[str, Any]], ground_truth_concepts: List[str]) -> float:
    """
    ------------------------------------------------------------------------------------
    Metric 2: Context Recall (Range: 0.0 to 1.0)
    ------------------------------------------------------------------------------------
    What it evaluates:
        Did the RAG retriever pull in context that covers all key historical failure factors
        known for this business category (ground truth concepts)?

    Mathematical Formula:
        Context Recall = (Matched Ground Truth Concepts) / (Total Expected Ground Truth Concepts)
    ------------------------------------------------------------------------------------
    """
    if not ground_truth_concepts:
        return 1.0
    if not retrieved_docs:
        return 0.0

    # Combine all retrieved contexts into one collective knowledge corpus
    combined_context = " ".join([
        f"{doc.get('name', '')} {doc.get('sector', '')} {doc.get('what_they_did', '')} {doc.get('failure_analysis', '')} {doc.get('learnings', '')}"
        for doc in retrieved_docs
    ]).lower()

    matched_concepts = 0
    for concept in ground_truth_concepts:
        # Check if concept keyphrases appear in the retrieved corpus
        words = [w.lower() for w in concept.split() if len(w) > 3]
        if any(w in combined_context for w in words):
            matched_concepts += 1

    recall = matched_concepts / len(ground_truth_concepts)
    return round(min(1.0, recall), 3)


def compute_faithfulness(answer: str, retrieved_docs: List[Dict[str, Any]], judge: EvaluationJudge) -> float:
    """
    ------------------------------------------------------------------------------------
    Metric 3: Faithfulness / Groundedness (Range: 0.0 to 1.0)
    ------------------------------------------------------------------------------------
    What it evaluates:
        Does the generated answer strictly derive from the retrieved failure cases, or does it
        hallucinate non-existent details?

    Process:
        1. Breaks the generated answer into analytical claims.
        2. Prompts the Judge LLM to verify whether each claim is supported by the context.
        3. Faithfulness = (Supported Claims) / (Total Claims).
    ------------------------------------------------------------------------------------
    """
    if not answer or not retrieved_docs:
        return 0.0

    # Build clean reference context from retrieved documents
    reference_context = "\n".join([
        f"- Startup: {d.get('name', 'Unknown')}, Sector: {d.get('sector', 'N/A')}. "
        f"Failure Reason: {d.get('failure_analysis', 'N/A')}. Learnings: {d.get('learnings', 'N/A')}"
        for d in retrieved_docs
    ])

    prompt = f"""You are a rigorous RAG evaluator assessing Faithfulness.
Evaluate whether the statements in the GENERATED ANSWER are grounded in and directly supported by the RETRIEVED CONTEXT.

RETRIEVED CONTEXT:
{reference_context}

GENERATED ANSWER:
{answer}

Instructions:
1. Identify key factual/analytical claims made in the answer.
2. Count how many of these claims are supported by the context versus unsupported/hallucinated.
3. Return ONLY a single JSON object in this format with no other text:
{{"total_claims": <int>, "supported_claims": <int>, "score": <float between 0.0 and 1.0>}}
"""

    res = judge.evaluate_prompt(prompt)
    
    # Parse JSON score from judge
    try:
        start_idx = res.find("{")
        end_idx = res.rfind("}")
        if start_idx != -1 and end_idx != -1:
            data = json.loads(res[start_idx:end_idx+1])
            score = float(data.get("score", 0.8))
            return round(min(1.0, max(0.0, score)), 3)
    except Exception:
        pass

    # Deterministic lexical fallback if LLM is offline:
    # Verifies word overlap between answer and reference context
    answer_words = set([w.lower() for w in answer.split() if len(w) > 4])
    context_words = set([w.lower() for w in reference_context.split() if len(w) > 4])
    if not answer_words:
        return 0.5
    overlap = len(answer_words & context_words) / len(answer_words)
    return round(min(1.0, 0.4 + (overlap * 0.6)), 3)


def compute_answer_relevance(query: str, answer: str, judge: EvaluationJudge) -> float:
    """
    ------------------------------------------------------------------------------------
    Metric 4: Answer Relevance (Range: 0.0 to 1.0)
    ------------------------------------------------------------------------------------
    What it evaluates:
        Does the generated answer directly and insightfully address the founder's pitch/concept,
        without including irrelevant or rambling filler?
    ------------------------------------------------------------------------------------
    """
    if not answer or not query:
        return 0.0

    prompt = f"""You are an expert AI evaluator assessing Answer Relevance in a venture intelligence RAG platform.

USER QUERY (STARTUP PITCH):
"{query}"

GENERATED MARKET FAILURE & RISK ANALYSIS:
"{answer}"

Task:
Score how relevant, complete, and tailored the answer is to the specific startup concept on a scale from 0.0 to 1.0.
- 1.0: Directly addresses the market risks, failure patterns, and economics of the exact idea.
- 0.5: Generic startup advice or only tangentially related.
- 0.0: Completely irrelevant or evasive response.

Return ONLY a JSON object: {{"relevance_score": <float between 0.0 and 1.0>}}
"""

    res = judge.evaluate_prompt(prompt)
    try:
        start_idx = res.find("{")
        end_idx = res.rfind("}")
        if start_idx != -1 and end_idx != -1:
            data = json.loads(res[start_idx:end_idx+1])
            score = float(data.get("relevance_score", 0.85))
            return round(min(1.0, max(0.0, score)), 3)
    except Exception:
        pass

    # Deterministic fallback based on query keyword coverage in answer
    q_words = [w.lower() for w in query.split() if len(w) > 4]
    a_lower = answer.lower()
    matches = sum(1 for w in q_words if w in a_lower)
    ratio = matches / len(q_words) if q_words else 0.8
    return round(min(1.0, 0.5 + (ratio * 0.5)), 3)


# ======================================================================================
# SECTION 4: EVALUATION PIPELINE RUNNER
# ======================================================================================

def run_ragas_evaluation(max_samples: int = 4, judge_provider: str = "groq") -> Dict[str, Any]:
    """
    Executes the end-to-end RAGAS evaluation over the StartupLens CRAG engine:
    1. Imports the real retriever `get_failed_startups_info`.
    2. Runs each benchmark test case.
    3. Calculates the 4 RAGAS metrics per case.
    4. Computes overall average performance.
    """
    print("\n" + "="*80)
    print("STARTUPLENS — CORRECTIVE RAGAS BENCHMARK SUITE")
    print("="*80)
    print(f"-> Active Evaluator Judge: {judge_provider.upper()}")
    print(f"-> Benchmark Test Cases:   {min(max_samples, len(BENCHMARK_TEST_CASES))}")
    print("-> Initializing RAG pipeline...\n")

    # Import the real retrieval function
    from src.rag.retriever import get_failed_startups_info
    
    judge = EvaluationJudge(preferred_provider=judge_provider)
    test_cases_to_run = BENCHMARK_TEST_CASES[:max_samples]

    results = []
    
    for i, tc in enumerate(test_cases_to_run, start=1):
        test_id = tc["id"]
        query = tc["query"]
        industry = tc["industry"]
        
        print(f"[{i}/{len(test_cases_to_run)}] Evaluating {test_id} ({industry})...")
        print(f"      Query: \"{query[:75]}...\"")
        
        t0 = time.time()
        
        # 1. Execute live RAG retrieval & synthesis
        try:
            rag_output = get_failed_startups_info(query, groq_api_key=GROQ_API_KEY)
        except Exception as e:
            print(f"      [Error] Retrieval failed: {e}")
            rag_output = {"startups": [], "summary": "", "confidence_level": "Low"}
            
        elapsed = round(time.time() - t0, 2)
        
        retrieved_startups = rag_output.get("startups", [])
        summary_answer = rag_output.get("summary", "")
        confidence = rag_output.get("confidence_level", "Unknown")
        hybrid_score = rag_output.get("hybrid_score", 0.0)

        # 2. Compute the 4 RAGAS metrics
        prec = compute_context_precision(retrieved_startups, tc["relevant_keywords"])
        rec = compute_context_recall(retrieved_startups, tc["ground_truth_concepts"])
        faith = compute_faithfulness(summary_answer, retrieved_startups, judge)
        relev = compute_answer_relevance(query, summary_answer, judge)
        
        # Harmonic composite score (RAGAS Index)
        ragas_score = round((prec + rec + faith + relev) / 4.0, 3)

        results.append({
            "id": test_id,
            "industry": industry,
            "query": query,
            "retrieved_count": len(retrieved_startups),
            "confidence": confidence,
            "hybrid_retrieval_score": hybrid_score,
            "latency_seconds": elapsed,
            "metrics": {
                "context_precision": prec,
                "context_recall": rec,
                "faithfulness": faith,
                "answer_relevance": relev,
                "ragas_composite": ragas_score
            },
            "retrieved_startups": [s.get("name") for s in retrieved_startups],
            "synthesis_summary": summary_answer
        })

        print(f"      -> Precision: {prec:.2f} | Recall: {rec:.2f} | Faithfulness: {faith:.2f} | Relevance: {relev:.2f} | Total: {ragas_score:.2f} ({elapsed}s)")
        
        # Small pause between queries to respect Groq free-tier rate limits
        if i < len(test_cases_to_run):
            time.sleep(2.0)

    # 3. Calculate Global Averages
    avg_precision = round(sum(r["metrics"]["context_precision"] for r in results) / len(results), 3)
    avg_recall = round(sum(r["metrics"]["context_recall"] for r in results) / len(results), 3)
    avg_faithfulness = round(sum(r["metrics"]["faithfulness"] for r in results) / len(results), 3)
    avg_relevance = round(sum(r["metrics"]["answer_relevance"] for r in results) / len(results), 3)
    avg_composite = round((avg_precision + avg_recall + avg_faithfulness + avg_relevance) / 4.0, 3)

    summary_report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_evaluated": len(results),
        "overall_metrics": {
            "average_context_precision": avg_precision,
            "average_context_recall": avg_recall,
            "average_faithfulness": avg_faithfulness,
            "average_answer_relevance": avg_relevance,
            "ragas_composite_score": avg_composite
        },
        "individual_results": results
    }

    # ==================================================================================
    # SECTION 5: HUMAN-READABLE FORMATTED REPORT
    # ==================================================================================
    print("\n" + "="*80)
    print("                      RAGAS EVALUATION SCORECARD TABLE                      ")
    print("="*80)
    print(f"{'Test ID':<8} | {'Industry':<28} | {'Precision':<9} | {'Recall':<7} | {'Faithful':<8} | {'Relevance':<9} | {'RAGAS':<6}")
    print("-" * 80)
    for r in results:
        m = r["metrics"]
        print(f"{r['id']:<8} | {r['industry'][:28]:<28} | {m['context_precision']:<9.2f} | {m['context_recall']:<7.2f} | {m['faithfulness']:<8.2f} | {m['answer_relevance']:<9.2f} | {m['ragas_composite']:<6.2f}")
    print("-" * 80)
    print(f"{'AVERAGE':<8} | {'All Sectors Combined':<28} | {avg_precision:<9.2f} | {avg_recall:<7.2f} | {avg_faithfulness:<8.2f} | {avg_relevance:<9.2f} | {avg_composite:<6.2f}")
    print("="*80)
    
    # Interpret score
    grade = "EXCELLENT (Production Ready)" if avg_composite >= 0.80 else ("GOOD (Strong Performance)" if avg_composite >= 0.65 else "NEEDS REFINEMENT")
    print(f"\nBenchmark Verdict: {grade}")
    print(f"Overall RAG Quality Index: {avg_composite * 100:.1f} / 100\n")

    # Export to JSON
    output_filename = "ragas_eval_results.json"
    with open(output_filename, "w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2)
    print(f"Full diagnostic report saved to: [ragas_eval_results.json](file:///{os.path.abspath(output_filename).replace(os.sep, '/')})\n")

    return summary_report


# ======================================================================================
# CLI ENTRY POINT
# ======================================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="StartupLens RAGAS Evaluation Suite")
    parser.add_argument("--samples", type=int, default=4, help="Number of benchmark test cases to run (1-4)")
    parser.add_argument("--judge", type=str, default="groq", choices=["groq", "gemini"], help="Preferred LLM judge provider")
    args = parser.parse_args()

    run_ragas_evaluation(max_samples=args.samples, judge_provider=args.judge)
