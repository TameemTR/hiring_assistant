#!/bin/zsh
# Smoke test for the chat endpoint (mock or real provider). Usage: zsh scripts/smoke_chat.sh [base_url]
BASE=${1:-http://localhost:8002/api/v1}
export $(grep '^SEED_' .env | xargs)
code() { curl -s -o /tmp/smoke_body -w '%{http_code}' "$@"; }
show() { printf '%-46s expected %s got %s\n' "$1" "$2" "$3"; }
tok() { curl -s -X POST $BASE/auth/login --data-urlencode "username=$1" --data-urlencode "password=$2" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
REC=$(tok "$SEED_RECRUITER_EMAIL" "$SEED_RECRUITER_PASSWORD")
RH="Authorization: Bearer $REC"; JSON='Content-Type: application/json'

show "chat without token" 401 "$(code -X POST $BASE/chat -H "$JSON" -d '{"message":"hi"}')"
show "chat empty message" 422 "$(code -X POST $BASE/chat -H "$RH" -H "$JSON" -d '{"message":""}')"
show "chat bad history role" 422 "$(code -X POST $BASE/chat -H "$RH" -H "$JSON" -d '{"message":"hi","history":[{"role":"system","content":"x"}]}')"
show "chat single message" 200 "$(code -X POST $BASE/chat -H "$RH" -H "$JSON" -d '{"message":"What makes a good job post for a junior developer?"}')"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   provider =',d['provider'],'| model =',d['model']);print('   reply    =',d['reply'][:300])"
show "chat with previous messages" 200 "$(code -X POST $BASE/chat -H "$RH" -H "$JSON" -d '{"message":"And for a senior role?","history":[{"role":"user","content":"What makes a good job post for a junior developer?"},{"role":"assistant","content":"Be clear about skills and growth."}]}')"
python3 -c "import json;d=json.load(open('/tmp/smoke_body'));print('   reply    =',d['reply'][:300])"
