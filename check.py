"""Check discovery and results via MCP. Optionally supply a local HTTP URL."""
import asyncio
import hashlib
import json
import sys
from fastmcp import Client
from server import mcp


async def check_lab(client):
    async def read(tool, **args):
        result = (await client.call_tool(tool, args)).data
        assert result["synthetic"] and result["architecture"] == "ARCH-001" and result["revision"] == 2
        return result

    original = await read("get_architecture")
    # Canonical no-argument response from Stage 2, commit 072c027.
    assert hashlib.sha256(json.dumps(original, sort_keys=True).encode()).hexdigest() == (
        "ea59e5f778599182031aea9108e89e096737c9e0e87c1da4774d04d19693fbb0")
    workflows = {}
    for name, count in (("profile-default", 7), ("profile-preview", 8),
                        ("statement-no-notice", 12), ("notice-enabled", 2)):
        flow = workflows[name] = await read("get_architecture", workflow=name)
        assert flow["catalogue_service_count"] == 8 and flow["workflow"] == name
        assert [s["number"] for s in flow["steps"]] == list(range(1, count + 1))
        assert "L1" not in [p["id"] for p in flow["participants"]]
        assert flow["assumptions"] and flow["provenance"]
        if name != "profile-preview":
            assert "L1" not in json.dumps(flow) and "library" not in flow
    preview = workflows["profile-preview"]
    assert preview["participants"] == workflows["profile-default"]["participants"]
    assert [s["id"] for s in preview["participants"]] == ["A", "B", "C"]
    assert preview["steps"][1]["service_call"] == "AB"
    assert preview["steps"][6] == {"number": 7, "kind": "local_import", "from": "B3", "to": "L1"}
    assert preview["library"]["runs_in"] == "B" and preview["library"]["version"] == "1.2.0"
    assert "B->>B: 7. B3 to L1" in preview["sequence_mermaid"]
    assert "B3 -->|Local package call| L1" in preview["function_mermaid"]
    accepted, rejected = preview["examples"]
    assert accepted["helper_result"] == accepted["preview_label"] == "Mira Patel"
    assert rejected["helper_result"] == "rejected" and rejected["preview_label"] is None

    tool = "get_lab_evidence"
    first = await read(tool, view="observation")
    assert first["observation"]["id"] == "LAB-03" and "sanitize_label" not in json.dumps(first)
    doc = await read(tool, view="DOC-L1")
    assert "single-line" in doc["readme"] and doc["evidence_type"] == "developer claim"
    for card in ("claim-only", "same-review", "changed-build", "different-use"):
        answer = await read(tool, view="card", card_id=card)
        assert answer["card"]["id"] == card and "cards" not in answer
        comparison = answer["exact_comparison"]
        if card == "claim-only":
            assert comparison == {"artifact_match": None, "scope_match": None}
            for value in (first, doc, answer):
                assert "LAB-REVIEW" not in json.dumps(value) and "prior_review" not in value
            continue
        assert comparison == {"artifact_match": card != "changed-build",
                              "scope_match": card != "different-use"}
        prior = answer["prior_review"]
        assert prior["id"] == answer["card"]["review_id"] == "LAB-REVIEW-01"
        assert (prior["scope"] != answer["card"]["scope"]) == (card == "different-use")
        assert (prior["artifact"] != answer["card"]["artifact"]) == (card == "changed-build")
    for name, args in [("get_architecture", {"workflow": "unknown"}),
                       (tool, {"view": "all"}), (tool, {"view": "card"}),
                       (tool, {"view": "card", "card_id": "unknown"}),
                       (tool, {"view": "observation", "card_id": "same-review"})]:
        assert (await client.call_tool(name, args, raise_on_error=False)).is_error
    print("PASS Stage 2 map, 4 workflows, local import, preview outcomes, scoped LAB-03 evidence")


