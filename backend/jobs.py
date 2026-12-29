from datetime import UTC, datetime
from uuid import uuid4

from backend.db import engine, lock, one, query, rows
from backend.domain import Brand, Business, Review, hash_json, mask, taxonomy
from backend.provider import MODEL, VERSION, Failure, infer
from backend.resources import Analysis


def uid():
    return uuid4().hex


def snapshot(store, brand):
    b = Business.model_validate(store)
    p = Brand.model_validate(brand)
    nodes = taxonomy(b, p.attributes)
    return dict(
        nodes=nodes,
        business=store,
        languages=p.supported_languages,
        taxonomy_version=p.config_version,
        version=hash_json([store, brand, MODEL, VERSION]),
    )


def error(code, trace, retry=False):
    return dict(
        code=code,
        message=code.replace("_", " ").capitalize(),
        trace_id=trace,
        retryable=retry,
    )


class Conflict(Exception):
    pass


def enqueue(c, scope, actor, trace, snap, entries, expected=None, ref=None):
    job = uid()
    args = dict(**scope, j=job, trace=trace, actor=actor)
    query(
        c,
        "insert into jobs(t,b,s,id,trace,actor,status,snapshot) values(:t,:b,:s,:j,:trace,:actor,'queued',:snap)",
        **args,
        snap=snap,
    )
    for n, r, problem in entries:
        key = rev = None
        if r:
            p = dict(
                **args, rid=r.review_id, source=r.source, digest=r.digest(scope["t"])
            )
            lock(c, str([scope, r.source, r.review_id]))
            old = one(
                c,
                "select * from reviews where t=:t and b=:b and s=:s and source=:source and rid=:rid order by rev desc limit 1",
                **p,
            )
            changed = old and old["digest"] != p["digest"]
            if expected and (
                not changed or old["rev"] != expected or ref != old["ref"]
            ):
                raise Conflict()
            if changed and not expected:
                if len(entries) == 1:
                    raise Conflict()
                problem = "REVISION_REQUIRED"
            else:
                key = old["ref"] if old else uid()
                rev = old["rev"] + int(bool(changed)) if old else 1
                if not old or changed:
                    query(
                        c,
                        "insert into reviews values(:t,:b,:s,:source,:rid,:rev,:key,:digest,:body)",
                        **p,
                        key=key,
                        rev=rev,
                        body=r.model_dump(),
                    )
        query(
            c,
            "insert into tasks(t,b,s,job,n,ref,rev,status,error) values(:t,:b,:s,:j,:n,:key,:rev,:status,:err)",
            **args,
            n=n,
            key=key,
            rev=rev,
            status="failed" if problem else "queued",
            err=error(problem, trace) if problem else None,
        )
    refresh(c, job)
    return report(c, job)


def refresh(c, j):
    lock(c, j)
    statuses = {
        x["status"] for x in rows(c, "select status from tasks where job=:j", j=j)
    }
    state = next(
        (x for x in ["running", "queued", "retry_wait"] if x in statuses),
        "partial" if len(statuses) > 1 else next(iter(statuses)),
    )
    query(c, "update jobs set status=:state where id=:j", j=j, state=state)


def report(c, j, cursor=0, limit=100):
    job = one(c, "select * from jobs where id=:j", j=j)
    items = [
        dict(x)
        for x in rows(
            c,
            """select n as row,status,result result_id,error,attempt,due next_attempt,
            ref review_ref,rev revision,rid review_id from tasks
            left join reviews using(t,b,s,ref,rev) where job=:j order by n""",
            j=j,
        )
    ]
    for x in items:
        x["next_attempt"] = (
            x["next_attempt"].isoformat() if x["status"] == "retry_wait" else None
        )
    return dict(
        schema_version="1.0",
        job_id=j,
        status=job["status"],
        trace_id=job["trace"],
        created=job["created"].isoformat(),
        counts=dict(
            total=len(items),
            succeeded=sum(x["status"] == "succeeded" for x in items),
            failed=sum(x["status"] == "failed" for x in items),
        ),
        result_id=items[0]["result_id"] if len(items) == 1 else None,
        rows=items[cursor : cursor + limit],
        next_cursor=cursor + limit if len(items) > cursor + limit else None,
    )


