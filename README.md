# Hiring Assistant

A policy-aware hiring assistant API for the recruiter side: FastAPI, PostgreSQL (pgvector), an LLM with tool calling, RAG and an MCP server.

## Links

- Git repository: https://github.com/TameemTR/hiring_assistant
- Live API (Swagger): https://hiring-assistant-api-xtso.onrender.com/docs
- Demo video: _to be added_

The live service runs on a free plan and sleeps when idle, so the first request can take about a minute.

## Who it is for

**Customer:** small and mid-sized software firms and agencies in Bangladesh with 1-2 HR people.

**Problem:** HR loses time and makes mistakes handling job posts, applications, tests and interviews across forms, Excel, email and phone calls.

**Why pay:** one tracked pipeline, and answers grounded in the company's own hiring policy instead of memory.

**Business model (proposed):** monthly subscription per company.

Applicants have no accounts. Staff roles are stored in the database:

| Role | Can do |
|---|---|
| `admin` | Everything a recruiter can, plus create, update and delete jobs, upload and delete policies, create users |
| `recruiter` | Read jobs, policies and applications, use the chat and MCP |

## What works now

- JWT authentication with argon2 password hashing, expiring tokens and role checks
- Jobs CRUD with search and filters
- Public application page (`/ui/apply.html?job=<id>`): applicants need no account and upload a PDF CV (up to 2 MB, text is extracted and stored with the PDF in the database); the same email can apply once per job; closed after the deadline
- Staff see the applications of a job and download CVs
- LinkedIn post: for a published job the AI writes a post with the application link (only facts from the job; the link is added if the model leaves it out). The admin edits it and then posts it, or copies it, posts it by hand and marks it as posted. Posting uses a **mock** LinkedIn client for now (clearly labelled, nothing reaches LinkedIn); a reposted job can get a new post
- Deadline handling: when the application window ends, a job with enough applications moves to `screening`; one with too few moves to `awaiting_decision`, and the admin extends the deadline or reposts it. The check runs at start, every few minutes, and on demand (`POST /api/v1/jobs/process-due`); running it twice is safe
- AI screening of CVs: score 0-100, strengths, gaps and reasons in a validated structure (anything else is rejected). Judges job-related criteria only; CV text is treated as untrusted data. The admin can override a score (the AI score stays visible) and approves the shortlist
- Email outbox: every email is stored with a status (`pending`, `sent`, `failed`) and a unique key, so nothing is sent twice; failed emails can be retried. Sending uses a **mock sender** for now (clearly labelled, no real email leaves the app); the real Gmail API sender comes later
- Shortlist email: each shortlisted applicant gets one email with the MCQ date (Bangladesh time)
- MCQ exam: the admin uploads a question PDF and sets the pattern (number of questions, minutes, marks, optional questions per topic). The app picks the questions by code (no AI writes or changes them), the admin reviews and approves. One hour before the start each shortlisted applicant gets a personal link by email (only a hash of it is stored, it expires when the start window closes). The applicant opens `/ui/exam.html?token=...`, has one attempt, a server-checked timer and shuffled questions; answers are graded by code and the applicant is not shown the score. Staff see scores and pass or fail against the job's pass mark
- Interviews: the admin approves the applicants who passed the MCQ. Each gets the first free slot in the HR calendar (Sunday to Thursday, 10:00-17:00 Bangladesh time, 30 minutes) and an email with the date. The calendar event is created **without guests**, so the Meet link is not shared early. 12 hours before the interview (or at once if it is closer) the guests are invited and the applicant and HR each get an email with the Meet link. The calendar is a **mock** for now (clearly labelled; the link it makes is not a real meeting); Google Calendar and Meet come later
- Interview result: the interviewer (recruiter or admin) records notes, a rating from 1 to 5 and a recommendation; the admin makes the final decision, which may differ from the recommendation and cannot be changed. Selected applicants get a congratulations email with a personal terms and conditions link (valid 7 days, only a hash is stored); they open `/ui/terms.html?token=...`, type their name and tick the box, and the answer is saved with the time. Others get a thank-you email. The terms text is a **sample** in `app/modules/interviews/terms.py`
- Simple web UI at `/ui/` (login, jobs, applications, screening, MCQ setup and results, interviews, assistant chat, policy)
- "Hiring Assistant" chat (multi-turn) with database tools: `search_applications`, `get_job_pipeline_stats`, `search_policies`
- RAG over the company hiring policy; it says so when the policy does not cover a question
- MCP server over HTTP (`/mcp`) and stdio
- Consistent JSON errors without stack traces