async def main():
    async with Client(sys.argv[1] if len(sys.argv) > 1 else mcp) as client:
        tools = await client.list_tools()
        assert len(tools) == 11 and {t.name for t in tools} == {
            "get_service_catalogue", "get_security_controls", "get_scanner_findings",
            "get_cloud_inventory", "get_service_documentation", "get_security_policies",
            "get_review_records", "get_architecture", "get_build_evidence", "get_lab_evidence", "get_review_summary"}
        assert all(t.annotations.read_only_hint for t in tools)
        await check_lab(client)
        services = (await client.call_tool("get_service_catalogue", {})).data
        controls = (await client.call_tool("get_security_controls", {})).data
        assert services["synthetic"] and controls["synthetic"]
        assert services["count"] == controls["count"] == 8
        assert controls["by_status"] == {"version_match": 3, "version_mismatch": 3, "missing": 2}
        repos = {s["id"]: s["repo"] for s in services["services"]}
        assert len(repos) == len(controls["registers"]) == 8
        for reg in controls["registers"]:
            assert repos.pop(reg["service_id"]) == reg["repository"]
            for c in reg["controls"]:
                approval = next((a for a in reg["approvals"] if a["id"] == c["approval_id"]
                                 and a["control_id"] == c["id"]), None)
                status = "missing" if not approval else (
                    "version_match" if approval["reviewed_version"] == c["declared_version"]
                    else "version_mismatch")
                assert status == c["evidence_status"]
        async def call(name, **kwargs):
            value = (await client.call_tool(name, kwargs)).data
            assert value["synthetic"] and value["snapshot"] == "MERIDIAN-02"
            return value

        summary = "get_review_summary"
        portfolio = await call(summary, report_at="2026-12-29T01:26:00Z")
        counts = portfolio["counts"]
        assert counts["services"] == counts["controls"] == 8 and counts["findings"] == 5
        assert counts["severity"] == {"WARNING": 3, "INFO": 2}
        assert counts["version_status"] == {"match": 3, "mismatch": 3, "missing": 2}
        assert counts["approval_requests"] == 5 and counts["follow_ups"] == 13
        assert counts["snapshot_freshness"] == {"fresh": 7, "stale": 1}
        assert counts["report_freshness"] == {"stale": 8}
        statement = await call(summary, case_id="CASE-002")
        assert statement["counts"]["approval_requests"] == 4
        assert (await call(summary, case_id="CASE-001"))["counts"]["approval_requests"] == 2
        assert (await call(summary, service_id="G", simulate_outage=True))["jira_status"] == "unavailable"
        for args in ({"service_id": "Z"}, {"case_id": "CASE-003"}, {"report_at": "yesterday"},
                     {"service_id": "B", "case_id": "CASE-001"}):
            assert (await client.call_tool(summary, args, raise_on_error=False)).is_error
        print("PASS two clocks, severity, five approval requests, case filters and Jira timeout")

        wiz = await call("get_cloud_inventory")
        assert wiz["source"] == "Wiz" and len(wiz["records"]) == 8
        assert all(r["source"] == "Wiz" and r["synthetic"] for r in wiz["records"])
        scans = await call("get_scanner_findings")
        assert scans["finding_count"] == 5 and scans["record_count"] == 8
        assert (await call("get_scanner_findings", service_id="B"))["finding_count"] == 0
        assert len((await call("get_architecture"))["service_calls"]) == 7
        policies = await call("get_security_policies")
        assert len(policies["policies"]) == 3
        for register in controls["registers"]:
            key = register["service_id"]
            async def one(name):
                result = await call(name, service_id=key)
                record, = result["records"]
                assert record["service_id"] == key
                return record
            doc = await one("get_service_documentation")
            build = await one("get_build_evidence")
            cloud = await one("get_cloud_inventory")
            ticket = await one("get_review_records")
            assert doc["repo"] == build["repository"] == register["repository"]
            assert build["id"] == cloud["build_id"]
            assert build["artifact_digest"] == cloud["artifact_digest"]
            assert ticket["approvals"] == register["approvals"]
            assert ticket["control_id"] == register["controls"][0]["id"]
        missing = await call("get_review_records", service_id="G")
        assert missing["status"] == "ok" and missing["records"][0]["approvals"] == []
        outage = await call("get_review_records", service_id="G", simulate_outage=True)
        assert outage["status"] == "unavailable" and "records" not in outage
        bad = await client.call_tool("get_service_documentation", {"service_id":"Z"}, raise_on_error=False)
        assert bad.is_error
        print("PASS", len(tools), "tools, 5 findings, scoped evidence, outage and invalid ID")
        print("PASS", services["count"], "services", controls["by_status"])


if __name__ == "__main__":
    asyncio.run(main())
