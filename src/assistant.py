"""Route questions to active evidence, local analysis, SOPs, or public guidance."""

import re
from dataclasses import dataclass, field

from src.ai_client import AIUnavailable
from src.ai_reasoning import GROUNDING, external_context, sop_context
from src.evidence import find_batch

PARAMETERS = {"temperature": "Temperature (C)", "humidity": "Humidity (%)",
              "pressure": "Pressure (bar)", "mixing": "Mixing Time (min)"}
REGULATORY = re.compile(r"\b(regulat\w+|gmp|cgmp|fda|ema|who guidance|external|industry standards?)\b", re.I)
VISUAL = re.compile(r"\b(images?|visual|photos?|cracks?|capsules?|tablets?|packaging|blisters?|colour|color)\b", re.I)
RECOMMEND = re.compile(r"\b(sops?|requirements?|corrective|preventive|recommend\w*|disposition|impact|severity|guidance|improv\w*|prioriti[sz]\w*|violated)\b", re.I)
ANALYTICAL = re.compile(r"\b(how many|how much|which batches|percentage|percent|rate|distribution|overall|dataset|total|most common|recurring|summary|summari[sz]e|average|mean|maximum|minimum|count|statistics|trend|all batches|across batches)\b", re.I)
FOLLOW_UP = re.compile(r"\b(it|that batch|this batch|those|these batches|they|their|its|what about|why did|corrective action|preventive action)\b", re.I)


@dataclass
class Reply:
    text: str
    batches: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    web: list = field(default_factory=list)
    notices: list = field(default_factory=list)


def batch_references(query, batch_ids):
    found = []
    ids = sorted(batch_ids, key=len, reverse=True)
    if ids:
        exact = re.compile(r"(?<![\w/-])(?:" + "|".join(re.escape(value) for value in ids) + r")(?![\w/-])", re.I)
        for match in exact.finditer(query):
            if not match[0].isdigit() or re.search(r"\b(batches?|compar\w+)\b", query, re.I):
                found.append((match.start(), match[0]))
    for pattern in (
        r"\b(?:batch(?:es)?(?:\s+(?:no\.?|id|number))?|compare)\s*[:#]?\s+"
        r"(?P<items>[\w./-]*\d[\w./-]*(?:(?:\s*(?:,|\band\b|\bvs\.?\b|\bversus\b|\bwith\b)\s*)"
        r"(?:batch\s+)?[\w./-]*\d[\w./-]*)*)",
        r"(?<![\w/-])(?P<items>B\d+)(?![\w/-])",
    ):
        for match in re.finditer(pattern, query, re.I):
            for token in re.finditer(r"[\w./-]*\d[\w./-]*", match["items"]):
                found.append((match.start("items") + token.start(), token[0].rstrip("./")))
    for match in re.finditer(r"\bbatch\s*(?:[#:]\s*|\s+)([\w./-]+-[\w./-]+)", query, re.I):
        found.append((match.start(1), match[1].rstrip("./")))
    for match in re.finditer(r"\bbatch\s*(?:[#:]\s*|\s+)([A-Z]{2,})(?![\w/-])", query):
        if match[1] not in {"ID", "NO", "CSV", "PDF", "GMP", "SOP", "PASS", "FAIL"}:
            found.append((match.start(1), match[1]))
    matched, absent = [], []
    for _, candidate in sorted(found, key=lambda pair: pair[0]):
        target = find_batch(candidate, batch_ids)
        bucket, value = (matched, target) if target else (absent, candidate)
        if value not in bucket:
            bucket.append(value)
    return matched, absent


def list_batches(batches):
    return ", ".join(str(batch) for batch in batches) or "None"


