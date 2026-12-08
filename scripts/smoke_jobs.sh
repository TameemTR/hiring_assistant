#!/bin/zsh
# Smoke test for jobs CRUD, filters, roles. Usage: zsh scripts/smoke_jobs.sh [base_url]
BASE=${1:-http://localhost:8010/api/v1}
export $(grep '^SEED_' .env | xargs)
code() { curl -s -o /tmp/smoke_body -w '%{http_code}' "$@"; }
show() { printf '%-46s expected %s got %s\n' "$1" "$2" "$3"; }
tok() { curl -s -X POST $BASE/auth/login --data-urlencode "username=$1" --data-urlencode "password=$2" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
ADMIN=$(tok "$SEED_ADMIN_EMAIL" "$SEED_ADMIN_PASSWORD")
REC=$(tok "$SEED_RECRUITER_EMAIL" "$SEED_RECRUITER_PASSWORD")
AH="Authorization: Bearer $ADMIN"; RH="Authorization: Bearer $REC"
JSON='Content-Type: application/json'
NEW='{"title":"Smoke Test Engineer","company":"Padma Software Ltd","location":"Dhaka","description":"A temporary job created by the smoke test script.","required_skills":["Python"]}'

show "list jobs without token" 401 "$(code $BASE/jobs)"
show "list jobs as recruiter" 200 "$(code $BASE/jobs -H "$RH")"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   total =',d['total'],'items =',len(d['items']))"
show "search title=backend" 200 "$(code "$BASE/jobs?title=backend" -H "$RH")"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   ',[i['title'] for i in d['items']])"
show "filter status=published" 200 "$(code "$BASE/jobs?status=published" -H "$RH")"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   total =',d['total'],{i['status'] for i in d['items']})"
show "filter status=bogus" 422 "$(code "$BASE/jobs?status=bogus" -H "$RH")"
show "create as recruiter" 403 "$(code -X POST $BASE/jobs -H "$RH" -H "$JSON" -d "$NEW")"
show "create without token" 401 "$(code -X POST $BASE/jobs -H "$JSON" -d "$NEW")"
show "create invalid (short title)" 422 "$(code -X POST $BASE/jobs -H "$AH" -H "$JSON" -d '{"title":"x"}')"
show "create as admin" 201 "$(code -X POST $BASE/jobs -H "$AH" -H "$JSON" -d "$NEW")"
ID=$(python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print(d['id'])"); python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   status =',d['status'])"
show "create duplicate company+title" 409 "$(code -X POST $BASE/jobs -H "$AH" -H "$JSON" -d "$NEW")"
show "get one" 200 "$(code $BASE/jobs/$ID -H "$RH")"
show "get missing id" 404 "$(code $BASE/jobs/00000000-0000-0000-0000-000000000000 -H "$RH")"
show "get bad id format" 422 "$(code $BASE/jobs/not-a-uuid -H "$RH")"
show "update as recruiter" 403 "$(code -X PATCH $BASE/jobs/$ID -H "$RH" -H "$JSON" -d '{"location":"Sylhet"}')"
show "update as admin (publish + location)" 200 "$(code -X PATCH $BASE/jobs/$ID -H "$AH" -H "$JSON" -d '{"location":"Sylhet","status":"published"}')"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   ',d['location'],d['status'],'published_at set:',d['published_at'] is not None)"
show "update clashing title -> 409" 409 "$(code -X PATCH $BASE/jobs/$ID -H "$AH" -H "$JSON" -d '{"title":"Frontend Developer (React)"}')"
show "delete as recruiter" 403 "$(code -X DELETE $BASE/jobs/$ID -H "$RH")"
show "delete as admin" 204 "$(code -X DELETE $BASE/jobs/$ID -H "$AH")"
show "delete again" 404 "$(code -X DELETE $BASE/jobs/$ID -H "$AH")"
