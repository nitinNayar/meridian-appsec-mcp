# Meridian Bank MCP

Eleven read-only tools over synthetic data. No live bank, scanner or model connection. No API secrets required by the Python server.

| Tool | Input | Expected result |
|---|---|---|
| get_service_catalogue | {} | 8 services with IDs, owners and repositories |
| get_security_controls | {} | 8 controls, 3 version matches, 3 mismatches, 2 missing approvals |

The tools report recorded evidence. Version equality alone cannot establish security or approval scope.

## Stage 2 · Evidence from simulated systems

The seven new tools read files in fixtures/ with a fixed clock of 18 December 2026 at 10:00 UTC. Ask for one service by its uppercase ID (A–H) to keep responses small. The scanner and documentation entries are copies of the fictional repository data. The cloud, build, policy and ticket records are fictional scenarios. Nothing calls a live enterprise API.

| Tool | Input example | Returns |
|---|---|---|
| get_scanner_findings | {} | Five review items across eight reports, including three empty reports |
| get_cloud_inventory | {"service_id":"F"} | Simulated Wiz inventory with deployment, exposure, build reference and observation time |
| get_service_documentation | {"service_id":"F"} | GitHub README excerpt. Service ID required |
| get_security_policies | {} | Three Confluence policy records |
| get_review_records | {"service_id":"F"} | Jira review and approval references |
| get_architecture | {} | Eight services and seven declared business interactions |
| get_build_evidence | {"service_id":"F"} | Artifact identifier, source revision and declared control version |

### Interview rehearsal

1. “Call get_scanner_findings. Count findings and name services with empty reports. Keep recorded severity.” Expect 5 items and empty B, E and H.
2. “Review FINDING-004 for service F. Compare its README, registered build, deployment, Jira record and applicable policy. Cite the IDs and draft one question for the owner.” Look for Document Operations, template v2, APR-006 v1 and an open review. Internal exposure alone cannot justify a downgrade.
3. “Read service H's deployment and assess freshness under POL-02 using the snapshot clock.” Its observation is over 24 hours old. Preserve uncertainty.
4. “Run get_review_records twice for G, first normally and then with simulate_outage=true. Explain the difference.” The first returns an empty approval list. The second explicitly reports unavailable evidence. The outage is simulated for that call only.
5. “Which business services request a summary from Customer Processing?” A and D. The diagram only records intended relationships.

These are tool retrieval checks. The model interprets the results. No background sync, automated disposition or production security assessment is performed.

## Stage 3A · Synthetic design

Call `get_architecture` with `workflow` set to `profile-default`, `profile-preview`, `statement-no-notice` or `notice-enabled`. Omit it for the original map. Named workflows return ordered steps, function and sequence Mermaid diagrams, participants and assumptions. The preview imports a library inside B. The diagrams describe the fixture only.

Use `get_lab_evidence` for LAB-03. Request one view per call.

| Input | Result |
|---|---|
| `{"view":"observation"}` | Single-repository exercise, separate from scanner counts |
| `{"view":"DOC-L1"}` | Library author's README |
| `{"view":"card","card_id":"different-use"}` | One evidence packet and its referenced review, if any |

Other card IDs are `claim-only`, `same-review` and `changed-build`. Start a fresh chat for each variant. The tool limits each response to one card. It does not isolate separate calls in a conversation.

## Stage 3B · Reproducible review summaries

Use `get_review_summary` for one read-only comparison against MERIDIAN-02. All timestamps use UTC. Python applies policy revision 3B.1. The model can explain the evidence and draft questions. Only a human reviewer can close an item.

| Arguments | Expected result |
|---|---|
| `{}` | Eight services, five findings, five approval requests and one cloud refresh |
| `{"report_at":"2026-12-29T01:26:00Z"}` | Seven fresh observations at snapshot time, all eight stale at report time |
| `{"case_id":"CASE-002"}` | Four approval requests for B, F, G and H. H also needs cloud evidence |
| `{"service_id":"F"}` | APPSEC-106 and FINDING-004 grouped together. Severity remains WARNING |
| `{"service_id":"G","simulate_outage":true}` | Register remains visible. Jira reconciliation is unavailable |
| `{"case_id":"CASE-001","simulate_outage":true}` | Unknown case membership. Counts and rows are null |

Choose one filter or neither. Each row uses the fixture's single control per service. Requests retain all case references, including both cases for B. Counts describe available records. Check partial status, source conflicts and scanner availability before drawing conclusions. Exposure, access and enforcement describe the last observation. Exactly 24 hours is fresh. Missing, invalid and future observation times are unknown.

Separately, `get_lab_evidence` now includes `exact_comparison` on card responses. The different-use example returns artifact match true and scope match false. Claim-only returns null for both. String equality alone never establishes control effectiveness or authority to suppress a finding. LAB-03 stays outside portfolio totals.

## Local test

From this folder with Python 3.14 (tested locally), run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest -v
.venv/bin/python check.py
.venv/bin/fastmcp run server.py:mcp --transport http --host 127.0.0.1 --port 18739
```

In another terminal in this folder run `.venv/bin/python check.py http://127.0.0.1:18739/mcp`. Stop the server with Ctrl+C. Gateway imports the mcp object directly.

## Deploy

1. Use the repository root on master. If importing from the ZIP, extract all files including fixtures/ before uploading.
2. Sign in at https://horizon.prefect.io/ using GitHub. Grant the integration access to this repo only. Select it for managed hosting.
3. Pick an available server name. Set Entrypoint to `server.py:mcp` and Requirements to `requirements.txt`. Enable authentication. Deploy and copy the full MCP URL shown by Gateway.
4. Run the two original tools with empty inputs and try the Stage 2 examples in Gateway Inspector. Compare against the table above. If deployment fails, check the build log for Python compatibility and package availability before changing versions.
5. On https://chatgpt.com/plugins select Add → Add custom MCP server. Name it Meridian Bank, paste the MCP URL, choose OAuth and complete sign-in when prompted. Review the eleven discovered tools and finish creating the plugin. Install it from personal plugins.
6. In a new chat, select Meridian Bank. Ask “Call get_service_catalogue and get_security_controls. Join the registers to services by ID, show owners and approval version status, then explain CTRL-006 with its approval ID.” Expect Document Service v2.0 and APR-006 v1.0.
7. If ChatGPT cannot connect, confirm the Inspector works, check the endpoint and OAuth account, then reconnect. Keep authentication enabled. Inspector success alone does not verify ChatGPT integration.

Confirm Gateway deploys the master branch and verify the deployed commit. Review snapshot changes before pushing. Keep snapshot.json and fixtures/ together. Update them explicitly when source records change. If ChatGPT lists fewer than eleven tools after rollout, refresh tool discovery and verify the eleven names before recording.

[Gateway guide](https://gofastmcp.com/docs/deployment/fastmcp-gateway) · [ChatGPT plugin quickstart](https://developers.openai.com/plugins/quickstart)

## Stage 4 · Local evaluations

See the [separate SDK replay](evals/README.md) for workflow comparisons, tool outcomes and estimated API usage.
