"""Regression tests use private copies of the synthetic snapshot."""
from copy import deepcopy
from unittest import TestCase

from review import Review, freshness, utc
from server import data, records, context

REPORT = "2026-12-29T01:26:00Z"


class ReviewTests(TestCase):
    def setUp(self):
        self.sources = deepcopy(records)
        self.snapshot = deepcopy(data)

    def summary(self, **kwargs):
        return Review(self.snapshot, self.sources, context).summary(**kwargs)

    def row(self, service="A", **kwargs):
        row, = self.summary(service_id=service, **kwargs)["services"]
        return row

    def test_clocks(self):
        clock = utc(context["as_of"])
        self.assertEqual(freshness("2026-12-17T10:00:00Z", clock), "fresh")
        self.assertEqual(freshness("2026-12-17T09:59:59Z", clock), "stale")
        for value in [None, "bad", "2026-12-18T10:00:01Z", "2026-12-18T09:00:00"]:
            self.assertEqual(freshness(value, clock), "unknown")
        for value in ["bad", "2026-12-16T01:00:00Z", "2026-12-29T01:26:00+01:00"]:
            with self.assertRaises(ValueError):
                self.summary(report_at=value)
        self.assertNotIn("report_freshness", self.row())
        counts = self.summary(report_at=REPORT)["counts"]
        self.assertEqual(counts["snapshot_freshness"], {"fresh": 7, "stale": 1})
        self.assertEqual(counts["report_freshness"], {"stale": 8})
        self.assertEqual(self.row("H")["exposure"], "unknown")

    def test_separate_cloud_and_approval(self):
        self.sources["deployments"][5].pop("observed_at")
        row = self.row("F")
        self.assertEqual(row["snapshot_freshness"], "unknown")
        self.assertEqual(row["version_status"], "mismatch")
        self.assertEqual(row["actions"], ["request_revision_review", "refresh_cloud_observation"])
        self.assertEqual(row["scope_status"], "unverified")

    def test_grouping(self):
        self.sources["jira"].append(deepcopy(self.sources["jira"][1]))
        for case, expected in [(None, 5), ("CASE-001", 2), ("CASE-002", 4)]:
            result = self.summary(case_id=case)
            self.assertEqual(result["counts"]["approval_requests"], expected)
            shared, = [g for g in result["follow_ups"] if "APPSEC-102" in g["tickets"]]
            self.assertEqual(shared["case_ids"], ["CASE-001", "CASE-002"])
        self.assertEqual(self.row("D")["findings"][0]["id"], "FINDING-003")
        f, = self.summary(service_id="F")["follow_ups"]
        self.assertEqual(f["finding_ids"], ["FINDING-004"])
        self.assertEqual(self.row("F")["findings"][0]["severity"], "WARNING")
        self.assertEqual(len(self.summary(service_id="F", report_at=REPORT)["follow_ups"]), 2)

    def test_timeout(self):
        self.assertEqual(self.row("G")["version_status"], "missing")
        g = self.row("G", simulate_outage=True)
        self.assertEqual(g["version_status"], "unavailable")
        self.assertEqual(g["register_status"], "missing")
        self.assertIsNone(g["ticket"])
        self.assertEqual(self.summary(simulate_outage=True)["counts"]["approval_requests"], 0)
        self.assertIsNone(self.summary(case_id="CASE-002", simulate_outage=True)["counts"])

    def test_conflicts(self):
        for source, key in [("builds", "artifact_digest"), ("jira", "owner"),
                            ("github", "revision"), ("scanner", "repository"),
                            ("builds", "declared_control_version"), ("deployments", "build_id")]:
            with self.subTest(source=source, key=key):
                original = self.sources[source][0][key]
                self.sources[source][0][key] = "changed"
                self.assertTrue(self.row()["conflicts"])
                self.sources[source][0][key] = original
        self.sources["jira"][0]["approvals"][0]["reviewed_version"] = "3.0"
        self.assertEqual(self.row()["version_status"], "conflict")

    def test_duplicate_and_absent(self):
        self.sources["scanner"].append(dict(self.sources["scanner"][0], revision="other"))
        self.assertIn("scanner_conflict", self.row()["conflicts"])
        self.assertEqual(self.row("B")["scanner_status"], "ok")
        self.sources["scanner"].pop(1)
        self.assertEqual(self.row("B")["scanner_status"], "missing")
        self.snapshot["registers"][1]["controls"][0]["evidence_status"] = "version_match"
        self.assertEqual(self.row("B")["register_status"], "mismatch")
        self.assertIn("stored_status", self.row("B")["conflicts"])
