"""A small deterministic multi-agent pipeline with a mock LLM.

Four agents (planner -> researcher -> coder -> reviewer), two tool calls and
one injected tool failure that is retried, so the trace shows exactly where
tokens, money, latency and the error went. Zero budget: no API key, no
network. Swap ``MockLLM.complete`` for a real client and the same spans carry
real usage numbers.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from .tracer import Tracer

# Illustrative price table, USD per 1K tokens (input, output).
PRICES = {
    "mock-large": (0.003, 0.015),
    "mock-small": (0.0005, 0.0015),
}


@dataclass
class Completion:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    cost_usd: float


class MockLLM:
    """Deterministic stand-in: token counts derive from the prompt hash."""

    def __init__(self, tracer: Tracer, agent: str, model: str):
        self.tracer = tracer
        self.agent = agent
        self.model = model

    def complete(self, system: str, prompt: str, reply: str) -> Completion:
        digest = int(hashlib.md5((system + prompt).encode()).hexdigest()[:8], 16)
        input_tokens = 180 + digest % 420 + len(prompt.split())
        output_tokens = 60 + (digest >> 4) % 240 + len(reply.split())
        latency_ms = 240.0 + (digest % 900)
        price_in, price_out = PRICES[self.model]
        cost = input_tokens / 1000 * price_in + output_tokens / 1000 * price_out
        with self.tracer.span(
            f"{self.agent} chat", "gen_ai.chat",
            **{
                "agent.name": self.agent,
                "gen_ai.system": "mock",
                "gen_ai.request.model": self.model,
                "gen_ai.usage.input_tokens": input_tokens,
                "gen_ai.usage.output_tokens": output_tokens,
                "cost_usd": round(cost, 6),
                "simulated_latency_ms": latency_ms,
                # Prompts are truncated in traces on purpose: never ship
                # private prompts or secrets to a tracing backend.
                "prompt_preview": prompt[:80],
            },
        ):
            pass
        return Completion(reply, input_tokens, output_tokens, latency_ms, cost)


def _tool(tracer: Tracer, agent: str, name: str, args: dict, result: str,
          fail: bool = False) -> str:
    with tracer.span(
        f"{agent} tool:{name}", "gen_ai.tool",
        **{"agent.name": agent, "gen_ai.tool.name": name,
           "tool.args": json.dumps(args, sort_keys=True)[:120],
           "simulated_latency_ms": 90.0},
    ):
        if fail:
            raise TimeoutError(f"tool {name} timed out after 90ms (injected)")
    return result


def run_pipeline(task: str) -> Tracer:
    tracer = Tracer("multi-agent-budget-plan")
    with tracer.span("run_pipeline", "agent.run", task=task[:120]):
        planner = MockLLM(tracer, "planner", "mock-large")
        with tracer.span("planner", "agent.step", **{"agent.name": "planner"}):
            plan = planner.complete(
                "You plan.", task,
                "1) gather prices 2) compute options 3) review risks")

        researcher = MockLLM(tracer, "researcher", "mock-small")
        with tracer.span("researcher", "agent.step", **{"agent.name": "researcher"}):
            prices = _tool(tracer, "researcher", "price_lookup",
                           {"gpu": "A100-80GB"}, "A100 $2.50/h, H100 $3.95/h")
            research = researcher.complete(
                "You research.", f"{task}\nPlan: {plan.text}\nData: {prices}",
                "A100 is the value pick; H100 only for deadline pressure.")

        coder = MockLLM(tracer, "coder", "mock-small")
        with tracer.span("coder", "agent.step", **{"agent.name": "coder"}):
            # First attempt fails on purpose: the trace must show the error
            # span, its agent/tool, and the successful retry next to it.
            try:
                _tool(tracer, "coder", "calculator",
                      {"hours": 200, "rate": 2.5}, "", fail=True)
            except TimeoutError:
                pass
            total = _tool(tracer, "coder", "calculator",
                          {"hours": 200, "rate": 2.5}, "200h * $2.50 = $500")
            draft = coder.complete(
                "You compute.", f"{research.text}\nMath: {total}",
                "Budget: $500 for 200 A100 hours, checkpoint every 2h.")

        reviewer = MockLLM(tracer, "reviewer", "mock-large")
        with tracer.span("reviewer", "agent.step", **{"agent.name": "reviewer"}):
            reviewer.complete(
                "You review.", draft.text,
                "Approved. Add a spend cap and a fallback region.")
    return tracer
