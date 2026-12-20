"""Session-local source evidence for overview, investigation, and question answering."""

from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
import re

from src.csv_analyzer import VALIDATED_RANGES, analyze_dataframe, canonical_id, summary_stats
from src.pdf_analyzer import incident_summary, split_by_batch


def fingerprint(data):
    return sha256(data).hexdigest()


def numerical_id(batch):
    match = re.fullmatch(r"(?:B)?(\d+)", batch, re.I)
    return (match[1].lstrip("0") or "0") if match else None


def find_batch(candidate, batch_ids):
    lookup = {canonical_id(batch): batch for batch in batch_ids}
    exact = lookup.get(canonical_id(candidate))
    if exact is not None:
        return exact
    number = numerical_id(candidate)
    if number is not None:
        matches = [batch for batch in batch_ids if numerical_id(batch) == number]
        if len(matches) == 1:
            return matches[0]
    return None


@dataclass
class BatchEvidence:
    record: dict
    process: dict
    log: dict = None
    classification: dict = None
    images: list = field(default_factory=list)
    incident: dict = None
    assessment: dict = None
    sop: list = field(default_factory=list)
    external: list = field(default_factory=list)

    @property
    def identifier(self):
        return self.record["Batch No"]

    @property
    def needs_review(self):
        return (self.process["discrepancy"] or self.log is None or
                self.log["result"] in ("Mixed", "Fail" if self.record["Result"] == "Pass" else "Pass") or
                bool(self.assessment and self.assessment["final_disposition"] == "Manual Review"))

    @property
    def category(self):
        return (self.incident or self.classification or {}).get("category", "Log unavailable")

    def compact(self, detail=1):
        result = {
            "Batch": self.identifier,
            "CSV parameters": {parameter: self.record[parameter] for parameter in VALIDATED_RANGES},
            "CSV recorded result": self.record["Result"],
            "Computed process result": self.process["computed_status"],
            "Process deviations": [issue["message"] for issue in self.process["issues"]],
            "CSV/computed status discrepancy": self.process["discrepancy"],
        }
        if self.log:
            result["PDF"] = {"result": self.log["result"], "reported incident": self.classification,
                             "excerpt": self.log["text"][:min(1300, int(750*detail))]}
        else:
            result["PDF"] = "No matched narrative"
        result["Visual inspections"] = [image.compact() for image in self.images[:max(1, int(2*detail))]]
        result["Image coverage"] = f"{sum(bool(i.result) for i in self.images)} inspected / {len(self.images)} assigned"
        if not self.images:
            result["Image coverage"] = "No batch-specific images assigned"
        if self.incident:
            result["Prior incident analysis"] = {k: v[:230] for k, v in self.incident.items()}
        if self.assessment:
            result["Prior AI disposition"] = self.assessment["final_disposition"]
            result["Prior AI reasoning"] = self.assessment["reasoning"][:300]
        return result


@dataclass
class ImageEvidence:
    name: str
    digest: str
    data: bytes
    prepared: bytes
    batch: str = None
    spec: dict = field(default_factory=dict)
    spec_source: str = "Unspecified"
    result: dict = None
    error: str = ""

    @property
    def defect(self):
        return bool(self.result and self.result["defect_type"] not in ("Normal", "Unclear"))

    def compact(self):
        return {
            "file": self.name[:120], "batch": self.batch, "expected": self.spec,
            "findings": ({key: value[:260] for key, value in self.result.items()}
                         if self.result else "Inspection unavailable or pending"),
        }


class EvidenceStore:
    def __init__(self, df, pdf_text, images, csv_name, pdf_name, progress=lambda message: None):
        self.df, self.images, self.csv_name, self.pdf_name = df, images, csv_name, pdf_name
        self.ranges = VALIDATED_RANGES
        progress("Analysing manufacturing parameters")
        results = analyze_dataframe(df, self.ranges)
        self.batches = {row["Batch No"]: BatchEvidence(row, result)
                        for row, result in zip(df.to_dict("records"), results)}
        progress("Associating CSV batches with PDF logs")
        self.unmatched_logs = {}
        for identifier, entry in split_by_batch(pdf_text, self.batches).items():
            target = find_batch(identifier, self.batches)
            if target is None:
                self.unmatched_logs[identifier] = entry
                continue
            batch = self.batches[target]
            if batch.log:
                status = entry["result"] if entry["result"] == batch.log["result"] else "Mixed"
                entry = {**entry, "text": batch.log["text"] + "\n\n" + entry["text"],
                         "result": status, "sections": batch.log["sections"] + entry["sections"]}
            if entry["text"]:
                batch.log = entry
                batch.classification = incident_summary(entry)
        progress("Calculating manufacturing statistics")
        self.stats = summary_stats(df, results)

    def sync_images(self):
        for batch in self.batches.values():
            batch.images.clear()
        for image in self.images:
            if image.batch in self.batches:
                self.batches[image.batch].images.append(image)

    def categories(self):
        return Counter(batch.category for batch in self.batches.values()
                       if batch.category not in ("None", "Unclassified", "Log unavailable"))
