import json
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

from backend.analytics import trends
from backend.db import query
from backend.domain import Review, Submit, validate
from backend.excel import parse, workbook
from backend.jobs import step, uid
from backend.provider import Failure, cooldown
from scripts.sample import case
from tests.test_lens import client as client
from tests.test_lens import fake, fixtures


def test_split():
    r, s = case(4)
    quotes = [r.review_text]

    def finding(q, sign):
        return dict(
            id="taste",
            sentiment=sign,
            confidence=0.9,
            quotes=[q],
            mention="explicit",
            feedback=q,
            importance="medium",
            rationale=q,
            improvement=None,
        )

    data = dict(
        sentiment="Mixed",
        confidence=0.95,
        language="en",
        quotes=quotes,
        experience="Contrasts",
        intent=None,
        complaints=[],
        explanation="Taste varied",
        flags=[],
        aspects=[
            finding("soup tasted wonderful", "Positive"),
            finding("dessert tasted awful", "Negative"),
        ],
    )
    a = validate(json.dumps(data), r, s)
    assert (
        len(a["attributes"]) == 1
        and a["attributes"][0]["sentiment"] == "Mixed"
        and a["attributes"][0]["sentiment_confidence"] is None
    )
    for q in a["overall_evidence"]:
        assert r.review_text[q["start"] : q["end"]] == q["quote"]
    data["aspects"][1]["sentiment"] = "Positive"
    with pytest.raises(ValueError):
        validate(json.dumps(data), r, s)
    data["aspects"][0]["confidence"] = 1.2
    with pytest.raises(ValueError):
        validate(json.dumps(data), r, s)


def test_guards(client, monkeypatch):
    api, t, c = client
    body = fixtures[0]
    for h in [{"origin": "https://example.org"}, {"X-CSRF-Token": "wrong"}]:
        assert api.post("/v1/analyses", json=body, headers=h).status_code == 403
    assert (
        api.post(
            "/v1/analyses", json=body, headers={"Authorization": "Bearer invalid"}
        ).status_code
        == 401
    )
    user = api.get("/v1/session").json()["actor"]
    monkeypatch.setenv("REVIEWLENS_SERVICE_TOKEN", "isolated-test-token")
    monkeypatch.setenv("SERVICE_ACTORS", user)
    h = {
        "Authorization": "Bearer isolated-test-token",
        "X-Actor-ID": user,
        "X-Tenant-ID": t,
    }
    assert api.get("/v1/brands", headers=h).status_code == 200
    assert (
        api.get("/v1/brands", headers=dict(h, **{"X-Tenant-ID": "other"})).status_code
        == 403
    )
    query(c, "update actors set roles=:roles where t=:t", roles=["viewer"], t=t)
    assert (
        api.post("/v1/analyses", json=body, headers={"X-Role": "admin"}).status_code
        == 403
    )


def test_isolation(client):
    api, t, c = client
    from backend.jobs import enqueue, snapshot
    from backend.main import profiles
    from scripts.provision import seed

    other = uid()
    actor = uid()
    seed(c, other, actor, "testing", ["viewer"])
    p = dict(t=other, b="b1", s="s1")
    job = enqueue(
        c, p, actor, "test", snapshot(**profiles(c, p)), [(1, case(0)[0], None)]
    )
    assert api.get("/v1/jobs/" + job["job_id"]).status_code == 404


def test_profiles(client):
    api, t, c = client

    def stores(b):
        return api.get("/v1/stores?brand_id=" + b).json()["items"]

    x = api.get("/v1/brands").json()["items"][0]
    b = x.pop("brand_id")
    x.update(
        config_version="2",
        attributes=[
            dict(
                id="valet",
                label="Valet",
                category="Parking",
                definition="Attendant",
                parent_id=None,
                aliases=["Car parking"],
            )
        ],
    )
    assert (
        api.put("/v1/brands/" + b, json=x, headers={"If-Match": '"1"'}).status_code
        == 200
    )
    assert stores(b)[1]["attributes"][-1]["id"] == "valet" and all(
        a["id"] != "valet" for a in stores("b2")[0]["attributes"]
    )
    store = stores(b)[0]
    for k in ["attributes", "taxonomy_version"]:
        store.pop(k)
    store.update(services=["Catering"], config_version="2")
    url = "/v1/brands/b1/stores/s1"
    assert api.put(url, json=store).status_code == 409
    assert api.put(url, json=store, headers={"If-Match": '"1"'}).status_code == 200
    assert "Catering" in stores(b)[0]["services"]


