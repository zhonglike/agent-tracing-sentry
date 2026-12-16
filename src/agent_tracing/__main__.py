"""CLI: run the pipeline, write trace JSON + Markdown report."""
from __future__ import annotations

import argparse
import json
import pathlib

from .agents import run_pipeline
from .report import render_markdown


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", default="Plan a 200-hour GPU rental budget")
    parser.add_argument("--out-dir", default="examples")
    args = parser.parse_args()

    tracer = run_pipeline(args.task)
    out = pathlib.Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "sample_trace.json").write_text(
        json.dumps(tracer.export(), indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "sample_report.md").write_text(render_markdown(tracer), encoding="utf-8")
    print(json.dumps(tracer.summary(), indent=2, ensure_ascii=False))
    print(f"\nWrote {out}/sample_trace.json and {out}/sample_report.md")


if __name__ == "__main__":
    main()