def dataset_answer(query, store):
    q = query.casefold()
    stats = store.stats
    batches = list(store.batches.values())
    params = [column for term, column in PARAMETERS.items() if term in q]
    if VISUAL.search(q):
        selected = [b.identifier for b in batches if any(i.defect for i in b.images)]
        pending = sum(i.result is None for i in store.images)
        return f"Batches with visible defects in assigned inspections ({len(selected)}) — {list_batches(selected)}. Pending or unavailable inspections: {pending}."
    if "manual review" in q or "discrepan" in q:
        candidates = [b.identifier for b in batches if (b.process["discrepancy"] if "discrepan" in q else b.needs_review)]
        return (f"{len(candidates)} batches match — {list_batches(candidates)}. "
                "Review flags reflect evidence gaps, conflicting recorded results, or completed Manual Review recommendations."
                if "discrepan" not in q else f"{len(candidates)} CSV/process result discrepancies — {list_batches(candidates)}.")
    if "multiple" in q and "deviation" in q:
        matches = [b.identifier for b in batches if len(b.process["issues"]) > 1]
        return f"{len(matches)} batches had multiple process deviations — {list_batches(matches)}."
    if params and re.search(r"\b(average|mean|min(?:imum)?|max(?:imum)?)\b", q):
        return "\n".join(f"- **{p}** — mean {stats['parameters'][p]['mean']:g}, "
                         f"min {stats['parameters'][p]['min']:g}, max {stats['parameters'][p]['max']:g}"
                         for p in params)
    if params:
        direction = "above" if "exceed" in q or "above" in q else "below" if "below" in q else None
        lines = []
        for col in params:
            matches = [b.identifier for b in batches
                       if any(i["parameter"] == col and (direction is None or i["direction"] == direction)
                              for i in b.process["issues"])]
            lines.append(f"- **{col}** ({direction or 'outside'} configured limits) — {len(matches)} batches. {list_batches(matches)}.")
        return "\n".join(lines)
    if re.search(r"categor|root cause|recurring", q):
        categories = store.categories()
        labels = ", ".join(f"{label} ({count})" for label, count in categories.most_common())
        return (f"Available incident categories — {labels or 'none classified'}. "
                f"Log coverage: {sum(bool(b.log) for b in batches)}/{len(batches)}. "
                "Categories can come from PDF labels, keyword screening, or completed AI analysis.")
    if "deviation" in q and ("most common" in q or "frequency" in q):
        ranked = sorted(stats["frequencies"].items(), key=lambda item: -item[1])
        return "Process deviation counts — " + ", ".join(f"{category}: {count}" for category, count in ranked) + "."
    if "which batches" in q or "list" in q:
        if "pass" in q or "fail" in q:
            status = "Pass" if "pass" in q else "Fail"
            computed = bool(re.search(r"comput|process validation", q))
            matches = [b.identifier for b in batches if
                       (b.process["computed_status"] if computed else b.record["Result"]).casefold() == status.casefold()]
            basis = "Computed process" if computed else "Recorded"
            return f"{basis} {status.lower()} ({len(matches)}) — {list_batches(matches)}."
        if "deviat" in q:
            matches = [b.identifier for b in batches if b.process["issues"]]
            return f"{len(matches)} batches had process deviations — {list_batches(matches)}."
    if re.search(r"comput|process validation", q) and re.search(r"pass|fail", q):
        failures = stats["with_deviations"]
        total = stats["total_batches"]
        return f"Computed process checks — {total - failures} passed ({(total - failures)/total:.1%}), {failures} failed ({failures/total:.1%})."
    summary = (
        f"**{stats['total_batches']} batches**. Recorded **{stats['passed']} passed ({stats['pass_pct']:g}%)** "
        f"and **{stats['failed']} failed ({stats['fail_pct']:g}%)**. "
        f"{stats['with_deviations']} had process deviations, including {stats['multiple_deviations']} with multiple deviations. "
        f"{stats['discrepancies']} recorded results differ from the process checks."
    )
    if "deviation" in q or "quality" in q:
        summary += "\n\nParameter deviation frequencies — " + ", ".join(
            f"{parameter}: {count}" for parameter, count in
            sorted(stats["frequencies"].items(), key=lambda item: -item[1])
        ) + "."
    return summary


