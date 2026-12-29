"""Check discovery and results via MCP. Optionally supply a local HTTP URL."""
import asyncio
import sys
from fastmcp import Client
from server import mcp


async def main():
    async with Client(sys.argv[1] if len(sys.argv) > 1 else mcp) as client:
        tools = await client.list_tools()
        assert len(tools) == 9 and {t.name for t in tools} == {
            "get_service_catalogue", "get_security_controls", "get_scanner_findings",
            "get_cloud_inventory", "get_service_documentation", "get_security_policies",
            "get_review_records", "get_architecture", "get_build_evidence"}
        assert all(t.annotations.read_only_hint for t in tools)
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
