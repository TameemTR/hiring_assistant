#!/bin/zsh
# Smoke test for auth + errors. Usage: zsh scripts/smoke_auth.sh [base_url]
BASE=${1:-http://localhost:8010/api/v1}
export $(grep '^SEED_' .env | xargs)
ADMIN_PW=$SEED_ADMIN_PASSWORD
REC_PW=$SEED_RECRUITER_PASSWORD
EMAIL="demo.$RANDOM@padmasoft.example.com"
code() { curl -s -o /tmp/smoke_body -w '%{http_code}' "$@"; }
show() { printf '%-42s expected %s got %s\n' "$1" "$2" "$3"; }

show "register new user" 201 "$(code -X POST $BASE/auth/register -H 'Content-Type: application/json' -d "{\"email\":\"$EMAIL\",\"full_name\":\"Demo User\",\"password\":\"Passw0rd!123\"}")"
grep -o '"role":"[a-z]*"' /tmp/smoke_body
show "register same email again" 409 "$(code -X POST $BASE/auth/register -H 'Content-Type: application/json' -d "{\"email\":\"$EMAIL\",\"full_name\":\"Demo User\",\"password\":\"Passw0rd!123\"}")"
show "register bad input (short password)" 422 "$(code -X POST $BASE/auth/register -H 'Content-Type: application/json' -d '{"email":"bad","full_name":"X","password":"1"}')"
cat /tmp/smoke_body | cut -c1-200; echo
show "login wrong password" 401 "$(code -X POST $BASE/auth/login -d "username=$SEED_ADMIN_EMAIL&password=wrong-password")"
cp /tmp/smoke_body /tmp/smoke_wrongpw
show "login unknown email" 401 "$(code -X POST $BASE/auth/login -d "username=nobody@padmasoft.example.com&password=wrong-password")"
cmp -s /tmp/smoke_body /tmp/smoke_wrongpw && echo "same error body for wrong email / wrong password: yes" || echo "same error body: NO"
show "login admin" 200 "$(code -X POST $BASE/auth/login --data-urlencode "username=$SEED_ADMIN_EMAIL" --data-urlencode "password=$ADMIN_PW")"
ADMIN_TOKEN=$(python3 -c "import json;print(json.load(open('/tmp/smoke_body'))['access_token'])")
show "login recruiter" 200 "$(code -X POST $BASE/auth/login --data-urlencode "username=$SEED_RECRUITER_EMAIL" --data-urlencode "password=$REC_PW")"
REC_TOKEN=$(python3 -c "import json;print(json.load(open('/tmp/smoke_body'))['access_token'])")
show "GET /me without token" 401 "$(code $BASE/auth/me)"
show "GET /me bad token" 401 "$(code $BASE/auth/me -H 'Authorization: Bearer abc.def.ghi')"
show "GET /me admin" 200 "$(code $BASE/auth/me -H "Authorization: Bearer $ADMIN_TOKEN")"
grep -o '"role":"[a-z]*"' /tmp/smoke_body
show "GET /me recruiter" 200 "$(code $BASE/auth/me -H "Authorization: Bearer $REC_TOKEN")"
grep -o '"role":"[a-z]*"' /tmp/smoke_body
show "unknown route" 404 "$(code $BASE/nope)"
cat /tmp/smoke_body; echo
