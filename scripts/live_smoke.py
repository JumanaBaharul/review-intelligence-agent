"""Opt-in single synthetic review via authenticated v1 and the real queue."""

import json
import time
from io import BytesIO
from pathlib import Path

import httpx
from openpyxl import load_workbook

from scripts.sample import business


def smoke():
    with httpx.Client(
        base_url="http://127.0.0.1:8001/v1/",
        headers={"Origin": "http://127.0.0.1:8001"},
    ) as client:
        auth = (
            client.post(
                "session",
                json=dict(
                    schema_version="1.0",
                    **json.loads(Path("private/login.json").read_text()),
                ),
            )
            .raise_for_status()
            .json()
        )
        client.headers.update(
            {"X-CSRF-Token": auth["csrf_token"], "Idempotency-Key": "live-smoke-4"}
        )
        body = dict(
            schema_version="1.0",
            review=dict(
                business=business(3).model_dump(),
                review_id="Loan-01",
                review_text="Loan approved on Tuesday.",
                source="api",
            ),
        )
        j = client.post("analyses", json=body).raise_for_status().json()["job_id"]
        for _ in range(110):
            job = client.get("jobs/" + j).raise_for_status().json()
            if job["status"] == "failed":
                raise RuntimeError(job["rows"][0]["error"]["code"])
            if job["result_id"]:
                break
            time.sleep(2)
        x = client.get("analyses/" + job["result_id"]).raise_for_status().json()
        w = load_workbook(
            BytesIO(client.get("exports/" + j).raise_for_status().content)
        )
        assert w.active["D2"].value == x["overall_sentiment"] and w.worksheets[
            1
        ].max_row == 1 + len(x["attributes"])
        print(
            x["overall_sentiment"],
            [(a["attribute_id"], a["sentiment"]) for a in x["attributes"]],
            x["provenance"]["model_id"],
        )
        client.delete("session")


if __name__ == "__main__":
    smoke()
