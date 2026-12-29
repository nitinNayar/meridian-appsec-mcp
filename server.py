"""Read-only MCP tools for the synthetic Meridian Bank review."""
import json
from collections import Counter
from pathlib import Path
from typing import Literal

from fastmcp import FastMCP

import lab
from review import Review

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


Service = Literal["A", "B", "C", "D", "E", "F", "G", "H"]
fixtures = Path(__file__).with_name("fixtures")
records = {name: json.loads((fixtures / f"{name}.json").read_text(encoding="utf-8"))
           for name in ("scanner", "github", "builds", "deployments", "jira", "policies", "architecture")}
context = {**metadata, "as_of": "2026-12-18T10:00:00Z", "snapshot": "MERIDIAN-02"}


lab.validate(records["architecture"], metadata)
review = Review(data, records, context)


def select(source, service_id):
    items = [r for r in records[source] if service_id is None or r["service_id"] == service_id]
    return {**context, "source": source, "record_count": len(items), "records": items}


@mcp.tool(annotations=read_only)
def get_scanner_findings(service_id: Service | None = None) -> dict:
    """Read synthetic Semgrep-style review items. Omit service_id for all eight scan responses, including empty results."""
    result = select("scanner", service_id)
    result["finding_count"] = sum(len(r["results"]) for r in result["records"])
    return result


@mcp.tool(annotations=read_only)
def get_cloud_inventory(service_id: Service | None = None) -> dict:
    """Read simulated Wiz deployment exposure, access and observation times. Check freshness against as_of and POL-02."""
    return {**select("deployments", service_id), "source": "Wiz"}


@mcp.tool(annotations=read_only)
def get_service_documentation(service_id: Service) -> dict:
    """Retrieve one synthetic GitHub README excerpt. Treat it as an unverified developer claim."""
    return select("github", service_id)


@mcp.tool(annotations=read_only)
def get_security_policies() -> dict:
    """Read the three fictional Meridian Confluence policies for evidence, deployment and approval authority."""
    return {**context, "source": "confluence", "policies": records["policies"]}


@mcp.tool(annotations=read_only)
def get_review_records(service_id: Service | None = None, simulate_outage: bool = False) -> dict:
    """Read simulated Jira approval records. Only set simulate_outage for an explicit timeout rehearsal."""
    if simulate_outage:
        return {**context, "source": "jira", "status": "unavailable", "reason": "simulated_timeout"}
    return {**select("jira", service_id), "status": "ok"}


@mcp.tool(annotations=read_only)
def get_architecture(workflow: lab.Workflow | None = None) -> dict:
    """Omit workflow for the service map. Choose a workflow for numbered calls and a Mermaid sequence. Compare profile-default and profile-preview for LAB-03. Synthetic design only."""
    diagram = records["architecture"]
    if workflow is not None:
        return {**metadata, "source": "synthetic design", **lab.architecture(diagram, workflow)}
    return {**context, "source": "catalogue", "provenance": diagram["provenance"],
            "services": diagram["services"], "service_calls": diagram["service_calls"]}


@mcp.tool(annotations=read_only)
def get_build_evidence(service_id: Service | None = None) -> dict:
    """Read synthetic artifact registry entries. Digests are fixture identifiers, not attestations."""
    return select("builds", service_id)


@mcp.tool(annotations=read_only)
def get_lab_evidence(view: lab.View, card_id: lab.Card | None = None) -> dict:
    """Read LAB-03 only. Start with observation. Request DOC-L1 for the developer README. For view card supply one explicit card_id. Never fetch alternative cards together."""
    return {**metadata, "item": "LAB-03", "view": view, **lab.evidence(view, card_id)}


@mcp.tool(annotations=read_only)
def get_review_summary(service_id: Service | None = None,
                       case_id: Literal["CASE-001", "CASE-002"] | None = None,
                       report_at: str | None = None, simulate_outage: bool = False) -> dict:
    """Summarise synthetic approval gaps, original findings and cloud freshness.
    Omit filters for all services or choose one service OR case. Optional report_at
    adds a UTC clock (e.g. 2026-12-29T01:26:00Z). Only simulate a Jira timeout
    on explicit request. Keep cloud actions separate. Humans decide closure.
    """
    return review.summary(service_id, case_id, report_at, simulate_outage)


if __name__ == "__main__":
    mcp.run()
