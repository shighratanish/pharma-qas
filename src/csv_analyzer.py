"""Read manufacturing records and compute process checks deterministically."""

import numpy as np
import pandas as pd

VALIDATED_RANGES = {
    "Temperature (C)": (70, 80),
    "Humidity (%)": (20, 35),
    "Pressure (bar)": (2.5, 4.0),
    "Mixing Time (min)": (85, 105),
}


def canonical_id(value):
    return str(value).strip().casefold()


def load_batches(csv_path_or_buffer):
    try:
        df = pd.read_csv(csv_path_or_buffer, dtype=str, keep_default_na=False)
    except (UnicodeError, pd.errors.ParserError, pd.errors.EmptyDataError):
        raise ValueError("Use a readable UTF-8 CSV with a header and one row per batch.") from None
    df.columns = df.columns.str.strip()
    required = ["Batch No", *VALIDATED_RANGES, "Result"]
    missing = [column for column in required if column not in df]
    if missing:
        raise ValueError("Missing CSV columns: " + ", ".join(missing))
    if not isinstance(df.index, pd.RangeIndex):
        raise ValueError("The CSV contains rows with more fields than header columns.")
    if df.empty:
        raise ValueError("The CSV has no manufacturing records.")
    df["Batch No"] = df["Batch No"].str.strip()
    missing_ids = df["Batch No"].eq("") | df["Batch No"].str.contains(r"[\r\n\t]")
    if missing_ids.any():
        raise ValueError("Each CSV row needs a nonblank batch identifier on one line.")
    repeats = df["Batch No"].str.casefold().duplicated(keep=False)
    if repeats.any():
        raise ValueError("Duplicate batch identifiers: " + ", ".join(df.loc[repeats, "Batch No"].unique()[:5]))
    df["Result"] = df["Result"].str.strip().str.title()
    problems = []
    for column in VALIDATED_RANGES:
        values = pd.to_numeric(df[column], errors="coerce")
        invalid = ~np.isfinite(values)
        if column == "Humidity (%)":
            invalid |= ~values.between(0, 100)
        if column in ("Pressure (bar)", "Mixing Time (min)"):
            invalid |= values.lt(0)
        if column == "Temperature (C)":
            invalid |= values.lt(-273.15)
        if invalid.any():
            problems.append(f"{column} in {', '.join(df.loc[invalid, 'Batch No'].head(3))}")
        df[column] = values.astype(float)
    invalid_results = ~df["Result"].isin(["Pass", "Fail"])
    if invalid_results.any():
        problems.append("Result (use Pass or Fail) in " + ", ".join(df.loc[invalid_results, "Batch No"].head(3)))
    if problems:
        raise ValueError("Missing or invalid values: " + "; ".join(problems))
    return df


def analyze_batch(row, ranges=None):
    issues = []
    for param, (lo, hi) in (ranges or VALIDATED_RANGES).items():
        val = float(row[param])
        if lo <= val <= hi:
            continue
        direction, boundary = ("below", lo) if val < lo else ("above", hi)
        magnitude = round(abs(val - boundary), 10)
        issues.append({
            "parameter": param, "value": val, "range": (lo, hi), "direction": direction,
            "magnitude": magnitude, "message": f"{param} = {val:g} ({magnitude:g} {direction} {boundary:g})",
        })
    return ("FAIL" if issues else "PASS"), issues


def analyze_dataframe(df, ranges=None):
    results = []
    for _, row in df.iterrows():
        status, issues = analyze_batch(row, ranges)
        recorded = row["Result"]
        results.append({
            "batch_no": row["Batch No"], "computed_status": status, "csv_status": recorded,
            "issues": issues, "discrepancy": status.casefold() != recorded.casefold(),
        })
    return results


def summary_stats(df, results=None):
    if results is None:
        results = analyze_dataframe(df)
    total = len(df)
    passed = int(df["Result"].eq("Pass").sum())
    failed = int(df["Result"].eq("Fail").sum())
    return {
        "total_batches": total, "passed": passed, "failed": failed,
        "pass_pct": round(passed / total * 100, 1) if total else 0,
        "fail_pct": round(failed / total * 100, 1) if total else 0,
        "with_deviations": sum(bool(r["issues"]) for r in results),
        "multiple_deviations": sum(len(r["issues"]) > 1 for r in results),
        "discrepancies": sum(r["discrepancy"] for r in results),
        "frequencies": {p: sum(any(i["parameter"] == p for i in r["issues"]) for r in results)
                        for p in VALIDATED_RANGES},
        "parameters": df[list(VALIDATED_RANGES)].agg(["mean", "min", "max"]).round(3).to_dict(),
    }
