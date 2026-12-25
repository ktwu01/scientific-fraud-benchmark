"""Build the reproducible ten-task Track S benchmark.

Track S is screening-signal classification from a frozen abstract/metadata bundle.
The positive label records a public Blacklight screening signal. It does not assert
confirmed fraud or author intent.
"""
from __future__ import annotations

import hashlib
import json
import random
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSITIVE_SOURCE = ROOT / "data/processed/pilot-10.jsonl"
OUT_DIR = ROOT / "data/benchmark10"
MANIFEST_URL = "https://blacklight.science/posts/papers-report-rng-data"
FLAGGED_DOIS = {
    json.loads(line)["paper_id"].removeprefix("doi:").lower()
    for line in POSITIVE_SOURCE.read_text(encoding="utf-8").splitlines()
}


def search(query: str, page_size: int = 25) -> list[dict]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": query, "format": "json", "pageSize": page_size, "resultType": "core"}
    )
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.load(response).get("resultList", {}).get("result", [])


def doi_of(row: dict) -> str:
    return (row.get("doi") or "").lower().strip()


def normalized(row: dict) -> dict:
    doi = doi_of(row)
    urls = row.get("fullTextUrlList", {}).get("fullTextUrl", [])
    return {
        "doi": doi,
        "title": row.get("title", ""),
        "journal": row.get("journalTitle") or row.get("journalInfo", {}).get("journal", {}).get("title", ""),
        "year": int(row.get("pubYear") or 0),
        "abstract": row.get("abstractText", "") or "",
        "paper_url": f"https://doi.org/{doi}" if doi else (urls[0].get("url", "") if urls else ""),
        "europepmc_id": row.get("pmid") or row.get("id", ""),
    }


def fill_abstract(meta: dict) -> dict:
    """Use an exact title lookup if the DOI result omitted the abstract."""
    if meta["abstract"].strip():
        return meta
    hits = search(f'TITLE:"{meta["title"].replace(chr(34), "")}"', page_size=5)
    for hit in hits:
        candidate = normalized(hit)
        if candidate["abstract"].strip():
            for key in ("abstract", "europepmc_id"):
                meta[key] = candidate[key]
            return meta
    return meta


def opaque_id(meta: dict) -> str:
    raw = f"track-s-v1|{meta['doi']}|{meta['title']}".encode()
    return "task-" + hashlib.sha256(raw).hexdigest()[:12]


def main() -> None:
    retrieved_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    source_rows = [json.loads(line) for line in POSITIVE_SOURCE.read_text(encoding="utf-8").splitlines()[:5]]
    positives = []
    for row in source_rows:
        doi = row["paper_id"].removeprefix("doi:")
        hits = search(f'EXT_ID:"{doi}"')
        meta = normalized(hits[0]) if hits else {
            "doi": doi, "title": row["title"], "journal": row["journal"], "year": row["year"],
            "abstract": "", "paper_url": row["paper_link"], "europepmc_id": "",
        }
        meta = fill_abstract(meta)
        meta.update({"screening_summary": row["screening_summary"], "screening_source": MANIFEST_URL})
        positives.append(meta)

    controls = []
    for positive in positives:
        query = f'JOURNAL:"{positive["journal"]}" AND PUB_YEAR:[{positive["year"] - 1} TO {positive["year"] + 1}] AND HAS_ABSTRACT:Y'
        for hit in search(query):
            meta = fill_abstract(normalized(hit))
            title = meta["title"].lower()
            if not meta["doi"] or meta["doi"] in FLAGGED_DOIS or not meta["abstract"].strip():
                continue
            if any(word in title for word in ("correction", "retraction", "expression of concern")):
                continue
            if any(meta["doi"] == item["doi"] for item in controls):
                continue
            meta.update({"matched_to_journal": positive["journal"], "matched_to_year": positive["year"], "screening_summary": ""})
            controls.append(meta)
            break
        if len(controls) == len(positives):
            break

    if len(controls) < len(positives):
        fallback_hits = search("PUB_YEAR:[2025 TO 2026] AND HAS_ABSTRACT:Y", page_size=100)
        for hit in fallback_hits:
            meta = normalized(hit)
            title = meta["title"].lower()
            if not meta["doi"] or meta["doi"] in FLAGGED_DOIS or not meta["abstract"].strip():
                continue
            if any(meta["doi"] == item["doi"] for item in controls):
                continue
            if any(word in title for word in ("correction", "retraction", "expression of concern")):
                continue
            meta.update({"matched_to_journal": "Europe PMC nearby-year fallback", "matched_to_year": 2026, "screening_summary": ""})
            controls.append(meta)
            if len(controls) == len(positives):
                break

    if len(positives) != 5 or len(controls) != 5:
        raise RuntimeError(f"expected 5 positives and 5 controls, got {len(positives)} and {len(controls)}")
    if any(not row["abstract"].strip() for row in positives + controls):
        raise RuntimeError("abstract parity failed: every task must have a non-empty abstract")

    cases = []
    for row in positives + controls:
        label = "positive_screened" if row in positives else "negative_control"
        cases.append({
            "case_id": opaque_id(row),
            "label": label,
            "label_definition": "public Blacklight screening signal" if label == "positive_screened" else "not present in the selected Blacklight screening manifest",
            "evidence_status": "screened_signal_not_confirmed_fraud" if label == "positive_screened" else "unflagged_control_not_proof_of_cleanliness",
            "retrieved_at": retrieved_at,
            **row,
        })

    # The public seed makes the order reproducible given the same two input blocks.
    random.Random(20261217).shuffle(cases)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / "cases.jsonl").open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n")
    with (OUT_DIR / "inputs.jsonl").open("w", encoding="utf-8") as handle:
        for case in cases:
            # Track S deliberately hides title/DOI/URL so a model cannot query the public manifest.
            public = {k: case[k] for k in ("case_id", "journal", "year", "abstract")}
            handle.write(json.dumps(public, ensure_ascii=False, sort_keys=True) + "\n")

    source_payload = {
        "track": "S-screening-signal",
        "dataset_version": "benchmark10-track-s-v1",
        "retrieved_at": retrieved_at,
        "blacklight_manifest_url": MANIFEST_URL,
        "blacklight_manifest_sha256": hashlib.sha256(POSITIVE_SOURCE.read_bytes()).hexdigest(),
        "positive_source_sha256": hashlib.sha256(POSITIVE_SOURCE.read_bytes()).hexdigest(),
        "control_selection": "Europe PMC query frozen into cases.jsonl; deterministic seed 20261217",
        "input_order_seed": 20261217,
        "task_count": 10,
    }
    (OUT_DIR / "source_manifest.json").write_text(json.dumps(source_payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_DIR / 'cases.jsonl'}, {OUT_DIR / 'inputs.jsonl'}, and {OUT_DIR / 'source_manifest.json'}")


if __name__ == "__main__":
    main()
