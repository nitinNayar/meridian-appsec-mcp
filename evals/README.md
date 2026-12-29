# Meridian · Agent evaluation replay

Use this separate local benchmark to compare structured review decisions on synthetic data. The production FastMCP server has no new dependencies or endpoints. The SDK calls local, case-scoped functions. Gateway and ChatGPT UI sessions are outside this trace.

| Workflow | Decision path |
|---|---|
| rules | Stage 3B Python checks plus the synthetic variations in cases.py |
| hybrid | Same rules, with a structured model proposal only when an extra policy document needs review |
| agent | The SDK offers two parameterless tools bound to the selected case. A model proposes a decision after reading evidence and policy. |

The guard checks the proposal against Python policy before display. Only a human can close a review. Keep raw errors visible even if the fallback passes. The scripted offline model exercises the SDK loop and returns the same proposal as Python. Its scores and latency cannot establish live model quality or savings.

## Offline replay

From the repository root, use Python 3.11+ and a separate environment. Keep results and reviewer labels outside the repository.

```sh
python3 -m venv ../.stage4-env
source ../.stage4-env/bin/activate
python -m pip install -r evals/requirements.txt
python -m unittest evals.checks -v
python -m evals.runner --key-file ../baselines/stage-4/expected.json --out ../replay-smoke
```

For a standalone clone, provide an independent JSON grading key. Each case maps to an array containing original severity, required action, then required citation IDs. The default smoke suite needs FINDING-004 and ALT-03. Obtain the values from a reviewer before running. The key is only used in grading. Unit tests need no key.

Open report.html in the new output folder. Expand the outage to see local transport success alongside upstream unavailability. The JSONL rows contain run IDs, steps, elapsed milliseconds, outcomes, allowed evidence identifiers and grades. No prompts or raw responses are saved in those rows. The three usage values are total input, cached input within that total, and output. Costs exclude hosting. The summary includes code and input hashes. A failed or interrupted run can have partial results.

- Smoke runs six workflows across two cases.
- `--suite dev` runs 30 across ten cases, keeping the last two variants reserved.
- `--suite full` runs 84 workflows across 12 cases including the two holdouts. Each hybrid and agent case runs three times. Repeats are not independent observations.

## Live runs

Use a separate OpenAI API project. Configure OPENAI_API_KEY in your local environment. Never commit it. Start with smoke. Add the following flags to the offline command with a new output directory. Supply your selected structured-output model, the applicable [per-million token prices](https://openai.com/api/pricing/) in USD and the date checked.

```sh
--live --model "$MODEL" --rates "$INPUT" "$CACHED_INPUT" "$OUTPUT" --rate-date "$RATE_DATE" --stop-usd "$STOP_USD"
```

The spend threshold stops subsequent requests after measured usage reaches it. A request can exceed the threshold. This is not a prepaid limit. The runner disables client retries and limits each workflow to four turns, three successful tool lookups and 60 seconds for the SDK run. Errors stop the suite. Missing costs stay unavailable. Compare the estimates with project billing separately.

Add `--export` only for an authorised synthetic trace export to OpenAI. By default tracing export is disabled. With export enabled, the SDK is configured to omit sensitive payloads. Check exported metadata and errors before sharing. Open the trace by its ID in the [Traces dashboard](https://platform.openai.com/traces) and compare the run ID with runs.jsonl. An ID alone does not confirm ingestion.

The grader checks exact citation membership, required IDs, severity, action, open status and tool coverage. It cannot judge prose quality. Policy variations use a synthetic extra-document flag for referral. The benchmark does not infer semantic agreement from policy text. Timings include local fixture loading. No ChatGPT subscription usage is inferred.

## Native trace walkthrough

Normal live runs keep response storage off. Add `--export` for payload-redacted SDK tracing. Each trace carries the local run ID, case, variant and policy revision. Open the linked trace from the local HTML report. The following custom spans explain the application decision.

| Span | What to inspect |
|---|---|
| Python policy check | Computes the fallback before the model runs |
| Model usage estimate | Per completed call, total input, cached subset, output, request ID and estimated USD |
| Lookup outcome | Local function success versus upstream unavailability |
| Citation validation | Missing and unexpected ID counts against the runtime policy and available evidence |
| Guardrail decision | Proposed action, tool path and rejection reasons |
| Deterministic fallback | Only present when Python substitutes its prepared decision |
| Evaluation outcome | Raw and final grades after the display decision, with no grading key in the prompt |

Usage and lookup spans are annotations. Read elapsed time from the model span or the usage metadata. Do not sum parent and child durations.

### Optional synthetic diagnostics

For a new paid two-case replay, append `--diagnostics` to the live command with `--export --suite smoke`. This requests API response storage and turns on model and function payload capture in OpenAI traces. It also records proposed citations, required IDs, missing IDs and unexpected values in the trace and local artifacts. Treat these artifacts as sensitive. Keep them out of Git and review them before sharing. The CLI rejects other suites and checks both synthetic packets against pinned hashes before the first request. Recheck the actual inputs before updating hashes.

Omit `--diagnostics` to return to redacted operation. Project data controls still apply. Enabling storage cannot restore details from earlier runs. The HTML comparison remains available even if the hosted response panel cannot load.

Run `python -m unittest evals.checks evals.trace_checks -v` in a separate process. Tests use local capture and mocked HTTP. No hosted trace or API credit is needed.

### Reading a diagnostic rerun

The terminal reports HTTP status per trace upload batch and a request ID when available. For HTTP 400, field hints show known field names found in the error. They cannot establish the cause. The diagnostic hook uses the pinned SDK's internal exporter client and omits the response body. A 2xx receipt indicates HTTP acceptance, without guaranteeing dashboard availability.

Check each agent row in runs.jsonl. A correct action with prose in the citations array fails the exact-ID check. If Jira is unavailable, null approval fields mean unknown and the expected action is retry_jira. The runner exits unsuccessfully when a raw check fails even if the Python fallback passes. Trace delivery is separate from those scores.