def test_lease_cache_recovery(client):
    api, t, c = client
    body = dict(schema_version="1.0", review=case(0)[0].model_dump())

    def submit():
        return api.post(
            "/v1/analyses", json=body, headers={"Idempotency-Key": uid()}
        ).json()["job_id"]

    j = submit()
    query(
        c,
        "update tasks set status='running',due=now()-interval '5 seconds',attempt=1 where job=:j",
        j=j,
    )
    assert step(fake, t)
    j2 = submit()
    assert step(lambda *_: pytest.fail("unexpected inference"), t)

    def result(j):
        return api.get("/v1/jobs/" + j).json()["result_id"]

    assert result(j) == result(j2) and result(j)
    assert api.get("/v1/insights?brand_id=b1&store_id=s1").json()["total"] == 1
    assert (
        api.post(
            "/v1/exports", json=dict(schema_version="1.0", job_ids=[j, j2])
        ).status_code
        == 422
    )


def test_retry(client):
    api, t, c = client
    j = api.post(
        "/v1/analyses", json=dict(schema_version="1.0", review=case(0)[0].model_dump())
    ).json()["job_id"]

    def timeout(*args):
        raise Failure("NETWORK", True, 60)

    for _ in range(3):
        query(c, "update tasks set due=now() where job=:j", j=j)
        assert step(timeout, t)
    assert api.get("/v1/jobs/" + j).json()["status"] == "failed"
    assert (
        api.post("/v1/jobs/" + j + "/retry", json={"schema_version": "1.0"}).status_code
        == 202
    )
    assert step(fake, t)
    assert api.get("/v1/jobs/" + j).json()["status"] == "succeeded"
    assert (
        cooldown(
            {"x-ratelimit-remaining-tokens": "10", "x-ratelimit-reset-tokens": "1m5s"}
        )
        == 65
    )


def test_import():
    w = Workbook()
    w.active.append(["Review ID", "Review Text"])
    for row in [["001", "Good"], ["001", "Good"], ["002", "=2+2"], ["003", ""]]:
        w.active.append(row)
    stream = BytesIO()
    w.save(stream)
    _, entries = parse(stream.getvalue(), case(0)[0].business)
    assert entries[0][1].review_id == "001"
    assert [e for _, _, e in entries] == [
        None,
        "DUPLICATE",
        "INVALID_ROW",
        "INVALID_ROW",
    ]


def test_archived():
    items = []
    for i in [0, 2, 6]:
        r, _ = case(i)
        x = json.loads(
            (Path("samples/runs") / (r.review_id + ".json")).read_text(encoding="utf8")
        )
        a = x["analysis"]
        items.append(
            dict(
                a,
                analysis_id=r.review_id,
                review_date=r.review_date,
                review_id=r.review_id,
                business=r.business.model_dump(),
                processed_at=x["at"],
            )
        )
    report = trends(
        items, date(2026, 12, 1), date(2026, 12, 7), "cleanliness", "en", "Negative", 2
    )
    assert report["matched"] == 2 and report["previous"]["total"] == 0
    assert (
        "Negative"
        in next(x for x in report["attributes"] if x["id"] == "pricing")["recurring"]
    )
    w = load_workbook(BytesIO(workbook(items)))
    for row, x in zip(list(w.active.values)[1:], items, strict=True):
        assert list(row[:6]) == [
            x["review_id"],
            "Cedar East",
            "Restaurant",
            x["overall_sentiment"],
            x["overall_confidence"],
            x["customer_experience"],
        ]
        assert list(row[6:9]) == [
            "\n".join(x[k]) or None
            for k in ["key_topics", "positive_aspects", "negative_aspects"]
        ]
        assert list(row[9:12]) == [
            x["customer_intent"],
            next(iter(x["complaint_categories"]), None),
            "\n".join([x["ai_analysis"], *x["recommended_improvement_areas"]]),
        ]
        assert row[12].date().isoformat() == x["processed_at"][:10]
    expected = [
        [
            x["review_id"],
            a["attribute"],
            a["sentiment"],
            a["customer_feedback"],
            a["attribute_id"],
            a["parent_attribute"],
            a["attribute_category"],
            a["sentiment_confidence"],
            "\n".join(q["quote"] for q in a["evidence"]),
            a["importance"],
            a["recommended_improvement_area"],
        ]
        for x in items
        for a in x["attributes"]
    ]
    assert [list(row) for row in list(w.worksheets[1].values)[1:]] == expected


