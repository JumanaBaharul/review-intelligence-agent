"""Load only validated, synthetic, historical measurements. Never call the provider."""

import json
from pathlib import Path

from backend.access import scope
from backend.db import engine, one, query
from backend.domain import hash_json
from backend.jobs import enqueue, refresh, save, snapshot
from backend.main import profiles
from scripts.sample import CASES, case


def install(c):
    for i, (rid, *_) in enumerate(CASES):
        path = Path("samples/runs") / (rid + ".json")
        if not path.exists():
            continue
        record = json.loads(path.read_text(encoding="utf8"))
        r, _ = case(i)
        p = scope(
            c, dict(actor="operator", t="t1"), r.business.brand_id, r.business.store_id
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
            "select 1 from reviews where t=:t and b=:b and s=:s and rid=:rid and source='excel'",
            **p,
            rid=rid,
        ):
            continue
        data = record["analysis"]
        for obj in [data, *data["attributes"]]:
            for q in obj.get("evidence", obj.get("overall_evidence", [])):
                if r.review_text[q["start"] : q["end"]] != q["quote"]:
                    raise ValueError("Recorded evidence mismatch")
        j = enqueue(c, p, "operator", "evaluation-" + rid, snap, [(2, r, None)])[
            "job_id"
        ]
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
