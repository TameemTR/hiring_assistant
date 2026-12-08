from fastapi import APIRouter, UploadFile, status

from app.modules.auth.dependencies import AdminUser, StaffUser
from app.modules.knowledge.dependencies import KnowledgeServiceDep
from app.modules.knowledge.schemas import PolicyDocument
from app.modules.policies.dependencies import PolicyServiceDep
from app.modules.policies.schemas import PolicyUploadResult
from app.modules.policies.services import MAX_BYTES

router = APIRouter(prefix="/policies", tags=["policies"])


@router.post("", response_model=PolicyUploadResult, status_code=status.HTTP_201_CREATED)
async def upload_policy(file: UploadFile, service: PolicyServiceDep, admin: AdminUser):
    """Upload a policy (.md or .txt). The same file name replaces the old one."""
    # Read one byte past the limit: enough to know it is too big.
    data = await file.read(MAX_BYTES + 1)
    return await service.upload(file.filename or "", data)


@router.get("", response_model=list[PolicyDocument])
async def list_policies(service: KnowledgeServiceDep, user: StaffUser):
    return await service.list_documents()


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_policy(name: str, service: KnowledgeServiceDep, admin: AdminUser):
    await service.delete_document(name)
