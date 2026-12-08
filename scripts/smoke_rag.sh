#!/bin/zsh
# Smoke test for policy upload and retrieval. Usage: zsh scripts/smoke_rag.sh [base_url]
BASE=${1:-http://localhost:8002/api/v1}
export $(grep '^SEED_' .env | xargs)
tok() { curl -s -X POST $BASE/auth/login --data-urlencode "username=$1" --data-urlencode "password=$2" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
AH="Authorization: Bearer $(tok "$SEED_ADMIN_EMAIL" "$SEED_ADMIN_PASSWORD")"
RH="Authorization: Bearer $(tok "$SEED_RECRUITER_EMAIL" "$SEED_RECRUITER_PASSWORD")"
code() { curl -s -o /tmp/smoke_body -w '%{http_code}' "$@"; }
show() { printf '%-40s expected %s got %s\n' "$1" "$2" "$3"; }
printf '## Referral\nEmployees get BDT 5000 for a successful referral.\n' > /tmp/smoke-referral.md
printf 'x' > /tmp/smoke.exe

show "upload as recruiter" 403 "$(code -X POST $BASE/policies -H "$RH" -F file=@/tmp/smoke-referral.md)"
show "upload wrong file type" 422 "$(code -X POST $BASE/policies -H "$AH" -F file=@/tmp/smoke.exe)"
show "upload as admin" 201 "$(code -X POST $BASE/policies -H "$AH" -F file=@/tmp/smoke-referral.md)"
show "upload again (replaces)" 201 "$(code -X POST $BASE/policies -H "$AH" -F file=@/tmp/smoke-referral.md)"
show "delete" 204 "$(code -X DELETE $BASE/policies/smoke-referral -H "$AH")"
show "delete again" 404 "$(code -X DELETE $BASE/policies/smoke-referral -H "$AH")"

search() {
  echo "Q: $1"
  curl -s -G $BASE/knowledge/search -H "$RH" --data-urlencode "q=$1" |
    python3 -c "import sys,json;d=json.load(sys.stdin);print('   found:',d['found'],[(r['section'],r['similarity']) for r in d['results']])"
}
search "How long is the probation period?"
search "Can a candidate reschedule the interview?"
search "What is the pass mark of the written test?"
search "When is candidate data deleted?"
search "What is the recipe for chicken biryani?"
search "Does the company give a car to employees?"
search "Who won the football world cup?"
