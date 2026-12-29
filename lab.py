"""Read only the authored Stage 3A examples. No runtime inference."""
import json
from pathlib import Path
from typing import Literal

Workflow = Literal["profile-default", "profile-preview", "statement-no-notice", "notice-enabled"]
Card = Literal["claim-only", "same-review", "changed-build", "different-use"]
View = Literal["observation", "DOC-L1", "card"]

ROOT = Path(__file__).with_name("fixtures") / "lab"


def load(name):
    record = json.loads((ROOT / name).read_text(encoding="utf-8"))
    if record["synthetic"] is not True:
        raise ValueError("Expected synthetic lab data")
    return record


sequences = load("sequences.json")
preview = load("profile-preview.json")
packet = load("sanitizer-cards.json")
observation = load("observation.json")
readme = (ROOT / "meridian-display-controls/README.md").read_text(encoding="utf-8")
library = preview["library"]
scenarios = {s["id"]: s for s in sequences["scenarios"]}
cards = {c["id"]: c for c in packet["cards"]}


def validate(diagram, metadata):
    for doc in (preview, sequences):
        if (doc["architecture"], doc["revision"]) != (diagram["id"], diagram["revision"]) or (
            doc["architecture"], doc["revision"]) != (metadata["architecture"], metadata["revision"]):
            raise ValueError("Lab architecture mismatch")
    if not (library["version"] == "1.2.0" and library["runs_in"] == "B"
            and library["claim_id"] == "DOC-L1" and library["id"] == "L1"
            and all(library[k] in readme for k in ("version", "claim_id", "symbol"))):
        raise ValueError("Inconsistent library documentation")
    review = packet["prior_review"]
    if not (observation["observation"]["id"] == packet["item"] == preview["item"]
            == review["item"] == "LAB-03"):
        raise ValueError("Inconsistent lab item")
    if any(c["review_id"] not in (None, review["id"]) for c in cards.values()):
        raise ValueError("Unresolved review reference")
    base = scenarios[preview["extends"]]["steps"]
    if preview["steps"] != base[:-1] + [{"from": "B3", "to": "L1", "kind": "local_import"}] + base[-1:]:
        raise ValueError("Unexpected profile variant")
    edges = {(e["caller"], e["callee"], e.get("service_call")) for e in diagram["function_calls"]}
    for scenario in scenarios.values():
        for step in scenario["steps"]:
            if (step["from"], step["to"], step.get("service_call")) not in edges:
                raise ValueError("Unknown function call")


def architecture(diagram, workflow):
    expanded = workflow == preview["scenario"]
    base = scenarios[preview["extends"] if expanded else workflow]
    steps = preview["steps"] if expanded else base["steps"]
    used = {s[key] for s in steps for key in ("from", "to")}
    functions = [f for f in diagram["functions"] if f["id"] in used]
    services = {f["service"] for f in functions}
    participants = [s for s in diagram["services"] if s["id"] in services]
    result = {
        "workflow": workflow, "provenance": sequences["source"],
        "title": "Synthetic design · " + ("Profile preview" if expanded else base["title"]),
        "assumptions": base["assumptions"], "entry": base["entry"],
        "catalogue_service_count": len(diagram["services"]), "participants": participants,
        "functions": functions,
        "steps": [{"number": i, "kind": "service_call" if "service_call" in s else "local_call", **s}
                  for i, s in enumerate(steps, 1)],
    }
    if expanded:
        functions.append({"id": library["id"], "service": library["runs_in"],
                          "label": library["symbol"] + "()"})
        result.update(item=preview["item"], extends=preview["extends"], library=library,
                      examples=preview["examples"], provenance=preview["provenance"],
                      display="A3 displays the returned label on acceptance and omits it on rejection.")
    else:
        result["case"] = base["case"]
    result["function_mermaid"] = function_diagram(result)
    result["sequence_mermaid"] = sequence_diagram(result)
    return result


def function_diagram(result):
    lines = ["flowchart LR"]
    for service in result["participants"]:
        lines.append(f'    subgraph {service["id"]}["{service["name"]}"]')
        for fn in result["functions"]:
            if fn["service"] == service["id"]:
                origin = f' · {library["repo"]}' if fn["id"] == library["id"] else ""
                lines.append(f'        {fn["id"]}["{fn["id"]} · {fn["label"]}{origin}"]')
        lines.append("    end")
    for step in result["steps"]:
        arrow = "-->"
        if "service_call" in step:
            arrow = f'-. {step["service_call"]} .->'
        elif step["kind"] == "local_import":
            arrow = "-->|Local package call|"
        elif "condition" in step:
            arrow = f'-->|{step["condition"]}|'
        lines.append(f'    {step["from"]} {arrow} {step["to"]}')
    if "library" in result:
        lines.append("    style L1 fill:#ffedbd,stroke:#b7791f,color:#202020")
    return "\n".join(lines)


def sequence_diagram(result):
    lines = ["sequenceDiagram", "    title " + result["title"]]
    for service in result["participants"]:
        lines.append(f'    participant {service["id"]} as {service["name"]}')
    fn = {f["id"]: f for f in result["functions"]}
    for step in result["steps"]:
        src, dst = fn[step["from"]], fn[step["to"]]
        label = step.get("service_call", step["kind"])
        condition = f' [{step["condition"]}]' if "condition" in step else ""
        lines.append(f'    {src["service"]}->>{dst["service"]}: {step["number"]}. '
                     f'{src["id"]} to {dst["id"]} {dst["label"]} ({label}){condition}')
        if step["kind"] == "local_import":
            lines.append(f'    Note over B: Local package {library["repo"]} {library["version"]}')
    if "examples" in result:
        accepted, rejected = result["examples"]
        lines.extend(["    alt Accepted", f'    Note over A: A3 displays {accepted["preview_label"]}',
                      "    else Blank label rejected", "    Note over A: A3 omits label", "    end"])
    return "\n".join(lines)


def evidence(view, card_id):
    if (view == "card") != (card_id is not None):
        raise ValueError("Supply card_id only for the card view, exactly one at a time")
    if view == "observation":
        return observation
    if view == "DOC-L1":
        return {"source": library["documentation"], "claim_id": library["claim_id"],
                "evidence_type": "developer claim", "readme": readme}
    card = cards[card_id]
    comparison = {"artifact_match": None, "scope_match": None}
    result = {"card": card, "exact_comparison": comparison}
    if card["review_id"] is not None:
        prior = packet["prior_review"]
        result["prior_review"] = prior
        for field in ("artifact", "scope"):
            if prior.get(field) and card.get(field):
                comparison[field + "_match"] = prior[field] == card[field]
    return result
