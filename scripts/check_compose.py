"""Build and test a disposable project, isolated from local credentials."""

import argparse
import json
import os
import secrets
import subprocess
import time

import httpx


def verify(browser=False):
    env = dict(
        os.environ,
        MIGRATION_PASSWORD=secrets.token_hex(24),
        PGPASSWORD=secrets.token_hex(24),
        GROQ_API_KEY="",
        REVIEWLENS_SERVICE_TOKEN="",
    )
    project = "lenscheck" + secrets.token_hex(6)

    def compose(*args, capture=False):
        return subprocess.run(
            args=[
                "docker",
                "compose",
                "--env-file",
                ".env.example",
                "-p",
                project,
                "-f",
                "compose.yaml",
                "-f",
                "compose.check.yaml",
                *args,
            ],
            check=True,
            stdout=subprocess.PIPE if capture else None,
            env=env,
        )

    try:
        compose("up", "-d", "--wait", "--build")
        time.sleep(2)
        for script in [
            (
                "-m",
                "scripts.provision",
            ),
            (
                "-m",
                "scripts.demo",
            ),
            ("-m", "pytest", "-q"),
        ]:
            compose("exec", "-T", "app", "python", *script)
        assert (
            httpx.get("http://127.0.0.1:18001/v1/health")
            .raise_for_status()
            .json()["database"]
        )
        if browser:
            from tests.browser import check

            login = compose(
                "exec", "-T", "app", "cat", "private/login.json", capture=True
            )
            check("http://127.0.0.1:18001", json.loads(login.stdout))
        print("Isolated startup verified")
    finally:
        compose("down", "--rmi", "local")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", action="store_true")
    verify(parser.parse_args().browser)
