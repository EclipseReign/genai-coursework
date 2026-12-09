"""Compare the generation contexts produced by the Module 3 and Module 4 retrievers."""

import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "module-3-rag"))

import rag


def measure(case, mode):
    start = time.perf_counter()
    trace, context = rag.select_context(case["question"], mode=mode)
    return {
        "trace": trace,
        "context": [match.passage.id for match in context],
        "retrieval_ms": round(1000 * (time.perf_counter() - start), 2),
    }


def summarize(rows, version):
    supported = [row for row in rows if row["expected"]]
    hits = sum(len(set(row["expected"]) & set(row[version]["context"])) for row in supported)
    sent = sum(len(row[version]["context"]) for row in supported)
    required = sum(len(row["expected"]) for row in supported)
    unsupported = [row for row in rows if not row["expected"]]
    return {
        "hits": hits,
        "sent": sent,
        "required": required,
        "precision": hits / sent if sent else 0,
        "recall": hits / required if required else None,
        "complete_sources": sum(set(row["expected"]) <= set(row[version]["context"]) for row in supported),
        "supported_cases": len(supported),
        "no_context_for_unsupported": sum(not row[version]["context"] for row in unsupported),
        "unsupported_cases": len(unsupported),
        "median_retrieval_ms": statistics.median(row[version]["retrieval_ms"] for row in rows),
    }


def bootstrap_precision(rows):
    """Resample paired answerable queries with a fixed seed."""
    supported = [row for row in rows if row["expected"]]
    rng = random.Random(42)
    gains = []
    for _ in range(2000):
        batch = rng.choices(supported, k=len(supported))
        first = summarize(batch, "baseline")["precision"]
        second = summarize(batch, "advanced")["precision"]
        gains.append(second - first)
    gains.sort()
    return [gains[50], gains[1949]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["calibration", "evaluation"], default="evaluation")
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    versions = {"baseline": "vector"}
    if not args.baseline_only:
        versions["advanced"] = "select"
    rows = []
    for case in cases:
        if case["split"] != args.split:
            continue
        print(f"Measuring {case['id']}", file=sys.stderr, flush=True)
        measurements = {name: measure(case, mode) for name, mode in versions.items()}
        rows.append({**case, **measurements})
    summary = {version: summarize(rows, version) for version in versions}
    if "advanced" in summary:
        before, after = (summary[version]["precision"] for version in ("baseline", "advanced"))
        summary["relative_precision_gain"] = (after - before) / before if before else None
        summary["paired_bootstrap_precision_delta_95pct"] = bootstrap_precision(rows)
    categories = {
        category: {
            version: summarize([row for row in rows if row["category"] == category], version)
            for version in versions
        }
        for category in sorted({row["category"] for row in rows})
    }
    result = {
        "split": args.split,
        "summary": summary,
        "by_category": categories,
        "queries": rows,
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
