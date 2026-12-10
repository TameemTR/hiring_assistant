"""Smoke test for step 4: the AI drafts a LinkedIn post with the form link, the admin reviews and posts it.

Usage: docker compose up -d, then
    uv run python -m scripts.smoke_posts [base_url]    (default http://localhost:8002)
Run with LLM_PROVIDER=mock (no API cost). LinkedIn is always mock for now. Deletes its job at the end.
"""

import sys
import uuid
from pathlib import Path

import httpx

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


def main() -> None:
    env = read_env()
    client = httpx.Client(base_url=BASE, timeout=60)

    def login(email: str, password: str) -> dict[str, str]:
        token = client.post("/auth/login", data={"username": email, "password": password}).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    admin = login(env["SEED_ADMIN_EMAIL"], env["SEED_ADMIN_PASSWORD"])
    recruiter = login(env["SEED_RECRUITER_EMAIL"], env["SEED_RECRUITER_PASSWORD"])

    job = client.post(
        "/jobs",
        headers=admin,
        json={
            "title": f"Smoke LinkedIn Engineer {uuid.uuid4().hex[:6]}",
            "company": "Padma Soft Ltd",
            "location": "Dhaka",
            "description": "Build and maintain FastAPI services for our hiring product.",
            "required_skills": ["Python", "FastAPI", "PostgreSQL"],
            "deadline_days": 14,
            "min_applications": 2,
        },
    ).json()
    job_id = job["id"]
    url = f"/posts/jobs/{job_id}"
    try:
        check("no token -> 401", client.post(f"{url}/draft").status_code, 401)
        check("recruiter draft -> 403", client.post(f"{url}/draft", headers=recruiter).status_code, 403)
        check("unknown job -> 404", client.post(f"/posts/jobs/{uuid.uuid4()}/draft", headers=admin).status_code, 404)
        check("draft job (not published) -> 409", client.post(f"{url}/draft", headers=admin).status_code, 409)
        check("get before any draft -> 404", client.get(url, headers=admin).status_code, 404)

        client.patch(f"/jobs/{job_id}", headers=admin, json={"status": "published"})
        r = client.post(f"{url}/draft", headers=admin)
        check("draft -> 201", r.status_code, 201)
        post = r.json()
        check("status draft", post["status"], "draft")
        check("apply link is in the text", post["apply_url"] in post["text"], True)
        check("apply link points at the form", post["apply_url"].endswith(f"/ui/apply.html?job={job_id}"), True)
        check("job title in the text", job["title"] in post["text"], True)
        check("not posted yet", post["posted_at"], None)

        check("recruiter can read -> 200", client.get(url, headers=recruiter).status_code, 200)
        check("recruiter edit -> 403", client.patch(url, headers=recruiter, json={"text": "x" * 30}).status_code, 403)
        check("edit without link -> 422", client.patch(url, headers=admin, json={"text": "A post with no link at all."}).status_code, 422)
        check("edit too short -> 422", client.patch(url, headers=admin, json={"text": "short"}).status_code, 422)
        new_text = f"Join Padma Soft as a backend engineer! Apply: {post['apply_url']}"
        r = client.patch(url, headers=admin, json={"text": new_text})
        check("edit -> 200", r.status_code, 200)
        check("edited text saved", r.json()["text"], new_text)

        r = client.post(f"{url}/draft", headers=admin)
        check("new draft replaces the old one -> 201", r.status_code, 201)
        check("still one post (same id)", r.json()["id"], post["id"])

        r = client.post(f"{url}/share", headers=admin)
        check("share (mock) -> 200", r.status_code, 200)
        shared = r.json()
        check("status posted", shared["status"], "posted")
        check("posted via mock", shared["posted_via"], "mock")
        check("mock post url", "mock-" in (shared["post_url"] or ""), True)
        check("share twice -> 409", client.post(f"{url}/share", headers=admin).status_code, 409)
        check("mark posted after share -> 409", client.post(f"{url}/mark-posted", headers=admin, json={}).status_code, 409)
        check("edit after posting -> 409", client.patch(url, headers=admin, json={"text": new_text}).status_code, 409)
        check("draft again in the same window -> 409", client.post(f"{url}/draft", headers=admin).status_code, 409)

        # Repost: the deadline passed with too few applications, the admin publishes the job again.
        client.patch(f"/jobs/{job_id}", headers=admin, json={"status": "awaiting_decision"})
        client.patch(f"/jobs/{job_id}", headers=admin, json={"status": "published"})
        r = client.post(f"{url}/draft", headers=admin)
        check("draft after repost -> 201", r.status_code, 201)
        check("back to draft", r.json()["status"], "draft")
        check("post url cleared", r.json()["post_url"], None)

        bad = client.post(f"{url}/mark-posted", headers=admin, json={"post_url": "not a url"})
        check("mark posted with bad url -> 422", bad.status_code, 422)
        r = client.post(f"{url}/mark-posted", headers=admin, json={"post_url": "https://www.linkedin.com/feed/update/123"})
        check("mark posted by hand -> 200", r.status_code, 200)
        check("posted via manual", r.json()["posted_via"], "manual")
    finally:
        client.delete(f"/jobs/{job_id}", headers=admin)

    print("ALL PASSED" if failures == 0 else f"{failures} FAILED")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
