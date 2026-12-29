import hashlib
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from threading import Event, Thread
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, Form, Query, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.exceptions import HTTPException

from backend.access import fail, mutate, router, scope, session
from backend.analytics import filtered, trends
from backend.db import engine, lock, one, query, rows
from backend.domain import (
    ID,
    Brand,
    Business,
    Review,
    Revision,
    Root,
    Sign,
    Store,
    Submit,
    hash_json,
    taxonomy,
)
from backend.excel import parse, workbook
from backend.jobs import Conflict, enqueue, error, refresh, report, snapshot, step, uid
from backend.resources import Analysis, AnalysisPage, Job


@asynccontextmanager
async def lifespan(app):
    stop = Event()

    def poll():
        while not stop.is_set():
            try:
                if not step():
                    stop.wait(1)
            except Exception:
                logging.warning(
                    "ReviewLens queue unavailable, retrying in four seconds"
                )
                stop.wait(4)

    worker = Thread(target=poll, daemon=True)
    worker.start()
    yield
    stop.set()
    worker.join(35)


app = FastAPI(title="ReviewLens AI", version="1.0", lifespan=lifespan)
api = APIRouter(prefix="/v1")
api.include_router(router)


def problem(req, status, message):
    code = {
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        409: "CONFLICT",
        422: "INVALID_INPUT",
        429: "THROTTLED",
        503: "UNAVAILABLE",
    }.get(status, "REQUEST_ERROR")
    return JSONResponse(
        dict(
            schema_version="1.0",
            error=dict(
                error(code, req.state.trace, status in (429, 503)), message=message
            ),
        ),
        status,
        headers={"Retry-After": "60"} if status == 429 else {},
    )


@app.middleware("http")
async def boundary(req: Request, call_next):
    token = req.headers.get("x-request-id", "")
    req.state.trace = token if re.fullmatch("[a-zA-Z0-9_.-]{1,100}", token) else uid()
    try:
        if int(req.headers.get("content-length", "0")) > 2200000:
            return problem(req, 413, "File too large")
        res = await call_next(req)
    except Exception:
        res = problem(req, 503, "Service unavailable")
    res.headers["X-Request-ID"] = req.state.trace
    res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["X-Frame-Options"] = "DENY"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res


@app.exception_handler(RequestValidationError)
async def invalid(req, e):
    return problem(
        req,
        400 if any(x["type"] == "json_invalid" for x in e.errors()) else 422,
        "Check fields, types and schema version",
    )


@app.exception_handler(HTTPException)
async def http(req, e):
    return problem(req, e.status_code, e.detail)


@app.exception_handler(Conflict)
async def conflict(req, e):
    return problem(req, 409, "Review changed. Submit an explicit revision.")


@app.exception_handler(ValueError)
async def bad(req, e):
    return problem(req, 422, "Invalid data, parent or alias")


@api.get("/health")
def health():
    with engine.begin() as c:
        ready = bool(
            one(c, "select 1 from alembic_version where version_num='lens_001'")
        )
    return dict(
        schema_version="1.0",
        database=ready,
        model_configured=bool(os.getenv("GROQ_API_KEY")),
        environment="Sandbox",
    )


Limit = Annotated[int, Query(ge=1, le=100)]
Cursor = Annotated[int, Query(ge=0)]


def page(values, cursor, limit):
    return dict(
        schema_version="1.0",
        items=values[cursor : cursor + limit],
        next_cursor=cursor + limit if len(values) > cursor + limit else None,
    )


def profiles(c, p):
    return one(
        c,
        "select stores.profile store,brands.profile brand from stores join brands using(t,b) where t=:t and b=:b and s=:s",
        **p,
    )


@api.get("/brands")
def brands(req: Request, cursor: Cursor = 0, limit: Limit = 100):
    with session(req) as (c, a):
        return page(
            [
                dict(x["profile"], brand_id=x["b"])
                for x in rows(
                    c,
                    "select distinct b,profile from brands join grants using(t,b) where actor=:u order by b",
                    u=a["actor"],
                )
            ],
            cursor,
            limit,
        )


