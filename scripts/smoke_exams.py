"""Smoke test for the admin side of the MCQ (question PDF, pattern, preview, approve, delete).

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_exams [base_url]    (default http://localhost:8002)
No AI is used. Creates two jobs and deletes them at the end (their exams go with them).
"""

import json
import subprocess
import sys
import uuid
from pathlib import Path

import httpx

from scripts.sample_pdf import make_pdf

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8002").rstrip("/") + "/api/v1"
failures = 0


def check(name: str, got, expected) -> None:
    global failures
    ok = got == expected
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name:62} expected {expected!r} got {got!r}")


def read_env() -> dict[str, str]:
    values = {}
    for line in Path(".env").read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip().strip('"')
    return values


def psql(env: dict[str, str], sql: str) -> str:
    """Run SQL in the db container (the API cannot move times or statuses, a test must)."""
    out = subprocess.run(
        ["docker", "compose", "exec", "-T", "db", "psql", "-U", env["DB_USER"], "-d", env["DB_NAME"], "-t", "-A", "-c", sql],
        check=True,
        capture_output=True,
        text=True,
    )
    return out.stdout.strip()


def bank_lines() -> list[str]:
    """5 Python questions and 4 SQL questions, two options each (short, so they fit the sample page)."""
    lines, number = [], 1
    for topic, count in (("Python", 5), ("SQL", 4)):
        lines.append(f"Topic: {topic}")
        for _ in range(count):
            lines += [f"{number}. Smoke question {number} about {topic}?", "A) wrong", "B) right", "Answer: B"]
            number += 1
    return lines