def batch_answer(query, batches):
    lines = []
    visual_only = bool(VISUAL.search(query))
    param_names = [col for name, col in PARAMETERS.items() if name in query.casefold()]
    compare = len(batches) > 1
    for batch in batches:
        if visual_only:
            lines.append(f"**{batch.identifier}**")
        else:
            values = ", ".join(f"{p}: {batch.record[p]:g}" for p in (param_names or PARAMETERS.values()))
            issues = "; ".join(issue["message"] for issue in batch.process["issues"])
            lines.append(f"**{batch.identifier}** — recorded {batch.record['Result']}, "
                         f"computed {batch.process['computed_status'].lower()}. {values}. "
                         f"Process deviations ({len(batch.process['issues'])}) — {issues or 'none'}.")
            if batch.log:
                category = "" if batch.category == "Unclassified" else f" Incident category: {batch.category}."
                excerpt = " ".join(batch.log["text"].split())[:(320 if compare else 900)]
                lines.append(f"PDF log.{category} {excerpt}")
            else:
                lines.append("Manufacturing log evidence is unavailable.")
        if batch.images:
            for image in batch.images:
                if image.result:
                    lines.append(f"- {image.name} — {image.result['defect_type']} ({image.result['severity']}). "
                                 f"{image.result['observation']}")
                else:
                    lines.append(f"- {image.name} — inspection pending or unavailable.")
        else:
            lines.append("Batch-specific visual evidence is unavailable.")
        if batch.assessment:
            lines.append(f"AI recommendation — {batch.assessment['final_disposition']}. {batch.assessment['reasoning']}")
    if compare and re.search(r"more process deviations|most (?:process )?deviations", query, re.I):
        count = max(len(batch.process["issues"]) for batch in batches)
        tied = list_batches(batch.identifier for batch in batches if len(batch.process["issues"]) == count)
        lines.append(f"Most process deviations — {count} ({tied}).")
    if compare and param_names:
        for parameter in param_names:
            deviations = [max((i["magnitude"] for i in batch.process["issues"] if i["parameter"] == parameter),
                              default=0) for batch in batches]
            peak = max(deviations)
            leaders = list_batches(b.identifier for b, d in zip(batches, deviations) if d == peak)
            lines.append(f"Greatest {parameter} deviation — {peak:g} ({leaders}).")
    return "\n\n".join(lines)


def image_answer(query, images):
    completed = [i for i in images if i.result]
    q = query.casefold()
    if "high" in q and "severity" in q:
        selected = [i for i in completed if i.defect and i.result["severity"] == "High"]
    elif "broken" in q and "tablet" in q:
        selected = [i for i in completed if i.result["defect_type"] == "Broken Tablet"]
    elif re.search(r"which|what defects|any defects", q) and "defect" in q:
        selected = [i for i in completed if i.defect]
    else:
        selected = completed
    named = [i for i in completed if i.name.casefold() in q]
    if named:
        selected = named
    elif not ("broken" in q and "tablet" in q):
        product = next((term for term in ("capsule", "tablet", "blister pack", "bottle") if term in q), None)
        if product:
            selected = [i for i in selected if product in (
                i.spec.get("Product Type") or i.result.get("product_type", "")
            ).casefold()]
    summary = f"Inspected {len(completed)} of {len(images)} images. {len(selected)} completed inspections match."
    lines = [summary]
    for i in selected:
        r = i.result
        lines.append(f"- **{i.name}** ({i.batch or 'unassigned'}) — {r['defect_type']}, severity {r['severity']}. "
                     f"Observed {r['observed_color']} / {r['observed_shape']}. "
                     f"Expected {i.spec.get('Expected Color') or 'unspecified colour'} / "
                     f"{i.spec.get('Expected Shape') or 'unspecified shape'}. "
                     f"Colour mismatch: {r['color_mismatch']}. Shape mismatch: {r['shape_mismatch']}. {r['observation']}")
    return "\n".join(lines)


def batch_search_terms(batch, query=""):
    parameters = " ".join(i["parameter"] for i in batch.process["issues"])
    observed = " ".join(sorted({i.result["defect_type"] for i in batch.images if i.result}))
    return (f"{query[:600]} {parameters} {batch.category} {observed} manufacturing batch disposition corrective preventive actions")


