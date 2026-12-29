"""Load synthetic archives and hand-written examples. Never call the provider."""

import json
from pathlib import Path

from backend.access import scope
from backend.db import engine, one, query
from backend.domain import Review, hash_json, validate
from backend.jobs import enqueue, refresh, save, snapshot
from backend.main import profiles
from scripts.sample import CASES, business, case

EXAMPLES = {
    "b3": [
        (
            "product_availability",
            5,
            "The shoes I wanted were in stock in every size.",
            "The shopper appreciated the range of sizes in stock.",
            None,
        ),
        (
            "billing_speed",
            2,
            "Checkout was painfully slow even with just two people in line.",
            "A short queue still meant a long wait at checkout.",
            "Open another till when queues build up.",
        ),
        (
            "return_policy",
            5,
            "Returning the shirt was easy and my refund arrived the next day.",
            "The shopper valued the easy return and quick refund.",
            None,
        ),
    ],
    "b5": [
        (
            "technician_expertise",
            5,
            "The technician found the cause of the rattling sound on the first visit. I was impressed.",
            "The customer praised the quick diagnosis.",
            None,
        ),
        (
            "delivery_punctuality",
            2,
            "I was frustrated that my car was ready two days later than promised.",
            "The car was handed back two days late.",
            "Confirm a realistic handover date before starting repairs.",
        ),
        (
            "repair_cost",
            2,
            "The repair bill was much higher than the estimate and nobody called me.",
            "The unexpected increase in cost upset the customer.",
            "Ask for approval before exceeding the estimate.",
        ),
    ],
    "b6": [
        (
            "staff_assistance",
            5,
            "A helpful assistant found a jacket that fit me perfectly.",
            "The shopper appreciated help finding the right fit.",
            None,
        ),
        (
            "product_quality",
            2,
            "The zip broke on the second day. Very disappointing.",
            "The shopper was disappointed by the early zip failure.",
            "Check zips during quality inspections.",
        ),
        (
            "store_cleanliness",
            5,
            "The fitting rooms were spotless even on a busy Saturday.",
            "The shopper praised the clean fitting rooms.",
            None,
        ),
    ],
    "b4": [
        (
            "digital_banking",
            5,
            "The mobile app made it easy to download my statements.",
            "The customer found statements easy to access in the app.",
            None,
        ),
        (
            "charges",
            2,
            "I was unhappy about an unexpected maintenance fee.",
            "The customer was surprised by a maintenance fee.",
            "Explain maintenance fees before opening an account.",
        ),
        (
            "loan_processing",
            5,
            "My loan application was processed impressively quickly.",
            "The customer appreciated the quick loan decision.",
            None,
        ),
    ],
}


def records():
    for i, (rid, *_) in enumerate(CASES):
        r, _ = case(i)
        yield (
            r,
            json.loads(
                (Path("samples/runs") / (rid + ".json")).read_text(encoding="utf8")
            ),
        )
    for brand, examples in EXAMPLES.items():
        store = business(int(brand[1:]) - 1)
        for i, (key, stars, quote, summary, action) in enumerate(examples, 1):
            r = Review(
                business=store,
                review_id=f"SAMPLE-{store.brand_name.upper()}-{i:02}",
                review_text=quote,
                source="api",
                star_rating=stars,
                review_date=f"2026-12-{20 + i}",
            )
            judgment = dict(
                sentiment="Positive" if stars == 5 else "Negative",
                confidence=None,
                quotes=[quote],
            )
            output = dict(
                **judgment,
                language="en",
                experience=summary,
                intent=None,
                complaints=[summary] if action else [],
                explanation=summary,
                flags=[],
                aspects=[
                    dict(
                        **judgment,
                        id=key,
                        mention="explicit",
                        feedback=summary,
                        importance="medium",
                        rationale=quote,
                        improvement=action,
                    )
                ],
            )
            yield (
                r,
                dict(
                    model="fixture",
                    version="manual-demo-v1",
                    at=f"{r.review_date}T12:00:00+00:00",
                    raw=json.dumps(output),
                ),
            )


def install(c, tenant="t1", actor="operator"):
    for r, record in records():
        rid = r.review_id
        p = scope(
            c, dict(actor=actor, t=tenant), r.business.brand_id, r.business.store_id
        )
        cfg = profiles(c, p)
        snap = snapshot(**cfg)
        if (
            cfg["store"] != r.business.model_dump()
            or cfg["brand"]["config_version"] != "1"
        ):
            raise ValueError("Expected unedited demo profiles")
        snap["version"] = hash_json(
            [cfg["store"], cfg["brand"], record["model"], record["version"]]
        )
        if one(
            c,
            "select 1 from reviews where t=:t and b=:b and s=:s and rid=:rid and source=:source",
            **p,
            rid=rid,
            source=r.source,
        ):
            continue
        data = (
            validate(record["raw"], r, snap) if "raw" in record else record["analysis"]
        )
        for obj in [data, *data["attributes"]]:
            for q in obj.get("evidence", obj.get("overall_evidence", [])):
                if r.review_text[q["start"] : q["end"]] != q["quote"]:
                    raise ValueError("Recorded evidence mismatch")
        j = enqueue(c, p, actor, "evaluation-" + rid, snap, [(2, r, None)])["job_id"]
        x = one(
            c,
            "select q.*,j.snapshot,j.trace from tasks q join jobs j on q.job=j.id where job=:j",
            j=j,
        )
        aid = save(c, x, r, data, record["model"], "Synthetic", record)
        query(
            c,
            "update tasks set result=:aid,status='succeeded' where job=:j",
            aid=aid,
            j=j,
        )
        refresh(c, j)


if __name__ == "__main__":
    with engine.begin() as c:
        install(c)
