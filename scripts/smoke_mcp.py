"""Smoke test for MCP over HTTP and stdio. Usage: uv run python -m scripts.smoke_mcp [base_url]"""

import asyncio
import json
import sys
from pathlib import Path

import httpx2
from mcp import Client, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8002"
ROOT = Path(__file__).resolve().parent.parent


def env(name: str) -> str:
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit(f"{name} is missing in .env")


async def exercise(client: Client) -> None:
    print("  tools:    ", [t.name for t in (await client.list_tools()).tools])
    print("  resources:", [r.uri_template for r in (await client.list_resource_templates()).resource_templates])
    print("  prompts:  ", [p.name for p in (await client.list_prompts()).prompts])

    stats = (await client.call_tool("get_job_pipeline_stats", {})).structured_content["result"]
    print("  stats:     jobs =", len(stats), "applications =", sum(s["total_applications"] for s in stats))

    found = (await client.call_tool("search_applications", {"limit": 3})).structured_content
    print("  search:    total =", found["total"], "| '@' in output:", "@" in json.dumps(found))

    job = await client.read_resource(f"job://{stats[0]['job_id']}")
    print("  resource:  ", json.loads(job.contents[0].text)["title"])

    prompt = await client.get_prompt(
        "candidate_evaluation",
        {"application_id": found["applications"][0]["application_id"]},
    )
    text = prompt.messages[0].content.text
    print("  prompt:    ", len(text), "chars | has <cv_text>:", "<cv_text>" in text)

    missing = "00000000-0000-0000-0000-000000000000"
    for label, call in [
        ("missing job", client.read_resource(f"job://{missing}")),
        ("missing application", client.get_prompt("candidate_evaluation", {"application_id": missing})),
    ]:
        try:
            await call
            print(f"  {label}: NO ERROR (wrong)")
        except Exception as exc:
            print(f"  {label}: {exc}")


async def main() -> None:
    async with httpx2.AsyncClient() as http:
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        no_token = await http.post(f"{BASE}/mcp", json=body)
        bad_token = await http.post(f"{BASE}/mcp", json=body, headers={"Authorization": "Bearer nonsense"})
        print("no token  expected 401 got", no_token.status_code, no_token.text)
        print("bad token expected 401 got", bad_token.status_code)
        login = await http.post(
            f"{BASE}/api/v1/auth/login",
            data={"username": env("SEED_RECRUITER_EMAIL"), "password": env("SEED_RECRUITER_PASSWORD")},
        )
        token = login.json()["access_token"]

    print("HTTP /mcp")
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
        async with Client(streamable_http_client(f"{BASE}/mcp", http_client=http)) as client:
            await exercise(client)

    print("stdio")
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server"], cwd=ROOT)
    async with Client(params) as client:
        await exercise(client)


asyncio.run(main())