def test_schema():
    for patch in [
        dict(review_id=" X "),
        dict(source="web"),
        dict(review_date="2026-12-01T00:00:00.0001Z"),
        dict(extra=1),
    ]:
        with pytest.raises(ValueError):
            Review(**dict(fixtures[0]["review"], **patch))
    assert Submit(**fixtures[0]).review.review_id == "S01"


def test_exchange_contract():
    from backend.resources import Analysis, Job

    request, _, standalone, analysis, job, reply = fixtures
    review = Review(**standalone["review"])
    Job.model_validate(job)
    a = Analysis.model_validate(analysis)
    a.check_review(review, "t1")
    with pytest.raises(ValueError, match="ANALYSIS_MISMATCH"):
        a.check_review(review.model_copy(update={"review_text": "Other"}), "t1")
    a.overall_evidence[0].quote = "missing"
    with pytest.raises(ValueError, match="invalid evidence"):
        a.check_review(review, "t1")
    assert (
        reply["publishing_status"] == "Pending" and reply["publish_mode"] == "sandbox"
    )
    assert "analysis" not in standalone and request["review"] == standalone["review"]


@pytest.mark.parametrize("failure", ["429", "timeout", "malformed", "401"])
def test_provider_failures(monkeypatch, failure):
    from contextlib import nullcontext
    from types import SimpleNamespace

    import httpx

    from backend import provider

    class TestConnection:
        def commit(self):
            pass

        def rollback(self):
            pass

    def request(url, **options):
        assert options["timeout"] == 30
        assert options["json"]["response_format"]["json_schema"]["strict"]
        if failure == "timeout":
            raise httpx.ReadTimeout("offline")
        if failure == "malformed":
            return httpx.Response(
                200, json={"choices": [{"message": {"content": "{}"}}]}
            )
        return httpx.Response(int(failure), headers={"retry-after": "90"})

    monkeypatch.setenv("GROQ_API_KEY", "test-only")
    monkeypatch.setattr(
        provider,
        "engine",
        SimpleNamespace(connect=lambda: nullcontext(TestConnection())),
    )
    monkeypatch.setattr(
        provider, "query", lambda *args, **kw: SimpleNamespace(scalar=lambda: True)
    )
    monkeypatch.setattr(provider, "one", lambda *args, **kw: {"n": 0, "wait": 0})
    monkeypatch.setattr(provider.httpx, "post", request)
    with pytest.raises(Failure) as exc:
        provider.infer(*case(0), "offline")
    assert exc.value.retry == (failure != "401")
    if failure == "429":
        assert exc.value.delay >= 90
    if failure == "malformed":
        with pytest.raises(Failure) as again:
            provider.infer(*case(0), "offline", True)
        assert not again.value.retry


def test_brand_change_requires_all_store_grants(client):
    api, t, c = client
    brand = api.get("/v1/brands").json()["items"][0]
    b = brand.pop("brand_id")
    query(c, "delete from grants where t=:t and b=:b and s='s2'", t=t, b=b)
    brand.update(config_version="2", supported_languages=["ta"])
    assert (
        api.put("/v1/brands/" + b, json=brand, headers={"If-Match": '"1"'}).status_code
        == 403
    )


def test_reanalysis_uses_job_profile(client):
    api, t, c = client
    body = dict(schema_version="1.0", review=case(0)[0].model_dump())
    assert api.post("/v1/analyses", json=body).status_code == 202
    assert step(fake, t)
    store = body["review"]["business"]
    store.update(config_version="2", services=["Catering"])
    assert (
        api.put(
            "/v1/brands/b1/stores/s1",
            json=dict(store, schema_version="1.0"),
            headers={"If-Match": '"1"'},
        ).status_code
        == 200
    )
    assert (
        api.post(
            "/v1/analyses", json=body, headers={"Idempotency-Key": uid()}
        ).status_code
        == 202
    )
    seen = []

    def capture(r, s, *args):
        seen.append(r.business.model_dump())
        return fake(r, s)

    assert step(capture, t)
    assert seen == [store]


