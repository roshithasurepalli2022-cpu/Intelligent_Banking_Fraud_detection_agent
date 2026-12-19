"""scripts/compare_frameworks.py - Side-by-side LangGraph vs Google ADK run.

Executes every synthetic complaint through BOTH runtimes on identical
inputs (deterministic mode, use_llm=False) and prints a comparison table:
route, priority, indicator count, citations and elapsed time.

Run with:   python scripts/compare_frameworks.py
Used for:   the framework-comparison evidence in the evaluation.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # project root

from tools.common import load_synthetic_data
from orchestration import google_adk_workflow as adk
from orchestration import langgraph_workflow as lg


def run_framework(name: str, complaint: dict) -> tuple[dict, float]:
    """Run one case through one runtime; return (report, elapsed_seconds)."""
    inputs = {**complaint, "use_llm": False}
    started = time.perf_counter()
    if name == "langgraph":
        run = lg.start_investigation(inputs)
    else:
        run = adk.start_investigation(inputs)
    elapsed = time.perf_counter() - started
    return run["state"]["report"], elapsed


def main() -> None:
    complaints = load_synthetic_data()["complaints"]
    print(f"{'case':<14}{'framework':<11}{'route':<30}{'priority':<10}"
          f"{'indicators':<11}{'citations':<10}{'time(s)':<8}")
    print("-" * 94)

    for case_id, complaint in complaints.items():
        reports = {}
        for framework in ("langgraph", "adk"):
            report, elapsed = run_framework(framework, complaint)
            reports[framework] = report
            rec = report["recommendation"]
            print(f"{case_id:<14}{framework:<11}{rec['route']:<30}"
                  f"{rec['review_priority']:<10}{len(report['risk']['indicators']):<11}"
                  f"{len(rec['policy_citations_used']):<10}{elapsed:<8.2f}")

        # Same-case verdict: identical normalized findings?
        a = {k: v for k, v in reports["langgraph"].items() if k != "generated_at"}
        b = {k: v for k, v in reports["adk"].items() if k != "generated_at"}
        print(f"{'':>25}-> identical normalized report: {a == b}\n")


if __name__ == "__main__":
    main()
