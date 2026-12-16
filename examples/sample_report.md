# Agent trace report

- Trace: `574d635d34ad46dca67930dff4f78740` (12 spans, 4 LLM calls, 3 tool calls)
- Tokens: 1846 in / 744 out
- Cost: **$0.0087**
- Slowest span: `planner chat` (1079ms)
- Errors: 1

## Span tree

- `agent.run` **run_pipeline** 3384ms
  - `agent.step` **planner** 1079ms
    - `gen_ai.chat` **planner chat** 1079ms — mock-large, 605→83 tok, $0.0031
  - `agent.step` **researcher** 363ms
    - `gen_ai.tool` **researcher tool:price_lookup** 90ms
    - `gen_ai.chat` **researcher chat** 273ms — mock-small, 594→207 tok, $0.0006
  - `agent.step` **coder** 1131ms
    - `gen_ai.tool` **coder tool:calculator** 90ms ❌ — TimeoutError: tool calculator timed out after 90ms (injected)
    - `gen_ai.tool` **coder tool:calculator** 90ms
    - `gen_ai.chat` **coder chat** 951ms — mock-small, 307→222 tok, $0.0005
  - `agent.step` **reviewer** 811ms
    - `gen_ai.chat` **reviewer chat** 811ms — mock-large, 340→232 tok, $0.0045

## Cost by agent

| Agent | Calls | In tok | Out tok | Cost USD | Latency ms |
|---|---:|---:|---:|---:|---:|
| coder | 1 | 307 | 222 | 0.0005 | 951 |
| planner | 1 | 605 | 83 | 0.0031 | 1079 |
| researcher | 1 | 594 | 207 | 0.0006 | 273 |
| reviewer | 1 | 340 | 232 | 0.0045 | 811 |

## Cost by model

| Model | Calls | In tok | Out tok | Cost USD |
|---|---:|---:|---:|---:|
| mock-large | 2 | 945 | 315 | 0.0076 |
| mock-small | 2 | 901 | 429 | 0.0011 |

## Error localization

- `coder tool:calculator` (gen_ai.tool): TimeoutError — tool calculator timed out after 90ms (injected). The retry span right after it shows recovery in the same trace.

_Mock model, deterministic token counts, zero API spend. Set `SENTRY_DSN` with `sentry-sdk` installed to mirror every span into Sentry Agent Tracing._
