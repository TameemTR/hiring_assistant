"""Smoke test for the email outbox (MOCK sender: nothing leaves the computer).

Usage: docker compose up -d --build, then
    uv run python -m scripts.smoke_notifications [base_url]    (default http://localhost:8002)
Needs the db container from docker compose (there is no endpoint that queues an email yet, so
the test inserts outbox rows with psql). It removes its own rows and job at the end.
"""

import subprocess
import sys
import uuid
from pathlib import Path

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8002").rstrip("/") + "/api/v1"
failures = 0


def read_env() -> dict[str, str]:
    values = {}
    for line in Path(".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"')
    return values


def check(name: str, got, expected) -> None:
    global failures
    ok = got == expected
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name:62} expected {expected!r} got {got!r}")


def psql(env: dict[str, str], sql: str) -> None:
    subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", env["DB_USER"], "-d", env["DB_NAME"], "-c", sql],
        check=True,
        capture_output=True,
    )


def main() -> None:
    env = read_env()
    schema = env.get("DB_SCHEMA", "hiring_assistant")
    tag = uuid.uuid4().hex[:8]
    client = httpx.Client(base_url=BASE, timeout=60)

    def login(email: str, password: str) -> dict[str, str]:
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(env["SEED_ADMIN_EMAIL"], env["SEED_ADMIN_PASSWORD"])
    recruiter = login(env["SEED_RECRUITER_EMAIL"], env["SEED_RECRUITER_PASSWORD"])

    def queue(label: str, to: str, key: str | None = None) -> None:
        psql(
            env,
            f"insert into {schema}.email_outbox (id, kind, dedupe_key, to_email, subject, body) "
            f"values (gen_random_uuid(), 'smoke', '{key or f'smoke-{tag}-{label}'}', '{to}', "
            f"'Smoke {label}', 'secret-body-{tag}')",
        )

    try:
        check("list needs a token", client.get("/notifications").status_code, 401)
        check("send needs admin", client.post("/notifications/send-pending", headers=recruiter).status_code, 403)
        check("retry needs admin", client.post(f"/notifications/{uuid.uuid4()}/retry", headers=recruiter).status_code, 403)
        check("recruiter can list", client.get("/notifications", headers=recruiter).status_code, 200)

        # The background loop may send rows by itself, so create the failing one first and look it up by key.
        queue("ok", f"nadia-{tag}@example.com")
        queue("bad", f"rahim-{tag}@fail.example.com")
        # Same key twice is refused by the database (the service uses ON CONFLICT DO NOTHING on this key).
        try:
            queue("dup", f"nadia-{tag}@example.com", key=f"smoke-{tag}-ok")
            check("duplicate dedupe_key refused", "accepted", "refused")
        except subprocess.CalledProcessError:
            check("duplicate dedupe_key refused", "refused", "refused")

        first = client.post("/notifications/send-pending", headers=admin)
        check("admin sends pending", first.status_code, 200)
        second = client.post("/notifications/send-pending", headers=admin).json()
        check("running again sends nothing new", (second["sent"], second["failed"]), (0, 0))

        items = client.get("/notifications?limit=100", headers=admin).json()["items"]
        mine = {i["subject"]: i for i in items if tag in i["to_email"]}
        check("ok email is sent via mock", (mine["Smoke ok"]["status"], mine["Smoke ok"]["provider"]), ("sent", "mock"))
        check("fail-domain email is failed with a message", (mine["Smoke bad"]["status"], bool(mine["Smoke bad"]["last_error"])), ("failed", True))
        check("body never shown in the list", any("body" in i for i in items), False)
        check("filter by status", {i["status"] for i in client.get("/notifications?status=failed", headers=admin).json()["items"]}, {"failed"})
        check("bad status filter", client.get("/notifications?status=nope", headers=admin).status_code, 422)

        bad_id = mine["Smoke bad"]["id"]
        check("retry a sent email is refused", client.post(f"/notifications/{mine['Smoke ok']['id']}/retry", headers=admin).status_code, 409)
        check("retry unknown id", client.post(f"/notifications/{uuid.uuid4()}/retry", headers=admin).status_code, 404)
        retried = client.post(f"/notifications/{bad_id}/retry", headers=admin)
        check("retry a failed email: still fails, attempts go up", (retried.status_code, retried.json()["status"], retried.json()["attempts"]), (200, "failed", 2))

        psql(env, f"update {schema}.email_outbox set to_email = 'rahim-{tag}@example.com' where id = '{bad_id}'")
        fixed = client.post(f"/notifications/{bad_id}/retry", headers=admin)
        check("retry after the address is fixed -> sent", (fixed.status_code, fixed.json()["status"], fixed.json()["last_error"]), (200, "sent", None))
    finally:
        psql(env, f"delete from {schema}.email_outbox where dedupe_key like 'smoke-{tag}-%'")

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