def main() -> None:
    env = read_env()
    client = httpx.Client(base_url=BASE, timeout=60)

    def login(email: str, password: str) -> dict[str, str]:
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(env["SEED_ADMIN_EMAIL"], env["SEED_ADMIN_PASSWORD"])
    recruiter = login(env["SEED_RECRUITER_EMAIL"], env["SEED_RECRUITER_PASSWORD"])
    job_ids: list[str] = []

    def new_job(label: str) -> str:
        job = client.post(
            "/jobs",
            headers=admin,
            json={
                "title": f"Exam Test {label} {uuid.uuid4().hex[:5]}",
                "company": "Smoke Test Ltd",
                "location": "Dhaka",
                "description": "A job used only to test the exam setup endpoints.",
                "required_skills": ["Python"],
            },
        ).json()
        job_ids.append(job["id"])
        return job["id"]

    pdf = make_pdf(bank_lines())

    def create(job: str, *, headers=None, file=None, **fields):
        data = {"total_questions": "5", "duration_minutes": "30"} | {k: str(v) for k, v in fields.items()}
        files = {"question_pdf": file or ("questions.pdf", pdf, "application/pdf")}
        return client.post(f"/exams/jobs/{job}", headers=headers or admin, data=data, files=files)

    try:
        job = new_job("A")
        check("no token", client.get(f"/exams/jobs/{job}").status_code, 401)
        check("recruiter cannot create an exam", create(job, headers=recruiter).status_code, 403)
        check("recruiter cannot see the answers", client.get(f"/exams/jobs/{job}", headers=recruiter).status_code, 403)
        check("preview before any exam", client.get(f"/exams/jobs/{job}", headers=admin).status_code, 404)
        check("unknown job", create(str(uuid.uuid4())).status_code, 404)

        check("not a PDF", create(job, file=("questions.txt", b"hello", "text/plain")).status_code, 422)
        check("fake PDF name", create(job, file=("questions.pdf", b"hello world", "application/pdf")).status_code, 422)
        check("PDF over 2 MB", create(job, file=("big.pdf", b"%PDF-" + b"0" * 2_000_100, "application/pdf")).status_code, 422)
        check("PDF with no questions", create(job, file=("empty.pdf", make_pdf(["Hello there."]), "application/pdf")).status_code, 422)
        check("more questions than the PDF has", create(job, total_questions=20).status_code, 422)
        check("total_questions 0", create(job, total_questions=0).status_code, 422)
        check("duration 1 minute", create(job, duration_minutes=1).status_code, 422)
        check("split is not JSON", create(job, topic_split="Python=5").status_code, 422)
        check("split with a zero", create(job, topic_split=json.dumps({"Python": 0, "SQL": 5})).status_code, 422)
        check("split does not add up", create(job, topic_split=json.dumps({"Python": 2, "SQL": 2})).status_code, 422)
        check("split with an unknown topic", create(job, topic_split=json.dumps({"Python": 3, "Java": 2})).status_code, 422)
        check("a split that uses a whole topic is fine", create(job, total_questions=6, topic_split=json.dumps({"Python": 2, "SQL": 4})).status_code, 201)
        client.delete(f"/exams/jobs/{job}", headers=admin)
        check("split above the topic size", create(job, total_questions=6, topic_split=json.dumps({"Python": 1, "SQL": 5})).status_code, 422)
        check("nothing was saved by the failures", client.get(f"/exams/jobs/{job}", headers=admin).status_code, 404)

        made = create(job, topic_split=json.dumps({"Python": 3, "sql": 2}), window_minutes=90)
        body = made.json()
        check("create the exam", made.status_code, 201)
        check("draft, 5 questions, max score 5", (body["status"], len(body["selected"]), body["max_score"]), ("draft", 5, 5))
        check("bank has 9 questions in 2 topics", (body["bank_size"], body["bank_topics"]), (9, {"Python": 5, "SQL": 4}))
        topics = sorted(q["topic"] for q in body["selected"])
        check("the split was followed (3 Python, 2 SQL)", topics, ["Python"] * 3 + ["SQL"] * 2)
        check("window and filename saved", (body["window_minutes"], body["source_filename"]), (90, "questions.pdf"))
        check("every selected question has its answer index", all(q["correct_index"] == 1 for q in body["selected"]), True)
        check("a second exam for the same job", create(job).status_code, 409)
        check("preview works", client.get(f"/exams/jobs/{job}", headers=admin).status_code, 200)

        check("recruiter cannot approve", client.post(f"/exams/jobs/{job}/approve", headers=recruiter).status_code, 403)
        approved = client.post(f"/exams/jobs/{job}/approve", headers=admin)
        check("admin approves", (approved.status_code, approved.json()["status"]), (200, "approved"))
        check("approving twice", client.post(f"/exams/jobs/{job}/approve", headers=admin).status_code, 409)
        check("an approved exam cannot be deleted", client.delete(f"/exams/jobs/{job}", headers=admin).status_code, 409)

        # random pick without a split, then delete the draft and upload again
        other = new_job("B")
        plain = create(other, total_questions=4)
        check("random pick without a split", (plain.status_code, len(plain.json()["selected"])), (201, 4))
        check("recruiter cannot delete a draft", client.delete(f"/exams/jobs/{other}", headers=recruiter).status_code, 403)
        check("admin deletes the draft", client.delete(f"/exams/jobs/{other}", headers=admin).status_code, 204)
        check("preview after delete", client.get(f"/exams/jobs/{other}", headers=admin).status_code, 404)
        check("upload again after delete", create(other, total_questions=3).status_code, 201)

        # ---- personal links (1 hour before the start)
        schema = env.get("DB_SCHEMA", "hiring_assistant")

        def apply(job_id: str, name: str, email: str) -> str:
            r = client.post(
                f"/public/jobs/{job_id}/applications",
                data={"full_name": name, "email": email},
                files={"cv": ("cv.pdf", make_pdf(["Python developer.", "Five years of work."]), "application/pdf")},
            )
            assert r.status_code == 201, r.text
            return r.json()["application_id"]

        def exam_job(label: str, starts_sql: str, window: int = 60, approve: bool = True) -> tuple[str, list[str]]:
            """A published job with an exam, 2 shortlisted applicants and 1 not shortlisted."""
            jid = new_job(label)
            client.patch(f"/jobs/{jid}", headers=admin, json={"status": "published"})
            assert create(jid, total_questions=3, window_minutes=window).status_code == 201
            if approve:
                assert client.post(f"/exams/jobs/{jid}/approve", headers=admin).status_code == 200
            ids = [apply(jid, f"Applicant {n}", f"{label.lower()}{n}-{uuid.uuid4().hex[:4]}@example.com") for n in (1, 2, 3)]
            psql(env, f"update {schema}.applications set status='shortlisted' where id in ('{ids[0]}','{ids[1]}')")
            psql(env, f"update {schema}.jobs set mcq_starts_at = {starts_sql} where id = '{jid}'")
            return jid, ids

        def attempts(ids: list[str]) -> int:
            quoted = ",".join(f"'{i}'" for i in ids)
            return int(psql(env, f"select count(*) from {schema}.exam_attempts where application_id in ({quoted})"))

        def link_mails(ids: list[str]) -> list[dict]:
            items = client.get("/notifications", headers=admin, params={"limit": 100}).json()["items"]
            return [m for m in items if m["application_id"] in ids and m["kind"] == "exam_link"]

        soon, soon_ids = exam_job("Soon", "now() + interval '30 minutes'", window=90)
        later, later_ids = exam_job("Later", "now() + interval '3 hours'")
        over, over_ids = exam_job("Over", "now() - interval '3 hours'")
        draft, draft_ids = exam_job("Draft", "now() + interval '30 minutes'", approve=False)

        check("recruiter cannot make links", client.post("/exams/send-links", headers=recruiter).status_code, 403)
        first = client.post("/exams/send-links", headers=admin)
        check("links are made for the 2 shortlisted applicants only", (first.status_code, first.json()), (200, {"queued": 2}))
        check("each got one attempt", attempts(soon_ids), 2)
        check("the not-shortlisted applicant got none", attempts(soon_ids[2:]), 0)
        check("one link email per shortlisted applicant", len(link_mails(soon_ids)), 2)
        check("running again makes nothing new", client.post("/exams/send-links", headers=admin).json(), {"queued": 0})
        check("still 2 attempts and 2 emails", (attempts(soon_ids), len(link_mails(soon_ids))), (2, 2))
        check("start is 3 hours away: no links yet", (attempts(later_ids), len(link_mails(later_ids))), (0, 0))
        check("window already closed: no links", (attempts(over_ids), len(link_mails(over_ids))), (0, 0))
        check("exam not approved: no links", (attempts(draft_ids), len(link_mails(draft_ids))), (0, 0))

        row = psql(
            env,
            f"select length(a.token_hash), a.expires_at = j.mcq_starts_at + interval '90 minutes' "
            f"from {schema}.exam_attempts a join {schema}.exams e on e.id=a.exam_id join {schema}.jobs j on j.id=e.job_id "
            f"where a.application_id = '{soon_ids[0]}'",
        )
        check("token is stored as a 64 character hash, expiry = start + window", row, "64|t")
        body = psql(env, f"select body from {schema}.email_outbox where application_id = '{soon_ids[0]}' and kind='exam_link'")
        token = body.split("token=")[1].split()[0] if "token=" in body else ""
        stored = psql(env, f"select count(*) from {schema}.exam_attempts where token_hash = '{token}'")
        check("the raw token in the email is not what the database stores", (len(token) > 30, stored), (True, "0"))

        # the time comes for the "Later" job: the next run makes its links
        psql(env, f"update {schema}.jobs set mcq_starts_at = now() + interval '50 minutes' where id = '{later}'")
        check("start within the hour: links are made", client.post("/exams/send-links", headers=admin).json(), {"queued": 2})
    finally:
        for job_id in job_ids:
            check("cleanup: delete a test job", client.delete(f"/jobs/{job_id}", headers=admin).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