@api.get("/stores")
def stores(req: Request, brand_id: str, cursor: Cursor = 0, limit: Limit = 100):
    with session(req) as (c, a):
        values = []
        for x in rows(
            c,
            "select stores.profile store, brands.profile brand from stores join grants using(t,b,s) join brands using(t,b) where actor=:u and b=:b order by s",
            u=a["actor"],
            b=brand_id,
        ):
            snap = snapshot(**x)
            values.append(
                dict(
                    x["store"],
                    schema_version="1.0",
                    taxonomy_version=snap["taxonomy_version"],
                    attributes=list(snap["nodes"].values()),
                )
            )
        return page(values, cursor, limit)


def check_version(req, prior, body):
    if not prior:
        if req.headers.get("if-none-match") != "*":
            fail(409)
    elif prior != body and (
        req.headers.get("if-match") != '"' + prior["config_version"] + '"'
        or int(body["config_version"]) <= int(prior["config_version"])
    ):
        fail(409, "Reload the latest configuration")


@api.put("/brands/{b}")
def update_brand(req: Request, b: ID, x: Brand):
    with session(req, "admin") as (c, a):
        if not one(
            c,
            """select 1 from stores s left join grants g
               on (g.t,g.b,g.s)=(s.t,s.b,s.s) and g.actor=:u
               where s.t=:t and s.b=:b
               having count(*)>0 and count(g.actor)=count(*)""",
            u=a["actor"],
            t=a["t"],
            b=b,
        ):
            fail(403)

        def action():
            lock(c, a["t"] + b)
            old = one(
                c, "select profile from brands where t=:t and b=:b", t=a["t"], b=b
            )["profile"]
            body = x.model_dump()
            check_version(req, old, body)
            if x.brand_name != old["brand_name"]:
                fail(422, "Brand name is fixed during provisioning")
            for store in rows(
                c, "select profile from stores where t=:t and b=:b", t=a["t"], b=b
            ):
                taxonomy(Business(**store["profile"]), x.attributes)
            query(
                c,
                "update brands set profile=:p where t=:t and b=:b",
                p=body,
                t=a["t"],
                b=b,
            )
            return body

        return mutate(c, a, req, x.model_dump(), action)


@api.put("/brands/{b}/stores/{s}")
def update_store(req: Request, b: ID, s: ID, x: Store):
    with session(req, "admin") as (c, a):
        p = scope(c, a, b, s)
        if os.getenv("INTEGRATED") == "1" and "authorization" not in req.headers:
            fail(403)
        if (b, s) != (x.brand_id, x.store_id):
            fail(422)

        def action():
            lock(c, a["t"] + b)
            old = profiles(c, p)
            body = x.model_dump(exclude={"schema_version"})
            check_version(req, old["store"], body)
            if x.brand_name != old["brand"]["brand_name"]:
                fail(422)
            snapshot(body, old["brand"])
            query(
                c,
                "update stores set profile=:p where t=:t and b=:b and s=:s",
                **p,
                p=body,
            )
            return x.model_dump()

        return mutate(c, a, req, x.model_dump(), action)


def submit(req, x, ref=None):
    with session(req, "editor") as (c, a):
        r = x.review
        p = scope(c, a, r.business.brand_id, r.business.store_id)

        def action():
            snap = snapshot(**profiles(c, p))
            if snap["business"] != r.business.model_dump():
                fail(409, "Profile mismatch")
            return enqueue(
                c,
                p,
                a["actor"],
                req.state.trace,
                snap,
                [(1, r, None)],
                getattr(x, "expected_revision", None),
                ref,
            )

        return mutate(c, a, req, x.model_dump(), action)


@api.post("/analyses", status_code=202)
def analyze(req: Request, x: Submit) -> Job:
    return submit(req, x)


