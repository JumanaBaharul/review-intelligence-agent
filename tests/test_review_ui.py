import json

import pytest

from backend.db import query
from backend.jobs import step, uid
from backend.provider import validate_live
from scripts.sample import case
from tests.test_lens import client as client
from tests.test_lens import fake


def test_scored_mixed():
    review, snap = case(4)
    quotes = ["soup tasted wonderful", "dessert tasted awful"]
    finding = dict(
        id="taste",
        sentiment="Mixed",
        confidence=0.83,
        quotes=quotes,
        mention="explicit",
        feedback="Taste varied",
        importance="high",
        rationale="Opposing descriptions",
        improvement=None,
    )
    raw = dict(
        language="en",
        sentiment="Mixed",
        confidence=0.94,
        quotes=quotes,
        experience="Taste varied",
        intent=None,
        complaints=[],
        explanation="Mixed",
        flags=[],
        aspects=[finding],
    )
    assert (
        validate_live(json.dumps(raw), review, snap)["attributes"][0][
            "sentiment_confidence"
        ]
        == 0.83
    )
    for score in (None, 1.1, -0.1):
        finding["confidence"] = score
        with pytest.raises(ValueError):
            validate_live(json.dumps(raw), review, snap)
    raw["aspects"] = [
        dict(finding, sentiment=sign, confidence=0.9, quotes=[q])
        for sign, q in zip(["Positive", "Negative"], quotes)
    ]
    with pytest.raises(ValueError):
        validate_live(json.dumps(raw), review, snap)


def test_sample_filter_and_rescore(client):
    api, tenant, c = client
    review, _ = case(0)
    res = api.post(
        "/v1/analyses", json=dict(schema_version="1.0", review=review.model_dump())
    )
    job = res.json()["job_id"]
    assert step(fake, tenant)
    aid = api.get("/v1/jobs/" + job).json()["result_id"]
    query(
        c,
        "update results set body=jsonb_set(body,'{provenance,origin}',to_jsonb(cast(:origin as text))) where id=:id",
        origin="Synthetic",
        id=aid,
    )
    args = "?brand_id=b1&store_id=s1&all_stores=true"
    for flag, count in [("true", 1), ("false", 0)]:
        params = args + "&sample=" + flag
        assert len(api.get("/v1/analyses" + params).json()["items"]) == count
        assert api.get("/v1/insights" + params).json()["total"] == count
    assert api.get("/v1/jobs" + args).json()["items"][0]["sample"]
    headers = {"Idempotency-Key": uid()}
    url = "/v1/analyses/" + aid + "/rescore"
    payload = {"schema_version": "1.0"}
    new = api.post(url, json=payload, headers=headers)
    assert new.status_code == 202
    assert (
        api.post(url, json=payload, headers=headers).json()["job_id"]
        == new.json()["job_id"]
    )

    def scored(*args):
        return dict(
            fake(*args), overall_confidence=0.91, confidence_kind="model_uncalibrated"
        )

    assert step(scored, tenant)
    # Legacy writes in one transaction share the same creation time.
    query(c, "update results set created=now() where t=:t", t=tenant)
    result = api.get("/v1/analyses" + args + "&sample=true").json()["items"][0]
    assert result["overall_confidence"] == 0.91
    assert api.get("/v1/analyses/" + aid).json()["overall_confidence"] is None


def test_demo_all_brands(client):
    from scripts.demo import install

    api, tenant, c = client
    actor = query(
        c, "select actor from grants where t=:t limit 1", t=tenant
    ).scalar_one()
    for _ in range(2):
        install(c, tenant, actor)
    for i, expected in enumerate([5, 2, 3, 3, 3, 3], 1):
        args = f"?brand_id=b{i}&store_id=s1&all_stores=true&sample=true"
        assert api.get("/v1/insights" + args).json()["total"] == expected
