from typing import Protocol


class EmailError(Exception):
    """Sending one email failed. The message is stored on the outbox row (never shown with secrets)."""


class EmailSender(Protocol):
    provider: str

    async def send(self, *, to_email: str, subject: str, body: str) -> None: ...
