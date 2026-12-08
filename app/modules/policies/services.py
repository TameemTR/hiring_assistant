from pathlib import PurePath

from app.core.exceptions import InvalidInputError
from app.modules.knowledge.services import KnowledgeService
from app.modules.policies.schemas import PolicyUploadResult

ALLOWED_SUFFIXES = {".md", ".txt"}
MAX_BYTES = 200_000


class PolicyService:
    def __init__(self, knowledge: KnowledgeService) -> None:
        self.knowledge = knowledge

    async def upload(self, filename: str, data: bytes) -> PolicyUploadResult:
        path = PurePath(filename)
        if path.suffix.lower() not in ALLOWED_SUFFIXES:
            raise InvalidInputError("Upload a .md or .txt file.")
        if len(data) > MAX_BYTES:
            raise InvalidInputError("The file is larger than 200 KB.")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise InvalidInputError("The file must be UTF-8 text.") from None
        if "\x00" in text:
            raise InvalidInputError("The file must be plain text.")

        name = path.stem[:150]
        chunks = await self.knowledge.ingest_document(name, text)
        return PolicyUploadResult(name=name, chunks=chunks)