def test_mask_before_serialization():
    from backend.provider import prompt

    r, s = case(0)
    r.business.business_description = "Visit https://example.org"
    raw = prompt(r, s)["messages"][1]["content"]
    assert "example.org" not in raw
    assert json.loads(raw)["review"] == r.review_text


def test_regional_language():
    from backend.analytics import filtered

    r, s = case(0)
    s["languages"] = ["en-IN"]
    assert "unsupported language" not in fake(r, s)["uncertainty_reasons"]
    rows = [dict(language="EN-in", review_date="2026-12-01")]
    assert filtered(rows, language="en") == rows
    assert not filtered(rows, language="ta")


def test_persisted_multilingual_workbooks(client):
    from scripts.sample import CASES

    api, t, c = client
    groups = {}
    for i, (rid, *_) in enumerate(CASES):
        review, _ = case(i)
        record = json.loads(Path(f"samples/runs/{rid}.json").read_text(encoding="utf8"))
        response = api.post(
            "/v1/analyses",
            json=dict(schema_version="1.0", review=review.model_dump()),
            headers={"Idempotency-Key": uid()},
        )
        assert response.status_code == 202
        j = response.json()["job_id"]
        assert step(lambda *_: record["analysis"], t)
        job = api.get("/v1/jobs/" + j).json()
        aid = job["result_id"]
        body = api.get("/v1/analyses/" + aid).json()
        assert (
            body
            == query(
                c, "select body from results where t=:t and id=:id", t=t, id=aid
            ).scalar_one()
        )
        assert body["review_digest"] == review.digest(t)
        stored = query(
            c,
            "select attribute,sentiment,evidence from aspects where t=:t and id=:id",
            t=t,
            id=aid,
        )
        assert {k: (s, e) for k, s, e in stored} == {
            a["attribute_id"]: (a["sentiment"], a["evidence"])
            for a in body["attributes"]
        }
        groups.setdefault(review.business.brand_id, []).append((j, body))
    for brand, entries in groups.items():
        response = api.post(
            "/v1/exports",
            json=dict(schema_version="1.0", job_ids=[j for j, _ in entries]),
            headers={"Idempotency-Key": uid()},
        )
        assert response.status_code == 200
        book = load_workbook(BytesIO(response.content))
        assert book.sheetnames == ["Review Summary", "Attribute-Level Sentiment"]
        summaries = list(book.active.values)[1:]
        detail = iter(list(book.worksheets[1].values)[1:])
        for row, (_, x) in zip(summaries, entries, strict=True):
            rid = x["review_id"]
            assert row[:6] == (
                rid,
                x["business"]["business_name"],
                x["business"]["business_category"],
                x["overall_sentiment"],
                x["overall_confidence"],
                x["customer_experience"],
            )
            assert row[6:9] == tuple(
                "\n".join(x[k]) or None
                for k in ("key_topics", "positive_aspects", "negative_aspects")
            )
            assert row[9:12] == (
                x["customer_intent"],
                next(iter(x["complaint_categories"]), None),
                "\n".join([x["ai_analysis"], *x["recommended_improvement_areas"]]),
            )
            from datetime import datetime

            assert (
                abs(
                    (
                        row[12]
                        - datetime.fromisoformat(x["processed_at"]).replace(tzinfo=None)
                    ).total_seconds()
                )
                <= 0.001
            )
            for a in x["attributes"]:
                assert next(detail) == (
                    rid,
                    a["attribute"],
                    a["sentiment"],
                    a["customer_feedback"],
                    a["attribute_id"],
                    a["parent_attribute"],
                    a["attribute_category"],
                    a["sentiment_confidence"],
                    "\n".join(q["quote"] for q in a["evidence"]),
                    a["importance"],
                    a["recommended_improvement_area"],
                )
        assert next(detail, None) is None
        lang = "ta" if brand == "b1" else "hi"
        stats = api.get(
            f"/v1/insights?brand_id={brand}&store_id=s1&language={lang}"
        ).json()
        assert stats["total"] == 1 and stats["review_links"] == [
            x["analysis_id"] for _, x in entries if x["language"] == lang
        ]


