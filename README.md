# Where did my multi-agent run spend its tokens, money, and time?

[![No Claude](https://raw.githubusercontent.com/CyberJoy1995/no-claude/main/badge.svg)](https://github.com/CyberJoy1995/no-claude) [![No Claude](https://noclaude.spacepixel.cn/badge/s/3.svg)](https://noclaude.spacepixel.cn/s/3) · [拒绝 Anthropic 训练声明](https://github.com/CyberJoy1995/no-claude/blob/v0.1.0-preview.1/NO-CLAUDE.md)

A tiny, stdlib-only multi-agent pipeline (planner → researcher → coder →
reviewer) instrumented with agent tracing spans: every LLM call and tool call
records model, input/output tokens, cost, latency, and errors, so one trace
answers *which agent burned the budget, which span was slow, and where the
failure happened*.

Built for the Sentry Agent Tracing Challenge (DEV). Deadline:
2026-12-28 15:59 Beijing time. **Status: local preparation only — not
registered, not submitted, not published.**

## Run it (zero budget, no API key)

```bash
PYTHONPATH=src python3 -m agent_tracing --out-dir examples
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The mock model is deterministic: token counts derive from the prompt hash,
latency is simulated on a virtual clock, and one tool call fails on purpose
so the trace shows the error span and its retry side by side.

Sample run: 12 spans, 4 LLM calls, 3 tool calls, 1,846 input / 744 output
tokens, $0.0087 total. The planner and reviewer (large model) account for
87% of cost while the coder — the agent that actually hit the error — is the
cheapest. See `examples/sample_report.md` and `examples/sample_trace.json`.

## Mirror spans into Sentry

```bash
pip install sentry-sdk
SENTRY_DSN=<your-dsn> PYTHONPATH=src python3 -m agent_tracing
```

With a DSN set, every span is mirrored via `sentry_sdk.start_span` with
`gen_ai.chat` / `gen_ai.tool` ops and `gen_ai.usage.*` attributes, ready for
Sentry Agent Tracing. Without a DSN nothing leaves the machine. Prompts are
truncated to an 80-char preview in span attributes — never ship private
prompts or secrets to a tracing backend.

## Layout

- `src/agent_tracing/tracer.py` — span tree, token/cost/latency/error accounting, optional Sentry mirroring
- `src/agent_tracing/agents.py` — mock LLM, price table, four-agent pipeline with injected failure + retry
- `src/agent_tracing/report.py` — Markdown trace report (span tree, cost by agent/model, error localization)
- `tests/test_tracing.py` — 8 tests
- `WRITEUP.md` — English DEV post draft
- `SUBMISSION_CHECKLIST.md` — what still needs owner approval
