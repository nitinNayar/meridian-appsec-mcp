# Meridian Bank MCP

Two read-only tools over synthetic data. No live bank, scanner or model connection. No API secrets required by the Python server.

| Tool | Input | Expected result |
|---|---|---|
| get_service_catalogue | {} | 8 services with IDs, owners and repositories |
| get_security_controls | {} | 8 controls, 3 version matches, 3 mismatches, 2 missing approvals |

The tools report recorded evidence. Version equality alone cannot establish security or approval scope.

## Local test

From this folder with Python 3.14 (tested locally), run

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python check.py
.venv/bin/fastmcp run server.py:mcp --transport http --host 127.0.0.1 --port 18739
```

In another terminal in this folder run `.venv/bin/python check.py http://127.0.0.1:18739/mcp`. Stop the server with Ctrl+C. Gateway imports the mcp object directly.

## Deploy

1. Use the repository root on master. If importing from the ZIP, extract the five files before uploading.
2. Sign in at https://horizon.prefect.io/ using GitHub. Grant the integration access to this repo only. Select it for managed hosting.
3. Pick an available server name. Set Entrypoint to `server.py:mcp` and Requirements to `requirements.txt`. Enable authentication. Deploy and copy the full MCP URL shown by Gateway.
4. Run both tools with empty inputs in Gateway Inspector. Compare against the table above. If deployment fails, check the build log for Python compatibility and package availability before changing versions.
5. On https://chatgpt.com/plugins select Add → Add custom MCP server. Name it Meridian Bank, paste the MCP URL, choose OAuth and complete sign-in when prompted. Review the two discovered tools and finish creating the plugin. Install it from personal plugins.
6. In a new chat, select Meridian Bank. Ask “Call both Meridian Bank tools. Join the registers to services by ID, show owners and approval version status, then explain CTRL-006 with its approval ID.” Expect Document Service v2.0 and APR-006 v1.0.
7. If ChatGPT cannot connect, confirm the Inspector works, check the endpoint and OAuth account, then reconnect. Keep authentication enabled. Inspector success alone does not verify ChatGPT integration.

Confirm Gateway deploys the master branch and verify the deployed commit. Review snapshot changes before pushing. The deployed copy contains only architecture metadata, service records and control registers. Update snapshot.json explicitly when the source fixtures change.

[Gateway guide](https://gofastmcp.com/docs/deployment/fastmcp-gateway) · [ChatGPT plugin quickstart](https://developers.openai.com/plugins/quickstart)