**Planned, not built yet:** real Google Calendar and Meet, real Gmail sending, real LinkedIn posting (the draft, review and manual-post flow already works).

### Hiring pipeline states

Job: `draft` -> `published` -> (deadline) -> `screening`, or `awaiting_decision` -> extend / repost -> `published` again. Application: `submitted` -> `screened` -> `shortlisted` -> `interview_scheduled` -> `selected` or `not_selected`. Exam: `draft` -> `approved`; each applicant's attempt is `not started` -> `in progress` -> `submitted`.

Screening costs one AI call per CV, so it is started by the admin (up to 20 CVs per run, run again for more) and never repeats a CV that already has a result.

## Project structure

```
app/
  main.py, api.py      application and /api/v1 router
  core/                settings, security, errors
  db/                  async SQLAlchemy base and session
  integrations/        llm/ and embeddings/ (LangChain), email/, calendar/, linkedin/ (each with a labelled mock mode)
  mcp_server/          MCP tools, resource, prompt
  modules/<feature>/   controllers, services, repositories, schemas, models, dependencies
alembic/               database migrations
scripts/               seed, ingest, smoke tests
```

Controllers handle HTTP, services hold the logic, repositories hold the queries, and they are wired with `Depends`.

## Quick start (Docker)

You need Git and Docker with Compose. No API key and no external accounts are needed.

**1. Clone and create `.env`**

```bash
git clone https://github.com/TameemTR/hiring_assistant.git
cd hiring_assistant
cp .env.example .env
```

On Apple Silicon (M1 or later), set this in `.env`:

```
EMBEDDINGS_IMAGE=ghcr.io/huggingface/text-embeddings-inference:cpu-arm64-1.9
```

The values in `.env.example` are enough for a local try. Change `DB_PASSWORD`, `JWT_SECRET_KEY` and the seed passwords for anything else.

**2. Start the backend, PostgreSQL with pgvector, and the embedding service**

```bash
docker compose up -d --build
```

Database migrations run automatically when the backend starts. To run them by hand: `docker compose exec backend python -m alembic upgrade head`.

**3. Seed demo data and ingest the hiring policy**

```bash
docker compose exec backend python -m scripts.seed_users
docker compose exec backend python -m scripts.seed_jobs
docker compose exec backend python -m scripts.ingest_knowledge
```

The embedding service downloads its model on the first start. The ingest script waits for it.

**4. Open** http://localhost:8002/docs

Click **Authorize** and use `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD` from your `.env`.

### Chat mode

All AI calls go through LangChain (`langchain-openai` chat model, tools, prompts, output parser, text splitters, embeddings) inside `app/integrations/`. `LLM_PROVIDER=mock` (default) gives clearly labelled mock replies with no key. For real answers set `LLM_PROVIDER=openai` and `LLM_API_KEY`, then run `docker compose up -d` again.

## Run without Docker for the backend

