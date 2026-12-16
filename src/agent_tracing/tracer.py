"""Minimal agent tracer: span tree + token/cost/latency/error accounting.

Stdlib-only. If ``sentry_sdk`` is installed and ``SENTRY_DSN`` is set, every
span is mirrored to Sentry (op names follow the gen_ai.* convention used by
Sentry Agent Tracing); otherwise spans are kept locally and exported as JSON.
No network call is made without an explicit DSN.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Iterator, Optional

try:  # optional dependency, only used when a DSN is provided
    import sentry_sdk  # type: ignore
except Exception:  # pragma: no cover
    sentry_sdk = None  # type: ignore


@dataclass
class Span:
    name: str
    op: str
    span_id: str
    parent_id: Optional[str]
    start_ms: float
    attributes: dict[str, Any] = field(default_factory=dict)
    children: list["Span"] = field(default_factory=list)
    end_ms: Optional[float] = None
    status: str = "ok"
    error: Optional[dict[str, str]] = None

    @property
    def duration_ms(self) -> float:
        return (self.end_ms or self.start_ms) - self.start_ms

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "op": self.op,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "start_ms": round(self.start_ms, 3),
            "duration_ms": round(self.duration_ms, 3),
            "status": self.status,
            "error": self.error,
            "attributes": self.attributes,
            "children": [c.to_dict() for c in self.children],
        }

    def walk(self) -> Iterator["Span"]:
        yield self
        for child in self.children:
            yield from child.walk()


class Tracer:
    """One trace = one multi-agent run. Spans nest via a context stack."""

    def __init__(self, trace_name: str, sentry_dsn: Optional[str] = None):
        self.trace_name = trace_name
        self.trace_id = uuid.uuid4().hex
        self.root: Optional[Span] = None
        self._stack: list[Span] = []
        self._t0 = time.perf_counter()
        self._virtual_ms = 0.0  # simulated latency advances a virtual clock
        self.sentry_enabled = False
        dsn = sentry_dsn or os.environ.get("SENTRY_DSN")
        if dsn and sentry_sdk is not None:
            sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0)
            self.sentry_enabled = True

    def _now_ms(self) -> float:
        return (time.perf_counter() - self._t0) * 1000.0

    @contextlib.contextmanager
    def span(self, name: str, op: str, **attributes: Any) -> Iterator[Span]:
        parent = self._stack[-1] if self._stack else None
        span = Span(
            name=name,
            op=op,
            span_id=hashlib.md5(uuid.uuid4().bytes).hexdigest()[:16],
            parent_id=parent.span_id if parent else None,
            start_ms=max(self._now_ms(), self._virtual_ms),
            attributes=dict(attributes),
        )
        if parent is None:
            self.root = span
        else:
            parent.children.append(span)
        self._stack.append(span)
        sentry_cm = None
        if self.sentry_enabled:
            sentry_cm = sentry_sdk.start_span(op=op, name=name)
            sentry_cm.__enter__()
            for key, value in attributes.items():
                sentry_cm.set_data(key, value)
        try:
            yield span
        except Exception as exc:  # record, then re-raise for caller retry logic
            span.status = "error"
            span.error = {"type": type(exc).__name__, "message": str(exc)}
            if sentry_cm is not None:
                sentry_sdk.capture_exception(exc)
            raise
        finally:
            span.end_ms = max(self._now_ms(), span.end_ms or 0.0,
                              self._virtual_ms)
            # Simulated latency (mock models) is reported, not slept through.
            simulated = span.attributes.get("simulated_latency_ms")
            if simulated:
                span.end_ms = span.start_ms + max(span.duration_ms, float(simulated))
                self._virtual_ms = max(self._virtual_ms, span.end_ms)
            self._stack.pop()
            # Simulated child latency counts toward ancestors' wall time.
            for ancestor in self._stack:
                ancestor.end_ms = max(ancestor.end_ms or 0.0, span.end_ms)
            if sentry_cm is not None:
                for key, value in span.attributes.items():
                    sentry_cm.set_data(key, value)
                sentry_cm.__exit__(None, None, None)

    def export(self) -> dict[str, Any]:
        assert self.root is not None, "no spans recorded"
        return {
            "trace_id": self.trace_id,
            "trace_name": self.trace_name,
            "sentry_mirrored": self.sentry_enabled,
            "root": self.root.to_dict(),
        }

    def summary(self) -> dict[str, Any]:
        assert self.root is not None
        spans = list(self.root.walk())
        llm = [s for s in spans if s.op == "gen_ai.chat"]
        tools = [s for s in spans if s.op == "gen_ai.tool"]
        errors = [s for s in spans if s.status == "error"]

        def agg(items: list[Span], key: str) -> dict[str, dict[str, float]]:
            out: dict[str, dict[str, float]] = {}
            for s in items:
                bucket = out.setdefault(
                    str(s.attributes.get(key, "unknown")),
                    {"calls": 0, "input_tokens": 0, "output_tokens": 0,
                     "cost_usd": 0.0, "latency_ms": 0.0},
                )
                bucket["calls"] += 1
                bucket["input_tokens"] += s.attributes.get("gen_ai.usage.input_tokens", 0)
                bucket["output_tokens"] += s.attributes.get("gen_ai.usage.output_tokens", 0)
                bucket["cost_usd"] += s.attributes.get("cost_usd", 0.0)
                bucket["latency_ms"] += s.duration_ms
            return out

        slowest = max(llm + tools, key=lambda s: s.duration_ms)
        return {
            "trace_id": self.trace_id,
            "total_spans": len(spans),
            "llm_calls": len(llm),
            "tool_calls": len(tools),
            "errors": [
                {"span": s.name, "op": s.op, **(s.error or {})} for s in errors
            ],
            "input_tokens": sum(s.attributes.get("gen_ai.usage.input_tokens", 0) for s in llm),
            "output_tokens": sum(s.attributes.get("gen_ai.usage.output_tokens", 0) for s in llm),
            "total_cost_usd": round(sum(s.attributes.get("cost_usd", 0.0) for s in llm), 6),
            "wall_ms": round(self.root.duration_ms, 3),
            "by_agent": agg(llm, "agent.name"),
            "by_model": agg(llm, "gen_ai.request.model"),
            "slowest_span": {"name": slowest.name, "op": slowest.op,
                             "duration_ms": round(slowest.duration_ms, 3)},
        }
