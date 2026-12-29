"""Local, self-contained scorecard. Render only allowlisted fields."""
import json
from html import escape


def show(value):
    return "—" if value is None else escape(str(value))


def money(value):
    return "Unavailable" if value is None else f"${value:.6f}"


def trace_link(tid):
    if not tid:
        return "—"
    return (f'<a href="https://platform.openai.com/logs/trace?trace_id={show(tid)}&amp;api=traces" '
            f'target="_blank" rel="noreferrer">{show(tid)}</a>')


def comparison(row):
    reasons = ", ".join(row.get("guard_reasons", [])) or "none"
    parts = [f'<p>Proposed <code>{show(row["proposed_action"])}</code> → '
             f'Displayed <code>{show(row["action"])}</code> · Guard issues: {show(reasons)}</p>']
    if row.get("diagnostics"):
        for key, title in [("proposed_citations", "Proposed citations"), ("required_ids", "Required IDs"),
                           ("missing_ids", "Missing IDs"), ("unexpected_ids", "Unexpected citations")]:
            value = row[key]
            text = "No proposal" if value is None else json.dumps(value, ensure_ascii=True)
            parts.append(f'<p>{title} <code>{show(text)}</code></p>')
    return "".join(parts)


def render(report, rows):
    offline = report["mode"] == "offline"
    banner = ("Offline rehearsal · Scripted SDK responses mirror Python. No model quality or API savings measured."
              if offline else "Live API · Costs use the supplied rate card. Confirm billed usage separately.")
    parts = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meridian Bank | Review evaluations</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f7fa;color:#183147;font:16px/1.5 system-ui}
main{max-width:1120px;margin:auto;padding:40px 22px}header{background:#103349;color:white;padding:28px;border-radius:14px}
h1{font-size:clamp(26px,4vw,40px);margin:10px 0}h2{margin-top:32px;font-size:21px}
small{font-weight:650;letter-spacing:1px}p{margin:10px 0}header p{color:#b8ede3}
table{border-collapse:collapse;width:100%;white-space:nowrap;text-align:left;font-size:14px}
td,th{padding:11px;border-bottom:1px solid #dde6ed}th{color:#486177;background:#eef3f7}
section,details{background:white;border:1px solid #dde6ed;border-radius:10px;overflow:auto;margin:8px 0}
summary{cursor:pointer;padding:14px;font-weight:600}details p{padding:0 14px;font-size:14px}
b{color:#096b58}.warn{color:#a63c15}code{font-size:13px}button{cursor:pointer;padding:9px 14px;background:white;
color:#163447;border:1px solid #b8c8d4;border-radius:6px;margin-right:6px}button:focus{outline:2px solid teal}
</style><main><header><small>MERIDIAN BANK &nbsp; / &nbsp; SYNTHETIC APPSEC</small>
<h1>Review decisions and call history</h1>''',
             f'<p>{banner}</p></header>']
    if report.get("diagnostics"):
        parts.append('<p class="warn">Synthetic diagnostics · Response storage and payload export requested. '
                     'Review citation details before sharing.</p>')
    if report["stopped"]:
        parts.append('<h2 class="warn">Incomplete run · Inspect failures or budget threshold</h2>')
    parts.append('''<h2>Comparison</h2><section><table><tr><th>Workflow</th><th>Runs</th>
<th>Scripted</th><th>Raw checks passed</th><th>Final checks passed</th><th>Fallbacks</th>
<th>API calls</th><th>Est. model cost</th></tr>''')
    for variant, item in report["variants"].items():
        parts.append(f'<tr><td>{show(variant)}</td>' + ''.join(f'<td>{item[k]}</td>' for k in
                     ("runs", "scripted", "raw_checks_passed", "final_checks_passed", "fallbacks",
                      "model_requests")) + f'<td>{money(item["estimated_usd"])}</td></tr>')
    parts.append('''</table></section><p>Raw checks include the retrieval path. Final checks score the displayed decision after safeguards.</p>
<h2>Inspect a run</h2><button onclick="filterRuns('')">All</button>
<button onclick="filterRuns('FINDING-004')">Document version</button>
<button onclick="filterRuns('ALT-03')">Jira outage</button>
<button onclick="filterRuns('flag')">Needs review</button>''')
    for row in rows:
        flagged = row["fallback"] or not row["final"]["correct"] or not row["raw"]["correct"]
        label = "Review" if flagged else "Pass"
        parts.append(f'''<details data-case="{show(row['case'])}" data-flag="{int(flagged)}">
<summary>{show(row['case'])} · {row['variant']} &nbsp; {show(row['action'])} &nbsp;
<b class="{'warn' if flagged else ''}">{label}</b> · {row['elapsed_ms']} ms</summary>
<p>Run <code>{row['run_id']}</code> · Trace <code>{trace_link(row['trace_id'])}</code></p>
{comparison(row)}
<p>Evidence {show(", ".join(row["citations"]))} · Failure {show(row["failure"])}</p>
<table><tr><th>Step</th><th>Start ms</th><th>Time ms</th><th>Transport</th><th>Outcome</th>
<th>Tokens (input / cached / output)</th><th>Est. cost</th></tr>''')
        for e in row["events"]:
            name = e.get("model", e["operation"])
            parts.append('<tr>' + ''.join(f'<td>{show(x)}</td>' for x in
                         (name, e["start_ms"], e.get("elapsed_ms"), e.get("transport"), e["outcome"],
                          e.get("tokens"))) + '<td>' +
                         (money(e.get("estimated_usd")) if e["operation"] == "model" else "—") + '</td></tr>')
        parts.append('</table></details>')
    parts.append('''</main><script>function filterRuns(id){document.querySelectorAll("details").forEach(d=>{
d.hidden=id==="flag"?d.dataset.flag!=="1":!!id&&d.dataset.case!==id;
d.open=!!id&&!d.hidden})}</script></html>''')
    return ''.join(parts)