@api.post("/analyses/{aid}/rescore", status_code=202)
def rescore(req: Request, aid: str, x: Root) -> Job:
    with session(req, "editor") as (c, a):
        record = one(
            c,
            """select r.body review, z.body analysis from results z
            join reviews r using(t,b,s,ref,rev)
            join grants g using(t,b,s)
            where z.id=:id and g.actor=:actor and z.t=:t""",
            id=aid,
            actor=a["actor"],
            t=a["t"],
        )
        if not record:
            fail(404)
        prior = record["analysis"]
        p = scope(c, a, prior["brand_id"], prior["store_id"])

        def action():
            if prior["overall_confidence"] is not None and all(
                item["sentiment_confidence"] is not None for item in prior["attributes"]
            ):
                fail(409, "This analysis already has confidence scores.")
            snap = snapshot(**profiles(c, p))
            snap["origin"] = prior["provenance"]["origin"]
            # Keep the incomplete result available for historical downloads.
            snap["version"] = hash_json([snap["version"], "rescore", aid])
            review = Review.model_validate(
                dict(record["review"], business=snap["business"])
            )
            return enqueue(c, p, a["actor"], req.state.trace, snap, [(1, review, None)])

        return mutate(c, a, req, x.model_dump(), action)


@api.post("/reviews/{ref}/revisions", status_code=202)
def revise(req: Request, ref: str, x: Revision) -> Job:
    return submit(req, x, ref)


@api.post("/imports", status_code=202, response_model=Job)
@api.post("/preview")
def upload(
    req: Request,
    file: UploadFile,
    brand_id: str = Form(),
    store_id: str = Form(),
    schema_version: Literal["1.0"] = Form(),
    operation: Literal["analyse"] = Form(),
):
    with session(req, "editor") as (c, a):
        p = scope(c, a, brand_id, store_id)
        data = file.file.read(2000001)
        if len(data) > 2000000:
            fail(413)

        def process():
            snap = snapshot(**profiles(c, p))
            try:
                headers, entries = parse(data, Business(**snap["business"]))
            except Exception:
                fail(422, "Use the sample XLSX headers and 1–100 rows")
            if req.url.path.endswith("imports"):
                return enqueue(c, p, a["actor"], req.state.trace, snap, entries)
            return dict(
                schema_version=schema_version,
                headers=headers,
                valid=sum(not e for _, _, e in entries),
                duplicates=sum(e == "DUPLICATE" for _, _, e in entries),
                invalid=sum(e == "INVALID_ROW" for _, _, e in entries),
                rows=[dict(row=n, error=e) for n, r, e in entries if e],
            )

        if req.url.path.endswith("preview"):
            return process()
        return mutate(
            c,
            a,
            req,
            [p, operation, schema_version, hashlib.sha256(data).hexdigest()],
            process,
        )


def owned(c, a, j):
    x = one(c, "select * from jobs where t=:t and id=:j", t=a["t"], j=j)
    if not x:
        fail(404)
    scope(c, a, x["b"], x["s"])
    return x


def listing_scope(c, actor, brand_id, store_id, all_stores):
    location = scope(c, actor, brand_id, store_id)
    stores = [store_id]
    if all_stores:
        stores = [
            row["s"]
            for row in rows(
                c,
                "select s from grants where t=:t and b=:b and actor=:actor",
                t=location["t"],
                b=brand_id,
                actor=actor["actor"],
            )
        ]
    return dict(t=location["t"], b=brand_id, stores=stores)


@api.get("/jobs")
def jobs(
    req: Request,
    brand_id: str,
    store_id: str,
    cursor: Cursor = 0,
    limit: Limit = 20,
    all_stores: bool = False,
):
    with session(req) as (c, a):
        p = listing_scope(c, a, brand_id, store_id, all_stores)
        ids = rows(
            c,
            """select j.id, exists (
                select 1 from tasks q join results z on q.result=z.id
                where q.job=j.id and z.body->'provenance'->>'origin'='Synthetic'
            ) as sample from jobs j where t=:t and b=:b
            and s in (select jsonb_array_elements_text(cast(:stores as jsonb)))
            order by created desc,id""",
            **p,
        )
        result = page(ids, cursor, limit)
        result["items"] = [
            dict(report(c, x["id"]), sample=x["sample"]) for x in result["items"]
        ]
        return result


@api.get("/jobs/{j}")
def job(req: Request, j: str, cursor: Cursor = 0, limit: Limit = 100) -> Job:
    with session(req) as (c, a):
        owned(c, a, j)
        return report(c, j, cursor, limit)


