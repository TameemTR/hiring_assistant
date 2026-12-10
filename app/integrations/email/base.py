from typing import Protocol


class EmailError(Exception):
    """Sending an email failed."""


class EmailSender(Protocol):
    provider: str

    async def send(self, *, to_email: str, subject: str, body: str) -> None: ...