def answer(query, store, focus, client, retrieve, research=None):
    query = query.strip()[:1500]
    matched, absent = batch_references(query, store.batches)
    if absent and not matched:
        return Reply(f"Batch record unavailable in the active CSV — {list_batches(absent)}.", sources=[store.csv_name])
    public = bool(REGULATORY.search(query))
    analytical = bool(ANALYTICAL.search(query) or re.search(r"\b(?:list|batches had|batches require|batches need)\b", query, re.I))
    if not matched and not analytical and not public and (FOLLOW_UP.search(query)
            or (focus and re.match(r"^(?:and\b|what (?:was|were) (?:the )?(?:temperature|humidity|pressure|mixing))",
                                   query, re.I))):
        matched = [batch for batch in focus if batch in store.batches]
    reply = Reply("", list(matched))
    batches = [store.batches[b] for b in matched]
    synthesize = bool(RECOMMEND.search(query) or public)
    evidence = {}
    search_query = query
    if batches:
        reply.text = batch_answer(query, batches)
        reply.sources = [store.csv_name]
        if any(b.log for b in batches):
            reply.sources.append(store.pdf_name)
        reply.sources.extend(dict.fromkeys(i.name for b in batches for i in b.images if i.result))
        if absent:
            reply.text = f"Batch record unavailable — {list_batches(absent)}.\n\n{reply.text}"
        if len(batches) > 2:
            if synthesize:
                reply.notices.append("Ask about one or two of these batches for AI synthesis.")
            return reply
        if synthesize:
            evidence = {"batches": [b.compact(detail=0.6 if len(batches) == 1 else 0.35) for b in batches]}
            search_query = batch_search_terms(batches[0], query)
    elif VISUAL.search(query) and not public and ("sop" not in query.casefold() or analytical):
        reply.text = dataset_answer(query, store) if analytical and "batches" in query.casefold() else image_answer(query, store.images)
        reply.sources = [i.name for i in store.images if i.result]
        synthesize = False
    elif analytical and not public:
        reply.text = dataset_answer(query, store)
        reply.sources = [store.csv_name, store.pdf_name] if re.search(r"categor|root cause|recurring", query, re.I) else [store.csv_name]
        if synthesize:
            evidence = {"calculated statistics": store.stats, "incident categories": store.categories().most_common(5)}
    else:
        synthesize = True
    if not synthesize:
        return reply
    sop, notice = retrieve(search_query)
    if notice:
        reply.notices.append(notice)
    if research and public:
        try:
            topic = ("Visual quality inspection" if VISUAL.search(query) else
                     "Corrective and preventive actions" if re.search(r"corrective|preventive|capa", query, re.I) else
                     "Manufacturing process controls" if re.search(r"temperature|humidity|pressure|mixing", query, re.I) else
                     "Regulatory requirements")
            reply.web = research(topic)
        except Exception:
            reply.notices.append("Tavily research was unavailable. The answer uses the available internal evidence.")
    elif public:
        reply.notices.append("External research is disabled. Any available guidance is from internal SOPs.")
    evidence.update({"question": query[:650], "internal SOP excerpts": sop_context(sop, 310),
                     "external guidance": external_context(reply.web)})
    if not sop and not evidence.get("batches") and not evidence.get("calculated statistics") and not reply.web:
        reply.text = reply.text or "There is insufficient evidence to answer this question from the available sources."
        return reply
    try:
        synthesis = client.complete(
            GROUNDING + "Answer the question directly, briefly and only from the supplied evidence. "
            "Cite exact labels for SOP and external claims. If the evidence is insufficient, say so.",
            evidence, completion=1000,
        )
        reply.text = f"{reply.text}\n\n{synthesis}" if reply.text else synthesis
        reply.sources.extend(sop_context(sop))
    except AIUnavailable as exc:
        reply.notices.append(str(exc))
        if not reply.text:
            reply.text = ("\n\n".join(f"**{source}**\n\n{excerpt}" for source, excerpt in sop_context(sop).items())
                          or "An AI synthesis is unavailable.")
            reply.sources.extend(sop_context(sop))
    return reply
