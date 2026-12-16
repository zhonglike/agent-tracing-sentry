<!-- DEV post draft for the Sentry Agent Tracing Challenge.
     Tag: #sentrychallenge. Deadline 2026-12-28 15:59 Beijing time.
     Placeholders [LIKE THIS] must be filled after owner approval:
     public repo link, Sentry screenshots, demo video/link. -->

# I traced my multi-agent pipeline and found the cheap agent wasn't the problem

When four agents collaborate on one task, the final answer tells you nothing
about the run itself. Which agent burned the tokens? Which span ate the
latency? When a tool call failed, did the retry actually recover — and what
did the failure cost?

I built a small multi-agent pipeline — planner → researcher → coder →
reviewer — and instrumented every LLM call and tool call as a tracing span,
mirrored into Sentry Agent Tracing. One trace now answers all three
questions.

## The setup

Each agent gets its own span. Inside it, `gen_ai.chat` spans carry the model,
`gen_ai.usage.input_tokens` / `output_tokens`, computed cost, and latency;
`gen_ai.tool` spans carry the tool name and arguments. Errors are recorded on
the span that raised them, so a failed tool call and its retry sit next to
each other in the same trace.

```python
with tracer.span("coder", "agent.step", **{"agent.name": "coder"}):
    try:
        call_tool("calculator", {"hours": 200, "rate": 2.5})  # times out
    except TimeoutError:
        pass
    call_tool("calculator", {"hours": 200, "rate": 2.5})      # retry succeeds
```

With `SENTRY_DSN` set, spans mirror into Sentry via
`sentry_sdk.start_span(op="gen_ai.chat", ...)`; without it, the same trace
exports as JSON and a Markdown report. Prompts are truncated to an 80-char
preview in span attributes — traces should never carry private prompts or
secrets.

[SCREENSHOT: Sentry trace waterfall showing agent steps, gen_ai.chat and
gen_ai.tool spans, and the error span]

## What one trace showed

A single run planning a 200-hour GPU rental budget produced 12 spans:
4 LLM calls, 3 tool calls, 1,846 input and 744 output tokens, $0.0087 total.

| Agent | Model tier | Cost | Share |
|---|---|---:|---:|
| planner | large | $0.0031 | 35% |
| researcher | small | $0.0006 | 7% |
| coder | small | $0.0005 | 6% |
| reviewer | large | $0.0045 | 52% |

Three findings I would not have guessed from logs alone:

1. **The reviewer is the budget.** One review pass on the large model costs
   more than the researcher and coder combined — 87% of spend sits in the two
   large-model agents. Downgrading the reviewer, or only escalating to it
   when the coder reports low confidence, is the obvious optimization.
2. **The slowest span is the planner** (1,079 ms simulated latency), not the
   agent doing tool calls. Latency work should start there.
3. **The failure was cheap and visible.** The coder's calculator tool timed
   out, the error landed on that exact `gen_ai.tool` span with type and
   message, and the retry span right after it shows recovery — no log
   archaeology, and the failed attempt cost no tokens at all.

[SCREENSHOT: Sentry span details for the failed tool call]

## Honest disclosure

The model here is a deterministic mock: token counts derive from the prompt
hash and latency runs on a virtual clock, so the demo costs $0 to reproduce
and every number above is from that mock run. The instrumentation is the
point — swap the mock client for a real one and the same spans carry real
usage, cost, and latency into Sentry.

## Try it

```bash
PYTHONPATH=src python3 -m agent_tracing --out-dir examples
pip install sentry-sdk
SENTRY_DSN=<your-dsn> PYTHONPATH=src python3 -m agent_tracing
```

Code: [PUBLIC REPO LINK]
Demo: [VIDEO OR LIVE LINK]

#sentrychallenge
