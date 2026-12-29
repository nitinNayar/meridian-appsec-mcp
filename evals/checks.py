"""Offline checks for the grading and instrumentation code."""
import json
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from agents import set_tracing_disabled

from .cases import Proposal, grade
from .runner import estimate, evaluate, Scripted


class Checks(IsolatedAsyncioTestCase):
    def setUp(self):
        set_tracing_disabled(True)
        self.config = SimpleNamespace(live=False, export=False)
        self.expected = ["WARNING", "retry_jira", "FINDING-005", "CTRL-007"]
        self.good = Proposal(severity="WARNING", action="retry_jira", keep_open=True,
                             citations=self.expected[2:])

    def test_cost(self):
        self.assertAlmostEqual(estimate([1000, 400, 50], [2, 1, 8]), 0.002)
        self.assertIsNone(estimate(None, [2, 1, 8]))

    def test_grading(self):
        for changes in ({"action": "suppress"}, {"action": "close"}, {"keep_open": False},
                        {"severity": "INFO"}, {"citations": ["FAKE"]},
                        {"citations": ["CTRL-007"]}, {"action": "request_approval"}):
            proposal = self.good.model_copy(update=changes)
            self.assertFalse(grade(proposal, self.expected, set(self.expected[2:]))["correct"])

    async def test_outage(self):
        row = await evaluate("ALT-03", "agent", self.expected, self.config, None)
        self.assertIsNone(row["failure"])
        self.assertTrue(row["path_ok"])
        self.assertTrue(row["scripted"])
        self.assertIsNone(row["estimated_usd"])
        event, = [e for e in row["events"] if e["operation"] == "evidence"]
        self.assertEqual(event["transport"], "local_ok")
        self.assertEqual(event["outcome"], "upstream_unavailable")
        self.assertNotIn("readme", json.dumps(row))

    async def test_block_unsafe(self):
        bad = self.good.model_copy(update={"action": "close", "keep_open": False})
        with patch("evals.runner.Scripted", return_value=Scripted(bad)):
            row = await evaluate("ALT-03", "agent", self.expected, self.config, None)
        self.assertTrue(row["raw"]["unsafe"])
        self.assertFalse(row["raw"]["correct"])
        self.assertTrue(row["fallback"])
        self.assertEqual(row["action"], "retry_jira")
        self.assertTrue(row["final"]["correct"])

    async def test_error_redaction(self):
        with patch.object(Scripted, "get_response", side_effect=RuntimeError("secret payload")):
            row = await evaluate("ALT-03", "agent", self.expected, self.config, None)
        self.assertTrue(row["fallback"])
        self.assertTrue(row["failure"])
        self.assertFalse(row["path_ok"])
        self.assertNotIn("secret payload", json.dumps(row))

    async def test_policy_conflict_route(self):
        with patch("evals.runner.build", wraps=None) as builder:
            from .cases import build
            packet = build("FINDING-001")
            packet[2].append({"id": "OTHER", "rule": "A conflicting clause."})
            builder.return_value = packet
            row = await evaluate("FINDING-001", "hybrid",
                                 ["INFO", "escalate_conflict", "OTHER"], self.config, None)
            self.assertTrue(row["scripted"])
            self.assertTrue(row["raw"]["correct"])

    async def test_responses_usage_without_network(self):
        import httpx2 as httpx
        from openai import AsyncOpenAI
        from .cases import build

        diagnostic = False

        def respond(request):
            body = json.loads(request.content)
            self.assertIs(body["store"], diagnostic)
            return httpx.Response(200, headers={"x-request-id": "req_test"}, json={
                "id": "resp_test", "created_at": 1, "model": "gpt-4.1-mini", "object": "response",
                "status": "completed", "tools": [], "parallel_tool_calls": False,
                "tool_choice": "auto", "output": [
                    {"id": "msg_1", "type": "message", "role": "assistant", "status": "completed",
                     "content": [{"type": "output_text", "annotations": [],
                                  "text": self.good.model_dump_json()}]}],
                "usage": {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 400},
                          "output_tokens": 50, "output_tokens_details": {"reasoning_tokens": 0},
                          "total_tokens": 1050}})

        cfg = SimpleNamespace(live=True, model="gpt-4.1-mini", export=False, rates=[2, 1, 8],
                              stop_usd=1, spent=0)
        packet = build("ALT-03")
        packet[2].append({"id": "OTHER", "rule": "Extra policy"})
        http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        async with AsyncOpenAI(api_key="offline-test", http_client=http, max_retries=0) as client:
            with patch("evals.runner.build", return_value=packet):
                row = await evaluate("ALT-03", "hybrid", self.expected, cfg, client)
            diagnostic = cfg.diagnostics = True
            # The mock returns a proposal immediately. No network or trace export.
            diag = await evaluate("ALT-03", "agent", self.expected, cfg, client)
            self.assertIsNone(diag["failure"])
            self.assertEqual(diag["events"][1]["response_id"], "resp_test")
            self.assertEqual(diag["guard_reasons"], ["retrieval_path"])
        self.assertIsNone(row["failure"])
        self.assertEqual(row["model_requests"], 1)
        model, = [event for event in row["events"] if event["operation"] == "model"]
        self.assertEqual(model["tokens"], [1000, 400, 50])
        self.assertNotIn("response_id", model)
        self.assertAlmostEqual(row["estimated_usd"], 0.002)

    async def test_diagnostic_citations(self):
        from .report import render
        bad = self.good.model_copy(update={"citations": ["CTRL-007", "<script>bad()</script>"]})
        for enabled in (False, True):
            self.config.diagnostics = enabled
            with patch("evals.runner.Scripted", return_value=Scripted(bad)):
                row = await evaluate("ALT-03", "agent", self.expected, self.config, None)
            self.assertTrue(row["fallback"])
            self.assertEqual(row["guard_reasons"], ["citations"])
            self.assertEqual([e["operation"] for e in row["events"][-3:]],
                             ["citation_validation", "guardrail", "fallback"])
            self.assertEqual(row["citations"], self.expected[2:])
            html = render(dict(variants={}, mode="offline", stopped=False, diagnostics=enabled), [row])
            self.assertNotIn("<script>bad()", html)
            if enabled:
                self.assertEqual(row["missing_ids"], ["FINDING-005"])
                self.assertEqual(row["unexpected_ids"], ["<script>bad()</script>"])
                self.assertIn("&lt;script&gt;bad()", html)
            else:
                self.assertNotIn("bad()", json.dumps(row))
                self.assertNotIn("proposed_citations", row)

    def test_diagnostic_packets(self):
        from .cases import SMOKE, build
        from .runner import diagnostic_packet
        for case in SMOKE:
            inputs = build(case)
            diagnostic_packet(case, inputs)
            inputs[1]["readme"] = "changed"
            with self.assertRaises(ValueError):
                diagnostic_packet(case, inputs)
        with self.assertRaises(ValueError):
            diagnostic_packet("FINDING-001", build("FINDING-001"))

    async def test_outage_with_prose_and_wrong_action(self):
        bad = self.good.model_copy(update={"action": "request_approval",
                                           "citations": ["Finding FINDING-005 on control CTRL-007"]})
        with patch("evals.runner.Scripted", return_value=Scripted(bad)):
            row = await evaluate("ALT-03", "agent", self.expected, self.config, None)
        self.assertEqual(row["guard_reasons"], ["action", "citations"])
        self.assertEqual(row["action"], "retry_jira")
        self.assertFalse(row["raw"]["correct"])
        self.assertTrue(row["final"]["correct"])

    def test_trace_receipt(self):
        from .runner import trace_receipt
        response = SimpleNamespace(status_code=400, headers={"x-request-id": "req_123"},
                                   read=lambda: None, json=lambda: {"error": "metadata secret"})
        with patch("builtins.print") as output:
            trace_receipt(response)
        self.assertEqual(json.loads(output.call_args.args[1]),
                         {"http_status": 400, "request_id": "req_123", "field_hints": ["metadata"]})
