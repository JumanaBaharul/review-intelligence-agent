"""Score the archived synthetic cases without provider access."""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from backend.domain import hash_json
from backend.excel import workbook
from scripts.sample import CASES, case


def measure():
    counts = Counter()
    times = []
    examples = []
    confusion = Counter()
    for i, (rid, _, _, sign, expected) in enumerate(CASES):
        r, _ = case(i)
        record = json.loads(Path(f"samples/runs/{rid}.json").read_text(encoding="utf8"))
        a = record["analysis"]
        times.append(record["seconds"])
        pred = {x["attribute_id"]: x["sentiment"] for x in a["attributes"]}
        overlap = expected.keys() & pred.keys()
        counts["TP"] += len(overlap)
        counts["FP"] += len(pred.keys() - overlap)
        counts["FN"] += len(expected.keys() - overlap)
        counts["matched_sign"] += sum(pred[k] == expected[k] for k in overlap)
        counts["overall"] += int(sign == a["overall_sentiment"])
        confusion[sign, a["overall_sentiment"]] += 1
        counts["provisional"] += sum(k.startswith("new:") for k in pred)
        for q in a["overall_evidence"] + [
            q for x in a["attributes"] for q in x["evidence"]
        ]:
            counts["spans"] += 1
            counts["exact"] += int(r.review_text[q["start"] : q["end"]] == q["quote"])
        print(
            rid,
            record["version"],
            record["dataset"][:8],
            round(record["seconds"], 3),
            a["overall_sentiment"],
            pred,
        )
        if rid in ("R101", "R107", "R103", "R102", "R105"):
            examples.append(
                dict(
                    a,
                    review_id=rid,
                    business=r.business.model_dump(),
                    processed_at=record["at"],
                )
            )
    print(counts, confusion)
    print("median", median(times), "nearest-rank p95", max(times))
    print("dataset", hash_json([list(x) for x in CASES]))
    Path("samples/ReviewLens-Sandbox.xlsx").write_bytes(workbook(examples))


if __name__ == "__main__":
    measure()
