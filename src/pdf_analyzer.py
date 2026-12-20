"""Extract text, match explicit batch headings, and retain source evidence."""

import re

import pdfplumber

if __package__:
    from src.csv_analyzer import canonical_id
else:
    from csv_analyzer import canonical_id

CATEGORIES = [
    "Power Outage", "Cooling System Failure", "HVAC Failure", "Pressure Valve Failure",
    "Sensor Calibration Error", "Mixer Malfunction", "Human Error",
    "Environmental Deviation", "None",
]
HEADING = re.compile(
    r"^[ \t]*Batch(?:[ \t]+(?:No\.?|ID|Number))?(?:[ \t]*[:#][ \t]*|[ \t]+)"
    r"(?P<id>[^\W_][\w./-]*(?:[ \t]+[\w./-]+)*?)"
    r"(?:(?:[ \t]*(?:[—–:|]|[ \t]-[ \t])[ \t]*|[ \t]+)(?P<result>Pass(?:ed)?|Fail(?:ed)?)"
    r"|[ \t]*:[ \t]*)?[ \t]*$", re.I | re.M,
)
CATEGORY_LINE = re.compile(r"^(?:Incident|Root Cause) Category[ \t]*:[ \t]*([^\n]+)", re.I | re.M)
SIGNALS = {
    "Power Outage": r"power (?:outage|loss|failure)|lost power",
    "Cooling System Failure": r"cooling (?:system |pump )?(?:failure|failed|malfunction)|chiller (?:failed|failure|fault)",
    "HVAC Failure": r"HVAC (?:unit )?(?:fail(?:ed|ure)|fault|malfunction)|air.handling (?:failure|failed)",
    "Pressure Valve Failure": r"(?:relief|pressure) valve.{0,30}(?:failed|stuck|failure|malfunction)",
    "Sensor Calibration Error": r"(?:sensor|thermocouple).{0,30}(?:mismatch|miscalibrat|calibration error|drift)",
    "Mixer Malfunction": r"mix(?:er|ing motor).{0,25}(?:failure|fault|malfunction|failed|stopped|stall)",
    "Human Error": r"operator error|human error|incorrect setpoint|incorrectly set|operator failed",
    "Environmental Deviation": r"environmental deviation|ambient (?:humidity|temperature).{0,25}(?:high|rose|spike)",
}


def extract_text(pdf_path_or_buffer):
    try:
        with pdfplumber.open(pdf_path_or_buffer) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    except Exception:
        raise ValueError("The PDF could not be read. Upload an unlocked, text-based manufacturing log.") from None


def split_by_batch(full_text, batch_ids=()):
    """Keep unmatched headings and repeated narratives visible for reconciliation."""
    known = {canonical_id(value): value for value in batch_ids}
    matches = [m for m in HEADING.finditer(full_text)
               if m["result"] or canonical_id(m["id"]) in known or " " not in m["id"]]
    entries = {}
    for ix, match in enumerate(matches):
        identifier = known.get(canonical_id(match["id"]), match["id"])
        end = matches[ix + 1].start() if ix + 1 < len(matches) else len(full_text)
        narrative = full_text[match.end():end].strip()
        status = match["result"]
        status = ("Pass" if status.casefold().startswith("pass") else "Fail") if status else None
        key = canonical_id(identifier)
        if key not in entries:
            entries[key] = {"id": identifier, "text": narrative, "result": status, "sections": 1}
        else:
            entry = entries[key]
            entry["text"] += f"\n\n{narrative}"
            entry["sections"] += 1
            if entry["result"] != status:
                entry["result"] = "Mixed"
    return {entry["id"]: entry for entry in entries.values()}


def incident_summary(entry):
    labels = [label.strip() for label in CATEGORY_LINE.findall(entry["text"])]
    categories = {category.casefold(): category for category in CATEGORIES}
    if labels:
        mapped = {categories.get(label.casefold(), "Other reported incident") for label in labels}
        category = mapped.pop() if len(mapped) == 1 else "Multiple reported categories"
        return {"category": category, "basis": "PDF incident label", "detail": ", ".join(labels)}
    candidates = []
    for category, pattern in SIGNALS.items():
        for match in re.finditer(pattern, entry["text"], re.I):
            before = re.split(r"[.!?]", entry["text"][:match.start()])[-1][-45:]
            after = entry["text"][match.end():match.end()+35]
            if not re.search(r"\b(?:no|not|without|ruled out|denied)\b", before, re.I) and not re.search(
                r"^(?:\s+\w+){0,4}\s+(?:ruled out|did not occur|was not observed)\b", after, re.I
            ):
                candidates.append(category)
                break
    if candidates:
        return {"category": candidates[0] if len(candidates) == 1 else "Multiple incident signals",
                "basis": "Narrative keyword match (unconfirmed)", "detail": ", ".join(candidates)}
    return {"category": "Unclassified", "basis": "No explicit category or supported keyword match", "detail": ""}


class PDFLogAnalyzer:
    """Compatibility interface for notebook users."""
    def __init__(self, groq_api_key=None):
        if __package__:
            from src.ai_client import AIClient
        else:
            from ai_client import AIClient
        self.client = AIClient(groq_api_key)

    def classify_entry(self, batch_no, entry_text, model=None):
        if __package__:
            from src.ai_reasoning import analyze_incident
        else:
            from ai_reasoning import analyze_incident
        context = {"batch": batch_no, "PDF narrative": entry_text[:2500]}
        result = analyze_incident(self.client, context, [], model=model)
        return {**result, "batch_no": batch_no, "recommendation": result["corrective_action"]}

    def analyze_all(self, entries, model=None):
        return {batch: self.classify_entry(batch, entry["text"], model) for batch, entry in entries.items()}
