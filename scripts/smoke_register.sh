#!/bin/zsh
# Checks sign-up when ALLOW_PUBLIC_REGISTRATION=false. Usage: zsh scripts/smoke_register.sh [base_url]
BASE=${1:-http://localhost:8002/api/v1}
export $(grep '^SEED_' .env | xargs)
tok() { curl -s -X POST $BASE/auth/login --data-urlencode "username=$1" --data-urlencode "password=$2" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
AH="Authorization: Bearer $(tok "$SEED_ADMIN_EMAIL" "$SEED_ADMIN_PASSWORD")"
RH="Authorization: Bearer $(tok "$SEED_RECRUITER_EMAIL" "$SEED_RECRUITER_PASSWORD")"
BODY="{\"email\":\"nadia.$RANDOM@padmasoft.example.com\",\"full_name\":\"Nadia Karim\",\"password\":\"Passw0rd!123\"}"
signup() { curl -s -o /tmp/smoke_body -w '%{http_code}' -X POST $BASE/auth/register -H 'Content-Type: application/json' -d "$BODY" "$@"; }
show() { printf '%-30s expected %s got %s\n' "$1" "$2" "$3"; }
show "sign up without token" 401 "$(signup)"
show "sign up with bad token" 401 "$(signup -H 'Authorization: Bearer nonsense')"
show "sign up as recruiter" 403 "$(signup -H "$RH")"
show "sign up as admin" 201 "$(signup -H "$AH")"
grep -o '"role":"[a-z]*"' /tmp/smoke_body
