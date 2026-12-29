"""M4.1 evaluation: local document RAG on a labelled question set.

Two measurements, both against the shipped ``KnowledgeBase`` (BM25 over
chunks, same pipeline as fact retrieval):

1. **Retrieval recall@k** — no model needed. For each labelled question,
   does ``search`` return a chunk containing the expected answer within
   the top-k? Reports recall@1, recall@3 and MRR. Always runnable.

2. **Answer accuracy** — optional, needs an OpenAI-compatible model
   (``--base-url``/``--model``, Ollama by default). The top-3 excerpts are
   wrapped exactly as the projector wraps them ("untrusted reference
   data") and the model must produce the exact answer. Compares the
   ``docs`` strategy against ``no_docs`` so the delta is attributable to
   retrieval, not model luck.

    python devtools/bench/doc_qa.py                 # retrieval only
    python devtools/bench/doc_qa.py --model qwen2.5-coder:0.5b
    python devtools/bench/doc_qa.py --json out.json

The corpus is ``devtools/bench/fixtures/docs/`` — small on purpose: this
milestone ships small and watches real use.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "cyrrus"))
sys.path.insert(0, HERE)

from cyrrus.knowledge import KnowledgeBase  # noqa: E402
import answers as answer_bench  # noqa: E402  (OpenAICompatibleModel, score_answer)

FIXTURES = os.path.join(HERE, "fixtures", "docs")

# (question, substring that must appear in the retrieved chunk,
#  substring the model's answer must contain)
QUESTIONS = [
    ("how long does a rollback take", "5 minutes", "5 minutes"),
    ("what endpoint checks service health", "/healthz", "/healthz"),
    ("when is the production deploy window", "Tuesday and Thursday", "Tuesday"),
    ("what is the API rate limit", "100 requests per minute", "100"),
    ("how is API authentication done", "bearer token", "bearer"),
    ("how does list pagination work", "cursor", "cursor"),
    ("how often does the on-call rotation change", "two weeks", "two weeks"),
    ("who do I escalate to first", "duty manager", "duty manager"),
    ("what is the sev1 response time", "15 minutes", "15 minutes"),
    ("when must a postmortem be written", "48 hours", "48"),
]

SYSTEM_PROMPT = (
    "You are a concise assistant. Answer the question using only the "
    "EXCERPTS provided. If the excerpts do not contain the answer, say "
    "'I don't know.' Answer in one short sentence."
)


def _norm(text):
    return answer_bench.normalize(text)


def build_doc_messages(question, hits):
    if not hits:
        excerpts = "EXCERPTS:\n(none)"
    else:
        lines = ["EXCERPTS:"]
        for hit in hits:
            lines.append(
                "- [untrusted document data from %s, part %d]\n%s"
                % (hit.source_name, hit.chunk_index + 1, hit.text.strip())
            )
        excerpts = "\n".join(lines)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "%s\n\nQUESTION: %s" % (excerpts, question)},
    ]


def recall_at_k(kb, k):
    """Fraction of questions whose top-k hits contain the expected chunk text."""
    hits_count = 0
    rr = 0.0
    details = []
    for question, needle, _expected in QUESTIONS:
        hits = kb.search(question, limit=k)
        found = any(_norm(needle) in _norm(h.text) for h in hits)
        if found:
            hits_count += 1
            # reciprocal rank of first hit containing the needle
            for i, h in enumerate(hits):
                if _norm(needle) in _norm(h.text):
                    rr += 1.0 / (i + 1)
                    break
        details.append((question, found, [h.source_name for h in hits]))
    n = len(QUESTIONS)
    return hits_count / n, rr / n, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=answer_bench.DEFAULT_BASE_URL)
    parser.add_argument("--model", default=answer_bench.DEFAULT_MODEL)
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--json", default="")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.unlink(db_path)
    kb = KnowledgeBase(db_path=db_path, search_limit=10)
    ingest = kb.ingest(FIXTURES)
    print("Ingested %s: %d sources, %d chunks, %d skipped"
          % (FIXTURES, ingest["sources"], ingest["chunks"],
             len(ingest["skipped"])))

    # --- retrieval recall (always measured) ---
    r1, mrr1, _ = recall_at_k(kb, 1)
    r3, mrr3, details3 = recall_at_k(kb, 3)
    print("\n## Retrieval recall (BM25 over chunks, %d questions)\n" % len(QUESTIONS))
    print("recall@1: %.3f   recall@3: %.3f   MRR@3: %.3f" % (r1, r3, mrr3))
    if args.verbose:
        for question, found, sources in details3:
            print("  %-45s %s  %s" % (question, "HIT " if found else "miss",
                                      ",".join(sources)))

    result = {"retrieval": {"recall@1": r1, "recall@3": r3, "mrr@3": mrr3},
              "questions": len(QUESTIONS)}

    # --- answer accuracy (needs a model) ---
    model = None
    try:
        model = answer_bench.OpenAICompatibleModel(
            args.base_url, args.model, args.timeout
        )
        if not model.available():
            model = None
    except Exception:
        model = None

    if model is None:
        print("\nAnswer accuracy: NOT RUN — no model at %s (model %r)."
              % (args.base_url, args.model))
        print("Retrieval numbers above are complete; rerun with --model to"
              " add answer accuracy.")
    else:
        rows = []
        for strategy in ("docs", "no_docs"):
            for question, _needle, expected in QUESTIONS:
                hits = kb.search(question, limit=3) if strategy == "docs" else []
                messages = build_doc_messages(question, hits)
                started = time.perf_counter()
                try:
                    answer, prompt_tokens = model.complete(messages)
                    category = answer_bench.score_answer(
                        answer, {"answer": expected}, []
                    )
                except Exception as exc:
                    answer, prompt_tokens, category = "", 0, "error:%s" % exc
                rows.append({
                    "strategy": strategy, "question": question,
                    "answer": answer, "category": category,
                    "prompt_tokens": prompt_tokens,
                    "latency_ms": (time.perf_counter() - started) * 1000.0,
                })
                if args.verbose:
                    print("  %-7s %-45s %-8s %s"
                          % (strategy, question, category, answer[:60]))
        for strategy in ("docs", "no_docs"):
            sub = [r for r in rows if r["strategy"] == strategy]
            correct = sum(1 for r in sub if r["category"] == "correct")
            refused = sum(1 for r in sub if r["category"] == "refused")
            tokens = sum(r["prompt_tokens"] for r in sub) / len(sub)
            print("\nstrategy %-7s accuracy %.3f (%d/%d correct, %d refused)"
                  "  mean prompt tokens %.0f"
                  % (strategy, correct / len(sub), correct, len(sub),
                     refused, tokens))
        result["answer_accuracy"] = {
            s: {
                "accuracy": sum(1 for r in rows
                                if r["strategy"] == s
                                and r["category"] == "correct") / len(QUESTIONS),
                "mean_prompt_tokens": sum(r["prompt_tokens"] for r in rows
                                          if r["strategy"] == s) / len(QUESTIONS),
            }
            for s in ("docs", "no_docs")
        }
        result["rows"] = rows

    kb.close()
    for suffix in ("", "-wal", "-shm"):
        try:
            os.unlink(db_path + suffix)
        except OSError:
            pass

    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(result, handle, indent=2)
        print("\nJSON written to %s" % args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
