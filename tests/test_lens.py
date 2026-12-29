import json
import re
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.analytics import aggregate
from backend.db import engine, query
from backend.domain import Node, Review, Submit, mask, taxonomy, validate
from backend.excel import workbook
from backend.jobs import step, uid
from backend.main import app
from backend.provider import Failure, cooldown, prompt
from scripts.provision import seed
from scripts.sample import CASES, business, case

contract = Path("docs/INTEGRATION_CONTRACT.md").read_text(encoding="utf8")
fixtures = [json.loads(x) for x in re.findall("~~~json\n(.*?)\n~~~", contract, re.S)]


def test_contract():
    submit, canonical, generate, a, j, reply = fixtures
    r = Submit(**submit).review
    assert r == Review(**generate["review"])
    assert (
        r.digest(canonical["tenant_id"]) == a["review_digest"] == reply["review_digest"]
    )
    assert reply["publish_mode"] == "sandbox" and not reply["published_at"]
    assert j["status"] == "queued" and j["counts"]["total"] == 1
    assert (
        r.model_copy(update={"review_text": "changed"}).digest("t1")
        != a["review_digest"]
    )
    for attr in a["attributes"]:
        for e in attr["evidence"]:
            assert r.review_text[e["start"] : e["end"]] == e["quote"]


@pytest.mark.parametrize(
    "i,key",
    list(
        enumerate(
            [
                "food_quality",
                "doctor_expertise",
                "offers",
                "loan_processing",
                "repair_cost",
            ]
        )
    ),
)
def test_pack(i, key):
    b = business(i)
    assert key in taxonomy(b, []) and "valet" not in taxonomy(b, [])
    b.services = ["Valet"]
    assert "valet" in taxonomy(b, [])
    n = Node(
        id="covered",
        label="Covered",
        category="Parking",
        definition="Covered parking",
        parent_id="valet",
    )
    assert taxonomy(b, [n])["covered"]["parent_id"] == "valet"
    with pytest.raises(ValueError):
        taxonomy(b, [n.model_copy(update={"parent_id": "covered"})])


def fake(r, s, *_):
    quotes = [
        "staff were very friendly and helpful",
        "service was quick",
        "waiting area was not clean",
        "Prices are also slightly expensive",
    ]
    x = dict(
        sentiment="Mixed",
        confidence=None,
        quotes=quotes,
        language="en",
        experience="Fast but dirty",
        intent=None,
        complaints=["Cleanliness"],
        explanation="Mixed",
        flags=[],
        aspects=[
            dict(
                id=k,
                sentiment=v,
                quotes=[q],
                confidence=0.85,
                mention="explicit",
                feedback=q,
                importance="unknown",
                rationale=q,
                improvement=None,
            )
            for (k, v), q in zip(CASES[0][-1].items(), quotes)
        ],
    )
    return validate(json.dumps(x), r, s)


def test_evidence():
    r, s = case(0)
    a = fake(r, s)
    assert (
        a["overall_confidence"] is None
        and "waiting_time" in a["unmentioned_attribute_ids"]
    )
    assert set(a["positive_aspects"]) == {"Staff Behaviour", "Service Quality"}
    with pytest.raises(ValueError):
        fake(case(1)[0], s)
    assert len(mask("☎ 9999999999")) == 12
    assert cooldown({"retry-after": "84"}) == 84
    assert all(
        k in prompt(r, s)["messages"][1]["content"]
        for k in [
            "brand_name",
            "business_name",
            "business_category",
            "business_description",
            "review",
            "stars",
            "attributes",
            "languages",
        ]
    )
    assert aggregate([dict(a, analysis_id="a"), dict(a, analysis_id="b")])[
        "attributes"
    ][0]["recurring"]


@pytest.mark.parametrize("bad", ["", "  ", True, 1.2, 0, 6])
def test_invalid(bad):
    with pytest.raises(ValueError):
        Review(**dict(fixtures[0]["review"], star_rating=bad))