def test_mixed_evidence_and_provisional_alias():
    review, snap = case(4)
    good = "soup tasted wonderful"
    bad = "dessert tasted awful"
    aspect = dict(
        id="new:Taste",
        mention="explicit",
        sentiment="Mixed",
        confidence=0.88,
        quotes=[good, bad],
        feedback="Taste varied",
        importance="unknown",
        rationale="Two dishes",
        improvement=None,
    )
    raw = dict(
        sentiment="Mixed",
        confidence=0.9,
        quotes=[good, bad],
        language="en-IN",
        experience="Contrasting tastes",
        intent=None,
        complaints=[],
        explanation="Different dishes",
        flags=[],
        aspects=[aspect],
    )
    result = validate(json.dumps(raw), review, snap)
    assert result["attributes"][0]["attribute_id"] == "taste"
    assert "taste" not in result["unmentioned_attribute_ids"]
    aspect["quotes"] = [good, "wonderful"]
    with pytest.raises(ValueError, match="distinct evidence"):
        validate(json.dumps(raw), review, snap)
    aspect.update(sentiment="Positive", quotes=[good])
    raw["aspects"].append(dict(aspect, sentiment="Negative", quotes=["wonderful"]))
    with pytest.raises(ValueError, match="duplicate"):
        validate(json.dumps(raw), review, snap)


def test_integrated_profile_is_service_only(client, monkeypatch):
    api, t, c = client
    monkeypatch.setenv("INTEGRATED", "1")
    business = case(0)[0].business.model_dump()
    business.update(config_version="2", services=["Valet"])
    body = dict(business, schema_version="1.0")
    url = "/v1/brands/b1/stores/s1"
    headers = {"If-Match": '"1"'}
    assert api.put(url, json=body, headers=headers).status_code == 403
    actor = api.get("/v1/session").json()["actor"]
    monkeypatch.setenv("REVIEWLENS_SERVICE_TOKEN", "test-only")
    monkeypatch.setenv("SERVICE_ACTORS", actor)
    headers.update(
        {"Authorization": "Bearer test-only", "X-Actor-ID": actor, "X-Tenant-ID": t}
    )
    assert api.put(url, json=body, headers=headers).status_code == 200


def test_archived_bulk_round_trip(client):
    api, t, c = client
    form = dict(brand_id="b1", store_id="s1", schema_version="1.0", operation="analyse")
    files = {"file": ("batch.xlsx", Path("samples/Cedar.xlsx").read_bytes())}

    def submit():
        response = api.post("/v1/imports", data=form, files=files)
        assert response.status_code == 202
        return response.json()["job_id"]

    job = submit()
    assert job == submit()
    assert (
        api.post(
            "/v1/imports", data=form, files={"file": ("changed.xlsx", b"changed")}
        ).status_code
        == 409
    )

    def archived(review, *args):
        record = Path(f"samples/runs/{review.review_id}.json")
        return json.loads(record.read_text(encoding="utf8"))["analysis"]

    for _ in range(4):
        assert step(archived, t)
    status = api.get("/v1/jobs/" + job).json()
    assert status["status"] == "partial" and status["counts"] == dict(
        total=5, succeeded=4, failed=1
    )
    assert status["rows"][-1]["error"]["code"] == "INVALID_ROW"
    exported = load_workbook(BytesIO(api.get("/v1/exports/" + job).content))
    assert [r[0] for r in list(exported.active.values)[1:]] == [
        "R101",
        "R102",
        "R103",
        "R105",
    ]
    assert exported.worksheets[1].max_row == 9
    selection = dict(schema_version="1.0", job_ids=[job])
    assert api.post("/v1/exports", json=selection).status_code == 200
    # A new retry may be active when a lost download is replayed.
    query(c, "update jobs set status='queued' where id=:j", j=job)
    replay = api.post("/v1/exports", json=selection)
    assert replay.status_code == 200
    assert list(load_workbook(BytesIO(replay.content)).active.values) == list(
        exported.active.values
    )
    assert api.get("/v1/exports/" + job).status_code == 409
    query(c, "update jobs set status='partial' where id=:j", j=job)
    api.headers["Idempotency-Key"] = uid()
    assert submit() != job
    for _ in range(4):
        assert step(lambda *_: pytest.fail("cache miss"), t)
    assert api.get("/v1/insights?brand_id=b1&store_id=s1").json()["total"] == 4
