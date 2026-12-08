"""Chunk, embed and store every policy file. Safe to run again: it replaces them.

Usage: python -m scripts.ingest_knowledge
"""

import asyncio
from pathlib import Path

from app.db import all_models  # noqa: F401
from app.db.session import SessionLocal, engine
from app.integrations.embeddings.base import EmbeddingError
from app.modules.knowledge.dependencies import build_knowledge_service

POLICY_DIR = Path(__file__).parent / "data" / "policies"
ATTEMPTS = 60  # the embedding service downloads its model on the first start


async def main() -> None:
    async with SessionLocal() as session:
        service = build_knowledge_service(session)
        for path in sorted(POLICY_DIR.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            for attempt in range(1, ATTEMPTS + 1):
                try:
                    count = await service.ingest_document(path.stem, text)
                    break
                except EmbeddingError:
                    if attempt == ATTEMPTS:
                        raise
                    print("Waiting for the embedding service...")
                    await asyncio.sleep(5)
            print(f"{path.name}: {count} chunks")
        await session.commit()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
