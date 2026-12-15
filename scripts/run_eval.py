"""Developer utility: run the curated RAG evaluation suite."""

import asyncio
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.evaluation.runner import run_evaluation  # noqa: E402


def main() -> None:
    dataset = BACKEND_DIR / "app" / "evaluation" / "sample_dataset.json"
    report = asyncio.run(run_evaluation(dataset))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
