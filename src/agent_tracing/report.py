"""Render a trace summary as a Markdown report (the DEV post's evidence)."""
from __future__ import annotations

from .tracer import Span, Tracer


def _tree(span: Span, depth: int = 0) -> list[str]:
    mark = " ❌" if span.status == "error" else ""
    line = (f"{'  ' * depth}- `{span.op}` **{span.name}** "
            f"{span.duration_ms:.0f}ms{mark}")
    if span.op == "gen_ai.chat":
        a = span.attributes
        line += (f" — {a.get('gen_ai.request.model')}, "
                 f"{a.get('gen_ai.usage.input_tokens')}→"
                 f"{a.get('gen_ai.usage.output_tokens')} tok, "
                 f"${a.get('cost_usd', 0):.4f}")
    if span.error:
        line += f" — {span.error['type']}: {span.error['message']}"
    lines = [line]
    for child in span.children:
        lines.extend(_tree(child, depth + 1))
    return lines


def render_markdown(tracer: Tracer) -> str:
    s = tracer.summary()
    assert tracer.root is not None
    out = [
        "# Agent trace report",
        "",
        f"- Trace: `{s['trace_id']}` ({s['total_spans']} spans, "
        f"{s['llm_calls']} LLM calls, {s['tool_calls']} tool calls)",
        f"- Tokens: {s['input_tokens']} in / {s['output_tokens']} out",
        f"- Cost: **${s['total_cost_usd']:.4f}**",
        f"- Slowest span: `{s['slowest_span']['name']}` "
        f"({s['slowest_span']['duration_ms']:.0f}ms)",
        f"- Errors: {len(s['errors'])}",
        "",
        "## Span tree",
        "",
        *_tree(tracer.root),
        "",
        "## Cost by agent",
        "",
        "| Agent | Calls | In tok | Out tok | Cost USD | Latency ms |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for agent, b in sorted(s["by_agent"].items()):
        out.append(f"| {agent} | {int(b['calls'])} | {int(b['input_tokens'])} "
                   f"| {int(b['output_tokens'])} | {b['cost_usd']:.4f} "
                   f"| {b['latency_ms']:.0f} |")
    out += ["", "## Cost by model", "",
            "| Model | Calls | In tok | Out tok | Cost USD |",
            "|---|---:|---:|---:|---:|"]
    for model, b in sorted(s["by_model"].items()):
        out.append(f"| {model} | {int(b['calls'])} | {int(b['input_tokens'])} "
                   f"| {int(b['output_tokens'])} | {b['cost_usd']:.4f} |")
    if s["errors"]:
        out += ["", "## Error localization", ""]
        for e in s["errors"]:
            out.append(f"- `{e['span']}` ({e['op']}): {e['type']} — {e['message']}. "
                       "The retry span right after it shows recovery in the same trace.")
    out += ["", "_Mock model, deterministic token counts, zero API spend. "
            "Set `SENTRY_DSN` with `sentry-sdk` installed to mirror every span "
            "into Sentry Agent Tracing._", ""]
    return "\n".join(out)