@pytest.fixture
def client(monkeypatch):
    # Standalone by default even when the local server is integrated.
    monkeypatch.setenv("INTEGRATED", "0")
    from backend import access, jobs, main

    with engine.connect() as c:
        tx = c.begin()

        class Local:
            @contextmanager
            def begin(self):
                with c.begin_nested():
                    yield c

        for m in (access, main, jobs):
            monkeypatch.setattr(m, "engine", Local())
        t = uid()
        user = uid()
        seed(c, t, user, "testing", ["viewer", "editor", "admin"])
        api = TestClient(
            app,
            base_url="http://localhost:8001",
            headers={"origin": "http://localhost:8001"},
        )
        assert api.get("/v1/brands").status_code == 401
        token = api.post(
            "/v1/session",
            json=dict(schema_version="1.0", username=user, password="testing"),
        ).json()["csrf_token"]
        api.headers.update({"X-CSRF-Token": token, "Idempotency-Key": "key"})
        yield api, t, c
        tx.rollback()


def test_api(client):
    api, t, c = client
    r, _ = case(0)
    body = dict(schema_version="1.0", review=r.model_dump())

    def post():
        return api.post("/v1/analyses", json=body)

    res = post()
    assert res.status_code == 202, res.text
    j = res.json()["job_id"]
    assert post().json()["job_id"] == j
    body["review"]["review_text"] = "changed"
    assert post().status_code == 409
    body["schema_version"] = "2.0"
    assert post().status_code == 422
    assert step(fake, t)
    result = api.get("/v1/jobs/" + j).json()
    assert result["status"] == "succeeded", result
    assert (
        api.get("/v1/analyses/" + result["result_id"]).json()["provenance"]["model_id"]
        == "fixture"
    )
    data = api.get("/v1/exports/" + j)
    w = load_workbook(BytesIO(data.content))
    assert w.sheetnames == ["Review Summary", "Attribute-Level Sentiment"]
    for i, sh in enumerate(w):
        assert [c.value for c in sh[1]] == re.search(
            f"D3-0{i + 1} .*? — (.*)\\.", contract
        )[1].split(", ")
        assert sh.max_row == [2, 5][i]
        assert all(row[0].value == "R101" for row in list(sh.rows)[1:])
    assert w.worksheets[0]["E2"].value is None
    assert w.worksheets[1]["H2"].value == 0.85
    assert api.get("/v1/insights?brand_id=b1&store_id=s1").json()["total"] == 1
    assert api.get("/v1/stores?brand_id=b1").json()["items"]
    assert api.get("/v1/analyses?brand_id=b1&store_id=other").status_code == 403
    api.headers["Idempotency-Key"] = "new"
    body["schema_version"] = "1.0"
    assert post().status_code == 409
    ref = result["rows"][0]["review_ref"]
    assert (
        api.post(
            f"/v1/reviews/{ref}/revisions", json=dict(body, expected_revision=1)
        ).status_code
        == 202
    )
    assert api.delete("/v1/session").status_code == 200


def test_bulk(client):
    api, t, c = client
    f = dict(file=("test.xlsx", Path("samples/Cedar.xlsx").read_bytes()))
    form = dict(brand_id="b1", store_id="s1", schema_version="1.0", operation="analyse")
    assert api.post("/v1/preview", data=form, files=f).json()["invalid"] == 1
    j = api.post("/v1/imports", data=form, files=f).json()["job_id"]

    def transient(*args):
        raise Failure("NETWORK", True, 62)

    assert step(transient, t)
    for _ in range(3):
        step(fake, t)
    query(c, "update tasks set due=now() where job=:j", j=j)
    assert step(fake, t)
    result = api.get("/v1/jobs/" + j).json()
    assert result["status"] == "partial" and result["counts"]["succeeded"] == 1
    assert (
        api.post(
            "/v1/exports", json=dict(schema_version="1.0", job_ids=[j])
        ).status_code
        == 200
    )


def test_literal():
    r, s = case(0)
    x = dict(
        fake(r, s),
        review_id="=1+1",
        business=r.business.model_dump(),
        processed_at="2026-12-01T00:00:00Z",
    )
    assert load_workbook(BytesIO(workbook([x]))).active["A2"].data_type == "s"