Needs [uv](https://docs.astral.sh/uv/). The database and embedding service still run in Docker, and the `.env.example` host settings already point to them.

```bash
docker compose up -d db embedder
uv sync
uv run alembic upgrade head
uv run python -m scripts.seed_users
uv run python -m scripts.seed_jobs
uv run python -m scripts.ingest_knowledge
uv run uvicorn app.main:app --port 8010
```

## Settings

Every setting is listed with comments in [`.env.example`](.env.example). The app refuses to start without `DB_PASSWORD` and `JWT_SECRET_KEY`, and without `LLM_API_KEY` when a provider is `openai`.

## Endpoints

| Method and path | Who |
|---|---|
| `POST /api/v1/auth/register` | see below |
| `POST /api/v1/auth/login` | anyone |
| `GET /api/v1/auth/me` | logged in |
| `GET /api/v1/jobs`, `GET /api/v1/jobs/{job_id}` | staff |
| `POST /api/v1/jobs`, `PATCH` and `DELETE /api/v1/jobs/{job_id}` | admin |
| `POST /api/v1/jobs/{job_id}/extend`, `POST /api/v1/jobs/process-due` | admin |
| `POST /api/v1/posts/jobs/{job_id}/draft`, `PATCH /api/v1/posts/jobs/{job_id}`, `POST /api/v1/posts/jobs/{job_id}/share`, `POST /api/v1/posts/jobs/{job_id}/mark-posted` | admin |
| `GET /api/v1/posts/jobs/{job_id}` | staff |
| `POST /api/v1/screening/jobs/{job_id}/run`, `PATCH /api/v1/screening/applications/{id}/override`, `POST /api/v1/screening/jobs/{job_id}/shortlist` | admin |
| `POST /api/v1/exams/jobs/{job_id}` (question PDF + pattern), `GET` and `DELETE` (draft only) `/api/v1/exams/jobs/{job_id}`, `POST /api/v1/exams/jobs/{job_id}/approve`, `POST /api/v1/exams/send-links` | admin |
| `GET /api/v1/exams/jobs/{job_id}/results` | staff |
| `POST /api/v1/interviews/jobs/{job_id}/approve`, `POST /api/v1/interviews/send-links`, `POST /api/v1/interviews/{id}/decision` | admin |
| `GET /api/v1/interviews/jobs/{job_id}`, `POST /api/v1/interviews/{id}/feedback` | staff |
| `GET /api/v1/public/terms/{token}`, `POST /api/v1/public/terms/{token}/accept` | the selected applicant's personal link |
| `GET /api/v1/notifications`, `POST /api/v1/notifications/send-pending`, `POST /api/v1/notifications/{id}/retry` | staff (list), admin (send, retry) |
| `GET /api/v1/public/exams/{token}`, `POST /api/v1/public/exams/{token}/start`, `POST /api/v1/public/exams/{token}/submit` | the applicant's personal link |
| `GET /api/v1/screening/jobs/{job_id}/results` | staff |
| `GET /api/v1/applications`, `GET /api/v1/applications/{id}/cv` | staff |
| `GET /api/v1/public/jobs/{job_id}`, `POST /api/v1/public/jobs/{job_id}/applications` | anyone (applicants) |
| `POST /api/v1/chat` | staff |
| `GET /api/v1/policies` | staff |
| `POST /api/v1/policies`, `DELETE /api/v1/policies/{name}` | admin |
| `GET /api/v1/knowledge/search?q=...` | staff |
| `GET /api/v1/health`, `GET /api/v1/health/db` | anyone |
| `/mcp` | staff token |

**Registration:** a new user is always a `recruiter`. With `ALLOW_PUBLIC_REGISTRATION=true` (local `.env.example`) anyone can register. On the live server it is `false`, so only an admin token can register users; without one the answer is 401. This protects applicant data and API credit.

## Example requests

For the Docker setup above. Replace the password if you changed it.

**Register and log in** (login is an OAuth2 form; `username` is the email)

```bash
BASE=http://localhost:8002/api/v1

curl -X POST $BASE/auth/register -H "Content-Type: application/json" \
  -d '{"email":"nadia@padmasoft.example.com","full_name":"Nadia Karim","password":"Passw0rd!123"}'

TOKEN=$(curl -s -X POST $BASE/auth/login \
  -d "username=admin@padmasoft.example.com&password=change-me" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl $BASE/auth/me -H "Authorization: Bearer $TOKEN"
```

**Jobs CRUD**

```bash
# create (admin)
JOB_ID=$(curl -s -X POST $BASE/jobs -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"title":"QA Engineer","company":"Padma Software Ltd","location":"Dhaka","description":"Test our web applications and write automated test cases.","required_skills":["Selenium","Python"],"deadline_days":14,"min_applications":5,"mcq_pass_mark":60}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")

# list with search and filter
curl "$BASE/jobs?title=engineer&status=published" -H "Authorization: Bearer $TOKEN"

# get one, update, delete
curl $BASE/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN"
curl -X PATCH $BASE/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"status":"published"}'
curl -X DELETE $BASE/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN"
```

**Chat** (send earlier messages in `history`)

```bash
curl -X POST $BASE/chat -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"How many applications does each job have?","history":[]}'

curl -X POST $BASE/chat -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"message":"And the probation period?","history":[{"role":"user","content":"I have a policy question."},{"role":"assistant","content":"Sure, what would you like to know?"}]}'
```

**Apply for a job** (public, no token; the job must be published)

```bash
curl -X POST $BASE/public/jobs/$JOB_ID/applications \
  -F "full_name=Nadia Karim" -F "email=nadia@example.com" -F "cv=@my-cv.pdf;type=application/pdf"

curl "$BASE/applications?job_id=$JOB_ID" -H "Authorization: Bearer $TOKEN"
```

**LinkedIn post** (admin token, job must be published)

```bash
# the AI writes a draft with the application link, you edit it, then post (mock) or mark it as posted by hand
curl -X POST $BASE/posts/jobs/$JOB_ID/draft -H "Authorization: Bearer $TOKEN"
curl -X PATCH $BASE/posts/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"text":"<edited text that still contains the application link>"}'
curl -X POST $BASE/posts/jobs/$JOB_ID/share -H "Authorization: Bearer $TOKEN"
# or: curl -X POST $BASE/posts/jobs/$JOB_ID/mark-posted -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"post_url":"https://www.linkedin.com/feed/update/..."}'
```

**Deadline and screening** (admin token)

```bash
# check deadlines now, or give a job more days
curl -X POST $BASE/jobs/process-due -H "Authorization: Bearer $TOKEN"
curl -X POST $BASE/jobs/$JOB_ID/extend -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"extra_days":7}'

# job in screening: score the CVs, read the ranking, override one score, approve the shortlist
curl -X POST $BASE/screening/jobs/$JOB_ID/run -H "Authorization: Bearer $TOKEN"
curl $BASE/screening/jobs/$JOB_ID/results -H "Authorization: Bearer $TOKEN"
curl -X PATCH $BASE/screening/applications/$APPLICATION_ID/override -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"score":85,"note":"Strong portfolio"}'
curl -X POST $BASE/screening/jobs/$JOB_ID/shortlist -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d "{\"application_ids\":[\"$APPLICATION_ID\"],\"mcq_starts_at\":\"2026-12-20T15:00:00+06:00\"}"
```

**MCQ** (admin token). The question PDF needs selectable text in this format: a `Topic: Python` line, then `1. Question`, options `A) ...`, and `Answer: B`. A mistake in any question rejects the whole file with a clear list.

```bash
# upload the question PDF and set the pattern (draft), review, approve
curl -X POST $BASE/exams/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN" \
  -F "question_pdf=@questions.pdf;type=application/pdf" -F total_questions=10 -F duration_minutes=30 \
  -F window_minutes=60 -F 'topic_split={"Python": 6, "SQL": 4}'
curl $BASE/exams/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN"
curl -X POST $BASE/exams/jobs/$JOB_ID/approve -H "Authorization: Bearer $TOKEN"

# make the personal links due now (normally 1 hour before the start, done by the background check) and send the emails
curl -X POST $BASE/exams/send-links -H "Authorization: Bearer $TOKEN"
curl -X POST $BASE/notifications/send-pending -H "Authorization: Bearer $TOKEN"
curl $BASE/exams/jobs/$JOB_ID/results -H "Authorization: Bearer $TOKEN"
```

```bash
# approve applicants who passed the MCQ (each gets a free slot and a date email), list, make the Meet links due now
curl -X POST $BASE/interviews/jobs/$JOB_ID/approve -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"application_ids":["<application-id>"]}'
curl $BASE/interviews/jobs/$JOB_ID -H "Authorization: Bearer $TOKEN"
curl -X POST $BASE/interviews/send-links -H "Authorization: Bearer $TOKEN"

# after the interview: feedback, then the admin's final decision (selected or not_selected)
curl -X POST $BASE/interviews/$INTERVIEW_ID/feedback -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"feedback":"Strong Python and clear communication.","rating":4,"recommendation":"select"}'
curl -X POST $BASE/interviews/$INTERVIEW_ID/decision -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"decision":"selected"}'
```

In mock mode the email text is not shown. The link is only in the stored email body, so to try an exam locally read it from the database, or use `scripts/smoke_exam_taking.py`, which does this. The same goes for the interview and terms links (`scripts/smoke_interviews.py`).

**Policy upload and retrieval**

```bash
curl -X POST $BASE/policies -H "Authorization: Bearer $TOKEN" \
  -F "file=@scripts/data/policies/hiring-policy.md"

curl -G $BASE/knowledge/search -H "Authorization: Bearer $TOKEN" \
  --data-urlencode "q=How long is the probation period?"
```

## MCP server

| Kind | Name |
|---|---|
| Tool | `search_applications` |
| Tool | `get_job_pipeline_stats` |
| Resource | `job://{job_id}` |
| Prompt | `candidate_evaluation` (argument `application_id`) |

**HTTP:** connect an MCP client to `http://localhost:8002/mcp` (live: `https://hiring-assistant-api-xtso.onrender.com/mcp`) with the header `Authorization: Bearer <token from login>`.

**stdio:** a local process that reads your `.env`, so it needs no token:

```bash
uv run python -m app.mcp_server
```

Client configuration example:

```json
{
  "mcpServers": {
    "hiring-assistant": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/hiring_assistant", "python", "-m", "app.mcp_server"]
    }
  }
}
```

Emails and phone numbers are not returned by the tools or the prompt.

## Smoke tests

With the Docker setup running (zsh and curl; the MCP test needs uv):

```bash
zsh scripts/smoke_auth.sh http://localhost:8002/api/v1
zsh scripts/smoke_jobs.sh http://localhost:8002/api/v1
zsh scripts/smoke_rag.sh http://localhost:8002/api/v1
uv run python -m scripts.smoke_mcp http://localhost:8002
uv run python -m scripts.smoke_apply http://localhost:8002
uv run python -m scripts.smoke_screening http://localhost:8002   # needs LLM_PROVIDER=mock
uv run python -m scripts.smoke_notifications http://localhost:8002
uv run python -m scripts.smoke_exams http://localhost:8002
uv run python -m scripts.smoke_exam_taking http://localhost:8002
uv run python -m scripts.smoke_interviews http://localhost:8002
uv run python -m scripts.smoke_posts http://localhost:8002        # needs LLM_PROVIDER=mock
uv run python -m scripts.smoke_question_bank
```

## Deployment (Render)

[`render.yaml`](render.yaml) creates the web service and the database. In the Render dashboard choose **New > Blueprint**, select the repository and branch `master`, and enter `LLM_API_KEY`, `SEED_ADMIN_PASSWORD` and `SEED_RECRUITER_PASSWORD`.

The free plan cannot run the local embedding service, so the deployed app uses OpenAI embeddings (same 384 dimensions). `scripts/start_render.sh` runs migrations, seeding and ingest on start. A free Render database expires 30 days after it is created. A free Render service sleeps when idle, so the background deadline check only runs while it is awake; the admin can run it by hand (`Check deadlines` in the UI, or `POST /api/v1/jobs/process-due`).
