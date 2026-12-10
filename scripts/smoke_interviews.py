"""Smoke test for step 10: the admin approves applicants who passed the MCQ and each gets an interview slot.

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_interviews [base_url]    (default http://localhost:8002)
No AI and no real calendar are used (mock calendar, mock email). Moves times with SQL in the db container
and deletes its job at the end.
"""

import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from scripts.sample_pdf import make_pdf

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8002").rstrip("/") + "/api/v1"
DHAKA = timezone(timedelta(hours=6))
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
            "title": f"Interview Test {uuid.uuid4().hex[:5]}",
            "company": "Smoke Test Ltd",
            "location": "Dhaka",
            "description": "A job used only to test interview scheduling.",
            "required_skills": ["Python"],
            "mcq_pass_mark": 60,
        },
    ).json()["id"]

    try:
        client.patch(f"/jobs/{job}", headers=admin, json={"status": "published"})
        client.post(
            f"/exams/jobs/{job}",
            headers=admin,
            data={"total_questions": "5", "duration_minutes": "30", "window_minutes": "90"},
            files={"question_pdf": ("q.pdf", make_pdf(bank_lines()), "application/pdf")},
        )
        client.post(f"/exams/jobs/{job}/approve", headers=admin)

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
        client.post("/exams/send-links", headers=admin)
        psql(f"update {schema}.jobs set mcq_starts_at = now() - interval '5 minutes' where id = '{job}'")

        tokens = {}
        for name, app_id in people.items():
            body = psql(f"select body from {schema}.email_outbox where application_id = '{app_id}' and kind = 'exam_link'")
            tokens[name] = body.split("token=")[1].split()[0]

        def take(name: str, wanted: str) -> None:
            started = client.post(f"/public/exams/{tokens[name]}/start").json()
            answers = {q["id"]: q["options"].index(wanted) for q in started["questions"]}
            client.post(f"/public/exams/{tokens[name]}/submit", json={"answers": answers})

        take("Aisha", "right")   # 100 %, passed
        take("Bilal", "right")   # 100 %, passed
        take("Chitra", "wrong")  # 0 %, failed
        # Dipu never took the test.

        approve_url = f"/interviews/jobs/{job}/approve"
        ok_ids = [people["Aisha"], people["Bilal"]]

        # ---- who may do this
        check("approve needs a login", client.post(approve_url, json={"application_ids": ok_ids}).status_code, 401)
        check("a recruiter cannot approve", client.post(approve_url, headers=recruiter, json={"application_ids": ok_ids}).status_code, 403)
        check("list needs a login", client.get(f"/interviews/jobs/{job}").status_code, 401)

        # ---- bad input
        check("empty list is refused", client.post(approve_url, headers=admin, json={"application_ids": []}).status_code, 422)
        check("not_before without time zone is refused", client.post(approve_url, headers=admin, json={"application_ids": ok_ids, "not_before": "2030-01-01T10:00:00"}).status_code, 422)
        check("unknown job", client.post(f"/interviews/jobs/{uuid.uuid4()}/approve", headers=admin, json={"application_ids": ok_ids}).status_code, 404)
        check("applicant who failed is refused", client.post(approve_url, headers=admin, json={"application_ids": [people["Chitra"]]}).status_code, 422)
        check("applicant who never took the test is refused", client.post(approve_url, headers=admin, json={"application_ids": [people["Dipu"]]}).status_code, 422)
        check("a random id is refused", client.post(approve_url, headers=admin, json={"application_ids": [str(uuid.uuid4())]}).status_code, 422)
        check("nothing was scheduled by the refused calls", int(psql(f"select count(*) from {schema}.interviews where job_id = '{job}'")), 0)

        # ---- approve the two who passed
        first = client.post(approve_url, headers=admin, json={"application_ids": ok_ids})
        check("approve works", first.status_code, 200)
        body = first.json()
        check("two scheduled, two emails", (body["scheduled"], body["already_scheduled"], body["emails_queued"]), (2, 0, 2))
        items = body["items"]
        check("two interviews returned", len(items), 2)
        starts = [datetime.fromisoformat(i["scheduled_at"]) for i in items]
        ends = [datetime.fromisoformat(i["ends_at"]) for i in items]
        now = datetime.now(timezone.utc)
        check("all are at least 23 hours away", all(s - now > timedelta(hours=23) for s in starts), True)
        check("slots are 30 minutes long", {(e - s).seconds // 60 for s, e in zip(starts, ends)}, {30})
        local = [s.astimezone(DHAKA) for s in starts]
        check("inside working hours (10:00-17:00)", all(10 <= t.hour < 17 and (t.hour, t.minute) <= (16, 30) for t in local), True)
        check("never on Friday or Saturday", all(t.weekday() not in (4, 5) for t in local), True)
        check("never in the 13:00-14:00 busy hour", all(t.hour != 13 for t in local), True)
        ordered = sorted(zip(starts, ends))
        check("the two slots do not overlap", ordered[0][1] <= ordered[1][0], True)
        check("every interview has a labelled mock Meet link", all(i["meet_link"] and i["provider"] == "mock" and "MOCK" in i["meet_link"] for i in items), True)
        check("Meet link is not sent yet", {i["link_sent_at"] for i in items}, {None})
        check("no feedback or decision yet", {(i["feedback"], i["decision"]) for i in items}, {(None, None)})

        # ---- emails: date only, never the Meet link
        mails = psql(f"select body from {schema}.email_outbox where kind = 'interview_scheduled' and application_id in ({ids})").splitlines()
        check("two interview emails in the outbox", int(psql(f"select count(*) from {schema}.email_outbox where kind = 'interview_scheduled' and application_id in ({ids})")), 2)
        check("the email does not contain the Meet link", "meet.example.com" in " ".join(mails), False)
        check("the email says the link comes 12 hours before", "12 hours" in " ".join(mails), True)
        check("application status is interview_scheduled", psql(f"select string_agg(distinct status, ',') from {schema}.applications where id in ('{ok_ids[0]}','{ok_ids[1]}')"), "interview_scheduled")
        check("the others keep their status", psql(f"select string_agg(distinct status, ',') from {schema}.applications where id in ('{people['Chitra']}','{people['Dipu']}')"), "shortlisted")

        # ---- twice is safe
        second = client.post(approve_url, headers=admin, json={"application_ids": ok_ids}).json()
        check("approving again does nothing", (second["scheduled"], second["already_scheduled"], second["emails_queued"]), (0, 2, 0))
        check("still two interviews and two emails", (
            int(psql(f"select count(*) from {schema}.interviews where job_id = '{job}'")),
            int(psql(f"select count(*) from {schema}.email_outbox where kind = 'interview_scheduled' and application_id in ({ids})")),
        ), (2, 2))

        # ---- list
        listing = client.get(f"/interviews/jobs/{job}", headers=recruiter)
        check("a recruiter can read the list", listing.status_code, 200)
        listed = [datetime.fromisoformat(i["scheduled_at"]) for i in listing.json()["items"]]
        check("list is in time order and has the same slots", listed, sorted(starts))

        # ---- slot collision: another approval must not take a used slot
        extra = client.post(
            f"/public/jobs/{job}/applications",
            data={"full_name": "Eshan Test", "email": f"eshan-{uuid.uuid4().hex[:4]}@example.com"},
            files={"cv": ("cv.pdf", make_pdf(["Python developer.", "Five years of work."]), "application/pdf")},
        ).json()["application_id"]
        psql(f"update {schema}.applications set status='shortlisted' where id = '{extra}'")
        client.post("/exams/send-links", headers=admin)
        body = psql(f"select body from {schema}.email_outbox where application_id = '{extra}' and kind = 'exam_link'")
        token = body.split("token=")[1].split()[0]
        started = client.post(f"/public/exams/{token}/start").json()
        client.post(f"/public/exams/{token}/submit", json={"answers": {q["id"]: q["options"].index("right") for q in started["questions"]}})
        third = client.post(approve_url, headers=admin, json={"application_ids": [extra]}).json()
        new_start = datetime.fromisoformat(third["items"][0]["scheduled_at"])
        check("a later approval gets a slot nobody else has", new_start not in starts, True)

        # ---- step (g): the Meet link, 12 hours before
        hr_email = env.get("HR_EMAIL", "recruiter@padmasoft.example.com")
        link_url = "/interviews/send-links"

        def link_mails(app_id: str, kind: str) -> int:
            return int(psql(f"select count(*) from {schema}.email_outbox where application_id = '{app_id}' and kind = '{kind}'"))

        def link_sent(app_id: str) -> bool:
            return psql(f"select link_sent_at is not null from {schema}.interviews where application_id = '{app_id}'") == "t"

        check("send-links needs a login", client.post(link_url).status_code, 401)
        check("a recruiter cannot run send-links", client.post(link_url, headers=recruiter).status_code, 403)

        every = [people["Aisha"], people["Bilal"], extra]
        client.post(link_url, headers=admin)
        check("interviews more than 12 hours away get no link yet", (sum(link_mails(a, "interview_link") for a in every), any(link_sent(a) for a in every)), (0, False))

        # Aisha: 6 hours away -> link goes out now (to her and to HR)
        psql(f"update {schema}.interviews set scheduled_at = now() + interval '6 hours', ends_at = now() + interval '6 hours 30 minutes' where application_id = '{people['Aisha']}'")
        sent_now = client.post(link_url, headers=admin)
        check("send-links works for an admin", (sent_now.status_code, sent_now.json()["queued"] >= 1), (200, True))
        check("Aisha got the link email, HR got one too", (link_mails(people["Aisha"], "interview_link"), link_mails(people["Aisha"], "interview_link_hr")), (1, 1))
        check("Aisha's interview is marked as sent", link_sent(people["Aisha"]), True)
        check("Bilal (more than 12 hours away) is untouched", (link_mails(people["Bilal"], "interview_link"), link_sent(people["Bilal"])), (0, False))
        to_applicant = psql(f"select to_email from {schema}.email_outbox where application_id = '{people['Aisha']}' and kind = 'interview_link'")
        to_hr = psql(f"select to_email from {schema}.email_outbox where application_id = '{people['Aisha']}' and kind = 'interview_link_hr'")
        check("the applicant email goes to the applicant", to_applicant.startswith("aisha-"), True)
        check("the HR email goes to HR_EMAIL", to_hr, hr_email)
        check("the link email contains the Meet link", "meet.example.com" in psql(f"select body from {schema}.email_outbox where application_id = '{people['Aisha']}' and kind = 'interview_link'"), True)

        client.post(link_url, headers=admin)
        check("running again sends nothing twice", (link_mails(people["Aisha"], "interview_link"), link_mails(people["Aisha"], "interview_link_hr")), (1, 1))

        # Bilal: 11 hours away -> now inside the 12 hour window
        psql(f"update {schema}.interviews set scheduled_at = now() + interval '11 hours', ends_at = now() + interval '11 hours 30 minutes' where application_id = '{people['Bilal']}'")
        client.post(link_url, headers=admin)
        check("Bilal gets the link inside the 12 hour window", (link_mails(people["Bilal"], "interview_link"), link_sent(people["Bilal"])), (1, True))

        # Eshan: the interview is already over -> no link
        psql(f"update {schema}.interviews set scheduled_at = now() - interval '3 hours', ends_at = now() - interval '2 hours 30 minutes' where application_id = '{extra}'")
        client.post(link_url, headers=admin)
        check("an interview that is already over gets no link", (link_mails(extra, "interview_link"), link_sent(extra)), (0, False))

        # The emails really go out (mock sender)
        client.post("/notifications/send-pending", headers=admin)
        check("the link emails are sent", psql(f"select string_agg(distinct status, ',') from {schema}.email_outbox where kind in ('interview_link','interview_link_hr') and application_id in ('{people['Aisha']}','{people['Bilal']}')"), "sent")

        # ---- step (h): interviewer feedback and the admin's final decision
        by_app = {i["application_id"]: i["interview_id"] for i in client.get(f"/interviews/jobs/{job}", headers=admin).json()["items"]}
        aisha_i, bilal_i, eshan_i = by_app[people["Aisha"]], by_app[people["Bilal"]], by_app[extra]
        good = {"feedback": "Strong Python and clear communication.", "rating": 4, "recommendation": "select"}

        def feedback(interview_id, headers, body=good):
            return client.post(f"/interviews/{interview_id}/feedback", headers=headers, json=body)

        def decide(interview_id, headers, decision):
            return client.post(f"/interviews/{interview_id}/decision", headers=headers, json={"decision": decision})

        def app_status(app_id: str) -> str:
            return psql(f"select status from {schema}.applications where id = '{app_id}'")

        check("feedback needs a login", client.post(f"/interviews/{eshan_i}/feedback", json=good).status_code, 401)
        check("decision needs a login", client.post(f"/interviews/{eshan_i}/decision", json={"decision": "selected"}).status_code, 401)
        check("unknown interview (feedback)", feedback(uuid.uuid4(), recruiter).status_code, 404)
        check("unknown interview (decision)", decide(uuid.uuid4(), admin, "selected").status_code, 404)
        check("rating 6 is refused", feedback(eshan_i, recruiter, good | {"rating": 6}).status_code, 422)
        check("rating 0 is refused", feedback(eshan_i, recruiter, good | {"rating": 0}).status_code, 422)
        check("too short feedback is refused", feedback(eshan_i, recruiter, good | {"feedback": "ok"}).status_code, 422)
        check("unknown recommendation is refused", feedback(eshan_i, recruiter, good | {"recommendation": "maybe"}).status_code, 422)
        check("unknown decision is refused", decide(eshan_i, admin, "maybe").status_code, 422)

        check("no feedback before the interview starts", feedback(aisha_i, recruiter).status_code, 409)
        check("no decision without feedback", decide(eshan_i, admin, "selected").status_code, 409)

        # Eshan: his interview is over, so feedback is allowed
        saved = feedback(eshan_i, recruiter)
        check("a recruiter records feedback", saved.status_code, 200)
        check("feedback is returned", (saved.json()["rating"], saved.json()["recommendation"], saved.json()["feedback_at"] is not None), (4, "select", True))
        check("who wrote it is stored", psql(f"select feedback_by is not null from {schema}.interviews where id = '{eshan_i}'"), "t")
        again = feedback(eshan_i, admin, good | {"rating": 5, "feedback": "Updated notes after a second look."})
        check("feedback can be changed before the decision", (again.status_code, again.json()["rating"]), (200, 5))
        check("the application is not decided yet", app_status(extra), "interview_scheduled")
        check("a recruiter cannot decide", decide(eshan_i, recruiter, "selected").status_code, 403)
        done = decide(eshan_i, admin, "selected")
        check("the admin decides", (done.status_code, done.json()["decision"], done.json()["decided_at"] is not None), (200, "selected", True))
        check("the application is selected", app_status(extra), "selected")
        check("deciding twice is refused", decide(eshan_i, admin, "not_selected").status_code, 409)
        check("the decision did not change", app_status(extra), "selected")
        check("feedback after the decision is refused", feedback(eshan_i, recruiter).status_code, 409)

        # Bilal: the admin may decide differently from the recommendation
        psql(f"update {schema}.interviews set scheduled_at = now() - interval '2 hours', ends_at = now() - interval '90 minutes' where id = '{bilal_i}'")
        check("an admin can record feedback too", feedback(bilal_i, admin, good | {"recommendation": "select"}).status_code, 200)
        rejected = decide(bilal_i, admin, "not_selected")
        check("the admin overrides the recommendation", (rejected.status_code, rejected.json()["decision"], rejected.json()["recommendation"]), (200, "not_selected", "select"))
        check("the application is not_selected", app_status(people["Bilal"]), "not_selected")
        check("Aisha is untouched", (app_status(people["Aisha"]), decide(aisha_i, admin, "selected").status_code), ("interview_scheduled", 409))
        listed_after = {i["application_id"]: i for i in client.get(f"/interviews/jobs/{job}", headers=recruiter).json()["items"]}
        check("the list shows feedback and decisions", (listed_after[extra]["decision"], listed_after[people["Bilal"]]["decision"], listed_after[people["Aisha"]]["decision"]), ("selected", "not_selected", None))

        # ---- step (i): result emails and the terms form
        def mails(app_id: str, kind: str) -> int:
            return int(psql(f"select count(*) from {schema}.email_outbox where application_id = '{app_id}' and kind = '{kind}'"))

        def mail_body(app_id: str, kind: str) -> str:
            return psql(f"select body from {schema}.email_outbox where application_id = '{app_id}' and kind = '{kind}'")

        check("selected applicant got one congratulations email", mails(extra, "interview_selected"), 1)
        check("the congratulations email has the terms link", "/ui/terms.html?token=" in mail_body(extra, "interview_selected"), True)
        check("rejected applicant got one thank-you email", mails(people["Bilal"], "interview_not_selected"), 1)
        check("the thank-you email has no link and no promise", ("token=" in mail_body(people["Bilal"], "interview_not_selected"), "selected for" in mail_body(people["Bilal"], "interview_not_selected")), (False, False))
        check("nobody else got a result email", (mails(people["Aisha"], "interview_selected"), mails(people["Aisha"], "interview_not_selected"), mails(extra, "interview_not_selected"), mails(people["Bilal"], "interview_selected")), (0, 0, 0, 0))
        check("a rejected applicant gets no terms form", int(psql(f"select count(*) from {schema}.terms_acceptances where application_id = '{people['Bilal']}'")), 0)

        terms_token = mail_body(extra, "interview_selected").split("token=")[1].split()[0]
        check("only a hash of the token is stored", psql(f"select token_hash from {schema}.terms_acceptances where application_id = '{extra}'") not in ("", terms_token), True)
        listed_terms = {i["application_id"]: i for i in client.get(f"/interviews/jobs/{job}", headers=recruiter).json()["items"]}
        check("the list shows terms status pending for the selected one only", (listed_terms[extra]["terms_status"], listed_terms[people["Bilal"]]["terms_status"], listed_terms[people["Aisha"]]["terms_status"]), ("pending", None, None))

        check("unknown terms token", client.get("/public/terms/not-a-real-token").status_code, 404)
        check("very long terms token", client.get("/public/terms/" + "a" * 500).status_code, 404)
        check("unknown token cannot accept", client.post("/public/terms/nope/accept", json={"full_name": "Eshan Test", "agree": True}).status_code, 404)
        page = client.get(f"/public/terms/{terms_token}")
        check("the terms page opens without login", (page.status_code, page.json()["state"], page.json()["applicant_name"]), (200, "pending", "Eshan Test"))
        check("the page shows the terms text", "Terms and conditions" in page.json()["terms_text"], True)
        check("the page shows no private data", {"email", "applicant_email", "score", "feedback", "rating"} & set(page.json()), set())

        # expired link
        psql(f"update {schema}.terms_acceptances set expires_at = now() - interval '1 minute' where application_id = '{extra}'")
        check("an expired link is shown as expired", client.get(f"/public/terms/{terms_token}").json()["state"], "expired")
        check("an expired link cannot accept", client.post(f"/public/terms/{terms_token}/accept", json={"full_name": "Eshan Test", "agree": True}).status_code, 409)
        check("the list shows expired", {i["application_id"]: i for i in client.get(f"/interviews/jobs/{job}", headers=recruiter).json()["items"]}[extra]["terms_status"], "expired")
        psql(f"update {schema}.terms_acceptances set expires_at = now() + interval '7 days' where application_id = '{extra}'")

        # bad answers
        accept_url = f"/public/terms/{terms_token}/accept"
        check("the box must be ticked", client.post(accept_url, json={"full_name": "Eshan Test", "agree": False}).status_code, 422)
        check("the box is required", client.post(accept_url, json={"full_name": "Eshan Test"}).status_code, 422)
        check("a name is required", client.post(accept_url, json={"full_name": " ", "agree": True}).status_code, 422)
        check("nothing was saved by the bad answers", psql(f"select accepted_at is null from {schema}.terms_acceptances where application_id = '{extra}'"), "t")

        accepted = client.post(accept_url, json={"full_name": "  Eshan Test  ", "agree": True})
        check("the applicant accepts", (accepted.status_code, accepted.json()["accepted_at"] is not None), (200, True))
        check("the typed name is saved", psql(f"select signed_name from {schema}.terms_acceptances where application_id = '{extra}'"), "Eshan Test")
        check("accepting twice is refused", client.post(accept_url, json={"full_name": "Someone Else", "agree": True}).status_code, 409)
        check("the first answer is kept", psql(f"select signed_name from {schema}.terms_acceptances where application_id = '{extra}'"), "Eshan Test")
        check("the page now shows accepted", client.get(f"/public/terms/{terms_token}").json()["state"], "accepted")
        done_item = {i["application_id"]: i for i in client.get(f"/interviews/jobs/{job}", headers=recruiter).json()["items"]}[extra]
        check("the list shows accepted with the time", (done_item["terms_status"], done_item["terms_accepted_at"] is not None), ("accepted", True))

        client.post("/notifications/send-pending", headers=admin)
        check("the result emails are sent", psql(f"select string_agg(distinct status, ',') from {schema}.email_outbox where kind in ('interview_selected','interview_not_selected') and application_id in ('{extra}','{people['Bilal']}')"), "sent")
    finally:
        check("cleanup: delete the test job", client.delete(f"/jobs/{job}", headers=admin).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
