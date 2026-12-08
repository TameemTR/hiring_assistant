"""Tools the model may ask for. The model only asks; this code runs them."""

from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.integrations.embeddings.base import EmbeddingError
from app.integrations.llm.base import ToolSpec
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.services import ApplicationService
from app.modules.auth.models import User, UserRole
from app.modules.knowledge.services import KnowledgeService

ALLOWED_ROLES = {UserRole.ADMIN, UserRole.RECRUITER}


class SearchApplicationsArgs(BaseModel):
    job_title: str | None = None
    status: ApplicationStatus | None = None
    keyword: str | None = None
    limit: int = Field(default=10, ge=1, le=20)


class PipelineStatsArgs(BaseModel):
    job_title: str | None = None


class SearchPoliciesArgs(BaseModel):
    query: str = Field(min_length=3, max_length=300)


TOOLS = [
    ToolSpec(
        name="search_applications",
        description=(
            "Search job applications in the company database. Returns applicant name, "
            "job, status and a short CV excerpt, plus the total number of matches."
        ),
        parameters={
            "type": "object",
            "properties": {
                "job_title": {
                    "type": "string",
                    "description": "Part of a job title, e.g. 'backend'.",
                },
                "status": {
                    "type": "string",
                    "enum": [s.value for s in ApplicationStatus],
                },
                "keyword": {
                    "type": "string",
                    "description": "ONE word to find in the name or CV, e.g. 'FastAPI'.",
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
        },
    ),
    ToolSpec(
        name="get_job_pipeline_stats",
        description=(
            "Count applications per job and per status. Use it for questions about how "
            "many applied or whether a job reached its minimum number of applications."
        ),
        parameters={
            "type": "object",
            "properties": {
                "job_title": {
                    "type": "string",
                    "description": "Part of a job title. Leave out to get every job.",
                },
            },
        },
    ),
    ToolSpec(
        name="search_policies",
        description=(
            "Search the company's hiring policy documents. Returns the most relevant "
            "sections, or found=false when the policy does not cover the question."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "A short question in English.",
                },
            },
            "required": ["query"],
        },
    ),
]


async def execute_tool(
    applications: ApplicationService,
    knowledge: KnowledgeService,
    user: User,
    name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    # The role comes from the database user, never from anything the model says.
    if user.role not in ALLOWED_ROLES:
        return {"error": "You are not allowed to use this tool."}
    try:
        if name == "search_applications":
            args = SearchApplicationsArgs.model_validate(arguments)
            result = await applications.search(**args.model_dump())
            return result.model_dump(mode="json")
        if name == "get_job_pipeline_stats":
            args = PipelineStatsArgs.model_validate(arguments)
            stats = await applications.pipeline_stats(job_title=args.job_title)
            return {"jobs": [s.model_dump(mode="json") for s in stats]}
        if name == "search_policies":
            args = SearchPoliciesArgs.model_validate(arguments)
            found = await knowledge.search(args.query)
            return found.model_dump(mode="json")
    except EmbeddingError as exc:
        return {"error": exc.message}
    except ValidationError:
        return {"error": f"Invalid arguments for {name}."}
    return {"error": f"Unknown tool: {name}"}