def save(c, x, r, data, model=MODEL, origin="Unknown", recorded=None):
    snap = x["snapshot"]
    scope = dict(
        t=x["t"], b=x["b"], s=x["s"], ref=x["ref"], rev=x["rev"], v=snap["version"]
    )
    lock(c, x["ref"])
    old = one(
        c,
        "select id from results where t=:t and b=:b and s=:s and ref=:ref and rev=:rev and version=:v",
        **scope,
    )
    if old:
        return old["id"]
    aid = uid()
    if one(
        c,
        "select 1 from reviews where t=:t and b=:b and s=:s and ref<>:ref and body->>'review_text'=:txt",
        **scope,
        txt=r.review_text,
    ):
        data["uncertainty_reasons"].append("same text on another review")
    body = dict(
        data,
        schema_version="1.0",
        analysis_id=aid,
        brand_id=x["b"],
        store_id=x["s"],
        review_id=r.review_id,
        review_ref=x["ref"],
        revision=x["rev"],
        source=r.source,
        review_digest=r.digest(x["t"]),
        review_text=mask(r.review_text),
        review_date=r.review_date,
        star_rating=r.star_rating,
        business=snap["business"],
        taxonomy_version=snap["taxonomy_version"],
        processed_at=recorded["at"] if recorded else datetime.now(UTC).isoformat(),
        provenance=dict(
            model_id=model,
            prompt_version=recorded["version"] if recorded else VERSION,
            config_version=snap["business"]["config_version"],
            trace_id=x["trace"],
            origin=origin,
        ),
    )
    Analysis.model_validate(body).check_review(r, x["t"])
    query(
        c,
        "insert into results(t,b,s,id,ref,rev,version,body,created) values(:t,:b,:s,:id,:ref,:rev,:v,:body,clock_timestamp())",
        **scope,
        id=aid,
        body=body,
    )
    for a in data["attributes"]:
        query(
            c,
            "insert into aspects values(:t,:b,:s,:id,:attr,:sign,:ev)",
            **scope,
            id=aid,
            attr=a["attribute_id"],
            sign=a["sentiment"],
            ev=a["evidence"],
        )
    return aid


def step(provider=infer, tenant=None):
    with engine.begin() as c:
        x = one(
            c,
            """select q.*,j.snapshot,j.trace,j.created,r.body,a.id cached from tasks q join jobs j on j.id=q.job
  join reviews r on (r.t,r.b,r.s,r.ref,r.rev)=(q.t,q.b,q.s,q.ref,q.rev)
  left join results a on (a.t,a.b,a.s,a.ref,a.rev)=(q.t,q.b,q.s,q.ref,q.rev) and a.version=j.snapshot->>'version'
  where q.status in ('queued','running','retry_wait') and q.due<=now() and (:tenant='' or q.t=:tenant)
  order by q.due,q.n limit 1 for update of q skip locked""",
            tenant=tenant or "",
        )
        if not x:
            return False
        params = dict(j=x["job"], n=x["n"])
        query(
            c,
            "update tasks set status='running',attempt=attempt+1,due=now()+interval '100 seconds' where job=:j and n=:n",
            **params,
        )
        refresh(c, x["job"])
    result = x["cached"]
    err = None
    delay = 0
    refund = 0
    data = None
    # The immutable review can predate a configuration change.
    r = Review.model_validate(dict(x["body"], business=x["snapshot"]["business"]))
    try:
        if not result:
            if x["attempt"] >= 3 or (datetime.now(UTC) - x["created"]).days >= 1:
                raise Failure("BUDGET_EXHAUSTED")
            data = provider(
                r,
                x["snapshot"],
                x["trace"],
                (x["error"] or {}).get("code") == "INVALID_OUTPUT",
            )
    except Failure as e:
        err = error(e.code, x["trace"], e.retry)
        refund = int(not e.spent)
        if e.retry and (not e.spent or x["attempt"] < 2):
            delay = e.delay or 62
    except Exception:
        err = error("ANALYSIS_ERROR", x["trace"])
    with engine.begin() as c:
        if not one(
            c,
            "select 1 from tasks where job=:j and n=:n and status='running' and attempt=:a for update",
            **params,
            a=x["attempt"] + 1,
        ):
            return True
        if data:
            result = save(
                c,
                x,
                r,
                data,
                "fixture" if provider != infer else MODEL,
                x["snapshot"].get("origin")
                or ("Imported" if r.source == "excel" else "Unknown"),
            )
        state = "succeeded" if result else "retry_wait" if delay else "failed"
        query(
            c,
            "update tasks set result=:rid,error=:err,status=:state,attempt=attempt-:refund,due=now()+:delay*interval '1 second' where job=:j and n=:n",
            **params,
            rid=result,
            state=state,
            err=err,
            delay=delay,
            refund=refund,
        )
        refresh(c, x["job"])
    return True
