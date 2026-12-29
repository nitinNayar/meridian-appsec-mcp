"""Deterministic review of the frozen Meridian snapshot. No external calls."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import re

POLICY = {"revision": "3B.1", "ids": ["POL-01", "POL-02", "POL-03"],
          "max_age_hours": 24, "closure": "human_only"}
APPROVAL = {"missing": "request_approval", "mismatch": "request_revision_review"}
SOURCES = ("scanner", "github", "builds", "deployments", "jira")


def utc(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)", value):
        raise ValueError("Expected a UTC timestamp such as 2026-12-29T01:26:00Z")
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def freshness(value, clock):
    try:
        age = clock - utc(value)
    except ValueError:
        return "unknown"
    if age < timedelta(0):
        return "unknown"
    return "stale" if age > timedelta(hours=POLICY["max_age_hours"]) else "fresh"


def unique(items):
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result


def approval_status(control, approvals):
    if not approvals and control["approval_id"] is None:
        return "missing", None
    if len(approvals) != 1:
        return "conflict", None
    approval = approvals[0]
    if (approval["id"] != control["approval_id"] or approval["control_id"] != control["id"]
            or not approval.get("reviewed_version")):
        return "conflict", None
    version = approval["reviewed_version"]
    return ("match" if version == control["declared_version"] else "mismatch"), version


class Review:
    """The current fixture has one control and one source record per service."""

    def __init__(self, data, records, context):
        self.context = context
        self.clock = utc(context["as_of"])
        self.services = {s["id"]: s for s in data["services"]}
        if len(self.services) != len(data["services"]) or not data["synthetic"]:
            raise ValueError("Invalid synthetic catalogue")
        if set(POLICY["ids"]) != {p["id"] for p in records["policies"]}:
            raise ValueError("Unexpected policy set")
        self.index = {sid: defaultdict(list) for sid in self.services}
        for source in (*SOURCES, "register"):
            entries = data["registers"] if source == "register" else records[source]
            for entry in entries:
                bucket = self.index[entry["service_id"]][source]
                if entry not in bucket:
                    bucket.append(entry)
        for index in self.index.values():
            if len(index["register"]) != 1 or len(index["register"][0]["controls"]) != 1:
                raise ValueError("Expected one unambiguous control register per service")

    def service_row(self, sid, report, outage):
        service = self.services[sid]
        index = self.index[sid]
        reg = index["register"][0]
        control, = reg["controls"]
        conflicts = []
        availability = {}

        def source(name):
            if name == "jira" and outage:
                availability[name] = "unavailable"
                return {}
            rows = index.get(name, [])
            if len(rows) == 1:
                availability[name] = "ok"
                return rows[0]
            availability[name] = "conflict" if rows else "missing"
            conflicts.append(name + "_" + availability[name])
            return {}

        scan, doc, build, cloud, jira = map(source, SOURCES)
        for name, record in (("register", reg), ("scanner", scan), ("github", doc),
                             ("builds", build), ("deployments", cloud)):
            if not record:
                continue
            if name != "deployments" and record.get("repo", record.get("repository")) != service["repo"]:
                conflicts.append(name + "_repository")
            if not reg.get("revision") or record.get("revision") != reg["revision"]:
                conflicts.append(name + "_revision")
        if build and cloud:
            if not build.get("id") or build["id"] != cloud.get("build_id"):
                conflicts.append("build_id")
            if not build.get("artifact_digest") or build["artifact_digest"] != cloud.get("artifact_digest"):
                conflicts.append("artifact_digest")
        if build and (build["control_id"] != control["id"] or
                      build["declared_control_version"] != control["declared_version"]):
            conflicts.append("build_control")
        if control["owner"] != service["owner"] or (jira and jira["owner"] != service["owner"]):
            conflicts.append("owner")

        approvals = unique(reg["approvals"])
        status, reviewed = approval_status(control, approvals)
        if status == "conflict":
            conflicts.append("register_approval")
        expected = "missing" if status == "missing" else "version_" + status
        if control["evidence_status"] != expected:
            conflicts.append("stored_status")
        if jira and (jira["control_id"] != control["id"] or unique(jira["approvals"]) != approvals):
            conflicts.append("jira_approval")
        approval_conflict = status == "conflict" or any(
            key.startswith("jira_") or key in {"stored_status", "build_control", "owner"}
            for key in conflicts)
        version = "unavailable" if outage else ("conflict" if approval_conflict else status)

        findings = []
        # Preserve distinct scanner records even when the source is inconsistent.
        results = unique([result for record in index.get("scanner", []) for result in record["results"]])
        for result in results:
            extra = result["extra"]
            meta = extra["metadata"]
            if meta["control_id"] != control["id"]:
                conflicts.append("finding_control")
            findings.append({"id": meta["finding_id"], "severity": extra["severity"],
                             "control_id": meta["control_id"]})

        observed = cloud.get("observed_at")
        row = dict(service_id=sid, owner=service["owner"], repository=service["repo"],
                   ticket=jira.get("ticket"), case_ids=jira.get("cases"),
                   findings=findings, scanner_status=availability["scanner"],
                   control_id=control["id"], approval_id=control["approval_id"],
                   declared_version=control["declared_version"], reviewed_version=reviewed,
                   register_status=status, version_status=version, scope_status="unverified",
                   sources=availability, conflicts=conflicts, build_id=build.get("id"),
                   deployment_id=cloud.get("id"), observed_at=observed,
                   exposure=cloud.get("exposure", "unknown"), access_control=cloud.get("access_control"),
                   enforcement=cloud.get("enforcement"), snapshot_freshness=freshness(observed, self.clock))
        if report:
            row["report_freshness"] = freshness(observed, report)
        actions = []
        if outage:
            actions.append("retry_jira")
        if conflicts or version == "conflict":
            actions.append("reconcile_sources")
        if version in APPROVAL:
            actions.append(APPROVAL[version])
        if (row.get("report_freshness", row["snapshot_freshness"]) != "fresh"
                or row["exposure"] == "unknown" or row["enforcement"] != "verified"):
            actions.append("refresh_cloud_observation")
        row["actions"] = actions
        return row

    def summary(self, service_id=None, case_id=None, report_at=None, simulate_outage=False):
        if service_id is not None and service_id not in self.services:
            raise ValueError("Unknown service")
        if case_id is not None and case_id not in {"CASE-001", "CASE-002"}:
            raise ValueError("Unknown case")
        if service_id is not None and case_id is not None:
            raise ValueError("Choose service_id or case_id, never both")
        report = utc(report_at) if report_at is not None else None
        if report and report < self.clock:
            raise ValueError("report_at precedes the snapshot")
        result = {**self.context, "policy": POLICY,
                  "jira_status": "unavailable" if simulate_outage else "ok"}
        if report:
            result["report_at"] = report_at
        ids = [service_id] if service_id else self.services
        if case_id:
            result["case_id"] = case_id
            if simulate_outage or any(len(i.get("jira", [])) != 1 for i in self.index.values()):
                return {**result, "status": "case_membership_unavailable", "counts": None,
                        "services": None, "follow_ups": None}
            ids = [sid for sid in ids if case_id in self.index[sid]["jira"][0]["cases"]]
        rows = [self.service_row(sid, report, simulate_outage) for sid in ids]
        groups = group_actions(rows)
        alerts = [finding for row in rows for finding in row["findings"]]
        counts = dict(services=len(rows), controls=len(rows), findings=len(alerts),
                      severity=dict(Counter(f["severity"] for f in alerts)),
                      follow_ups=len(groups),
                      approval_requests=sum(g["action"] in APPROVAL.values() for g in groups))
        for field in ("version_status", "snapshot_freshness", "scanner_status", "report_freshness"):
            if field != "report_freshness" or report:
                counts[field] = dict(Counter(row[field] for row in rows))
        partial = simulate_outage or any(r["conflicts"] for r in rows)
        return {**result, "status": "partial" if partial else "ok", "counts": counts,
                "services": rows, "follow_ups": groups}


def group_actions(rows):
    groups = {}
    for row in rows:
        for action in row["actions"]:
            key = (row["owner"], row["control_id"], row["declared_version"], action)
            group = groups.setdefault(key, dict(owner=key[0], control_id=key[1], declared_version=key[2],
                                                action=action, service_ids=[], case_ids=[], tickets=[],
                                                finding_ids=[]))
            group["service_ids"].append(row["service_id"])
            group["case_ids"].extend(row["case_ids"] or [])
            if row["ticket"]:
                group["tickets"].append(row["ticket"])
            group["finding_ids"].extend(f["id"] for f in row["findings"] if f["control_id"] == row["control_id"])
    for group in groups.values():
        for field in ("service_ids", "case_ids", "tickets", "finding_ids"):
            group[field] = sorted(set(group[field]))
    return list(groups.values())