@api.post("/jobs/{j}/retry", status_code=202)
def retry(req: Request, j: str, x: Root) -> Job:
    with session(req, "editor") as (c, a):
        owned(c, a, j)

        def action():
            if not query(
                c,
                "update tasks set status='queued',attempt=0,due=now(),error=null where job=:j and status='failed' and error->>'retryable'='true'",
                j=j,
            ).rowcount:
                fail(409, "No eligible rows")
            refresh(c, j)
            return report(c, j)

        return mutate(c, a, req, x.model_dump(), action)


def latest(c, p, sample):
    return [
        x["body"]
        for x in rows(
            c,
            """select body from (
                select distinct on(ref) ref, body, created from results
                where t=:t and b=:b and s in (
                    select jsonb_array_elements_text(cast(:stores as jsonb))
                )
                order by ref, rev desc, created desc,
                    (body->>'processed_at')::timestamptz desc, id desc
            ) q order by created desc, ref""",
            **p,
        )
        if sample is None
        or (x["body"]["provenance"]["origin"] == "Synthetic") == sample
    ]


@api.get("/analyses")
def analyses(
    req: Request,
    brand_id: str,
    store_id: str,
    all_stores: bool = False,
    sample: bool | None = None,
    start: date | None = None,
    end: date | None = None,
    attribute: str | None = None,
    language: str | None = None,
    sentiment: Sign | None = None,
    cursor: Cursor = 0,
    limit: Limit = 100,
) -> AnalysisPage:
    with session(req) as (c, a):
        return page(
            filtered(
                latest(c, listing_scope(c, a, brand_id, store_id, all_stores), sample),
                start,
                end,
                attribute,
                language,
                sentiment,
            ),
            cursor,
            limit,
        )


@api.get("/analyses/{aid}")
def analysis(req: Request, aid: str) -> Analysis:
    with session(req) as (c, a):
        row = one(
            c,
            "select body from results join grants using(t,b,s) where actor=:u and id=:id",
            u=a["actor"],
            id=aid,
        )
        if not row:
            fail(404)
        return row["body"]


@api.get("/insights")
def insights(
    req: Request,
    brand_id: str,
    store_id: str,
    all_stores: bool = False,
    sample: bool | None = None,
    start: date | None = None,
    end: date | None = None,
    attribute: str | None = None,
    language: str | None = None,
    sentiment: Sign | None = None,
    minimum: Annotated[int, Query(ge=2, le=100)] = 2,
):
    with session(req) as (c, a):
        return trends(
            latest(c, listing_scope(c, a, brand_id, store_id, all_stores), sample),
            start,
            end,
            attribute,
            language,
            sentiment,
            minimum,
        )


class Export(Root):
    job_ids: list[ID] = Field(min_length=1, max_length=100)


def download(req, ids, brand_id=None):
    with session(req) as (c, a):
        jobs = [owned(c, a, j) for j in ids]
        if brand_id is not None:
            if any(j["b"] != brand_id for j in jobs):
                fail(403)
        elif len({(j["b"], j["s"]) for j in jobs}) != 1:
            fail(403)

        def select():
            if any(j["status"] not in ("succeeded", "partial", "failed") for j in jobs):
                fail(409)
            values = [
                x["body"]
                for j in ids
                for x in rows(
                    c,
                    "select body from tasks join results on results.id=tasks.result where job=:j order by n",
                    j=j,
                )
            ]
            if (
                not values
                or len(set(ids)) != len(ids)
                or len({v["review_id"] for v in values}) != len(values)
            ):
                fail(422, "Empty or ambiguous export")
            return dict(ids=[v["analysis_id"] for v in values])

        selection = mutate(c, a, req, ids, select) if req.method == "POST" else select()
        items = [
            one(
                c,
                "select body from results join grants using(t,b,s) where actor=:u and id=:id",
                id=i,
                u=a["actor"],
            )["body"]
            for i in selection["ids"]
        ]
        return Response(
            workbook(items),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=ReviewLens-Sandbox.xlsx"
            },
        )


@api.get("/exports/{j}")
def export(req: Request, j: str):
    return download(req, [j])


@api.post("/exports")
def combined(req: Request, x: Export, brand_id: str | None = None):
    return download(req, x.job_ids, brand_id)


app.include_router(api)
if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))
if __name__ == "__main__":
    Path("docs/openapi.json").write_text(
        json.dumps(app.openapi(), indent=2), encoding="utf8"
    )
