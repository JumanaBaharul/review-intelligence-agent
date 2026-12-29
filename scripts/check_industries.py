"""Explicitly opt in to five synthetic provider requests. No analysis writes."""

import argparse
import time

from backend.domain import Review, taxonomy
from backend.jobs import uid
from backend.provider import MODEL, VERSION, Failure, infer
from scripts.sample import business

PROBES = [
    ("taste", "The soup tasted delicious.", "Positive"),
    ("cleanliness", "The hospital floors were filthy.", "Negative"),
    (
        "product_availability",
        "I was disappointed that the jacket was out of stock.",
        "Negative",
    ),
    ("charges", "I hated the unexpected maintenance charges.", "Negative"),
    ("repair_cost", "The repair cost was surprisingly affordable.", "Positive"),
]


def check():
    print(MODEL, VERSION, flush=True)
    passed = 0
    for i, (key, quote, expected) in enumerate(PROBES):
        b = business(i)
        r = Review(business=b, review_id=f"probe-{i}", review_text=quote, source="api")
        snap = dict(
            nodes=taxonomy(b, []), business=b.model_dump(), languages=["en", "ta", "hi"]
        )
        assert key in snap["nodes"]
        while True:
            try:
                data = infer(r, snap, uid())
            except Failure as exc:
                if exc.code == "COOLDOWN" and not exc.spent and exc.delay < 120:
                    time.sleep(exc.delay)
                    continue
                print(b.business_category, exc.code, flush=True)
                break
            labels = {a["attribute_id"]: a["sentiment"] for a in data["attributes"]}
            passed += int(
                data["overall_sentiment"] == expected and labels.get(key) == expected
            )
            print(b.business_category, data["overall_sentiment"], labels, flush=True)
            break
    print(f"{passed}/{len(PROBES)} matched")
    return passed == len(PROBES)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    raise SystemExit(0 if check() else 1)
