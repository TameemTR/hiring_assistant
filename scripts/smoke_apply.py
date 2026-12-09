"""Smoke test for the public application form and CV upload.

Usage: uv run python -m scripts.smoke_apply [base_url]    (default http://localhost:8002)
Reads SEED_ADMIN_EMAIL and SEED_ADMIN_PASSWORD from .env. Creates one job and deletes it at the end.
"""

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


def make_pdf(lines: list[str]) -> bytes:
    """A tiny valid PDF with one page of text. Empty list = a page with no text."""
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    stream = "BT /F1 12 Tf 50 750 Td 16 TL " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def check(name: str, got: int, expected: int) -> None:
    global failures
    ok = got == expected
    failures += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {name:55} expected {expected} got {got}")


def main() -> None:
    env = read_env()
    client = httpx.Client(base_url=BASE, timeout=120)

    token = client.post(
        "/auth/login",
        data={"username": env["SEED_ADMIN_EMAIL"], "password": env["SEED_ADMIN_PASSWORD"]},
    ).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}

    job = client.post(
        "/jobs",
        headers=auth,
        json={
            "title": f"Smoke Test Engineer {uuid.uuid4().hex[:6]}",
            "company": "Smoke Test Ltd",
            "location": "Dhaka",
            "description": "A job that exists only for the application smoke test.",
            "required_skills": ["Python"],
        },
    ).json()
    job_id = job["id"]

    try:
        apply_url = f"/public/jobs/{job_id}/applications"
        good_cv = make_pdf(
            [
                "Nadia Karim - Software Engineer",
                "Five years of Python and FastAPI experience.",
                "Built REST APIs with PostgreSQL and Docker.",
            ]
        )
        form = {"full_name": "Nadia Karim", "email": "Nadia.Karim@example.com", "phone": "+880 1712 345678"}

        check("draft job is hidden from the public", client.get(f"/public/jobs/{job_id}").status_code, 404)
        check("apply to a draft job", client.post(apply_url, data=form, files={"cv": ("cv.pdf", good_cv, "application/pdf")}).status_code, 404)

        client.patch(f"/jobs/{job_id}", headers=auth, json={"status": "published"})
        public = client.get(f"/public/jobs/{job_id}")
        check("published job is public", public.status_code, 200)
        check("public job hides internal fields", int("created_by" in public.json() or "status" in public.json()), 0)

        files = {"cv": ("nadia cv.pdf", good_cv, "application/pdf")}
        check("apply with a valid PDF", client.post(apply_url, data=form, files=files).status_code, 201)
        check("same email again (case differs)", client.post(apply_url, data={**form, "email": "NADIA.KARIM@example.com"}, files=files).status_code, 409)

        other = {**form, "email": "rafiq@example.com"}
        check("text file renamed to .pdf", client.post(apply_url, data=other, files={"cv": ("cv.pdf", b"just some text, not a pdf at all" * 5, "application/pdf")}).status_code, 422)
        check("a .docx file", client.post(apply_url, data=other, files={"cv": ("cv.docx", good_cv, "application/octet-stream")}).status_code, 422)
        check("PDF without text (scanned)", client.post(apply_url, data=other, files={"cv": ("cv.pdf", make_pdf([]), "application/pdf")}).status_code, 422)
        check("PDF larger than 2 MB", client.post(apply_url, data=other, files={"cv": ("cv.pdf", good_cv + b" " * 2_100_000, "application/pdf")}).status_code, 422)
        check("invalid email", client.post(apply_url, data={**other, "email": "not-an-email"}, files=files).status_code, 422)
        check("invalid phone", client.post(apply_url, data={**other, "phone": "abc"}, files=files).status_code, 422)
        check("missing CV file", client.post(apply_url, data=other).status_code, 422)

        check("staff list without token", client.get("/applications").status_code, 401)
        listing = client.get("/applications", headers=auth, params={"job_id": job_id})
        check("staff list for the job", listing.status_code, 200)
        check("exactly one application stored", listing.json()["total"], 1)
        item = listing.json()["items"][0]
        check("email stored in lower case", int(item["email"] == "nadia.karim@example.com"), 1)
        check("CV bytes not in the list", int("cv_pdf" in item), 0)

        cv = client.get(f"/applications/{item['id']}/cv", headers=auth)
        check("staff downloads the CV", cv.status_code, 200)
        check("download is a PDF", int(cv.content.startswith(b"%PDF-") and cv.headers["content-type"] == "application/pdf"), 1)
        check("CV download without token", client.get(f"/applications/{item['id']}/cv").status_code, 401)
        check("CV of unknown application", client.get(f"/applications/{uuid.uuid4()}/cv", headers=auth).status_code, 404)

        client.patch(f"/jobs/{job_id}", headers=auth, json={"status": "closed"})
        check("apply to a closed job", client.post(apply_url, data=other, files=files).status_code, 409)
    finally:
        check("cleanup: delete the test job", client.delete(f"/jobs/{job_id}", headers=auth).status_code, 204)

    print(f"\n{'ALL PASSED' if not failures else f'{failures} FAILED'}")
    sys.exit(1 if failures else 0)


main()
