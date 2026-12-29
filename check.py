"""Check discovery and results via MCP. Optionally supply a local HTTP URL."""
import asyncio
import sys
from fastmcp import Client
from server import mcp


async def main():
    async with Client(sys.argv[1] if len(sys.argv) > 1 else mcp) as client:
        tools = await client.list_tools()
        assert len(tools) == 2 and {t.name for t in tools} == {
            "get_service_catalogue", "get_security_controls"}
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
        print("PASS", services["count"], "services", controls["by_status"])


if __name__ == "__main__":
    asyncio.run(main())
