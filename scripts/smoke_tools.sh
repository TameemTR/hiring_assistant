#!/bin/zsh
# Smoke test for chat tool calling. Usage: zsh scripts/smoke_tools.sh [base_url]
BASE=${1:-http://localhost:8002/api/v1}
export $(grep '^SEED_' .env | xargs)
TOKEN=$(curl -s -X POST $BASE/auth/login --data-urlencode "username=$SEED_RECRUITER_EMAIL" \
  --data-urlencode "password=$SEED_RECRUITER_PASSWORD" |
  python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

ask() {
  echo "Q: $1"
  curl -s -X POST $BASE/chat -H "Authorization: Bearer $TOKEN" \
    -H 'Content-Type: application/json' -d "{\"message\":\"$1\"}" |
    python3 -c "import sys,json;d=json.load(sys.stdin);print('   tools:',d.get('tool_calls'));print('   reply:',d.get('reply',d)[:500])"
}

ask "How many applications does each job have?"
ask "Show me candidates for the backend job who know FastAPI"
