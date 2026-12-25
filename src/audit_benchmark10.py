"""Check the Track S input contract and measure two shortcuts offline."""
from __future__ import annotations

import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/benchmark10"
PUBLIC_FIELDS = {"case_id", "journal", "year", "abstract"}
POSITIVE = "positive_screened"
CONTROL = "negative_control"


def validate_inputs(cases: list[dict], inputs: list[dict], manifest: dict) -> None:
    if not isinstance(manifest, dict) or not all(isinstance(r, dict) for r in cases + inputs):
        raise ValueError("expected a manifest and records encoded as JSON objects")
    if len(cases) != 10 or len(inputs) != 10 or manifest.get("task_count") != 10:
        raise ValueError("expected ten Track S cases and inputs")
    if Counter(row.get("label") for row in cases) != {POSITIVE: 5, CONTROL: 5}:
        raise ValueError("expected five screened cases and five controls")
    if type(manifest.get("input_order_seed")) is not int:
        raise ValueError("expected an integer input_order_seed")

    seen = set()
    for index, (case, row) in enumerate(zip(cases, inputs), start=1):
        if set(row) != PUBLIC_FIELDS:
            raise ValueError(f"input {index}: unexpected or missing public fields")
        case_id = row["case_id"]
        if not isinstance(case_id, str) or not re.fullmatch(r"task-[0-9a-f]{12}", case_id):
            raise ValueError(f"input {index}: invalid case ID")
        if case_id in seen:
            raise ValueError(f"input {index}: duplicate case ID")
        seen.add(case_id)
        for field in ("journal", "abstract"):
            if not isinstance(row[field], str) or not row[field].strip():
                raise ValueError(f"input {index}: empty or invalid {field}")
        if type(row["year"]) is not int:
            raise ValueError(f"input {index}: invalid year")
        if any(row[key] != case.get(key) for key in PUBLIC_FIELDS):
            raise ValueError(f"input {index}: public fields or order differ from cases")


def replay_order(seed: int) -> list[str]:
    # Reproduce the builder's public v1 layout without reading the gold file.
    labels = [POSITIVE] * 5 + [CONTROL] * 5
    random.Random(seed).shuffle(labels)
    return labels


def journal_guess(journal: str) -> str:
    return POSITIVE if journal.istitle() else CONTROL


def audit(cases: list[dict], inputs: list[dict], manifest: dict) -> dict:
    validate_inputs(cases, inputs, manifest)
    seed = manifest["input_order_seed"]
    order = replay_order(seed)
    gold = {case["case_id"]: case["label"] for case in cases}

    def hits(records, predictions):
        return sum(
            gold[row["case_id"]] == guess
            for row, guess in zip(records, predictions, strict=True)
        )

    # Apply the same probes to transformed copies, without refitting either rule.
    by_id = sorted(inputs, key=lambda row: row["case_id"])
    journals = [row["journal"] for row in inputs]
    folded = [journal.casefold() for journal in journals]
    return {
        "input_contract": "pass",
        "n": len(inputs),
        "field_lengths": field_lengths(cases),
        "order_replay": {
            "seed": seed,
            "correct": hits(inputs, order),
            "correct_after_sort_by_id": hits(by_id, order),
        },
        "journal_istitle": {
            "correct": hits(inputs, map(journal_guess, journals)),
            "correct_after_casefold": hits(inputs, map(journal_guess, folded)),
        },
    }


def field_lengths(cases: list[dict]) -> dict:
    by_group = defaultdict(list)
    for case in cases:
        by_group[case["label"]].append(case)
    summary = {}
    for field in ("abstract", "journal", "year"):
        pos = [len(str(row[field])) for row in by_group[POSITIVE]]
        neg = [len(str(row[field])) for row in by_group[CONTROL]]
        summary[field] = {
            "positive_mean": sum(pos) / len(pos),
            "negative_mean": sum(neg) / len(neg),
            "positive_missing": pos.count(0),
            "negative_missing": neg.count(0),
        }
    return summary


def main() -> None:
    def read_rows(filename):
        text = (DATA / filename).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines()]

    try:
        cases = read_rows("cases.jsonl")
        inputs = read_rows("inputs.jsonl")
        manifest = json.loads((DATA / "source_manifest.json").read_text(encoding="utf-8"))
        report = audit(cases, inputs, manifest)
    except ValueError as error:
        raise SystemExit(f"Track S audit failed: {error}") from error
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
