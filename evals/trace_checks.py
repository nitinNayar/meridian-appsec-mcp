"""Run in a dedicated test process. The in-memory processor replaces SDK exporters."""
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from agents import TracingProcessor, set_trace_processors, set_tracing_disabled

from .cases import Proposal
from .runner import Recorder, Scripted, evaluate


class Capture(TracingProcessor):
    def __init__(self):
        self.spans = []

    def on_span_end(self, span):
        self.spans.append(span.export())

    def on_trace_start(self, trace):
        self.metadata = trace.export()["metadata"]

    def on_trace_end(self, trace):
        pass

    def on_span_start(self, span):
        pass

    def shutdown(self):
        pass

    def force_flush(self):
        pass


class NativeTraceTests(IsolatedAsyncioTestCase):
    async def test_exported_decision(self):
        for enabled in (False, True):
            capture = Capture()
            set_trace_processors([capture])
            set_tracing_disabled(False)
            self.addCleanup(set_tracing_disabled, True)
            cfg = SimpleNamespace(export=True, live=False, diagnostics=enabled)
            bad = Proposal(severity="WARNING", action="retry_jira",
                           citations=["FINDING-005", "BAD-ID"], keep_open=True)
            with patch("evals.runner.Scripted", return_value=Scripted(bad)):
                row = await evaluate("ALT-03", "agent", ["WARNING", "retry_jira",
                                                         "FINDING-005", "CTRL-007"], cfg, None)
            self.assertFalse(row["failure"])
            self.assertEqual(capture.metadata["diagnostics"], str(enabled).lower())
            self.assertTrue(all(isinstance(v, str) for v in capture.metadata.values()))
            self.assertEqual({s["trace_id"] for s in capture.spans}, {row["trace_id"]})
            custom = [s["span_data"] for s in capture.spans if s["span_data"]["type"] == "custom"]
            by_name = {s["name"]: s["data"] for s in custom}
            self.assertEqual(by_name["Citation validation"]["missing_count"], 1)
            self.assertEqual(by_name["Guardrail decision"]["reasons"], ["citations"])
            self.assertEqual(by_name["Deterministic fallback"]["action"], "retry_jira")
            self.assertFalse(by_name["Evaluation outcome"]["raw_pass"])
            self.assertTrue(by_name["Evaluation outcome"]["final_pass"])
            outcomes = [s["data"]["outcome"] for s in custom if s["name"] == "Lookup outcome"]
            self.assertEqual(outcomes, ["upstream_unavailable", "ok"])
            self.assertEqual("BAD-ID" in json.dumps(capture.spans), enabled)

    async def test_usage_span(self):
        from agents import trace
        from time import perf_counter
        capture = Capture()
        set_trace_processors([capture])
        set_tracing_disabled(False)
        self.addCleanup(set_tracing_disabled, True)
        cfg = SimpleNamespace(model="test", live=True, rates=[2, 1, 8], stop_usd=1, spent=0)
        hooks = Recorder(cfg, perf_counter())
        usage = SimpleNamespace(requests=1, input_tokens=1000, output_tokens=50,
                                input_tokens_details=SimpleNamespace(cached_tokens=400),
                                request_usage_entries=[])
        with trace("Test usage"):
            await hooks.on_llm_start(None, None, None, None)
            await hooks.on_llm_end(None, None, SimpleNamespace(usage=usage, request_id="req_test"))
        span, = capture.spans
        self.assertEqual(span["span_data"]["name"], "Model usage estimate")
        self.assertEqual(span["span_data"]["data"]["estimated_usd"], 0.002)
