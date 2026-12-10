"""LangChain tools for the chat. The model asks, our code runs them."""

from typing import Any

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, ValidationError

from app.integrations.embeddings.base import EmbeddingError
from app.modules.applications.models import ApplicationStatus
from app.modules.applications.services import ApplicationService
from app.modules.auth.models import User, UserRole
from app.modules.knowledge.services import KnowledgeService

ALLOWED_ROLES = {UserRole.ADMIN, UserRole.RECRUITER}


class SearchApplicationsArgs(BaseModel):
    job_title: str | None = Field(default=None, description="Part of a job title, e.g. 'backend'.")
    status: ApplicationStatus | None = None
    keyword: str | None = Field(
        default=None, description="ONE word to find in the name or CV, e.g. 'FastAPI'."
    )
    limit: int = Field(default=10, ge=1, le=20)


class PipelineStatsArgs(BaseModel):
    job_title: str | None = Field(
        default=None, description="Part of a job title. Leave out to get every job."
    )


class SearchPoliciesArgs(BaseModel):
    query: str = Field(min_length=3, max_length=300, description="A short question in English.")


def build_tools(
    applications: ApplicationService, knowledge: KnowledgeService
) -> list[StructuredTool]:
    """Tools are built per request so they use this request's DB session."""

    async def search_applications(
        job_title: str | None = None,
        status: ApplicationStatus | None = None,
        keyword: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        result = await applications.search(
            job_title=job_title, status=status, keyword=keyword, limit=limit
        )
        return result.model_dump(mode="json")

    async def get_job_pipeline_stats(job_title: str | None = None) -> dict[str, Any]:
        stats = await applications.pipeline_stats(job_title=job_title)
        return {"jobs": [s.model_dump(mode="json") for s in stats]}

    async def search_policies(query: str) -> dict[str, Any]:
        found = await knowledge.search(query)
        return found.model_dump(mode="json")

    return [
        StructuredTool.from_function(
            coroutine=search_applications,
            name="search_applications",
            description=(
                "Search job applications in the company database. Returns applicant name, "
                "job, status and a short CV excerpt, plus the total number of matches."
            ),
            args_schema=SearchApplicationsArgs,
        ),
        StructuredTool.from_function(
            coroutine=get_job_pipeline_stats,
            name="get_job_pipeline_stats",
            description=(
                "Count applications per job and per status. Use it for questions about how "
                "many applied or whether a job reached its minimum number of applications."
            ),
            args_schema=PipelineStatsArgs,
        ),
        StructuredTool.from_function(
            coroutine=search_policies,
            name="search_policies",
            description=(
                "Search the company's hiring policy documents. Returns the most relevant "
                "sections, or found=false when the policy does not cover the question."
            ),
            args_schema=SearchPoliciesArgs,
        ),
    ]


async def execute_tool(
    tools: dict[str, StructuredTool], user: User, name: str, args: dict[str, Any]
) -> dict[str, Any]:
    # role comes from the DB user, never from the model
    if user.role not in ALLOWED_ROLES:
        return {"error": "You are not allowed to use this tool."}
    tool = tools.get(name)
    if tool is None:
        return {"error": f"Unknown tool: {name}"}
    try:
        return await tool.ainvoke(args)  # args are checked by args_schema
    except EmbeddingError as exc:
        return {"error": exc.message}
    except ValidationError:
        return {"error": f"Invalid arguments for {name}."}
