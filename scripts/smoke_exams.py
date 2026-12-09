"""Smoke test for the admin side of the MCQ (question PDF, pattern, preview, approve, delete).

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_exams [base_url]    (default http://localhost:8002)
No AI is used. Creates two jobs and deletes them at the end (their exams go with them).
"""

import json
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
    finally:
        for job_id in job_ids:
            check("cleanup: delete a test job", client.delete(f"/jobs/{job_id}", headers=admin).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
