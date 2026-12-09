"""Smoke test for deadline handling and CV screening. Uses the MOCK AI only (no cost).

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_screening [base_url]    (default http://localhost:8002)
Needs LLM_PROVIDER=mock in .env, and the db container from docker compose (it moves a job's
publish date into the past, which the API cannot do). Creates two jobs and deletes them at the end.
"""

import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from scripts.sample_pdf import make_pdf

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


def make_due(env: dict[str, str], job_id: str) -> None:
    """Pretend the job was published a year ago."""
    sql = (
        f"update {env.get('DB_SCHEMA', 'hiring_assistant')}.jobs "
        f"set published_at = now() - interval '365 days' where id = '{job_id}'"
    )
    subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", env["DB_USER"], "-d", env["DB_NAME"], "-c", sql],
        check=True,
        capture_output=True,
    )


def main() -> None:
    env = read_env()
    if env.get("LLM_PROVIDER", "mock") != "mock":
        sys.exit("Set LLM_PROVIDER=mock in .env first (this test must not spend OpenAI credit).")

    # The AI answer check: pure function, no server needed.
    from app.modules.screening.services import parse_output

    good = '{"score": 70, "strengths": ["a"], "gaps": [], "reasons": "ok"}'
    check("AI answer: valid JSON accepted", parse_output(good).score, 70)
    check("AI answer: valid JSON in a code fence accepted", parse_output(f"```json\n{good}\n```").score, 70)
    for name, bad in {
        "score above 100": '{"score": 150, "strengths": [], "gaps": [], "reasons": "x"}',
        "missing key": '{"score": 50, "strengths": []}',
        "not JSON": "I think this is a great candidate!",
        "too many strengths": '{"score": 50, "strengths": ["a","b","c","d","e","f"], "gaps": [], "reasons": "x"}',
    }.items():
        try:
            parse_output(bad)
            check(f"AI answer rejected: {name}", "accepted", "rejected")
        except ValueError:
            check(f"AI answer rejected: {name}", "rejected", "rejected")

    client = httpx.Client(base_url=BASE, timeout=120)

    def login(email: str, password: str) -> dict[str, str]:
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(env["SEED_ADMIN_EMAIL"], env["SEED_ADMIN_PASSWORD"])
    recruiter = login(env["SEED_RECRUITER_EMAIL"], env["SEED_RECRUITER_PASSWORD"])
    job_ids: list[str] = []

    def new_job(label: str, minimum: int) -> str:
        job = client.post(
            "/jobs",
            headers=admin,
            json={
                "title": f"Backend Engineer {label} {uuid.uuid4().hex[:5]}",
                "company": "Smoke Test Ltd",
                "location": "Dhaka",
                "description": "Build and run backend services for our hiring product.",
                "required_skills": ["Python", "FastAPI", "Docker"],
                "min_applications": minimum,
                "deadline_days": 7,
            },
        ).json()
        job_ids.append(job["id"])
        client.patch(f"/jobs/{job['id']}", headers=admin, json={"status": "published"})
        return job["id"]

    def apply(job_id: str, name: str, email: str, lines: list[str]) -> int:
        r = client.post(
            f"/public/jobs/{job_id}/applications",
            data={"full_name": name, "email": email},
            files={"cv": ("cv.pdf", make_pdf(lines), "application/pdf")},
        )
        return r.status_code

    def job_status(job_id: str) -> str:
        return client.get(f"/jobs/{job_id}", headers=admin).json()["status"]

    try:
        # ---- enough applications: screening starts after the deadline
        job = new_job("Enough", 3)
        cvs = {
            "strong": ("Strong Candidate", "strong@example.com", ["Senior engineer.", "Python, FastAPI and Docker in production for six years."]),
            "medium": ("Medium Candidate", "medium@example.com", ["Developer.", "Four years of Python scripting and automation work."]),
            "weak": ("Weak Candidate", "weak@example.com", ["Graphic designer.", "Brand identity, posters and illustration for clients."]),
        }
        for name, email, lines in cvs.values():
            check(f"apply: {email}", apply(job, name, email, lines), 201)

        check("screening before the deadline is refused", client.post(f"/screening/jobs/{job}/run", headers=admin).status_code, 409)
        client.post("/jobs/process-due", headers=admin)
        check("deadline check before the deadline changes nothing", job_status(job), "published")
        check("deadline check needs admin", client.post("/jobs/process-due", headers=recruiter).status_code, 403)

        make_due(env, job)
        done = client.post("/jobs/process-due", headers=admin).json()
        mine = [d for d in done if d["job_id"] == job]
        check("deadline passed: this job was handled", len(mine), 1)
        check("enough applications -> screening", mine[0]["new_status"], "screening")
        check("running the check again does nothing to it", [d for d in client.post("/jobs/process-due", headers=admin).json() if d["job_id"] == job], [])
        check("applying after the deadline", apply(job, "Late Person", "late@example.com", cvs["strong"][2]), 409)

        check("recruiter cannot run screening", client.post(f"/screening/jobs/{job}/run", headers=recruiter).status_code, 403)
        run = client.post(f"/screening/jobs/{job}/run", headers=admin)
        check("admin runs screening", run.status_code, 200)
        check("3 applications screened", (run.json()["screened"], run.json()["failed"], run.json()["remaining"]), (3, 0, 0))
        again = client.post(f"/screening/jobs/{job}/run", headers=admin).json()
        check("running screening again screens nothing new", again["screened"], 0)

        results = client.get(f"/screening/jobs/{job}/results", headers=recruiter)
        check("recruiter can read results", results.status_code, 200)
        items = results.json()["items"]
        check("best score first", [i["applicant_name"] for i in items], ["Strong Candidate", "Medium Candidate", "Weak Candidate"])
        check("scores follow the skills in the CV", [i["ai_score"] for i in items], [100, 53, 30])
        check("results are labelled mock", {i["provider"] for i in items}, {"mock"})
        check("strengths and gaps are lists", (items[0]["strengths"][0], items[2]["gaps"][0]), ("CV mentions Python", "No mention of Python"))
        check("application status is screened", {i["application_status"] for i in items}, {"screened"})

        weak_id, strong_id = items[2]["application_id"], items[0]["application_id"]
        check("recruiter cannot override", client.patch(f"/screening/applications/{weak_id}/override", headers=recruiter, json={"score": 90}).status_code, 403)
        check("override above 100", client.patch(f"/screening/applications/{weak_id}/override", headers=admin, json={"score": 101}).status_code, 422)
        check("override unknown application", client.patch(f"/screening/applications/{uuid.uuid4()}/override", headers=admin, json={"score": 90}).status_code, 404)
        check("admin overrides a score", client.patch(f"/screening/applications/{weak_id}/override", headers=admin, json={"score": 95, "note": "Strong portfolio in the interview notes."}).status_code, 204)
        items = client.get(f"/screening/jobs/{job}/results", headers=admin).json()["items"]
        check("override wins, AI score stays visible", (items[1]["applicant_name"], items[1]["final_score"], items[1]["ai_score"]), ("Weak Candidate", 95, 30))
        check("list is ordered by the final score", [i["final_score"] for i in items], [100, 95, 53])

        mcq_at = (datetime.now(timezone.utc) + timedelta(days=7)).replace(microsecond=0).isoformat()
        check("shortlist with a foreign id", client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [str(uuid.uuid4())], "mcq_starts_at": mcq_at}).status_code, 422)
        check("shortlist without an MCQ date", client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [strong_id]}).status_code, 422)
        check("MCQ date in the past", client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [strong_id], "mcq_starts_at": "2020-01-01T10:00:00+06:00"}).status_code, 422)
        check("MCQ date without a time zone", client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [strong_id], "mcq_starts_at": "2030-01-01T10:00:00"}).status_code, 422)
        check("recruiter cannot approve a shortlist", client.post(f"/screening/jobs/{job}/shortlist", headers=recruiter, json={"application_ids": [strong_id], "mcq_starts_at": mcq_at}).status_code, 403)
        short = client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [strong_id, weak_id], "mcq_starts_at": mcq_at})
        check("admin approves the shortlist", (short.status_code, short.json().get("shortlisted"), short.json().get("emails_queued")), (200, 2, 2))
        saved = client.get(f"/jobs/{job}", headers=admin).json().get("mcq_starts_at")
        check("MCQ start is saved on the job", (saved or "")[:16] == mcq_at[:16], True)
        again = client.post(f"/screening/jobs/{job}/shortlist", headers=admin, json={"application_ids": [strong_id, weak_id], "mcq_starts_at": mcq_at})
        check("approving again queues no second email", (again.status_code, again.json().get("emails_queued")), (200, 0))
        mails = [
            m for m in client.get("/notifications", headers=admin, params={"limit": 100}).json()["items"]
            if m["application_id"] in (strong_id, weak_id) and m["kind"] == "shortlisted"
        ]
        check("one shortlisted email per applicant in the outbox", len(mails), 2)
        statuses = {i["applicant_name"]: i["application_status"] for i in client.get(f"/screening/jobs/{job}/results", headers=admin).json()["items"]}
        check("statuses after the shortlist", statuses, {"Strong Candidate": "shortlisted", "Weak Candidate": "shortlisted", "Medium Candidate": "screened"})

        # ---- too few applications: the admin decides
        few = new_job("Few", 5)
        check("apply to the second job", apply(few, "Only One", "one@example.com", cvs["strong"][2]), 201)
        make_due(env, few)
        mine = [d for d in client.post("/jobs/process-due", headers=admin).json() if d["job_id"] == few]
        check("too few applications -> awaiting decision", (mine[0]["new_status"], mine[0]["applications"]), ("awaiting_decision", 1))
        check("no applying while the admin decides", apply(few, "Another", "two@example.com", cvs["strong"][2]), 409)
        check("screening is not allowed yet", client.post(f"/screening/jobs/{few}/run", headers=admin).status_code, 409)

        extended = client.post(f"/jobs/{few}/extend", headers=admin, json={"extra_days": 7})
        check("admin extends the deadline", (extended.status_code, extended.json()["status"], extended.json()["deadline_days"]), (200, "published", 7))
        check("the new window starts today (the old deadline was long over)", [d for d in client.post("/jobs/process-due", headers=admin).json() if d["job_id"] == few], [])
        check("extend by 0 days", client.post(f"/jobs/{few}/extend", headers=admin, json={"extra_days": 0}).status_code, 422)
        check("extend needs admin", client.post(f"/jobs/{few}/extend", headers=recruiter, json={"extra_days": 3}).status_code, 403)
        check("applying works again", apply(few, "Another", "two@example.com", cvs["strong"][2]), 201)

        # An extension before the deadline adds days to the deadline that is still ahead.
        early = client.post(f"/jobs/{few}/extend", headers=admin, json={"extra_days": 3})
        check("extend before the deadline adds days", (early.status_code, early.json()["deadline_days"]), (200, 10))
        codes = [client.post(f"/jobs/{few}/extend", headers=admin, json={"extra_days": 60}).status_code for _ in range(3)]
        check("total deadline above 180 days is refused (10 +60 +60 +60)", codes, [200, 200, 422])

        make_due(env, few)
        client.post("/jobs/process-due", headers=admin)
        check("still too few -> awaiting decision again", job_status(few), "awaiting_decision")
        reposted = client.patch(f"/jobs/{few}", headers=admin, json={"status": "published", "description": "Improved description of the backend role."})
        check("repost starts a new window", (reposted.status_code, reposted.json()["status"]), (200, "published"))
        check("applying works after the repost", apply(few, "Third Person", "three@example.com", cvs["medium"][2]), 201)
        check("extend a closed job is refused", (client.patch(f"/jobs/{few}", headers=admin, json={"status": "closed"}).status_code, client.post(f"/jobs/{few}/extend", headers=admin, json={"extra_days": 3}).status_code), (200, 409))
    finally:
        for job_id in job_ids:
            check("cleanup: delete a test job", client.delete(f"/jobs/{job_id}", headers=admin).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
