"""Two read-only MCP tools for the synthetic Meridian Bank review."""
import json
from collections import Counter
from pathlib import Path

from fastmcp import FastMCP

mcp = FastMCP("Meridian Bank")
data = json.loads(Path(__file__).with_name("snapshot.json").read_text(encoding="utf-8"))
if data["synthetic"] is not True:
    raise ValueError("Expected a synthetic snapshot")
metadata = {k: data[k] for k in ("synthetic", "architecture", "revision")}
read_only = {"readOnlyHint": True, "destructiveHint": False,
             "idempotentHint": True, "openWorldHint": False}


@mcp.tool(annotations=read_only)
def get_service_catalogue() -> dict:
    """List all synthetic Meridian Bank services, repository names, IDs and owners."""
    return {**metadata, "count": len(data["services"]), "services": data["services"]}


@mcp.tool(annotations=read_only)
def get_security_controls() -> dict:
    """List recorded controls and approvals for all Meridian services. Version match alone cannot establish security or scope."""
    counts = Counter(c["evidence_status"] for r in data["registers"] for c in r["controls"])
    return {**metadata, "count": sum(counts.values()), "by_status": dict(counts),
            "registers": data["registers"]}


if __name__ == "__main__":
    mcp.run()
