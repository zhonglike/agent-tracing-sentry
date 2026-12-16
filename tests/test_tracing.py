import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from agent_tracing import render_markdown, run_pipeline  # noqa: E402


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tracer = run_pipeline("Plan a 200-hour GPU rental budget")
        cls.summary = cls.tracer.summary()

    def test_four_agents_four_llm_calls(self):
        self.assertEqual(self.summary["llm_calls"], 4)
        self.assertEqual(set(self.summary["by_agent"]),
                         {"planner", "researcher", "coder", "reviewer"})

    def test_tool_calls_include_failed_attempt_and_retry(self):
        self.assertEqual(self.summary["tool_calls"], 3)  # lookup + fail + retry
        self.assertEqual(len(self.summary["errors"]), 1)
        self.assertIn("calculator", self.summary["errors"][0]["span"])
        self.assertEqual(self.summary["errors"][0]["type"], "TimeoutError")

    def test_tokens_and_cost_aggregate(self):
        self.assertGreater(self.summary["input_tokens"], 0)
        self.assertGreater(self.summary["output_tokens"], 0)
        self.assertGreater(self.summary["total_cost_usd"], 0)
        by_agent_cost = sum(b["cost_usd"] for b in self.summary["by_agent"].values())
        self.assertAlmostEqual(by_agent_cost, self.summary["total_cost_usd"], places=5)

    def test_span_tree_nesting(self):
        root = self.tracer.root
        self.assertEqual([c.name for c in root.children],
                         ["planner", "researcher", "coder", "reviewer"])
        coder_ops = [s.op for s in root.children[2].walk()]
        self.assertIn("gen_ai.tool", coder_ops)
        self.assertIn("gen_ai.chat", coder_ops)

    def test_export_is_json_serializable(self):
        payload = json.dumps(self.tracer.export())
        self.assertIn("gen_ai.chat", payload)
        self.assertIn("TimeoutError", payload)

    def test_report_sections(self):
        md = render_markdown(self.tracer)
        for section in ("Span tree", "Cost by agent", "Cost by model",
                        "Error localization"):
            self.assertIn(section, md)
        self.assertIn("planner", md)

    def test_wall_time_includes_simulated_latency(self):
        self.assertGreater(self.summary["wall_ms"], 3000)

    def test_deterministic(self):
        again = run_pipeline("Plan a 200-hour GPU rental budget").summary()
        self.assertEqual(again["input_tokens"], self.summary["input_tokens"])
        self.assertEqual(again["total_cost_usd"], self.summary["total_cost_usd"])


if __name__ == "__main__":
    unittest.main()
