"""Smoke test for the applicant side of the MCQ (personal link, start, submit, grading) and the results list.

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_exam_taking [base_url]    (default http://localhost:8002)
No AI is used. Moves times with SQL in the db container (the API cannot) and deletes its job at the end.
"""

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


def bank_lines() -> list[str]:
    """5 questions, two options each. B ("right") is always the correct one."""
    lines = ["Topic: Python"]
    for number in range(1, 6):
        lines += [f"{number}. Smoke question {number}?", "A) wrong", "B) right", "Answer: B"]
    return lines


def main() -> None:
    env = read_env()
    schema = env.get("DB_SCHEMA", "hiring_assistant")
    client = httpx.Client(base_url=BASE, timeout=60)

    def psql(sql: str) -> str:
        out = subprocess.run(
            ["docker", "compose", "exec", "-T", "db", "psql", "-U", env["DB_USER"], "-d", env["DB_NAME"], "-t", "-A", "-c", sql],
            check=True,
            capture_output=True,
            text=True,
        )
        return out.stdout.strip()

    def login(email: str, password: str) -> dict[str, str]:
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(env["SEED_ADMIN_EMAIL"], env["SEED_ADMIN_PASSWORD"])
    recruiter = login(env["SEED_RECRUITER_EMAIL"], env["SEED_RECRUITER_PASSWORD"])

    job = client.post(
        "/jobs",
        headers=admin,
        json={
            "title": f"Exam Taking {uuid.uuid4().hex[:5]}",
            "company": "Smoke Test Ltd",
            "location": "Dhaka",
            "description": "A job used only to test the applicant side of the exam.",
            "required_skills": ["Python"],
            "mcq_pass_mark": 60,
        },
    ).json()["id"]

    try:
        client.patch(f"/jobs/{job}", headers=admin, json={"status": "published"})
        made = client.post(
            f"/exams/jobs/{job}",
            headers=admin,
            data={"total_questions": "5", "duration_minutes": "30", "window_minutes": "90"},
            files={"question_pdf": ("q.pdf", make_pdf(bank_lines()), "application/pdf")},
        )
        check("exam created", made.status_code, 201)
        check("exam approved", client.post(f"/exams/jobs/{job}/approve", headers=admin).status_code, 200)

        people = {}
        for name in ("Aisha", "Bilal", "Chitra", "Dipu"):
            r = client.post(
                f"/public/jobs/{job}/applications",
                data={"full_name": f"{name} Test", "email": f"{name.lower()}-{uuid.uuid4().hex[:4]}@example.com"},
                files={"cv": ("cv.pdf", make_pdf(["Python developer.", "Five years of work."]), "application/pdf")},
            )
            people[name] = r.json()["application_id"]
        ids = ",".join(f"'{i}'" for i in people.values())
        psql(f"update {schema}.applications set status='shortlisted' where id in ({ids})")
        psql(f"update {schema}.jobs set mcq_starts_at = now() + interval '30 minutes' where id = '{job}'")
        check("links are made for the 4 shortlisted applicants", client.post("/exams/send-links", headers=admin).json(), {"queued": 4})

        tokens = {}
        for name, app_id in people.items():
            body = psql(f"select body from {schema}.email_outbox where application_id = '{app_id}' and kind = 'exam_link'")
            tokens[name] = body.split("token=")[1].split()[0]

        def info(name):
            return client.get(f"/public/exams/{tokens[name]}")

        def start(name):
            return client.post(f"/public/exams/{tokens[name]}/start")

        def submit(name, answers):
            return client.post(f"/public/exams/{tokens[name]}/submit", json={"answers": answers})

        def pick(started: dict, wanted: str) -> dict[str, int]:
            """For every question, the shown position of the option with this text."""
            return {q["id"]: q["options"].index(wanted) for q in started["questions"]}

        # ---- wrong links
        check("unknown token", client.get("/public/exams/not-a-real-token").status_code, 404)
        check("very long token", client.get("/public/exams/" + "a" * 500).status_code, 404)
        check("unknown token cannot start", client.post("/public/exams/nope/start").status_code, 404)
        check("unknown token cannot submit", client.post("/public/exams/nope/submit", json={"answers": {}}).status_code, 404)

        # ---- before the opening time
        first = info("Aisha")
        check("not open yet", (first.status_code, first.json()["state"]), (200, "not_open_yet"))
        check("the info page has no questions or answers", {"questions", "correct_index", "answers"} & set(first.json()), set())
        check("cannot start before the opening time", start("Aisha").status_code, 409)
        check("cannot submit before starting", submit("Aisha", {}).status_code, 409)

        # ---- the test opens
        psql(f"update {schema}.jobs set mcq_starts_at = now() - interval '5 minutes' where id = '{job}'")
        check("now ready", info("Aisha").json()["state"], "ready")
        check("submit before start is refused", submit("Aisha", {}).status_code, 409)

        began = start("Aisha")
        started = began.json()
        check("start works", (began.status_code, len(started["questions"])), (200, 5))
        check("no correct answer is sent", "correct" in began.text.lower() or "answer" in began.text.lower(), False)
        check("each question shows 2 options", sorted(len(q["options"]) for q in started["questions"]), [2] * 5)
        check("timer is about 30 minutes", 29 * 60 <= started["remaining_seconds"] <= 30 * 60, True)
        again = start("Aisha").json()
        check("refresh returns the same questions and end time", ([q["id"] for q in again["questions"]], again["ends_at"]), ([q["id"] for q in started["questions"]], started["ends_at"]))
        check("state while taking", info("Aisha").json()["state"], "in_progress")

        # Aisha: 4 right, 1 wrong -> 80 %
        answers = pick(started, "right")
        first_q = started["questions"][0]
        answers[first_q["id"]] = first_q["options"].index("wrong")
        done = submit("Aisha", answers)
        check("submit works", (done.status_code, done.json()["on_time"]), (200, True))
        check("the applicant is not shown the score", {"score", "percent", "passed"} & set(done.json()), set())
        check("second submit is refused", submit("Aisha", answers).status_code, 409)
        check("start after submit is refused", start("Aisha").status_code, 409)
        check("state after submit", info("Aisha").json()["state"], "submitted")

        # Bilal: everything wrong, plus junk in the answers (ignored, never a crash)
        bilal = start("Bilal").json()
        junk = pick(bilal, "wrong") | {"not-a-question": 1}
        junk[bilal["questions"][0]["id"]] = 99
        check("junk answers are accepted and counted wrong", (submit("Bilal", junk).status_code,), (200,))

        # Chitra starts, then her time runs out
        check("Chitra starts", start("Chitra").status_code, 200)
        psql(f"update {schema}.exam_attempts set started_at = now() - interval '40 minutes' where application_id = '{people['Chitra']}'")
        check("time over is shown", info("Chitra").json()["state"], "time_over")
        check("cannot start again after time is over", start("Chitra").status_code, 409)
        late = submit("Chitra", pick(started, "right"))
        check("a late submit is closed without grading", (late.status_code, late.json()["on_time"]), (200, False))

        # Dipu never started and the window closed
        psql(f"update {schema}.exam_attempts set expires_at = now() - interval '1 minute' where application_id = '{people['Dipu']}'")
        check("window closed is shown", info("Dipu").json()["state"], "expired")
        check("cannot start after the window", start("Dipu").status_code, 409)

        # ---- results
        check("results need a login", client.get(f"/exams/jobs/{job}/results").status_code, 401)
        r = client.get(f"/exams/jobs/{job}/results", headers=recruiter)
        check("a recruiter can read the results", r.status_code, 200)
        res = r.json()
        check("counts", (res["pass_mark"], res["links_sent"], res["submitted"], res["passed"]), (60, 4, 3, 1))
        by_name = {i["applicant_name"]: i for i in res["items"]}
        check("Aisha: 4 of 5, 80 %, passed", (by_name["Aisha Test"]["score"], by_name["Aisha Test"]["percent"], by_name["Aisha Test"]["passed"]), (4, 80.0, True))
        check("Bilal: 0 of 5, failed", (by_name["Bilal Test"]["score"], by_name["Bilal Test"]["percent"], by_name["Bilal Test"]["passed"]), (0, 0.0, False))
        check("Chitra: closed with 0, failed", (by_name["Chitra Test"]["state"], by_name["Chitra Test"]["score"], by_name["Chitra Test"]["passed"]), ("submitted", 0, False))
        check("Dipu: never started", (by_name["Dipu Test"]["state"], by_name["Dipu Test"]["score"], by_name["Dipu Test"]["passed"]), ("not_started", None, None))
        check("best score first", res["items"][0]["applicant_name"], "Aisha Test")
        check("one attempt per applicant in the database", int(psql(f"select count(*) from {schema}.exam_attempts where application_id in ({ids})")), 4)
    finally:
        check("cleanup: delete the test job", client.delete(f"/jobs/{job}", headers=admin).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
