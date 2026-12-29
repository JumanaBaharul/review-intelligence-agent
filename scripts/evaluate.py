import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from backend.domain import hash_json
from backend.provider import MODEL, VERSION, Failure, infer
from scripts.sample import CASES, case

if __name__ == "__main__":
    Path("artifacts").mkdir(exist_ok=True)
    for idx in sys.argv[1:]:
        i = int(idx)
        r, s = case(i)
        path = Path("artifacts") / (r.review_id + ".json")
        while True:
            start = time.monotonic()
            try:
                a = infer(r, s, "evaluation-" + r.review_id)
                record = dict(
                    at=datetime.now(UTC).isoformat(),
                    seconds=time.monotonic() - start,
                    dataset=hash_json([list(x) for x in CASES]),
                    model=MODEL,
                    version=VERSION,
                    analysis=a,
                )
                path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf8")
                print(
                    r.review_id,
                    record["seconds"],
                    a["overall_sentiment"],
                    [(x["attribute_id"], x["sentiment"]) for x in a["attributes"]],
                    a["uncertainty_reasons"],
                    flush=True,
                )
                break
            except Failure as e:
                print(
                    e.code,
                    type(e.__cause__).__name__,
                    str(e.__cause__)[:80] if type(e.__cause__) is ValueError else "",
                    flush=True,
                )
                if e.code not in ("COOLDOWN", "BUSY"):
                    break
                time.sleep(e.delay)
